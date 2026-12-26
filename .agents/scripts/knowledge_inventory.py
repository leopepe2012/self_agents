"""Read checkout-local workflow states without inspecting history or controls."""
import argparse
import json
import stat
from pathlib import Path

from workflow_definition import TERMINAL


def _mode(path: Path) -> int:
    entry = path.lstat()
    if stat.S_ISLNK(entry.st_mode) or getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError(f"Unsafe runtime path: {path}")
    return entry.st_mode


def _invalid_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def inventory(root: Path) -> dict:
    """Warn on unreadable states; inability to enumerate the checkout is fatal."""
    directory = root.resolve(strict=True)
    for part in (".agents", "orchestration", "runtime"):
        directory /= part
        try:
            mode = _mode(directory)
        except FileNotFoundError:
            return {"complete": True, "unsettled": False, "workflows": [], "warnings": []}
        if not stat.S_ISDIR(mode):
            raise NotADirectoryError(directory)

    workflows, warnings = [], []
    names = (p.name for p in directory.iterdir() if not p.name.startswith(".") and p.name.endswith(".json"))
    for name in sorted(names):
        path = directory / name
        try:
            mode = _mode(path)
            if stat.S_ISDIR(mode):
                continue
            if not stat.S_ISREG(mode):
                raise OSError(f"Not a regular file: {path}")
            data = json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=_invalid_constant,
                              object_pairs_hook=_unique_object)
            state = data.get("current_state") if isinstance(data, dict) else None
            if not isinstance(state, str) or not state.strip():
                raise ValueError("Invalid current_state")
        except (OSError, ValueError, RecursionError):
            warnings.append(name)
            continue
        workflows.append({"file": name, "current_state": state, "settled": state in TERMINAL})
    return {"complete": not warnings, "unsettled": any(not row["settled"] for row in workflows),
            "workflows": workflows, "warnings": warnings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--inventory", action="store_true", required=True)
    parser.add_argument("--root", type=Path, required=True)
    print(json.dumps(inventory(parser.parse_args().root)))
