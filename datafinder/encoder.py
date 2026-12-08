"""Pinned CPU encoder and explicit acquisition of verified local artifacts."""

import argparse
import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
ENCODER_KEY = "minilm-l6-v2-onnx-fp32-mean-l2-256-recipe1"
DIMENSIONS = 384
TOKENS = 256
FILES = {
    "onnx/model.onnx": (
        90405214,
        "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    ),
    "tokenizer.json": (
        466247,
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
}
DEFAULT_PATH = Path(".local/models") / MODEL_REVISION


def verify_file(path, size, checksum):
    try:
        if path.stat().st_size != size:
            return False
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == checksum
    except OSError:
        return False


def acquire(root):
    import httpx

    with httpx.Client(follow_redirects=True, max_redirects=5, timeout=45) as client:
        for remote, (size, checksum) in FILES.items():
            path = root / Path(remote).name
            if verify_file(path, size, checksum):
                continue
            root.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                url = f"https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REVISION}/{remote}"
                with NamedTemporaryFile(dir=root, delete=False) as stream:
                    temporary = Path(stream.name)
                    length = 0
                    with client.stream("GET", url) as response:
                        response.raise_for_status()
                        for chunk in response.iter_bytes():
                            length += len(chunk)
                            if length > size:
                                raise ValueError("model_artifact_size_mismatch")
                            stream.write(chunk)
                if not verify_file(temporary, size, checksum):
                    raise ValueError("model_artifact_hash_mismatch")
                os.replace(temporary, path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)


class MiniLM:
    revision = MODEL_REVISION
    key = ENCODER_KEY

    def __init__(self, root):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        started = perf_counter()
        for remote, (size, checksum) in FILES.items():
            if not verify_file(root / Path(remote).name, size, checksum):
                raise ValueError("missing_or_invalid_local_model_artifact")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(root / "model.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=TOKENS)
        self.tokenizer.enable_padding()
        self.startup_seconds = perf_counter() - started

    def encode(self, texts):
        import numpy as np

        tokens = self.tokenizer.encode_batch(texts)
        mask = np.asarray([row.attention_mask for row in tokens], dtype=np.int64)
        encoded = self.session.run(
            ["last_hidden_state"],
            {
                "input_ids": np.asarray([row.ids for row in tokens], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.asarray(
                    [row.type_ids for row in tokens], dtype=np.int64
                ),
            },
        )[0]
        vectors = (encoded * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1)[:, None]
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if (
            vectors.shape != (len(texts), DIMENSIONS)
            or not np.isfinite(vectors).all()
            or (norms <= 0).any()
        ):
            raise ValueError("invalid_embedding")
        return (vectors / norms).astype(np.float32).tolist()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", required=True)
    parser.add_argument("--directory", type=Path, default=DEFAULT_PATH)
    args = parser.parse_args()
    if Path(".local").resolve() not in args.directory.resolve().parents:
        parser.error("model directory must be inside .local/")
    acquire(args.directory)
    print(f"Verified {MODEL_ID}@{MODEL_REVISION}")
