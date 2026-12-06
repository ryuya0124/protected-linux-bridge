#!/usr/bin/env python3
"""Fetch one pinned Cryptex1,SystemOS member without downloading the IPSW.

The image stays unchanged and private. This tool only performs a versioned
Apple-CDN range download, verifies the selected ZIP member through EOF, checks
both matching restore-manifest digests and records a local report. It never
converts, mounts, deploys or boots the image.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import tomllib
import zipfile

from fetch_native_ios_rootdisk import VersionedOsArchive
from inspect_native_ios_payload import inspect


COMPONENT = "Cryptex1,SystemOS"
MEMBER = "044-76034-038.dmg"
IMAGE_BYTES = 3_303_014_400
COMPRESSED_BYTES = 1_321_525_120
IMAGE_SHA256 = "b4908cde41d23e6bc05e6af51a2c9eeb00cf0f863a6a18b1600c96a3fd70414f"
MAC_FREE_FLOOR = 8 * 1024**3
WORKING_HEADROOM = 1024**3


def validate_plan(plan: dict) -> dict:
    """Return the exact SystemOS layout or refuse a changed restore archive."""

    layout = plan["components"].get(COMPONENT)
    if layout != {
        "member": MEMBER,
        "bytes": IMAGE_BYTES,
        "compressed_bytes": COMPRESSED_BYTES,
    }:
        raise ValueError("The pinned SystemOS component layout changed")
    return layout


def matching_restore_identities(manifest: dict, device_class: str, member: str) -> list[dict]:
    """Select every board identity that binds this exact SystemOS member."""

    identities = [
        identity
        for identity in manifest["BuildIdentities"]
        if identity["Info"]["DeviceClass"] == device_class
        and identity["Manifest"][COMPONENT]["Info"]["Path"] == member
    ]
    if len(identities) != 2:
        raise ValueError("Missing or ambiguous SystemOS restore identities")
    return identities


def fetch(source: Path, output: Path) -> dict:
    # The ordinary bounded inspector first validates the exact board revision,
    # product/build, official URL and central-directory metadata.
    plan = inspect(source, output)
    source = source.resolve(strict=True)
    output = output.resolve(strict=True)
    config = tomllib.loads((source / "board.toml").read_text())["ipsw"]
    layout = validate_plan(plan)

    reserve = MAC_FREE_FLOOR + WORKING_HEADROOM
    if shutil.disk_usage(output).free < reserve + IMAGE_BYTES:
        raise ValueError("Insufficient space for SystemOS and the Mac storage reserve")

    # Compressed bytes are fetched through ZIP's streaming decoder. The extra
    # 64 MiB covers central-directory and block-boundary reads without allowing
    # a whole-archive fallback.
    stream = VersionedOsArchive(config["url"], COMPRESSED_BYTES + 64 * 1024**2)
    if stream.size != plan["archive_bytes"]:
        raise ValueError("Restore archive size changed after planning")

    destination = output / MEMBER
    temporary = output / (MEMBER + ".partial")
    h256 = hashlib.sha256()
    h384 = hashlib.sha384()
    actual = 0
    reported = 0
    try:
        with zipfile.ZipFile(stream) as archive:
            manifest_bytes = archive.read("BuildManifest.plist")
            if hashlib.sha256(manifest_bytes).hexdigest() != plan["manifest_sha256"]:
                raise ValueError("The actual restore manifest changed")
            manifest = plistlib.loads(manifest_bytes)
            info = archive.getinfo(MEMBER)
            if (
                info.file_size != IMAGE_BYTES
                or info.compress_size != COMPRESSED_BYTES
                or info.compress_type != zipfile.ZIP_DEFLATED
            ):
                raise ValueError("The selected SystemOS ZIP member changed")
            identities = matching_restore_identities(manifest, config["device_class"], MEMBER)

            with archive.open(info) as body, temporary.open("xb") as target:
                while block := body.read(1024**2):
                    if len(block) > IMAGE_BYTES - actual:
                        raise ValueError("SystemOS output exceeds its declared size")
                    if shutil.disk_usage(output).free < reserve + len(block):
                        raise ValueError("Reserved Mac storage floor would be crossed")
                    target.write(block)
                    h256.update(block)
                    h384.update(block)
                    actual += len(block)
                    if actual == IMAGE_BYTES or actual - reported >= 256 * 1024**2:
                        print(
                            f"SYSTEMOS_MEMBER_DOWNLOAD bytes={actual} total={IMAGE_BYTES}",
                            flush=True,
                        )
                        reported = actual
                target.flush()
                os.fsync(target.fileno())

            # ZipExtFile verifies the selected member's actual CRC when EOF is
            # reached. Independently pin both uncompressed cryptographic digests.
            if actual != IMAGE_BYTES or h256.hexdigest() != IMAGE_SHA256:
                raise ValueError("Incomplete or unexpected SystemOS image")
            if any(identity["Manifest"][COMPONENT]["Digest"] != h384.digest() for identity in identities):
                raise ValueError("SystemOS disagrees with the restore-manifest digest")
        temporary.rename(destination)
        directory = os.open(output, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    report = {
        "product": plan["product"],
        "version": plan["version"],
        "build": plan["build"],
        "component": COMPONENT,
        "member": MEMBER,
        "bytes": actual,
        "compressed_bytes": COMPRESSED_BYTES,
        "sha256": h256.hexdigest(),
        "sha384": h384.hexdigest(),
        "both_restore_digests_matched": True,
        "selected_member_crc_checked": True,
        "range_bytes": stream.fetched,
        "reserved_mac_bytes": reserve,
        "full_ipsw_downloaded": False,
        "image_converted": False,
        "image_mounted": False,
        "device_modified": False,
        "vm_started": False,
        "ios_boot_verified": False,
    }
    (output / "download.private.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    print(json.dumps(fetch(arguments.source, arguments.output), indent=2))
