"""Atomic local checkpoints, identity checks and corruption detection.

Pickles are only for trusted, locally generated optimizer state. Never load a downloaded
or third-party checkpoint. A SHA-256 detects corruption, not malicious replacement.
"""

import hashlib
import json
import os
import uuid
from pathlib import Path

import cloudpickle as pickle


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{uuid.uuid4().hex}.tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def save(directory, identity, state):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    payload = pickle.dumps(state, protocol=5)
    digest = hashlib.sha256(payload).hexdigest()
    # Immutable, content-addressed payload; pointer replaced only after the payload is durable.
    path = directory / f"checkpoint-{digest}.pkl"
    if not path.exists():
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    atomic_json(directory / "checkpoint.json", {"identity": identity, "payload": path.name,
                                                "sha256": digest, "schema": 1})
    # Retain the current and one preceding state to bound storage without losing crash safety.
    old = sorted(directory.glob("checkpoint-*.pkl"), key=lambda p: p.stat().st_mtime, reverse=True)
    for obsolete in old[2:]:
        if obsolete != path:
            obsolete.unlink()


def load(directory, identity):
    directory = Path(directory)
    meta = json.loads((directory / "checkpoint.json").read_text(encoding="utf-8"))
    if meta["identity"] != identity:
        raise ValueError("Checkpoint configuration/code/environment differs")
    name = meta["payload"]
    if Path(name).name != name or not name.startswith("checkpoint-"):
        raise ValueError("Invalid checkpoint payload path")
    data = (directory / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != meta["sha256"]:
        raise ValueError("Corrupt checkpoint")
    return pickle.loads(data)
