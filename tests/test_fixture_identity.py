"""Publication/tooling checks; deliberately not an SSZ semantic verifier."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("verify_fixture", ROOT / "tools/verify_fixture.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class FixtureIdentity(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        (self.folder / "state.ssz").write_bytes(b"state")
        self.m = dict(format_version=2, artifact_role="primary_pre_epoch_input", benchmark_id="pq-orbit-pr5989-b9bcbcc-pre-epoch", boundary="test", boundary_id="before_heze_epoch_processing", process_slot_completed=True, pq_epoch=10, slots_per_epoch=32, state_slot=319, spec_sha="b" * 40, pre_state_sha256=hashlib.sha256(b"state").hexdigest(), pre_state_bytes=5, pre_state_root="0x" + "1" * 64, expected_pre_upgrade_root="0x" + "2" * 64, expected_post_root="0x" + "3" * 64)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name="manifest.json"):
        (self.folder / name).write_text(json.dumps(self.m))

    def test_v2_and_explicit_c(self):
        self.write(); self.assertEqual(module.verify(self.folder)["implementation_variant"], "full")
        self.m["experiment"] = dict(implementation_variant="key_only")
        self.write("manifest-key-only.json")
        self.assertEqual(module.verify(self.folder, manifest_name="manifest-key-only.json")["implementation_variant"], "key_only")

    def test_preserves_v1(self):
        self.m["format_version"] = 1
        self.m.pop("artifact_role")
        self.write(); self.assertEqual(module.verify(self.folder)["file_identity"], "verified")

    def test_checkpoint_rejected(self):
        self.m.update(format_version=1, artifact_role="registration_stage_checkpoint")
        self.write()
        with self.assertRaisesRegex(ValueError, "not a primary"):
            module.verify(self.folder)

    def test_wrong_boundary_and_slot(self):
        for field, value in [("boundary_id", "after_epoch"), ("process_slot_completed", False), ("state_slot", 320), ("expected_pre_upgrade_root", None)]:
            old = self.m[field]; self.m[field] = value; self.write()
            with self.assertRaises((ValueError, TypeError)):
                module.verify(self.folder)
            self.m[field] = old

    def test_corrupt_bytes(self):
        self.write(); (self.folder / "state.ssz").write_bytes(b"statu")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            module.verify(self.folder)


if __name__ == "__main__":
    unittest.main()
