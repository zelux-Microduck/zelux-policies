import importlib.util
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from configure_walk import prepare

BASE = '''# original robot config
[bus]
protocol = "feetech-sts"
port = "/dev/ttyS2"
[bus.imu]
source = "imu-dxl"
model = "qingmu-a1"
mount_correction_wxyz = [1.0, 0.0, 0.0, 0.0]
[bus.feetech]
directions = [-1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]
p_scale = 0.16
[policy]
action_scale = 0.9
gain = 200
[control]
hz = 50
[safety]
gain_limp = 50
[audio]
enabled = false
'''


class ConfigureTrialTests(unittest.TestCase):
    def test_preserves_calibration_and_unrelated_config(self):
        old = tomllib.loads(BASE)
        result = prepare(BASE, ROOT)
        new = tomllib.loads(result)
        self.assertIn('# original robot config', result)
        self.assertEqual(new['bus']['imu'], old['bus']['imu'])
        self.assertEqual(new['bus']['feetech']['directions'], old['bus']['feetech']['directions'])
        self.assertEqual(new['audio'], old['audio'])
        self.assertEqual(new['policy']['profile'], 'hd1910-walk-v2')
        self.assertEqual(new['policy']['action_scale'], 1.0)
        self.assertEqual(new['bus']['feetech'].get('p_scale'), old['bus']['feetech'].get('p_scale'))
        self.assertEqual(new['policy']['head_lowpass'], 0.5)
        self.assertEqual(new['policy']['legs_lowpass'], 0.7)
        for slot in ('stand', 'sitstand', 'ground_pick', 'kick_left', 'kick_right', 'roulade'):
            self.assertEqual(new['policy'][slot], 'none')

    def test_idempotent_candidate(self):
        once = prepare(BASE, ROOT)
        self.assertEqual(once, prepare(once, ROOT))

    def test_generic_bus_defaults_do_not_require_an_override_table(self):
        result = tomllib.loads(prepare('[bus]\nprotocol="feetech-sts"\n', ROOT))
        self.assertEqual(result['bus'], {'protocol': 'feetech-sts'})
        self.assertEqual(result['policy']['profile'], 'hd1910-walk-v2')

    def test_unreviewed_runtime_sidecar_is_refused(self):
        import shutil
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory)
            target = bundle / 'models/walk'
            target.mkdir(parents=True)
            shutil.copyfile(ROOT / 'models/walk/policy.onnx', target / 'policy.onnx')
            (target / 'deployment-execution.json').write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'unreviewed runtime'):
                prepare(BASE, bundle)

    def test_never_guesses_protocol(self):
        with self.assertRaisesRegex(ValueError, 'feetech-sts'):
            prepare(BASE.replace('feetech-sts', 'dynamixel2'), ROOT)

    def test_custom_skill_is_not_silently_enabled(self):
        text = BASE + '\n[[policy.skill]]\nname="custom"\npath="/some/model.onnx"\nduration=1.0\n'
        with self.assertRaisesRegex(ValueError, 'custom'):
            prepare(text, ROOT)

    def test_wrong_weight_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            (bundle / 'models/walk').mkdir(parents=True)
            (bundle / 'models/walk/policy.onnx').write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError, 'wrong walk model'):
                prepare(BASE, bundle)

    def test_unsafe_limp_gain_refused(self):
        with self.assertRaisesRegex(ValueError, 'gain_limp'):
            prepare(BASE.replace('gain_limp = 50', 'gain_limp = 500'), ROOT)

    def test_final_line_without_newline(self):
        result = prepare(BASE.rstrip(), ROOT)
        self.assertEqual(tomllib.loads(result)['policy']['profile'], 'hd1910-walk-v2')


if __name__ == '__main__':
    unittest.main()
