"""Synthetic inference for exported skills. Not hardware or closed-loop motion validation."""
import argparse
import json
from pathlib import Path

from configure_skills import SUPPORTED, validate_models


def rehearse(root, steps=1000, skills=SUPPORTED):
    import numpy as np
    import onnx
    import onnxruntime as ort
    if type(steps) is not int or steps < 1:
        raise ValueError('steps must be positive')
    root = Path(root)
    report = validate_models(root, skills)
    for name, info in report.items():
        path = root / 'models' / name / 'policy.onnx'
        graph = onnx.load(str(path))
        onnx.checker.check_model(graph)
        session = ort.InferenceSession(str(path), providers=['CPUExecutionProvider'])
        inputs = session.get_inputs()
        obs = next((item for item in inputs if item.name == 'obs'), None)
        if obs is None or len(obs.shape) != 2 or obs.shape[1] != 61:
            raise ValueError(f'{name}: unsupported observation shape')
        recurrent = {item.name: np.zeros([d if isinstance(d, int) and d > 0 else 1 for d in item.shape], dtype=np.float32)
                     for item in inputs if item.name != 'obs'}
        if set(recurrent) not in (set(), {'h_in', 'c_in'}):
            raise ValueError(f'{name}: unsupported recurrent state names')
        maximum = 0.0
        last = np.zeros(14, dtype=np.float32)
        for tick in range(steps):
            observation = np.zeros((1, 61), dtype=np.float32)
            observation[0, 5] = -1.0  # upright gravity, stationary synthetic joints
            observation[0, 34:48] = last
            if name == 'sitstand':
                observation[0, 48] = float(tick < steps // 2)
            elif name == 'ground_pick':
                phase = (tick % 140) / 200.0
                observation[0, 48:50] = [np.cos(phase * 2 * np.pi), np.sin(phase * 2 * np.pi)]
            output = dict(zip([item.name for item in session.get_outputs()],
                              session.run(None, {'obs': observation, **recurrent})))
            actions = output.get('actions', next(iter(output.values())))
            if actions.shape != (1, 14) or not np.isfinite(actions).all():
                raise ValueError(f'{name}: expected 14 finite actions')
            last = actions[0]
            maximum = max(maximum, float(np.max(np.abs(last))))
            for key in recurrent:
                value = output[key.replace('_in', '_out')]
                if value.shape != recurrent[key].shape or not np.isfinite(value).all():
                    raise ValueError(f'{name}: invalid recurrent feedback')
                recurrent[key] = value
        info.update(steps=steps, max_abs_action=maximum)
    return {'profile': 'hd1910-skills-v1', 'runtime': ort.__version__, 'models': report,
            'motion_validated': False, 'scope': 'synthetic inference only; no motor I/O'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--steps', type=int, default=1000)
    parser.add_argument('--skills', nargs='+', choices=SUPPORTED, default=list(SUPPORTED))
    args = parser.parse_args()
    print(json.dumps(rehearse(args.root, args.steps, args.skills), indent=2))
