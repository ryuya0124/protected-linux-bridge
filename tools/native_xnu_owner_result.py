#!/usr/bin/env python3
"""Describe explicit owner-root progress; never promote a panic/deadline to iOS boot."""

import argparse
import json
from pathlib import Path
import re

from build_native_ios_block_policy import TABLE_SHA256, TABLE_BYTES, CHUNK_BYTES
from native_ios_root_contract import (
    RAW_BYTES,
    RAW_SHA256,
    VOLUME_UUID,
    PREFIX_FNV64,
    TAIL_FNV64,
    TAIL_BYTES,
)
from native_xnu_verified_result import RECEIPTS
from native_xnu_result import assess as assess_kernel


def assess(console: str, runner: str, contract: dict, pattern: dict) -> dict:
    nonce = contract["nonce"]
    policy = pattern.get("block_policy", {})
    precedent = pattern.get("qualified_binding_precedent", {}) or {}
    if (
        contract.get("owner_root_policy_enabled") is not True
        or pattern.get("owner_root_policy_enabled") is not True
        or contract.get("root_binding_audit") is not True
        or pattern.get("root_binding_audit") is not True
        or contract.get("block_verification") is not True
        or contract.get("inject_block_fault") is not False
        or pattern.get("inject_block_fault") is not False
        or contract.get("source_storage_archive_linked") is not False
        or contract.get("fixture_kind") != "official_main_os"
        or pattern.get("nonce") != nonce
        or pattern.get("disk_bytes") != RAW_BYTES
        or pattern.get("disk_sha256") != RAW_SHA256
        or pattern.get("volume_uuid") != VOLUME_UUID
        or policy.get("table_sha256") != TABLE_SHA256
        or policy.get("table_bytes") != TABLE_BYTES
        or policy.get("image_sha256") != RAW_SHA256
        or policy.get("image_bytes") != RAW_BYTES
        or policy.get("chunk_bytes") != CHUNK_BYTES
        or precedent.get("mounted_root_binding_audit_verified") is not True
        or precedent.get("owner_root_policy_enabled") is not False
    ):
        raise ValueError("Not the explicit, separately qualified owner-root input profile")
    kernel = assess_kernel(
        console, runner, contract.get("firmware_nonce", nonce), result_nonce=nonce
    )
    if not kernel["xnu_serial_execution_observed"] or not kernel["crypto_post_all_passed_observed"]:
        raise ValueError("Real native kernel/crypto startup was not established")
    rows = RECEIPTS.findall(console)
    if any(row[0] != nonce for row in rows):
        raise ValueError("Mixed owner-policy receipt nonces")
    expected = [
        "entry",
        "base_class_size",
        "sha256_kat",
        "integrity_policy_ready",
        "block_started",
        "bsd_node",
        "bsd_gpt_prefix_pass",
        "bsd_partial_tail_pass",
        "bsd_closed",
        "root_selected",
        "vfs_mount_result",
        "vfs_apfs_readonly",
        "apple_root_auth_result",
        "root_binding_device",
        "root_binding_matches",
        "root_binding_checks",
        "root_binding_negative",
        "root_binding_audit",
        "owner_root_decision",
        "owner_root_crypto",
        "owner_root_storage",
        "owner_root_accepted",
    ]
    if [row[1] for row in rows[: len(expected)]] != expected:
        raise ValueError("Missing, reordered or incomplete actual owner authorization boundary")
    values = {phase: (int(a), int(b)) for _, phase, a, b in rows[: len(expected)]}
    fixed = {
        "entry": (0, 0),
        "base_class_size": (144, 144),
        "sha256_kat": (1, 256),
        "integrity_policy_ready": (CHUNK_BYTES, TABLE_BYTES // 32),
        "block_started": (0, 0),
        "bsd_gpt_prefix_pass": (4096, PREFIX_FNV64),
        "bsd_partial_tail_pass": (TAIL_BYTES, TAIL_FNV64),
        "bsd_closed": (0, 0),
        "vfs_mount_result": (0, 0),
        "vfs_apfs_readonly": (1, 1),
        "apple_root_auth_result": (80, 0),
        "root_binding_checks": (127, 127),
        "root_binding_negative": (7, 7),
        "root_binding_audit": (1, 0),
        "owner_root_decision": (1, 80),
        "owner_root_storage": (0, 0),
        "owner_root_accepted": (80, 1),
    }
    if any(values[name] != pair for name, pair in fixed.items()):
        raise ValueError("Verification/binding failed or Apple's real refusal was replaced")
    for name in ("bsd_node", "root_binding_device"):
        a, b = values[name]
        if not 0 <= a <= 255 or not 0 <= b <= 0xFFFFFF:
            raise ValueError("Invalid actual device identity")
    if values["root_selected"][0] != 1 or not 1 <= values["root_selected"][1] <= 128:
        raise ValueError("Root selection was not unique/bounded")
    if values["root_binding_matches"][0] != 1 or not 1 <= values["root_binding_matches"][1] <= 16:
        raise ValueError("Actual mounted provider binding was not qualified")
    chunks, pages = values["owner_root_crypto"]
    if not 2 <= chunks <= pages < 2**64:
        raise ValueError("No qualified private read verification at the owner gate")
    media = re.findall(
        r"PLB_XNU_MEDIA nonce=([0-9a-f]{32}) phase=([a-z_]+) a=(\d+) b=(\d+)", console
    )
    if (
        len(media) != 3
        or any(row[0] != nonce for row in media)
        or [row[1] for row in media] != ["candidate", "candidate", "queue_ready"]
        or {int(media[0][3]), int(media[1][3])} != {131072, RAW_BYTES // 512}
        or media[0][2] == media[1][2]
        or any(not 0 <= int(row[2]) < 256 for row in media[:2])
        or tuple(map(int, media[2][2:])) != (0x9FFF0000, 8192)
    ):
        raise ValueError("Owner mode left the qualified read-only PCI/private-memory profile")
    roots = re.findall(
        r"PLB_XNU_REGISTRY nonce=([0-9a-f]{32}) depth=\d+ class=(\S+) bsd=(\S+) uuid="
        + VOLUME_UUID
        + r"(?:\r?\n|$)",
        console,
    )
    if len(roots) != 1 or roots[0][0] != nonce or roots[0][1] != "AppleAPFSVolume":
        raise ValueError("Actual main APFS volume UUID was not uniquely observed")
    later = [(phase, int(a), int(b)) for _, phase, a, b in rows[len(expected) :]]
    allowed = {"owner_init_exec_enter", "owner_init_exec_returned", "integrity_rejected"}
    if any(phase not in allowed for phase, _, _ in later):
        raise ValueError("Unexpected owner-policy continuation evidence")
    init = [row for row in later if row[0].startswith("owner_init_exec_")]
    if init not in (
        [],
        [("owner_init_exec_enter", 0, 0)],
        [("owner_init_exec_enter", 0, 0), ("owner_init_exec_returned", 0, 0)],
    ):
        raise ValueError("Ambiguous init exec entry/return; not userspace execution proof")
    return {
        "owner_root_policy_enabled": True,
        "owner_root_acceptance_observed": True,
        "apple_root_authentication_errno": 80,
        "apple_root_authentication_verified": False,
        "mounted_root_binding_verified_at_gate": True,
        "authenticated_chunk_loads_at_gate": chunks,
        "authenticated_page_deliveries_at_gate": pages,
        "counts_are_unique_coverage": False,
        "post_gate_integrity_failure_observed": any(
            row[0] == "integrity_rejected" for row in later
        ),
        "kernel_init_exec_enter_observed": bool(init),
        "kernel_init_exec_return_observed": len(init) == 2,
        "userspace_execution_verified": False,
        "guest_panic": kernel["guest_panic"],
        "supervisor_exit": kernel["host_supervisor_exit"],
        "diagnostic_deadline_reached": kernel["diagnostic_deadline_reached"],
        "runtime_safety_stop": kernel["runtime_safety_stop"],
        "guest_shutdown_verified": False,
        "ios_boot_verified": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("console", "runner", "contract", "pci-contract"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            assess(
                args.console.read_text(),
                args.runner.read_text(),
                json.loads(args.contract.read_text()),
                json.loads(args.pci_contract.read_text()),
            ),
            indent=2,
        )
    )
