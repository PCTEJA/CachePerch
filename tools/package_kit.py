"""Package one committed release, its stage refs and independently built Windows executables."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from restore_kit import sha256

HANDOFF = "CACHEPERCH-AGENT-HANDOFF.md"
KIT = "CachePerch-Agent-Kit.zip"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--portable", required=True, type=Path)
    ap.add_argument("--measured", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    repo = Path(__file__).resolve().parents[1]
    def git(*args):
        return subprocess.check_output(["git", "-C", repo, *args])
    if git("status", "--porcelain").strip():
        raise ValueError("Package from a clean, committed checkout.")
    a.out.mkdir(parents=True, exist_ok=True)
    for output in (KIT, HANDOFF):
        if (a.out / output).exists():
            ap.error("Use a fresh output directory.")
    refs = ["refs/heads/cacheperch/cpu", "refs/heads/cacheperch/resident-cpu"]
    refs += [f"refs/tags/cacheperch-v2-stage-{n}" for n in range(1, 5)]
    revisions = {ref: git("rev-parse", "--verify", ref).decode().strip() for ref in refs}
    head = git("rev-parse", "HEAD").decode().strip()
    if head != revisions[refs[1]] or head != revisions[refs[-1]]:
        raise ValueError("Stage 4 and the release branch must identify the packaged HEAD.")
    portable = a.portable.resolve()
    bins = {"build/qwen36.exe": portable / "qwen36.exe",
            "build/cacheperch-preflight.exe": portable / "cacheperch-preflight.exe",
            "build-measured/qwen36.exe": a.measured.resolve()}
    for name, oracle in (("build/qwen36.exe", "portable-oracle.json"), ("build-measured/qwen36.exe", "oracle.json")):
        data = json.loads((repo / "evidence/resident-v2" / oracle).read_text("utf8"))
        if {r["engine_sha256"] for r in data} != {sha256(bins[name])}:
            raise ValueError(f"{name} does not match verification evidence.")
    with tempfile.TemporaryDirectory(dir=a.out) as temp:
        root = Path(temp)
        source, bundle = root / "Source-and-History.zip", root / "history.bundle"
        git("bundle", "create", str(bundle.resolve()), *refs)
        git("archive", "--format=zip", "--prefix=source/", "-o", str(source.resolve()), "HEAD")
        with zipfile.ZipFile(source, "a") as z:
            z.write(bundle, "history.bundle", compress_type=zipfile.ZIP_STORED)
        for f in (repo / "docs/windows-runtime-licenses").iterdir():
            if f.is_file():
                bins["licenses/" + f.name] = f
        runtime = root / "Windows-x64.zip"
        with zipfile.ZipFile(runtime, "x", zipfile.ZIP_DEFLATED) as z:
            for name, path in sorted(bins.items()):
                z.write(path, name)
        (root / HANDOFF).write_bytes(git("show", "HEAD:" + HANDOFF))
        (root / "restore_kit.py").write_bytes(git("show", "HEAD:tools/restore_kit.py"))
        files = [source.name, runtime.name, HANDOFF, "restore_kit.py"]
        manifest = dict(head=head, refs=revisions, files={n: sha256(root / n) for n in files},
                        runtime={n: sha256(p) for n, p in bins.items()})
        (root / "KIT-MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", "utf8")
        outer = root / KIT
        with zipfile.ZipFile(outer, "x") as z:
            for name in ["KIT-MANIFEST.json", HANDOFF, "restore_kit.py", source.name, runtime.name]:
                z.write(root / name, name)
        for archive in (source, runtime, outer):
            with zipfile.ZipFile(archive) as z:
                if z.testzip() is not None:
                    raise ValueError(f"CRC verification failed for {archive.name}")
        shutil.copyfile(root / HANDOFF, a.out / HANDOFF)
        outer.rename(a.out / KIT)
    print(sha256(a.out / KIT), KIT)


if __name__ == "__main__":
    main()
