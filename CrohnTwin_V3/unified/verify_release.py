"""Check a copy of patched V3 against private data. All output is aggregate only."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def run(root, *args):
    proc = subprocess.run([sys.executable, "-B", *map(str,args)], cwd=root, capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f"Check failed ({args[0]}), status {proc.returncode}. Check dependencies.")
    return proc.stdout


def page_data(raw):
    return re.search(rb'<script id="payload" type="application/json">(.*?)</script>', raw, re.S)[1]


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Current V3 code")
    parser.add_argument("trusted", type=Path, help="Prepared private V3 with Data and Models")
    parser.add_argument("archive", type=Path, help="Original trusted V3 VSCode ZIP")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        root = Path(directory) / "CrohnTwin_V3"
        shutil.copytree(args.source, root, ignore=shutil.ignore_patterns(
            "Data", "Models", "local_views", ".git", ".pytest_cache", "__pycache__", "Outputs"))
        for part in ("Data", "Models"):
            shutil.copytree(args.trusted / part, root / part)
        code = root / "restore_views.py"
        run(root, code, args.archive.resolve())
        digests = runpy.run_path(str(code))
        with ZipFile(args.archive) as src:
            for page, digest in digests["SOURCE_DIGESTS"].items():
                orig = src.read("CrohnTwin_V3/" + page)
                check(hashlib.sha256(orig).hexdigest() == digest, "Invalid source digest.")
                rebuilt = (root / "local_views" / page).read_bytes()
                hashed = hashlib.sha256(rebuilt).hexdigest()
                check(hashed == digests["RENDERED_DIGESTS"].get(page, digest), "Invalid restored digest.")
                if page in digests["RENDERED_DIGESTS"]:
                    check(page_data(orig) == page_data(rebuilt), "Modified local data.")
                print(f"PASS {page} SHA256 {hashed}")
        print("PASS both V3 data payloads byte-identical to archive inputs.")
        result = run(root, "-m", "pytest", "-q", "tests", "--disable-warnings")
        check(re.search(r"\b27 passed\b", result), "Unexpected number of core tests.")
        print("PASS 27 of 27 V3 tests on a private clean copy with study inputs.")
        output = run(root, Path(__file__).resolve().with_name("engine.py"), root)
        print(output.strip())


if __name__ == "__main__":
    main()
