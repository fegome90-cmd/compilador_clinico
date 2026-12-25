from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest import mock

import artifact
import promotion_trial
import test_artifact


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="r1-promotion-trial-fixture-")
        self.root = Path(self.temp.name)
        self.staged_dir = self.root / "staged"
        self.trial = self.root / "trial"
        self.staged_dir.mkdir(mode=0o700)
        self.trial.mkdir(mode=0o700)
        self.staged = self.staged_dir / artifact.BINARY
        self.fixture = test_artifact.synthetic_elf()
        self.staged.write_bytes(self.fixture)
        self.staged.chmod(0o500)

    def tearDown(self):
        self.temp.cleanup()

    def test_copy_exact_fixture_no_execution_and_no_overwrite(self):
        with mock.patch.object(artifact, "PROVEN_BINARY_SHA256", artifact.sha256(self.fixture)):
            with mock.patch("subprocess.Popen", side_effect=AssertionError("staging executed a process")):
                result = promotion_trial.prepare_trial_command(self.staged, self.trial)
            self.assertEqual(result, self.trial / "clinical-compiler")
            self.assertEqual(result.read_bytes(), self.fixture)
            self.assertEqual(result.stat().st_mode & 0o777, 0o500)
            with self.assertRaises(FileExistsError):
                promotion_trial.prepare_trial_command(self.staged, self.trial)
            self.assertEqual(result.read_bytes(), self.fixture)
            self.assertEqual(self.staged.read_bytes(), self.fixture)

    def test_production_pin_and_wrong_permissions_refuse_copy(self):
        with self.assertRaises(artifact.ArtifactError):
            promotion_trial.prepare_trial_command(self.staged, self.trial)
        self.assertFalse(list(self.trial.iterdir()))
        self.staged.chmod(0o700)
        with mock.patch.object(artifact, "PROVEN_BINARY_SHA256", artifact.sha256(self.fixture)):
            with self.assertRaises(artifact.ArtifactError):
                promotion_trial.prepare_trial_command(self.staged, self.trial)
        self.assertFalse(list(self.trial.iterdir()))

    def test_readback_failure_cleanup_only_own_file(self):
        witness = self.trial / "unrelated"
        witness.write_bytes(b"synthetic unrelated")
        original = artifact.read_staged
        def failure(fd, name, size, mode):
            if name == promotion_trial.CANONICAL:
                raise OSError("injected readback failure")
            return original(fd, name, size, mode)
        with mock.patch.object(artifact, "PROVEN_BINARY_SHA256", artifact.sha256(self.fixture)):
            with mock.patch.object(artifact, "read_staged", side_effect=failure):
                with self.assertRaises(OSError):
                    promotion_trial.prepare_trial_command(self.staged, self.trial)
        self.assertEqual(witness.read_bytes(), b"synthetic unrelated")
        self.assertFalse((self.trial / promotion_trial.CANONICAL).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
