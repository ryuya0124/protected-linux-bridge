"""Pinned identity for the unchanged read-only SystemOS cryptex image."""

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
IMAGE_BYTES = 3_303_014_400
IMAGE_SHA256 = "b4908cde41d23e6bc05e6af51a2c9eeb00cf0f863a6a18b1600c96a3fd70414f"
VOLUME_UUID = "8846FE78-2910-4297-AF97-D59BB6F8FC16"
FIRST_PAGE_FNV64 = 1_628_309_995_456_557_162


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fnv64(data: bytes) -> int:
    value = 14_695_981_039_346_656_037
    for byte in data:
        value = ((value ^ byte) * 1_099_511_628_211) & (2**64 - 1)
    return value


def validate(directory: Path) -> dict:
    directory = directory.resolve(strict=True)
    if not directory.is_relative_to((ROOT / "artifacts").resolve()):
        raise ValueError("Use the separately fetched private SystemOS image")
    report = json.loads((directory / "download.private.json").read_text())
    expected = {
        "product": "iPad7,1",
        "version": "17.7.11",
        "build": "21H461",
        "component": "Cryptex1,SystemOS",
        "member": "044-76034-038.dmg",
        "bytes": IMAGE_BYTES,
        "sha256": IMAGE_SHA256,
        "both_restore_digests_matched": True,
        "selected_member_crc_checked": True,
        "full_ipsw_downloaded": False,
        "image_converted": False,
        "device_modified": False,
        "vm_started": False,
    }
    if any(report.get(key) != value for key, value in expected.items()):
        raise ValueError("SystemOS download report does not match the pinned component")
    image = (directory / "044-76034-038.dmg").resolve(strict=True)
    if not image.is_relative_to(directory) or image.stat().st_size != IMAGE_BYTES:
        raise ValueError("SystemOS image escaped its directory or changed geometry")
    if digest(image) != IMAGE_SHA256:
        raise ValueError("SystemOS image changed after download")
    with image.open("rb") as stream:
        first_page = stream.read(4096)
    if first_page[32:36] != b"NXSB" or fnv64(first_page) != FIRST_PAGE_FNV64:
        raise ValueError("SystemOS APFS container header changed")
    return {
        "disk_path": str(image),
        "disk_bytes": IMAGE_BYTES,
        "disk_sha256": IMAGE_SHA256,
        "volume_uuid": VOLUME_UUID,
        "first_page_fnv64": FIRST_PAGE_FNV64,
        "fixture": "official Cryptex1,SystemOS",
        "apple_signature_authentication_qualified": False,
    }
