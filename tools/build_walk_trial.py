"""Build the reviewed walk-only bench-trial archive; does not install or activate it."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile

from rehearse_walk import rehearse
from verify import verify


def build(root, output):
    root, output = Path(root), Path(output)
    errors, _, _ = verify(root)
    if errors:
        raise ValueError('; '.join(errors))
    report = rehearse(root)
    version = (root / 'VERSION').read_text().strip()
    names = ['VERSION', 'NOTICE', 'profiles/hd1910-walk-v2.json', 'tools/configure_walk.py',
             'tools/rehearse_walk.py', 'requirements-validation.txt', 'docs/WALK-V2-VALIDATION.md', 'docs/DECOUPLED-MODEL-INTEGRATION.md', 'docs/CODE-CLOSURE-20261125.md']
    names += sorted(p.relative_to(root).as_posix() for p in (root / 'models/walk').iterdir() if p.is_file())
    blobs = {name: (root / name).read_bytes() for name in names}
    blobs['rehearsal.json'] = (json.dumps(report, indent=2) + '\n').encode()
    index = {'schema': 'zelux.policy-trial-bundle/v1', 'version': version,
             'profile': 'hd1910-walk-v2', 'runtime_api_min': 42, 'motion_validated': False,
             'files': {name: {'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data)} for name, data in blobs.items()}}
    blobs['bundle.json'] = (json.dumps(index, indent=2) + '\n').encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation: never replace a previously handed-off artifact silently.
    with output.open('xb') as stream, tarfile.open(fileobj=stream, mode='w:gz') as archive:
        for name, data in blobs.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            archive.addfile(info, io.BytesIO(data))
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    with Path(str(output) + '.sha256').open('x', encoding='utf-8') as f:
        f.write(digest + '  ' + output.name + '\n')
    print(output)
    print('SHA256:', digest)
    return index


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    destination = args.output or args.root / 'dist/zelux-policies-hd1910-walk-v2-trial-0.1.0.tar.gz'
    build(args.root, destination)
