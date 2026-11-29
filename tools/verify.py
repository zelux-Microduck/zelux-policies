"""Offline archive integrity check; not an ONNX/runtime compatibility certification."""
import argparse
import hashlib
import json
from pathlib import Path


def verify(root, require_complete=False, deployment=False):
    root = Path(root).resolve()
    catalog = json.loads((root / 'catalog.json').read_text(encoding='utf-8'))
    errors, missing, complete, seen, expected = [], [], 0, set(), set()
    if catalog.get('schema') != 'zelux.policy-catalog/v1' or not catalog.get('entries'):
        return ['invalid or empty catalog'], [], 0
    if catalog.get('version') != (root / 'VERSION').read_text().strip():
        errors.append('catalog / VERSION mismatch')
    for entry in catalog['entries']:
        rel = entry['path']
        candidate = root / rel
        directory = candidate.resolve()
        if (Path(rel).is_absolute() or '..' in Path(rel).parts
                or not directory.is_relative_to(root) or candidate.is_symlink()
                or not rel.startswith(('models/', 'roller/')) or rel in seen):
            errors.append('unsafe or duplicate path: ' + rel)
            continue
        seen.add(rel)
        artifacts = entry['artifacts']
        for required in ('manifest.json', 'deployment-contract.json'):
            if required not in artifacts:
                errors.append(rel + ': missing catalog artifact ' + required)
        for name, record in artifacts.items():
            if Path(name).name != name or name in ('.', '..'):
                errors.append(rel + ': unsafe artifact path')
                continue
            file = directory / name
            expected.add(file.relative_to(root).as_posix())
            if file.is_symlink() or not file.is_file():
                errors.append(rel + ': missing or symlink artifact ' + name)
                continue
            raw = file.read_bytes()
            if len(raw) != record['size'] or hashlib.sha256(raw).hexdigest() != record['sha256']:
                errors.append(rel + ': checksum mismatch ' + name)
        try:
            manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
            contract = json.loads((directory / 'deployment-contract.json').read_text(encoding='utf-8'))
            if contract.get('schema') != 'microduck-deployment-contract/v1':
                errors.append(rel + ': unknown contract schema')
            if manifest.get('onnx_sha256') != entry['expected_onnx_sha256']:
                errors.append(rel + ': model identity mismatch')
            present = 'policy.onnx' in artifacts
            if present != entry['weight_present']:
                errors.append(rel + ': weight availability mismatch')
            if present:
                complete += 1
                if artifacts['policy.onnx']['sha256'] != manifest.get('onnx_sha256'):
                    errors.append(rel + ': weight does not match manifest')
            else:
                missing.append(rel)
            if bool(manifest.get('teacher_only', False)) != entry['teacher_only']:
                errors.append(rel + ': teacher flag mismatch')
            if deployment:
                # This archive has no current-runtime compatibility approval mechanism.
                errors.append(rel + ': deployment blocked: archive only; runtime approval required')
                if manifest.get('teacher_only'):
                    errors.append(rel + ': teacher-only model cannot be activated')
                if not manifest.get('deployment_verified'):
                    errors.append(rel + ': source deployment is unverified')
        except (OSError, ValueError) as exc:
            errors.append(rel + ': unreadable metadata: ' + str(exc))
    actual = set()
    for family in ('models', 'roller'):
        for file in (root / family).rglob('*'):
            if file.is_symlink():
                errors.append('symlink is not allowed: ' + str(file))
            elif file.is_file():
                actual.add(file.relative_to(root).as_posix())
    for extra in sorted(actual - expected):
        errors.append('uncatalogued artifact: ' + extra)
    if require_complete and missing:
        errors.append('missing weights: ' + ', '.join(missing))
    return errors, missing, complete


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--require-complete', action='store_true')
    parser.add_argument('--deployment', action='store_true')
    args = parser.parse_args()
    try:
        errors, missing, complete = verify(args.root, args.require_complete, args.deployment)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print('FAIL:', exc)
        return 1
    print(f'weights present={complete}, explicitly missing={len(missing)}')
    for item in missing:
        print('MISSING:', item)
    for error in errors:
        print('FAIL:', error)
    if not errors:
        print('PASS: archive integrity only; NOT deployment approval')
    return int(bool(errors))


if __name__ == '__main__':
    raise SystemExit(main())
