"""Create a versioned source kit with stage refs and matching offline release evidence."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

from projection_gate import MODEL
from restore_kit import sha256

PROOF_FILES = ("environment.txt", "ctest.log", "offline-chat.json",
               "portable-oracle.json", "binary-sha256.json", "source-sha.txt", "network.txt")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def verify_evidence(proof, head):
    require(set(p.name for p in proof.iterdir()) == set(PROOF_FILES),
            "Evidence directory must contain exactly the documented proof files")
    require(all((proof / n).is_file() and not (proof / n).is_symlink() for n in PROOF_FILES),
            "Evidence must consist of regular files")
    require((proof / "source-sha.txt").read_text().strip() == head,
            "Evidence is for a different source commit")
    require("100% tests passed, 0 tests failed out of 9" in (proof / "ctest.log").read_text(),
            "Missing a successful nine-suite run")
    require((proof / "network.txt").read_text().splitlines() == ["interfaces: lo", "default route: none"],
            "Missing the isolated network receipt")
    chat = read_json(proof / "offline-chat.json")
    turns, stats = chat["turns"], chat["stats"]
    require(chat["model_sha256"] == MODEL and len(turns) == len(stats) == 3
            and "Tokyo" in turns[0] and "Japan" in turns[1] and turns[0] == turns[2]
            and all(not row["limited"] and row["generated_tokens"] > 0 for row in stats)
            and stats[0]["output_sha256"] == stats[2]["output_sha256"],
            "Missing a complete matching pinned-model chat and reset")
    binaries = read_json(proof / "binary-sha256.json")
    require(set(binaries) == {"qwen36", "cacheperch-preflight"} and
            all(re.fullmatch("[0-9a-f]{64}", h) for h in binaries.values()), "Invalid binary hashes")
    oracle = read_json(proof / "portable-oracle.json")
    require(len(oracle) == 6 and {(r["threads"], r["policy"]) for r in oracle}
            == {(t, p) for t in (1, 2, 4) for p in ("stock", "grouped")},
            "Incomplete portable oracle")
    for row in oracle:
        require(row["engine_sha256"] == binaries["qwen36"] and row["model_sha256"] == MODEL,
                "Portable oracle binary or model does not match the release proof")
    for threads in (1, 2, 4):
        stock, grouped = (next(r for r in oracle if r["threads"] == threads and r["policy"] == p)
                          for p in ("stock", "grouped"))
        require(len(stock["greedy_ids"]) == 8 and stock["greedy_ids"] == grouped["greedy_ids"]
                and stock["logit_floats"] == grouped["logit_floats"] > 0
                and 0 <= grouped["max_absolute_difference"] <= 1e-5
                and all(any(f"grouped={n} " in msg for msg in grouped["dispatch"]) for n in (2, 3)),
                "Portable oracle has a mismatch or missing dispatch")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", required=True)
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    version, proof, out = args.version, args.evidence.resolve(), args.out.resolve()
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", version):
        p.error("Use a version in vX.Y.Z form.")
    repo = Path(__file__).resolve().parents[1]
    def git(*git_args):
        return subprocess.check_output(["git", "-C", str(repo), *map(str, git_args)], text=True).strip()
    require(not git("status", "--porcelain"), "Package from a clean checkout")
    head = git("rev-parse", "HEAD")
    refs = dict(read_json(repo / "releases" / (version+"-stages.json"))["stages"])
    refs[version] = head
    for tag, commit in refs.items():
        require(git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}") == commit,
                f"Unexpected commit for {tag}")
        require(subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, head],
                               check=False).returncode == 0, f"{tag} is not contained in the release")
    verify_evidence(proof, head)
    out.mkdir(parents=True, exist_ok=True)
    name = f"CachePerch-{version}-source-kit.zip"
    kit, checksum = out / name, out / "SHA256SUMS"
    require(not kit.exists() and not checksum.exists(), "Use a fresh release output directory")
    with tempfile.TemporaryDirectory(dir=out) as temp:
        root = Path(temp)
        bundle = root / "history.bundle"
        git("bundle", "create", bundle, *(f"refs/tags/{t}" for t in refs))
        git("bundle", "verify", bundle)
        details = {
            "schema_version": 1, "version": version, "commit": head, "stage_refs": refs,
            "model_sha256": MODEL, "weights_included": False, "binaries_included": False,
            "files": {"history.bundle": sha256(bundle),
                      **{"evidence/" + n: sha256(proof / n) for n in PROOF_FILES}},
        }
        instructions = (
            f"# CachePerch {version}\n\n"
            "Verify this ZIP with SHA256SUMS, then extract it. The Git bundle contains "
            "the complete source, documentation and history. No model weights or binaries are bundled.\n\n"
            f"```sh\ngit clone --branch {version} history.bundle CachePerch\ncd CachePerch\n"
            "git rev-parse HEAD\ngit fsck --full --no-dangling\n```\n\n"
            f"Expected commit: `{head}`. Follow README.md for the pinned model and build. "
            "See docs/RELEASE-CLOSURE.md for the status of all handoff stages.\n"
        )
        with zipfile.ZipFile(kit, "x", zipfile.ZIP_DEFLATED) as z:
            z.writestr("START-HERE.md", instructions)
            z.writestr("MANIFEST.json", json.dumps(details, indent=2) + "\n")
            z.write(bundle, "history.bundle", zipfile.ZIP_STORED)
            for n in PROOF_FILES:
                z.write(proof / n, "evidence/" + n)
        with zipfile.ZipFile(kit) as z:
            require(z.testzip() is None, "ZIP verification failed")
        with checksum.open("x", encoding="utf8") as f:
            f.write(f"{sha256(kit)}  {name}\n")
    print(checksum.read_text().strip())


if __name__ == "__main__":
    main()
