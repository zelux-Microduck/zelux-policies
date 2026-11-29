"""Prepare a new robotd TOML; never edit the live config or start a service."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tomllib


def update_table(text, table, values):
    text = text.rstrip() + '\n'
    lines = text.splitlines(keepends=True)
    start = None
    end = len(lines)
    for i, line in enumerate(lines):
        header = line.split('#', 1)[0].strip()
        if header == '[' + table + ']':
            start = i + 1
        elif start is not None and header.startswith('['):
            end = i
            break
    if start is None:
        return text.rstrip() + '\n\n[' + table + ']\n' + ''.join(f'{k} = {json.dumps(v)}\n' for k, v in values.items())
    pending = dict(values)
    for i in range(start, end):
        match = re.match(r'^\s*([A-Za-z_][A-Za-z_0-9]*)\s*=', lines[i])
        if match and match[1] in pending:
            key = match[1]
            lines[i] = f'{key} = {json.dumps(pending.pop(key))}\n'
    lines[end:end] = [f'{k} = {json.dumps(v)}\n' for k, v in pending.items()]
    return ''.join(lines)


def prepare(text, bundle):
    bundle = Path(bundle).resolve()
    # Immutable, reviewed weights. Do not trust an editable inventory to choose the digest.
    expected = '1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f'
    if hashlib.sha256((bundle / 'models/walk/policy.onnx').read_bytes()).hexdigest() != expected:
        raise ValueError('wrong walk model')
    execution = json.loads((bundle / 'models/walk/deployment-execution.json').read_text(encoding='utf-8'))
    required = {'schema': 'microduck-runtime-execution/v1', 'model_sha256': expected,
                'mode': 'uniform', 'action_scale': 1.0, 'head_lowpass': 0.5, 'legs_lowpass': 0.7}
    if execution != required:
        raise ValueError('unreviewed runtime execution profile')
    before = tomllib.loads(text)
    if before.get('bus', {}).get('protocol') != 'feetech-sts':
        raise ValueError('existing bus.protocol must explicitly be feetech-sts; never guess hardware')
    # Custom one-shots can otherwise remain active beside the reviewed walk-only profile.
    if before.get('policy', {}).get('skill'):
        raise ValueError('custom [[policy.skill]] entries exist: review and disable them before preparing this walk-only trial')
    values = {'profile': 'hd1910-walk-v2', 'enabled': True, 'mode': 'walk',
              'walk': str(bundle / 'models/walk/policy.onnx'), 'stand': 'none', 'sitstand': 'none',
              'ground_pick': 'none', 'kick_left': 'none', 'kick_right': 'none', 'roulade': 'none',
              'action_scale': 1.0, 'head_lowpass': 0.5, 'legs_lowpass': 0.7,
              'gain': 200, 'voltage_adapt': False}
    for table, changes in [('policy', values),
                           ('control', {'hz': 50}), ('safety', {'limp_fall': False})]:
        text = update_table(text, table, changes)
    after = tomllib.loads(text)
    for key in ('port', 'protocol', 'imu'):
        if before.get('bus', {}).get(key) != after.get('bus', {}).get(key):
            raise ValueError('attempted to alter bus/IMU calibration')
    if before.get('bus', {}).get('feetech', {}).get('directions') != after.get('bus', {}).get('feetech', {}).get('directions'):
        raise ValueError('attempted to alter servo software directions')
    if after.get('safety', {}).get('gain_limp', 50) > 200:
        raise ValueError('existing safety.gain_limp must not exceed 200')
    for key, value in values.items():
        if after['policy'].get(key) != value:
            raise ValueError('TOML update did not produce expected policy settings')
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--bundle', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() == args.config.resolve():
        parser.error('output must not be the live config')
    result = prepare(args.config.read_text(encoding='utf-8'), args.bundle)
    with args.output.open('x', encoding='utf-8', newline='\n') as f:
        f.write(result)
    print('Candidate written:', args.output)
    print('No live configuration changed. Requires robotd/robotctl API 42+, verified runtime and manual activation.')


if __name__ == '__main__':
    main()
