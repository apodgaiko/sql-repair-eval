import hashlib
import json
from pathlib import Path

GROUPS = {"prompts", "code", "tasks", "public", "hidden", "gold", "references", "dev_ledger"}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def freeze(path, groups, n):
    if set(groups) != GROUPS or n not in (36, 42, 48):
        raise ValueError("incomplete manifest")
    files = {}
    for name, paths in groups.items():
        files[name] = {str(p): hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths}
        if not files[name]:
            raise ValueError(name)
    data = canonical({"n": n, "files": files})
    with Path(path).open("xb") as f:
        f.write(data)
    return hashlib.sha256(data).hexdigest()
