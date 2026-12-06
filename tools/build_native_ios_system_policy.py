#!/usr/bin/env python3
"""Build the separate owner-pinned hash table for unchanged SystemOS reads."""

import argparse
import json
from pathlib import Path
import shutil

from build_native_ios_block_policy import DOMAIN, write_hashes_with_chunk
from native_ios_system_contract import (
    IMAGE_BYTES,
    IMAGE_SHA256,
    ROOT,
    VOLUME_UUID,
    digest,
    validate,
)


CHUNK_BYTES = 32_768
TABLE_BYTES = 3_225_600
TABLE_SHA256 = "eb7f42fdb968d7a8fe0c842d4609d214432e9d425a409d046ed37ca62ca0e943"


def prepare(system_disk: Path, output: Path) -> dict:
    system = validate(system_disk)
    output = output.resolve()
    if not output.is_relative_to((ROOT / "artifacts").resolve()) or output.exists():
        raise ValueError("Use a fresh private SystemOS policy directory")
    if shutil.disk_usage(output.parent).free < 8 * 1024**3 + TABLE_BYTES + 64 * 1024**2:
        raise ValueError("Preserve the Mac 8 GiB floor")
    output.mkdir()
    table = output / "block-hashes.bin"
    with Path(system["disk_path"]).open("rb") as stream, table.open("xb") as destination:
        image_hash, table_hash, count = write_hashes_with_chunk(
            stream, destination, IMAGE_BYTES, CHUNK_BYTES
        )
    if (
        image_hash != IMAGE_SHA256
        or table.stat().st_size != TABLE_BYTES
        or table_hash != TABLE_SHA256
    ):
        raise ValueError("SystemOS changed or its table geometry differs")
    report = {
        "version": 1,
        "trust_model": "owner_build_time_pinned_private_guest_table",
        "component": "Cryptex1,SystemOS",
        "image_bytes": IMAGE_BYTES,
        "image_sha256": image_hash,
        "volume_uuid": VOLUME_UUID,
        "chunk_bytes": CHUNK_BYTES,
        "block_count": count,
        "domain_hex": DOMAIN.hex(),
        "table_bytes": TABLE_BYTES,
        "table_sha256": table_hash,
        "apple_signature_authentication_qualified": False,
        "vm_started": False,
    }
    (output / "policy.private.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def validate_policy(directory: Path) -> dict:
    directory = directory.resolve(strict=True)
    if not directory.is_relative_to((ROOT / "artifacts").resolve()):
        raise ValueError("Use the private prepared SystemOS policy")
    report = json.loads((directory / "policy.private.json").read_text())
    expected = {
        "version": 1,
        "trust_model": "owner_build_time_pinned_private_guest_table",
        "component": "Cryptex1,SystemOS",
        "image_bytes": IMAGE_BYTES,
        "image_sha256": IMAGE_SHA256,
        "volume_uuid": VOLUME_UUID,
        "chunk_bytes": CHUNK_BYTES,
        "block_count": TABLE_BYTES // 32,
        "domain_hex": DOMAIN.hex(),
        "table_bytes": TABLE_BYTES,
        "table_sha256": TABLE_SHA256,
        "apple_signature_authentication_qualified": False,
    }
    table = (directory / "block-hashes.bin").resolve(strict=True)
    if (
        any(report.get(key) != value for key, value in expected.items())
        or not table.is_relative_to(directory)
        or table.stat().st_size != TABLE_BYTES
        or digest(table) != TABLE_SHA256
    ):
        raise ValueError("SystemOS block policy changed or describes another source")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--system-disk", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    print(json.dumps(prepare(arguments.system_disk, arguments.output), indent=2))
