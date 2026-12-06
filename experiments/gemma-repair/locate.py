"""List project-local Python traceback frames without executing project code."""
import argparse
import json
import re
import sys
from pathlib import Path

FRAME = re.compile(r'^\s*File "([^"\r\n]+)", line ([0-9]{1,9}), in ([^\r\n]+)$')
MAX_INPUT = 256 * 1024
MAX_FRAMES = 64


def locate(root: Path, trace: str) -> list[dict]:
    root = root.resolve(strict=True)
    if not root.is_dir() or len(trace.encode("utf-8")) > MAX_INPUT:
        raise ValueError("expected a project directory and a bounded traceback")
    found = []
    seen = set()
    for text in trace.splitlines():
        match = FRAME.fullmatch(text)
        if not match:
            continue
        raw, number, symbol = match.groups()
        path = Path(raw)
        if path.suffix != ".py" or ".." in path.parts or int(number) < 1:
            continue
        try:
            candidate = path if path.is_absolute() else root / path
            # Reject even in-project aliases; the tool should show a direct,
            # unambiguous location, not follow a traceback's symlink.
            normalized = candidate.resolve(strict=True)
            relative = normalized.relative_to(root)
            if (normalized != candidate or not normalized.is_file()
                    or any(part.startswith(".") for part in relative.parts)):
                continue
        except (ValueError, OSError, RuntimeError):
            continue
        key = (relative.as_posix(), int(number), symbol)
        if key not in seen:
            seen.add(key)
            found.append({"path": key[0], "line": key[1], "function": key[2]})
        if len(found) == MAX_FRAMES:
            break
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    args = parser.parse_args()
    try:
        data = sys.stdin.buffer.read(MAX_INPUT + 1)
        if len(data) > MAX_INPUT:
            raise ValueError("traceback exceeds 256 KiB")
        frames = locate(args.root, data.decode("utf-8"))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(frames, ensure_ascii=True, indent=2))
    return 0 if frames else 1


if __name__ == "__main__":
    sys.exit(main())
