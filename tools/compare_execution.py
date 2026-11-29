"""Compile isolated upstream/local Controllers and compare 4000 no-I/O replay ticks.

The reviewed upstream is an explicit local checkout, not a runtime dependency. No source
checkout is modified. Cargo is invoked only in fresh temporary harness directories.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

MODEL_SHA = '1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(checkout, model, directory, template):
    directory.mkdir()
    source = checkout / 'robotd/src/control.rs'
    # Diagnostic accessor only. The imported execution implementation is unchanged.
    (directory / 'control.rs').write_text(source.read_text(encoding='utf-8') +
        '\nimpl Controller {pub fn replay_raw_action(&self) -> [f32; 14] {self.last_action}}\n', encoding='utf-8')
    shutil.copyfile(template, directory / 'main.rs')
    dependency = lambda p: json.dumps(str(p.resolve()).replace('\\', '/'))
    (directory / 'Cargo.toml').write_text(
        '[package]\nname="execution-replay"\nversion="0.0.0"\nedition="2024"\n'
        '[[bin]]\nname="execution-replay"\npath="main.rs"\n[dependencies]\n'
        'serde_json="1"\n' +
        'duck-control={path=' + dependency(checkout / 'duck-control') + '}\n' +
        'robotd-params={path=' + dependency(checkout / 'robotd-params') + '}\n', encoding='utf-8')
    try:
        result = subprocess.run(['cargo', 'run', '--release', '--manifest-path', str(directory / 'Cargo.toml'),
                                 '--', str(model)], check=True, text=True, capture_output=True)
    except subprocess.CalledProcessError as error:
        raise RuntimeError(error.stderr) from error
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    if len(rows) != 4000:
        raise ValueError('incomplete execution trace')
    return rows


def compare(left, right):
    if len(left) != len(right) or not left:
        raise ValueError('different/empty trace lengths')
    import math
    maximum = 0.0
    for a, b in zip(left, right):
        if a['tick'] != b['tick'] or a['gain'] != b['gain']:
            raise ValueError('tick/gain mismatch')
        for field, count in [('action', 14), ('targets', 15)]:
            if len(a[field]) != count or len(b[field]) != count:
                raise ValueError('trace dimension mismatch')
            for x, y in zip(a[field], b[field]):
                if not math.isfinite(x) or not math.isfinite(y):
                    raise ValueError('non-finite trace')
                maximum = max(maximum, abs(x-y))
                if abs(x-y) > 1e-6:
                    raise ValueError(f"tick {a['tick']} {field} mismatch: {x} vs {y}")
    return maximum


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True, help='reviewed firmware root')
    parser.add_argument('--local', type=Path, required=True, help='zelux-robotd root')
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists():
        parser.error('report already exists')
    if sha(args.model) != MODEL_SHA:
        parser.error('wrong model digest')
    # Check the source fingerprints against the reviewed source pin, not a floating checkout.
    pin = json.loads((Path(__file__).with_name('upstream-execution-pin.json')).read_text(encoding='utf-8'))
    for name, expected in pin['files'].items():
        if sha(args.upstream / name) != expected:
            parser.error('unreviewed upstream source: ' + name)
    with tempfile.TemporaryDirectory(prefix='zelux-execution-replay-') as temporary:
        base = Path(temporary)
        template = Path(__file__).with_name('replay-main.rs')
        upstream = run(args.upstream.resolve(), args.model.resolve(), base / 'upstream', template)
        local = run(args.local.resolve(), args.model.resolve(), base / 'local', template)
        maximum = compare(upstream, local)
    report = {'schema': 'zelux.execution-replay/v1', 'ticks': len(local),
              'model_sha256': MODEL_SHA, 'upstream': pin, 'max_abs_difference': maximum,
              'scope': 'actual Controller + ONNX replay; no driver I/O or motion approval',
              'local_sources': {name: sha(args.local / name) for name in pin['files']
                                if (args.local / name).is_file()}}
    with args.report.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
