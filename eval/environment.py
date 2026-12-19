#!/usr/bin/env python3
"""Record what a model run ran on, to publish beside its answers.

    python -B environment.py CHECKPOINT [MORE_FILES...] > environment.json

Run it with the interpreter that runs the model. It hashes the files named, and reports the versions
of the packages the runners import when they are installed. It loads no model.
"""

from datetime import datetime, timezone
import hashlib
import importlib
import json
import platform
import subprocess
import sys


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 22), b""):
            digest.update(block)
    return digest.hexdigest()


def versions(names=("torch", "transformers", "PIL", "safetensors", "numpy")):
    found = {}
    for name in names:
        try:
            found[name] = getattr(importlib.import_module(name), "__version__", "unknown")
        except ImportError:
            found[name] = None
    return found


def gpus():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return [line.strip() for line in out.stdout.splitlines() if line.strip()] if out.returncode == 0 else None


def record(paths):
    return {
        "recorded": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python": sys.version.split()[0], "machine": platform.machine(), "system": platform.system(),
        "packages": versions(), "gpus": gpus(),
        "files": {path: sha256(path) for path in paths},
    }


if __name__ == "__main__":
    print(json.dumps(record(sys.argv[1:]), indent=1))
