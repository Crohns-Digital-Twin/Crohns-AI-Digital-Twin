"""Restore the original local dashboard and timeline using an authorized V3 workspace archive."""
from pathlib import Path
import hashlib
import re
import sys
import zipfile

HERE = Path(__file__).resolve().parent
EXPECTED = {
    "Crohn_Twin_3D.html": "51b88fc67dd09f405cc6fd79e962e73fb004ee44859a448175ea4b74cedaf082",
    "Crohn_Twin_Demo.html": "14defadab7f758475b21fe43e433536c6f36769fa4be7e3a0e8f1f7ef53a371f",
    "START_HERE.html": "f08a9dddfdbe04809816abec96011438dd174b4176702b52aa9245b39ff5d82c"
}
SOURCE = "CrohnTwin_V3/"
MARKER = b"__LOCAL_V3_JSON__"


def check(data, name):
    if hashlib.sha256(data).hexdigest() != EXPECTED[name]:
        raise ValueError("Unexpected or modified local file: " + name)


def restore(archive):
    pages = {}
    with zipfile.ZipFile(archive) as z:
        for name in EXPECTED:
            path = SOURCE + name
            if z.getinfo(path).file_size > 2_000_000:
                raise ValueError("Unexpected page size")
            original = z.read(path)
            check(original, name)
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
            check(page, name)
            pages[name] = page
    destination = HERE / "local_views"
    if destination.exists():
        raise FileExistsError("local_views already exists. Use its START_HERE.html or move the folder before restoring.")
    destination.mkdir()
    for name, data in pages.items():
        with (destination / name).open("xb") as output:
            output.write(data)
    print("Three original pages verified. Open", destination / "START_HERE.html")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python restore_views.py PATH_TO_CrohnTwin_V3_VSCode.zip")
    restore(Path(sys.argv[1]))
