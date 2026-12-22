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


def k1_groups(test_path, dev_ledger):
    """Use from the repository root for both freeze and live verification."""
    package = Path(__file__).parent
    return dict(code=[*package.glob("*.py"), Path("reproduce"), Path("PREREG.md")],
                prompts=[package/"graders.py"],
                references=[package/"references.py", package/"heldout_a.py", package/"heldout_b.py"],
                tasks=[test_path], public=[test_path], hidden=[test_path], gold=[test_path],
                dev_ledger=dev_ledger)


def verify_k1(path, digest, test_path, corpus_digest, n):
    verify(path, digest)
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("manifest changed")
    locked = json.loads(data)
    required = k1_groups(test_path, locked["files"]["dev_ledger"])
    if locked["n"] != n:
        raise ValueError("manifest task count mismatch")
    for group, entries in required.items():
        for entry in entries:
            name = str(Path(entry).resolve().relative_to(Path.cwd()))
            if name not in locked["files"][group]:
                raise ValueError(f"missing manifest entry {name}")
            if group == "tasks" and locked["files"][group][name] != corpus_digest:
                raise ValueError("loaded corpus digest mismatch")
