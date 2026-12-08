"""Measure a fixed, warm local HTTP workload on a Phase 4A product copy."""

import argparse
import json
import math
import platform
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from threading import Event, Thread
from time import perf_counter
from urllib.parse import urlsplit

import httpx
import psutil

CASES = {
    "search": ("/v1/datasets", {"q": "weather", "page_size": 10}),
    "filtered_search": (
        "/v1/datasets",
        {"q": "weather", "source": "zenodo", "license": "CC-BY-4.0", "page_size": 10},
    ),
    "known_item": ("/v1/datasets", {"q": "10.5281/zenodo.8341366", "page_size": 10}),
    "detail": ("/v1/datasets/zenodo/8341366", {}),
    "profiles": ("/v1/datasets/zenodo/15388336/profiles", {}),
    "comparison_export": (
        "/v1/portability",
        {
            "left": "zenodo:8341366",
            "right": "zenodo:15388336",
            "right_file": "2d66dada-e9f4-4443-9396-2debdfce3af9",
        },
    ),
}
SEMANTIC = {
    ranker: (
        "/v1/datasets",
        {
            "q": "air temperatures and weather stations",
            "ranker": ranker,
            "page_size": 10,
        },
    )
    for ranker in ("semantic", "hybrid")
}
REPEATS = 20


def request(client, name, case):
    path, params = case
    started = perf_counter()
    try:
        response = client.get(path, params=params)
        data = response.json()
        shape = (
            isinstance(data.get("items"), list)
            if path == "/v1/datasets"
            else data.get("source_record_id") == "8341366"
            if name == "detail"
            else len(data.get("files", [])) == 4
            if name == "profiles"
            else len(data.get("records", [])) == 2 and data.get("schema_version") == 1
        )
        good = response.status_code == 200 and shape
    except (httpx.HTTPError, ValueError):
        good = False
    return name, (perf_counter() - started) * 1000, good


def summarize(items):
    samples = sorted(latency for _, latency, good in items if good)
    return {
        "requests": len(items),
        "errors": len(items) - len(samples),
        "p50_ms": round(median(samples), 3) if samples else None,
        "p95_ms": round(samples[math.ceil(0.95 * len(samples)) - 1], 3)
        if samples
        else None,
    }


def sample_rss(pid, stop, peak):
    process = psutil.Process(pid)
    while not stop.wait(0.01):
        peak[0] = max(peak[0], process.memory_info().rss)


def run(origin, pid, semantic):
    cases = SEMANTIC if semantic else CASES
    groups = {}
    idle = psutil.Process(pid).memory_info().rss
    stop = Event()
    peak = [idle]
    sampler = Thread(target=sample_rss, args=(pid, stop, peak))
    with httpx.Client(
        base_url=origin, timeout=5, trust_env=False, follow_redirects=False
    ) as client:
        capabilities = client.get("/v1/capabilities").json()["experimental_rankers"]
        if bool(capabilities) != semantic:
            raise ValueError("unexpected_semantic_server_mode")
        sampler.start()
        try:
            for workers in (1, 4):
                with ThreadPoolExecutor(max_workers=workers) as executor:

                    def run_case(item):
                        return request(client, *item)

                    if not all(
                        row[2]
                        for row in executor.map(run_case, list(cases.items()) * 2)
                    ):
                        raise ValueError("HTTP warmup failed")
                    started = perf_counter()
                    rows = list(executor.map(run_case, list(cases.items()) * REPEATS))
                    elapsed = perf_counter() - started
                summary = summarize(rows)
                groups[str(workers)] = {
                    **summary,
                    "elapsed_seconds": round(elapsed, 6),
                    "successful_requests_per_second": round(
                        (len(rows) - summary["errors"]) / elapsed, 2
                    ),
                    "by_case": {
                        name: summarize([row for row in rows if row[0] == name])
                        for name in cases
                    },
                }
        finally:
            stop.set()
            sampler.join()
    cpu = platform.processor()
    if platform.system() == "Darwin":
        cpu = subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
    return {
        "schema_version": 1,
        "measurement": "local_http_release_candidate",
        "scope": "phase4a_product",
        "host": {
            "cpu": cpu,
            "os": platform.system(),
            "machine": platform.machine(),
            "ram_bytes": psutil.virtual_memory().total,
            "python": platform.python_version(),
        },
        "runtime": {
            "experimental_rankers": capabilities,
            "uvicorn_workers": 1,
            "keep_alive": True,
            "timeout_seconds": 5,
            "api_rss_idle_bytes": idle,
            "api_rss_sampled_peak_bytes": peak[0],
            "rss_sample_interval_ms": 10,
        },
        "cache": "Two warmup passes per concurrency level. Reused HTTP connections and database caches.",
        "workload": cases,
        "measured_passes_per_concurrency": REPEATS,
        "results": groups,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--pid", required=True, type=int)
    parser.add_argument("--semantic", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    origin = urlsplit(args.origin)
    if (
        origin.hostname != "127.0.0.1"
        or origin.scheme != "http"
        or origin.path
        or origin.username
        or origin.query
        or origin.fragment
    ):
        parser.error("use a local loopback HTTP origin")
    if not args.output.resolve().is_relative_to(Path(".local").absolute()):
        parser.error("write measurements under .local/")
    report = run(args.origin, args.pid, args.semantic)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(int(any(row["errors"] for row in report["results"].values())))


if __name__ == "__main__":
    main()
