"""Inventory the two immutable source archives, without executing their contents."""
import argparse
import csv
import hashlib
import json
import re
import zlib
from collections import Counter
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


SOURCES = {
    "colibri": ("colibri-main.zip", "2a89b1db88c2dac71d365c11385522da45e2e3b3",
                "e04888d69348ebe0d401d3e0a0aee1f07cc48dbbdf7f35821843c0b7c9812034"),
    "deepseek-harness": ("deepseek-harness-master.zip", "841f76d3c51966375ebed9b25512ebce4ac02079",
                         "3511404e46bc6cc32555410687dcaf677c67baf6c39997ad485958e7508b2df9"),
}

TREE_HASH = {
    "colibri": "b1ff2186614271a430a6423f467776336acc06915230034d9122dee3ec87633b",
    "deepseek-harness": "0c80bed98d322cc675f9c2a4e30a6da796802370dccd0e02d6f43ffbdb6fac19",
}


def classify(path):
    p = PurePosixPath(path)
    if (p.parts[0] in {"vendor", "snapshots"} or "fixtures" in p.parts or "locale" in p.parts
            or p.suffix.lower() in {".svg", ".png", ".gif", ".ico", ".jpg", ".woff", ".woff2",
                                    ".mp4", ".webp", ".wav", ".icns", ".ttf", ".jpeg", ".webm"}
            or ".i18n." in p.name or re.search(r"\.(?:de|es|fr|it|ja|pt-BR|ru|zh(?:-CN|-TW)?|id)\.md$",p.name)):
        return "classified", "Vendor, snapshot, fixture, localization or media asset by path/type"
    return "not read", "Outside the focused source review"


def inventory(directory, filename, commit, expected):
    archive = directory/filename
    if archive.is_file():
        h = hashlib.sha256()
        with archive.open("rb") as fp:
            for block in iter(lambda: fp.read(1<<20), b""):
                h.update(block)
        if h.hexdigest() != expected:
            raise ValueError(f"{filename}: different archive bytes")
        with ZipFile(archive) as z:
            if z.comment.decode() != commit:
                raise ValueError(f"{filename}: unexpected Git archive comment")
            for e in z.infolist():
                if not e.is_dir():
                    yield e.filename.split("/",1)[1], e.file_size, e.CRC
        return
    root = directory/Path(filename).stem
    if (root/root.name).is_dir():
        root = root/root.name
    if not root.is_dir():
        raise FileNotFoundError(archive)
    for p in root.rglob("*"):
        if p.is_file():
            data = p.read_bytes()
            yield p.relative_to(root).as_posix(), len(data), zlib.crc32(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archives", type=Path)
    parser.add_argument("--docs", type=Path, default=Path(__file__).resolve().parents[1]/"docs")
    args = parser.parse_args()
    args.docs.mkdir(parents=True, exist_ok=True)
    reviews = json.loads((args.docs/"reviewed-paths.json").read_text("utf8"))
    rows, summary = [], {}
    for repo, (filename, commit, expected) in SOURCES.items():
        counts, seen, content_records = Counter(), set(), []
        for path, size, crc in inventory(args.archives,filename,commit,expected):
            if path in seen:
                raise ValueError(f"duplicate {repo}/{path}")
            seen.add(path)
            status, reason = reviews.get(repo,{}).get(path, classify(path))
            if status not in {"read", "classified", "not read"}:
                raise ValueError(f"unknown status {status}")
            rows.append((repo,commit,path,status,reason,size,f"{crc:08x}"))
            content_records.append(f"{path}\t{size}\t{crc:08x}\n")
            counts[status] += 1
        if len(seen) != {"colibri":2639,"deepseek-harness":24539}[repo]:
            raise ValueError(f"{repo}: unexpected source file count: {len(seen)}")
        if set(reviews.get(repo,{})) - seen:
            raise ValueError(f"{repo}: reviewed path absent from archive")
        # Order by path only, matching the stable TSV sort even for prefix-related names.
        content_records.sort(key=lambda record: record.split("\t", 1)[0])
        actual_hash = hashlib.sha256("".join(content_records).encode("utf8")).hexdigest()
        if actual_hash != TREE_HASH[repo]:
            raise ValueError(f"{repo}: paths, sizes or CRCs differ from the pinned inventory")
        summary[repo] = dict(archive=filename,sha256=expected,commit=commit,
                             files=len(seen),status=dict(counts))
    with (args.docs/"audit-coverage.tsv").open("w",encoding="utf8",newline="") as out:
        w = csv.writer(out,delimiter="\t",lineterminator="\n")
        w.writerow(("repository","commit","path","status","reason","bytes","zip_crc32"))
        w.writerows(sorted(rows))
    (args.docs/"upstream-lock.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")
    print(json.dumps(summary,indent=2))


if __name__ == "__main__":
    main()
