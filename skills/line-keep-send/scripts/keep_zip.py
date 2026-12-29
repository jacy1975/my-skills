"""Package explicitly named files or compare an existing ZIP against local originals. No LINE or network calls."""
import argparse
import json
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED, BadZipFile

def check(path, originals):
    sizes = {}
    with ZipFile(path, "r") as z:
        entries = z.infolist()
        if len(entries) != len(originals) or {entry.filename for entry in entries} != set(originals):
            raise ValueError("ZIP member names or count differ from the requested files")
        for entry in entries:
            src = originals[entry.filename]
            if entry.file_size != src.stat().st_size:
                raise ValueError("Size differs: " + src.name)
            with src.open("rb") as a, z.open(entry) as b:
                while True:
                    chunk = a.read(1024 * 1024)
                    if chunk != b.read(len(chunk)):
                        raise ValueError("Bytes differ: " + src.name)
                    if not chunk:
                        if b.read(1):
                            raise ValueError("Extra data: " + src.name)
                        break
            sizes[src.name] = entry.file_size
    return sizes

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["pack", "verify"])
    parser.add_argument("archive", type=Path)
    parser.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    if args.archive.suffix.lower() != ".zip":
        raise ValueError("Use a .zip archive name")
    originals = {}
    if len({f.name.casefold() for f in args.files}) != len(args.files):
        raise ValueError("Duplicate base names. Choose distinct originals.")
    for f in args.files:
        if not f.is_file() or not f.stat().st_size or f.resolve() == args.archive.resolve():
            raise ValueError("Invalid or empty source: " + f.name)
        originals[f.name] = f
    if args.mode == "pack":
        with ZipFile(args.archive, "x", compression=ZIP_STORED) as z:
            for name, src in originals.items():
                z.write(src, arcname=name)
    sizes = check(args.archive, originals)
    print(json.dumps({"mode": args.mode, "archive": args.archive.name,
                      "identical_bytes": sizes}, ensure_ascii=False))

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, BadZipFile, RuntimeError, EOFError) as exc:
        print("FAILED: " + str(exc), file=sys.stderr)
        sys.exit(1)
