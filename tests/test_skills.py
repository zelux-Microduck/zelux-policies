import json
import os
from pathlib import Path
import sys
import subprocess
import tarfile
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from configure_skills import prepare, validate_models, SUPPORTED
from build_skills_trial import build
from test_walk_trial import BASE


class SkillsTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('PREFLIGHT_BIN'), 'set PREFLIGHT_BIN for production Rust loader')
    def test_production_preflight_loads_selected_models_without_hardware(self):
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / 'candidate.toml'
            candidate.write_text(prepare(BASE, ROOT), encoding='utf-8')
            output = subprocess.check_output([os.environ['PREFLIGHT_BIN'], str(candidate)], text=True)
            report = json.loads(output)
            self.assertGreaterEqual(report['api_version'], 44)
            self.assertEqual(report['profile'], 'hd1910-skills-v1')
            self.assertEqual(set(report['models']), {'walk', *SUPPORTED})
            self.assertTrue(all(model['steps'] == 1000 for model in report['models'].values()))

    def test_available_models_are_hash_bound(self):
        self.assertEqual(set(validate_models(ROOT)), {'walk', *SUPPORTED})
        for name in ('stand', 'kick_right', 'roller', 'unknown'):
            with self.assertRaisesRegex(ValueError, 'unsupported'):
                validate_models(ROOT, [name])

    def test_candidate_preserves_hardware_and_selects_real_skills(self):
        original = BASE.replace('p_scale = 0.16', 'p_scale = 0.16\nleg_ids_mirrored = true')
        before = tomllib.loads(original)
        result = tomllib.loads(prepare(original, ROOT))
        self.assertEqual(result['bus'], before['bus'])
        self.assertEqual(result['audio'], before['audio'])
        policy = result['policy']
        self.assertEqual(policy['profile'], 'hd1910-skills-v1')
        self.assertEqual(policy['stand'], 'none')
        self.assertEqual(policy['kick_right'], 'none')
        self.assertEqual(policy['head_lowpass'], .5)
        self.assertEqual(policy['legs_lowpass'], .7)
        self.assertEqual([skill['name'] for skill in policy['skill']], ['roulade', 'kick_left'])
        for skill in policy['skill']:
            self.assertEqual(skill['params']['action_scale'], 1.0)
            self.assertEqual(skill['duration'], 1.0 if skill['name'] == 'roulade' else .5)
            self.assertEqual(skill['chain'], skill['name'] == 'roulade')
        self.assertNotIn('robot enable', prepare(original, ROOT))

    def test_sit_only_candidate_never_enables_other_models(self):
        policy = tomllib.loads(prepare(BASE, ROOT, ['sitstand']))['policy']
        for name in ('roulade', 'kick_left', 'kick_right', 'ground_pick', 'stand'):
            self.assertEqual(policy[name], 'none')
        self.assertNotIn('skill', policy)

    def test_existing_custom_skills_not_silently_replaced(self):
        with self.assertRaisesRegex(ValueError, 'custom'):
            prepare(BASE + '\n[[policy.skill]]\nname="custom"\n', ROOT)

    def test_bundle_has_full_sidecars_and_excludes_unselected_weights(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'skills.tar.gz'
            with patch('build_skills_trial.rehearse', return_value={'motion_validated': False}):
                index = build(ROOT, target, ['sitstand'])
                with tarfile.open(target) as archive:
                    names = set(archive.getnames())
                    embedded = json.load(archive.extractfile('bundle.json'))
                self.assertIn('models/sitstand/deployment-contract.json', names)
                self.assertIn('models/walk/deployment-execution.json', names)
                self.assertIn('tools/configure_walk.py', names)
                self.assertNotIn('models/roulade/policy.onnx', names)
                self.assertEqual(index, embedded)
                self.assertEqual(index['runtime_api_min'], 44)
                self.assertFalse(index['motion_validated'])
                with self.assertRaises(FileExistsError):
                    build(ROOT, target, ['sitstand'])
