"""Package selected HD1910 skills and contracts; never install or activate them."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile

from configure_skills import SUPPORTED, validate_models
from rehearse_skills import rehearse


def build(root, output, skills=SUPPORTED):
    root, output = Path(root), Path(output)
    validate_models(root, skills)
    report = rehearse(root, skills=skills)
    names = ['VERSION', 'docs/NOTICE', 'docs/SKILLS-INTEGRATION.md',
             'profiles/hd1910-skills-v1.json', 'tools/configure_walk.py',
             'tools/configure_skills.py', 'tools/rehearse_skills.py', 'requirements-validation.txt']
    for name in ('walk', *skills):
        names += [path.relative_to(root).as_posix() for path in (root / 'models' / name).iterdir()
                  if path.is_file() and (path.suffix == '.json' or path.name == 'policy.onnx')]
    blobs = {name: (root / name).read_bytes() for name in names}
    blobs['rehearsal.json'] = (json.dumps(report, indent=2) + '\n').encode()
    index = {'schema': 'zelux.policy-trial-bundle/v1', 'profile': 'hd1910-skills-v1',
             'runtime_api_min': 44, 'motion_validated': False, 'skills': list(skills),
             'files': {name: {'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data)} for name, data in blobs.items()}}
    blobs['bundle.json'] = (json.dumps(index, indent=2) + '\n').encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream, tarfile.open(fileobj=stream, mode='w:gz') as archive:
        for name, data in blobs.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            archive.addfile(info, io.BytesIO(data))
    with Path(str(output) + '.sha256').open('x', encoding='utf-8') as stream:
        stream.write(hashlib.sha256(output.read_bytes()).hexdigest() + '  ' + output.name + '\n')
    return index


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--skills', nargs='+', choices=SUPPORTED, default=list(SUPPORTED))
    args = parser.parse_args()
    print(json.dumps(build(args.root, args.output, args.skills), indent=2))
