"""Check the exported graph and run synthetic CPU inference, never hardware I/O."""
import argparse
import hashlib
import json
from pathlib import Path
import time


def rehearse(root, steps=1000):
    import numpy as np
    import onnx
    import onnxruntime as ort
    root = Path(root)
    profile = json.loads((root / 'profiles/hd1910-walk-v2.json').read_text(encoding='utf-8'))
    directory = root / 'models/walk'
    model_path = directory / 'policy.onnx'
    if hashlib.sha256(model_path.read_bytes()).hexdigest() != profile['model_sha256']:
        raise ValueError('model hash does not match the reviewed profile')
    contract = json.loads((directory / 'deployment-contract.json').read_text(encoding='utf-8'))
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    if (contract['runtime_joint_order'] != profile['joint_order']
            or contract['runtime_home_rad'] != profile['home_rad']
            or contract['control_hz'] != profile['control_hz']
            or contract['teacher_only'] or manifest['teacher_only']
            or contract['previous_action_observation'] != 'raw_policy_output_before_scaling_and_filtering'
            or contract['normalization'] != 'embedded_in_onnx_once'):
        raise ValueError('unsupported observation/action contract')
    # Training defaults describe the immutable export, not the reviewed runtime override.
    expected = {'action_scale': 1.0, 'head_lowpass': 1.0, 'legs_lowpass': 1.0}
    execution = json.loads((directory / 'deployment-execution.json').read_text(encoding='utf-8'))
    if (execution.get('model_sha256') != profile['model_sha256']
            or execution.get('mode') != 'uniform'
            or any(execution.get(k) != profile[k] for k in expected)):
        raise ValueError('runtime execution sidecar mismatch')
    if contract['required_policy_settings'] != expected or manifest['required_policy_settings'] != expected:
        raise ValueError('execution settings mismatch')
    graph = onnx.load(model_path)
    onnx.checker.check_model(graph)
    metadata = {v.key: v.value for v in graph.metadata_props}
    if metadata['joint_names'].split(',') != profile['joint_order']:
        raise ValueError('ONNX joint order mismatch')
    deployed = json.loads(metadata['microduck.deployment'])
    if deployed['required_policy_settings'] != expected or deployed['normalization'] != contract['normalization']:
        raise ValueError('embedded ONNX execution metadata mismatch')
    filt = json.loads(metadata['microduck.action_filter'])
    if filt['enabled'] or filt['head_alpha'] != 1 or filt['legs_alpha'] != 1:
        raise ValueError('unexpected ONNX filter metadata')
    if metadata['observation_names'].split(',') != list(contract['observations']['terms']):
        raise ValueError('observation block order mismatch')
    if not np.allclose([float(v) for v in metadata['default_joint_pos'].split(',')], profile['home_rad'], atol=0.00051, rtol=0):
        raise ValueError('ONNX rounded home metadata mismatch')
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    session = ort.InferenceSession(str(model_path), options, providers=['CPUExecutionProvider'])
    ins, outs = session.get_inputs(), session.get_outputs()
    if (len(ins), len(outs)) != (1, 1) or ins[0].name != 'obs' or ins[0].shape != [1, 61] or outs[0].shape != [1, 14] or any(x.type != 'tensor(float)' for x in ins + outs):
        raise ValueError('unsupported ONNX tensor contract')
    previous = np.zeros((1, 14), dtype=np.float32)
    home = np.asarray(profile['home_rad'])
    filtered = None
    alpha = np.asarray([profile['head_lowpass'] if 5 <= j <= 8 else profile['legs_lowpass'] for j in range(14)])
    times, maximum, target_maximum = [], 0.0, 0.0
    for i in range(steps):
        obs = np.zeros((1, 61), dtype=np.float32)
        obs[0, 5] = -1
        # Home-relative positions and zero velocity; raw previous action, no second normalization.
        if i % 100 == 0:
            previous.fill(0)
            filtered = None
        obs[0, 34:48] = previous[0]
        if i % 200 >= 100:
            obs[0, 48] = 0.02
        start = time.perf_counter()
        previous = session.run(None, {'obs': obs})[0]
        times.append((time.perf_counter() - start) * 1000)
        if previous.shape != (1, 14) or not np.isfinite(previous).all():
            raise ValueError('non-finite or malformed inference output')
        target = home + previous[0] * profile['action_scale']
        filtered = target if filtered is None else filtered + alpha * (target - filtered)
        maximum = max(maximum, float(np.abs(previous).max()))
        target_maximum = max(target_maximum, float(np.abs(filtered).max()))
        if np.abs(filtered).max() > np.pi:
            raise ValueError('synthetic target exceeds one-turn servo position range')
    return {'schema': 'zelux.policy-rehearsal/v1', 'model_sha256': profile['model_sha256'],
            'steps': steps, 'runtime': ort.__version__, 'max_abs_action_rad': maximum,
            'max_abs_target_rad': target_maximum, 'latency_ms': {
                'p50': float(np.percentile(times, 50)), 'p99': float(np.percentile(times, 99)), 'max': max(times)},
            'scope': 'synthetic CPU inference only; not closed-loop simulation or motion approval',
            'execution_profile': profile['id']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--steps', type=int, default=1000)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.steps < 1:
        parser.error('--steps must be positive')
    report = rehearse(args.root, args.steps)
    text = json.dumps(report, indent=2) + '\n'
    if args.output:
        with args.output.open('x', encoding='utf-8') as f:
            f.write(text)
    print(text)


if __name__ == '__main__':
    main()
