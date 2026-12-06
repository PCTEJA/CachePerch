"""Run beside the extracted kit manifest. Restore Git and the supplied Windows runtime."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
import zipfile


def sha256(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("destination", type=Path)
    a = ap.parse_args()
    dest = a.destination.resolve()
    if dest.exists():
        ap.error("Choose a new checkout path.")
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / "KIT-MANIFEST.json").read_text("utf8"))
    for name in ("Source-and-History.zip", "Windows-x64.zip", "CACHEPERCH-AGENT-HANDOFF.md", "restore_kit.py"):
        if sha256(root / name) != manifest["files"][name]:
            raise ValueError(f"Digest differs for {name}. Re-extract the kit.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        base = Path(tmp)
        repo, bundle = base / "checkout", base / "history.bundle"
        with zipfile.ZipFile(root / "Source-and-History.zip") as z:
            with z.open("history.bundle") as src, bundle.open("wb") as dst:
                shutil.copyfileobj(src, dst)
        repo.mkdir()
        git(repo, "init", "-q")
        git(repo, "bundle", "verify", str(bundle))
        refs = {ref: sha for sha, ref in (line.split() for line in git(repo, "bundle", "unbundle", str(bundle)).splitlines())}
        if refs != manifest["refs"]:
            raise ValueError("Git bundle references differ from manifest")
        for ref, sha in refs.items():
            if not ref.startswith(("refs/heads/cacheperch/", "refs/tags/cacheperch-v2-stage-")):
                raise ValueError(f"Unexpected bundled reference {ref}")
            git(repo, "update-ref", ref, sha)
        git(repo, "checkout", "--quiet", "cacheperch/resident-cpu")
        if git(repo, "rev-parse", "HEAD") != manifest["head"]:
            raise ValueError("Restored the wrong commit")
        git(repo, "fsck", "--full", "--no-dangling")
        with zipfile.ZipFile(root / "Windows-x64.zip") as z:
            for name in manifest["runtime"]:
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
                    raise ValueError(f"Invalid runtime path {name}")
                if path.parts[0] == "licenses":
                    continue  # Identical notices are tracked in docs/windows-runtime-licenses.
                if name not in ("build/qwen36.exe", "build/cacheperch-preflight.exe", "build-measured/qwen36.exe"):
                    raise ValueError(f"Unknown runtime file {name}")
                target = repo / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(name) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                if sha256(target) != manifest["runtime"][name]:
                    raise ValueError(f"Runtime hash mismatch for {name}")
        if git(repo, "status", "--porcelain"):
            raise ValueError("Restored checkout contains unexpected changes")
        repo.rename(dest)
    print(f"Restored {manifest['head']} in {dest}")


if __name__ == "__main__":
    main()
