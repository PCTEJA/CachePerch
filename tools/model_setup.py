"""Verify or explicitly fetch the supported CachePerch checkpoint."""
import argparse
import hashlib
from http.client import HTTPException
import os
from pathlib import Path
import sys
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
NAME = "Qwen3-0.6B-Q4_0.gguf"
URL = ("https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/"
       "233b3855f89029f46416b3e8fe5970c79b2ad25d/" + NAME)
SHA256 = "b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd"
BYTES = 382156480
BLOCK = 1024 * 1024


def _checked_stream(source, copy_to=None):
    digest = hashlib.sha256()
    count = 0
    while block := source.read(min(BLOCK, BYTES + 1 - count)):
        count += len(block)
        if count > BYTES:
            raise ValueError("Checkpoint exceeds the pinned byte count.")
        digest.update(block)
        if copy_to is not None:
            copy_to.write(block)
    if count != BYTES:
        raise ValueError(f"Wrong checkpoint size: got {count:,}, expected {BYTES:,} bytes.")
    if digest.hexdigest() != SHA256:
        raise ValueError("Checkpoint SHA-256 mismatch. The existing file was not replaced.")


def verify(path):
    if not path.is_file():
        raise ValueError(f"No checkpoint file at {path}. Use --fetch or supply the pinned file.")
    if path.stat().st_size != BYTES:
        raise ValueError(f"Wrong size for {path}; expected {BYTES:,} bytes. File was not replaced.")
    with path.open("rb") as source:
        _checked_stream(source)
    return path.resolve(strict=True)


def prepare(path, fetch=False):
    # Even a broken symlink counts as an existing destination.
    if not fetch or path.exists() or path.is_symlink():
        return verify(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = None
    try:
        with tempfile.NamedTemporaryFile(prefix="." + path.name + ".", suffix=".part",
                                         dir=path.parent, delete=False) as staging:
            scratch = Path(staging.name)
            with urlopen(URL, timeout=30) as response:
                _checked_stream(response, staging)
            staging.flush()
            os.fsync(staging.fileno())
        # Atomically install without replacing any file created during the download.
        try:
            os.link(scratch, path)
        except FileExistsError:
            return verify(path)
        except OSError as exc:
            raise ValueError("Could not install the verified file without overwriting. "
                             "Use a local filesystem with hard-link support, or download manually.") from exc
        return path.resolve(strict=True)
    finally:
        if scratch is not None:
            scratch.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", default=ROOT / "models" / NAME, type=Path)
    parser.add_argument("--fetch", action="store_true",
                        help="Fetch only if missing. Existing files are checked but not replaced.")
    args = parser.parse_args()
    try:
        verified = prepare(args.path, args.fetch)
    except (OSError, ValueError, HTTPException) as exc:
        parser.exit(1, f"CachePerch checkpoint: {exc}\n")
    except KeyboardInterrupt:
        parser.exit(130, "CachePerch checkpoint: interrupted.\n")
    print(verified)
    return 0


if __name__ == "__main__":
    sys.exit(main())
