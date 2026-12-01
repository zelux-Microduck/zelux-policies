"""Prepare an explicit HD1910 skills candidate. Never install, enable or move hardware."""
import argparse
import hashlib
import json
from pathlib import Path
import tomllib

from configure_walk import prepare as prepare_walk, update_table

SUPPORTED = ('sitstand', 'roulade', 'ground_pick', 'kick_left')


def validate_models(bundle, skills=SUPPORTED):
    bundle = Path(bundle).resolve()
    if len(set(skills)) != len(skills) or any(name not in SUPPORTED for name in skills):
        raise ValueError('unsupported or duplicate skill; teacher stand and missing weights cannot be selected')
    profile = json.loads((bundle / 'profiles/hd1910-skills-v1.json').read_text(encoding='utf-8'))
    result = {}
    for name in ('walk', *skills):
        directory = bundle / 'models' / name
        digest = hashlib.sha256((directory / 'policy.onnx').read_bytes()).hexdigest()
        manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
        contract = json.loads((directory / 'deployment-contract.json').read_text(encoding='utf-8'))
        if (digest != profile['models'][name] or manifest.get('onnx_sha256') != digest
                or contract.get('task') != manifest.get('task')
                or manifest.get('teacher_only') or contract.get('teacher_only')
                or contract.get('input_dim') != 61 or contract.get('output_dim') != 14):
            raise ValueError(f'{name}: unsupported model identity or export contract')
        result[name] = {'sha256': digest, 'task': contract['task']}
    return result


def prepare(text, bundle, skills=SUPPORTED):
    bundle = Path(bundle).resolve()
    validate_models(bundle, skills)
    before = tomllib.loads(text)
    # The walk tool deliberately refuses existing custom skills rather than discarding them.
    text = prepare_walk(text, bundle)
    values = {'profile': 'hd1910-skills-v1', 'ground_pick_period': 4.0,
              'ground_pick_action_scale': 1.0, 'ground_pick_gain_ratio': 1.0}
    values.update({name: str(bundle / 'models' / name / 'policy.onnx') if name in skills else 'none'
                   for name in SUPPORTED})
    text = update_table(text, 'policy', values)
    for name in ('roulade', 'kick_left'):
        if name not in skills:
            continue
        text += ('\n[[policy.skill]]\n' + f'name = {json.dumps(name)}\n'
                 + f'path = {json.dumps(str(bundle / "models" / name / "policy.onnx"))}\n'
                 + f'duration = {1.0 if name == "roulade" else 0.5}\n'
                 + f'chain = {str(name == "roulade").lower()}\n'
                 + 'command = [0.0, 0.0, 0.0]\nunwind = [0.0, 0.0, 0.0]\nunwind_s = 0.0\n'
                 + '[policy.skill.params]\naction_scale = 1.0\ngain_ratio = 1.0\n')
    after = tomllib.loads(text)
    # Preserve the entire bus table, including calibration, direction and mirrored leg IDs.
    if before.get('bus') != after.get('bus'):
        raise ValueError('bus calibration or servo mapping changed')
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--bundle', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--skills', nargs='+', choices=SUPPORTED, default=list(SUPPORTED))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.config.resolve() == args.output.resolve():
        parser.error('output must not be the live config')
    result = prepare(args.config.read_text(encoding='utf-8'), args.bundle, args.skills)
    with args.output.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(result)
    print('Candidate only; API 44+ required. No install, restart, enable or motion performed.')


if __name__ == '__main__':
    main()
