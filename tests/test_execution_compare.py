import math
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from compare_execution import compare


def row():
    return dict(tick=0, gain=200, action=[0.0] * 14, targets=[0.0] * 15)


class ExecutionComparisonTests(unittest.TestCase):
    def test_equal_traces(self):
        self.assertEqual(compare([row()], [row()]), 0)

    def test_action_or_target_mismatch_is_not_hidden(self):
        for key in ['action', 'targets']:
            other = row()
            other[key][0] = .001
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                compare([row()], [other])

    def test_nan_and_wrong_dimensions_and_missing_ticks_fail(self):
        other = row()
        other['action'][0] = math.nan
        with self.assertRaisesRegex(ValueError, 'non-finite'):
            compare([row()], [other])
        other = row()
        other['targets'].pop()
        with self.assertRaisesRegex(ValueError, 'dimension'):
            compare([row()], [other])
        with self.assertRaises(ValueError):
            compare([row()], [])


if __name__ == '__main__':
    unittest.main()
