import hashlib
import json
import os
from pathlib import Path

GROUPS = {"prompts", "code", "tasks", "public", "hidden", "gold", "references", "dev_ledger"}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def snapshot(groups, n):
    if set(groups) != GROUPS or n not in (36, 42, 48):
        raise ValueError("incomplete manifest")
    files = {}
    for name, paths in groups.items():
        files[name] = {}
        for path in paths:
            relative = Path(path).resolve(strict=True).relative_to(Path.cwd())
            files[name][str(relative)] = hashlib.sha256(relative.read_bytes()).hexdigest()
        if not files[name]:
            raise ValueError(name)
    return canonical({"n": n, "files": files})


def freeze(path, groups, n):
    data = snapshot(groups, n)
    with Path(path).open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    directory = os.open(Path(path).parent, os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    return hashlib.sha256(data).hexdigest()


def verify(path, expected_digest):
    """Run from the repository root, as for freeze. Authenticate before opening entries."""
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_digest:
        raise ValueError("manifest digest mismatch")
    manifest = json.loads(data)
    if snapshot(manifest["files"], manifest["n"]) != data:
        raise ValueError("manifest content mismatch")
    return True
