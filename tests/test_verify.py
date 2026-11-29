import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('verify', ROOT / 'tools' / 'verify.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'repo'
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns('.git', '__pycache__', '.venv', 'dist'))

    def check(self, **kwargs):
        return MODULE.verify(self.root, **kwargs)

    def test_archive_and_declared_missing(self):
        errors, missing, complete = self.check()
        self.assertEqual(errors, [])
        self.assertEqual((len(missing), complete), (5, 6))

    def test_complete_gate(self):
        self.assertTrue(self.check(require_complete=True)[0])

    def test_deployment_gate_and_teacher(self):
        errors = self.check(deployment=True)[0]
        self.assertTrue(any('teacher-only' in e for e in errors))
        self.assertTrue(any('unverified' in e for e in errors))

    def test_tampered_weight(self):
        with (self.root / 'models/walk/policy.onnx').open('ab') as f:
            f.write(b'changed')
        self.assertTrue(any('checksum mismatch' in e for e in self.check()[0]))

    def test_missing_contract(self):
        (self.root / 'models/walk/deployment-contract.json').unlink()
        self.assertTrue(self.check()[0])

    def test_changed_metadata(self):
        with (self.root / 'models/walk/manifest.json').open('a') as f:
            f.write(' ')
        self.assertTrue(any('checksum mismatch' in e for e in self.check()[0]))

    def test_unlisted_file(self):
        (self.root / 'models/walk/extra.json').write_text('{}')
        self.assertTrue(any('uncatalogued' in e for e in self.check()[0]))

    def test_path_escape(self):
        file = self.root / 'catalog.json'
        catalog = json.loads(file.read_text())
        catalog['entries'][0]['path'] = '../outside'
        file.write_text(json.dumps(catalog))
        self.assertTrue(any('unsafe' in e for e in self.check()[0]))

    def test_empty_catalog(self):
        file = self.root / 'catalog.json'
        catalog = json.loads(file.read_text())
        catalog['entries'] = []
        file.write_text(json.dumps(catalog))
        self.assertTrue(self.check()[0])

    def test_version_mismatch(self):
        (self.root / 'VERSION').write_text('99.0.0')
        self.assertTrue(self.check()[0])


if __name__ == '__main__':
    unittest.main()
