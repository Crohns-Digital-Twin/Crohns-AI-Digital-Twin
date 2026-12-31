"""Prepare a private service setting and a separate review code, outside the repository."""
import argparse
from pathlib import Path
import os
from cryptography.fernet import Fernet


def seal(raw, destination):
    dest = Path(destination).resolve()
    if (Path(__file__).resolve().parents[2] in (dest, *dest.parents) or
            any((p / '.git').exists() for p in (dest, *dest.parents))):
        raise ValueError('Keep service settings and codes outside source control.')
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    key = Fernet.generate_key()
    payload = Fernet(key).encrypt(raw)
    files = {'CT_STUDY.txt': payload, 'CrohnTwin_Review_Code.txt': key.rstrip(b'=')}
    for name, content in files.items():
        fd = os.open(dest / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(content)
    return len(payload)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pack', type=Path)
    p.add_argument('new_private_directory', type=Path)
    args = p.parse_args()
    size = seal(args.pack.read_bytes(), args.new_private_directory)
    print('Created an encrypted setting (%d characters) and a separate access code.' % size)
