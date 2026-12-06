"""SystemOS identity and policy stay separate from the main root."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import native_ios_system_contract as contract


class NativeIosSystemContractTest(unittest.TestCase):
    def report(self, directory: Path) -> dict:
        report = {
            "product": "iPad7,1",
            "version": "17.7.11",
            "build": "21H461",
            "component": "Cryptex1,SystemOS",
            "member": "044-76034-038.dmg",
            "bytes": contract.IMAGE_BYTES,
            "sha256": contract.IMAGE_SHA256,
            "both_restore_digests_matched": True,
            "selected_member_crc_checked": True,
            "full_ipsw_downloaded": False,
            "image_converted": False,
            "device_modified": False,
            "vm_started": False,
        }
        (directory / "download.private.json").write_text(json.dumps(report))
        return report

    def test_outside_artifacts_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                contract.validate(Path(directory))

    def test_changed_component_report_is_refused_before_image_access(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "artifacts") as folder:
            directory = Path(folder)
            report = self.report(directory)
            report["component"] = "OS"
            (directory / "download.private.json").write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, "report"):
                contract.validate(directory)

    def test_wrong_geometry_is_refused_before_hashing(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "artifacts") as folder:
            directory = Path(folder)
            self.report(directory)
            (directory / "044-76034-038.dmg").write_bytes(b"small")
            with patch.object(contract, "digest", side_effect=AssertionError("must reject first")):
                with self.assertRaisesRegex(ValueError, "geometry"):
                    contract.validate(directory)
