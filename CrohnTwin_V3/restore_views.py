"""Restore the relabelled local views from a verified original V3 workspace archive."""
from pathlib import Path
import hashlib
import re
import sys
import zipfile

HERE = Path(__file__).resolve().parent
SOURCE_DIGESTS = {
    "Crohn_Twin_3D.html": "51b88fc67dd09f405cc6fd79e962e73fb004ee44859a448175ea4b74cedaf082",
    "Crohn_Twin_Demo.html": "14defadab7f758475b21fe43e433536c6f36769fa4be7e3a0e8f1f7ef53a371f",
    "START_HERE.html": "f08a9dddfdbe04809816abec96011438dd174b4176702b52aa9245b39ff5d82c"
}
# The templates preserve both original data payloads. The start page is copied unchanged.
RENDERED_DIGESTS = {
    "Crohn_Twin_3D.html": "25ddbe0391fe12877e6f75cdad672a90e62513f42bd0864fafd9ee5ca9c2af9d",
    "Crohn_Twin_Demo.html": "48178f5c32b988051d6edff6e5efae1013a9fc1ff3e3cc97a7fa4c59acc8924f",
}
SOURCE = "CrohnTwin_V3/"
MARKER = b"__LOCAL_V3_JSON__"


def check(data, name, digests):
    if hashlib.sha256(data).hexdigest() != digests[name]:
        raise ValueError("Unexpected or modified local file: " + name)


def restore(archive):
    pages = {}
    with zipfile.ZipFile(archive) as z:
        for name in SOURCE_DIGESTS:
            path = SOURCE + name
            if z.getinfo(path).file_size > 2_000_000:
                raise ValueError("Unexpected page size")
            original = z.read(path)
            check(original, name, SOURCE_DIGESTS)
            if name == "START_HERE.html":
                pages[name] = original
                continue
            match = re.search(br'<script id="payload" type="application/json">(.*?)</script>', original, re.S)
            if not match:
                raise ValueError("Missing local payload")
            template = (HERE / "Views" / (name + ".template")).read_bytes()
            if template.count(MARKER) != 1:
                raise ValueError("Unexpected template")
            page = template.replace(MARKER, match.group(1))
            check(page, name, RENDERED_DIGESTS)
            pages[name] = page
    destination = HERE / "local_views"
    if destination.exists():
        raise FileExistsError("local_views already exists. Use its START_HERE.html or move the folder before restoring.")
    destination.mkdir()
    for name, data in pages.items():
        with (destination / name).open("xb") as output:
            output.write(data)
    print("Original archive pages and relabelled views verified. Open", destination / "START_HERE.html")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python restore_views.py PATH_TO_CrohnTwin_V3_VSCode.zip")
    restore(Path(sys.argv[1]))
