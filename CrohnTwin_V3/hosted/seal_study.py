"""Prepare a private service setting and a separate review code, outside the repository."""
import argparse
from pathlib import Path
import os
from cryptography.fernet import Fernet


def railway_parts(payload):
    """Keep each value small enough for common service configuration forms."""
    pieces = [payload[i:i+16000] for i in range(0, len(payload), 16000)]
    if not 1 <= len(pieces) <= 64:
        raise ValueError('Unexpected encrypted setting size.')
    return {'CT_STUDY_PARTS': str(len(pieces)),
            **{f'CT_STUDY_{i:02d}': part.decode('ascii') for i, part in enumerate(pieces, 1)}}


def seal(raw, destination, railway=False):
    dest = Path(destination).resolve()
    if (Path(__file__).resolve().parents[2] in (dest, *dest.parents) or
            any((p / '.git').exists() for p in (dest, *dest.parents))):
        raise ValueError('Keep service settings and codes outside source control.')
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    key = Fernet.generate_key()
    payload = Fernet(key).encrypt(raw)
    files = {'CrohnTwin_Review_Code.txt': key.rstrip(b'=')}
    if railway:
        settings = railway_parts(payload)
        files['railway-private.env'] = ''.join(f'{k}={v}\n' for k, v in settings.items()).encode('ascii')
    else:
        files['CT_STUDY.txt'] = payload
    for name, content in files.items():
        fd = os.open(dest / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(content)
    return len(payload)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pack', type=Path)
    p.add_argument('new_private_directory', type=Path)
    p.add_argument('--railway', action='store_true', help='Write a split private settings file for Railway.')
    args = p.parse_args()
    size = seal(args.pack.read_bytes(), args.new_private_directory, railway=args.railway)
    print('Created an encrypted setting (%d characters) and a separate access code.' % size)
