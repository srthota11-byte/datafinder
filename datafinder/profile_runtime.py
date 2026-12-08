"""Start an isolated local parser and enforce wall time and resident-memory bounds."""

import json
import os
import signal
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from time import monotonic, sleep

import psutil
from pydantic import ValidationError

from .profile_acquire import ProfileFailure
from .profile_contract import CompletedProfile, Metrics

SEATBELT = "(version 1) (allow default) (deny network*)"
SCRUBBED_ENV = {
    "PATH": "/usr/bin:/bin",
    "LANG": "C.UTF-8",
    "OPENBLAS_NUM_THREADS": "1",
    "OMP_NUM_THREADS": "1",
}
PROBE = """
import errno
import socket
try:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.25)
        s.connect(("127.0.0.1", 9))
except OSError as exc:
    raise SystemExit(0 if exc.errno in (errno.EPERM, errno.EACCES) else 1)
raise SystemExit(1)
"""
WORKER = """
import runpy, sys
sys.path.insert(0, sys.argv.pop(1))
runpy.run_module("datafinder.profile_worker", run_name="__main__")
"""
PARSER_ERRORS = {
    "input_limit",
    "row_limit",
    "column_limit",
    "decoded_limit",
    "structure_limit",
    "unsupported_schema",
    "invalid_header",
    "invalid_target",
    "parse_error",
}


@lru_cache(maxsize=1)
def native_isolation():
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        return False
    try:
        result = subprocess.run(
            [
                "/usr/bin/sandbox-exec",
                "-p",
                SEATBELT,
                sys.executable,
                "-I",
                "-c",
                PROBE,
            ],
            env=SCRUBBED_ENV,
            timeout=3,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def terminate(process):
    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def run_staged(path, kind, configuration, *, loader_path=None):
    result_path = path.parent / "profile-result.json"
    sandbox = native_isolation()
    command = [
        sys.executable,
        "-I",
        "-c",
        WORKER,
        str(Path(__file__).resolve().parents[1]),
        str(path.resolve()),
        str(result_path.resolve()),
        kind,
        configuration.model_dump_json(),
    ]
    if loader_path:
        command.append(str(loader_path.resolve()))
    if sandbox:
        command = ["/usr/bin/sandbox-exec", "-p", SEATBELT, *command]
    peak = 0
    started = monotonic()
    with subprocess.Popen(
        command,
        cwd=path.parent,
        env=SCRUBBED_ENV,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    ) as worker:
        try:
            monitored = psutil.Process(worker.pid)
            while worker.poll() is None:
                elapsed = monotonic() - started
                if elapsed > configuration.limits.wall_seconds:
                    raise ProfileFailure("wall_time_limit")
                try:
                    peak = max(peak, monitored.memory_info().rss)
                except (psutil.NoSuchProcess, psutil.ZombieProcess):
                    pass
                if peak > configuration.limits.rss_bytes:
                    raise ProfileFailure("memory_limit")
                sleep(0.01)
        except BaseException:
            terminate(worker)
            raise
    elapsed = monotonic() - started
    if elapsed > configuration.limits.wall_seconds:
        raise ProfileFailure("wall_time_limit")
    if worker.returncode:
        if worker.returncode in {-signal.SIGXCPU, -signal.SIGKILL, -signal.SIGXFSZ}:
            raise ProfileFailure("worker_resource_limit")
        raise ProfileFailure("worker_failed")
    try:
        if result_path.stat().st_size > 512 * 1024:
            raise ProfileFailure("worker_resource_limit")
        outcome = json.loads(result_path.read_text())
        peak = max(peak, int(outcome["peak_rss_bytes"]))
        if peak > configuration.limits.rss_bytes:
            raise ProfileFailure("memory_limit")
        if "error" in outcome:
            raise ProfileFailure(
                outcome["error"]
                if outcome["error"] in PARSER_ERRORS
                else "worker_failed"
            )
    except (OSError, KeyError, TypeError, ValueError, ValidationError):
        raise ProfileFailure("worker_invalid_response") from None
    return outcome, elapsed, peak, sandbox


def parse_staged(
    path, kind, configuration, *, declared_bytes=None, acquisition_seconds=None
):
    outcome, elapsed, peak, sandbox = run_staged(path, kind, configuration)
    try:
        metrics = Metrics.model_validate(outcome["metrics"])
    except (KeyError, ValidationError):
        raise ProfileFailure("worker_invalid_response") from None
    return CompletedProfile(
        metrics=metrics,
        limits=configuration.limits,
        input_bytes=path.stat().st_size,
        declared_bytes=declared_bytes,
        wall_seconds=elapsed,
        rows_per_second=metrics.observed_rows / elapsed,
        peak_rss_bytes=peak,
        isolation="macos_deny_network" if sandbox else "os_egress_unverified",
        acquisition_seconds=acquisition_seconds,
    )
