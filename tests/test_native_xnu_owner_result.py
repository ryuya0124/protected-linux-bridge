"""Keep explicit owner authorization, Apple's refusal and userspace proof distinct."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import test_native_xnu_root_binding as fixtures
from native_xnu_owner_result import assess


class OwnerRootProgressTest(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.RootBindingAuditTest()
        self.fixture.setUp()
        self.contract = dict(self.fixture.contract, owner_root_policy_enabled=True)
        self.pattern = dict(
            self.fixture.pattern,
            owner_root_policy_enabled=True,
            qualified_binding_precedent={
                "mounted_root_binding_audit_verified": True,
                "owner_root_policy_enabled": False,
            },
        )
        self.runner = self.fixture.fixture.fixture.runner.replace("result=0", "result=124")
        console = self.fixture.console()
        cut = console.index(self.fixture.receipt("integrity_stats", 70, 400))
        registry = console[console.index("PLB_XNU_REGISTRY") :]
        self.console = console[:cut] + (
            self.fixture.receipt("owner_root_decision", 1, 80)
            + self.fixture.receipt("owner_root_crypto", 70, 400)
            + self.fixture.receipt("owner_root_storage", 0, 0)
            + self.fixture.receipt("owner_root_accepted", 80, 1)
            + self.fixture.receipt("owner_init_exec_enter", 0, 0)
            + "panic(cpu 0 caller 0xffff0000): fixture next-stage refusal\n"
            + registry
        )

    def test_actual_supervisor_and_guest_panic_remain_failure_not_ios_boot(self):
        result = assess(self.console, self.runner, self.contract, self.pattern)
        self.assertTrue(result["owner_root_acceptance_observed"])
        self.assertEqual(result["apple_root_authentication_errno"], 80)
        self.assertFalse(result["apple_root_authentication_verified"])
        self.assertTrue(result["kernel_init_exec_enter_observed"])
        self.assertFalse(result["kernel_init_exec_return_observed"])
        self.assertFalse(result["userspace_execution_verified"])
        self.assertFalse(result["guest_shutdown_verified"])
        self.assertTrue(result["diagnostic_deadline_reached"])
        self.assertEqual(result["guest_panic"], "fixture next-stage refusal")
        self.assertFalse(result["ios_boot_verified"])

    def test_no_promotion_for_missing_gate_bad_crypto_or_changed_apple_result(self):
        for bad in (
            self.console.replace(
                "phase=apple_root_auth_result a=80", "phase=apple_root_auth_result a=0"
            ),
            self.console.replace("phase=owner_root_decision a=1", "phase=owner_root_decision a=0"),
            self.console.replace(
                "phase=root_binding_negative a=7", "phase=root_binding_negative a=3"
            ),
            self.console.replace(self.fixture.receipt("owner_root_accepted", 80, 1), ""),
            self.console + self.fixture.receipt("owner_root_accepted", 80, 1),
            self.console.replace(
                "phase=owner_root_crypto a=70 b=400", "phase=owner_root_crypto a=401 b=400"
            ),
            self.console.replace("phase=owner_init_exec_enter", "phase=owner_init_exec_returned"),
        ):
            with self.assertRaises(ValueError):
                assess(bad, self.runner, self.contract, self.pattern)
        with self.assertRaises(ValueError):
            assess(
                self.console,
                self.runner,
                dict(self.contract, owner_root_policy_enabled=False),
                self.pattern,
            )
        with self.assertRaises(ValueError):
            assess(
                self.console,
                self.runner,
                self.contract,
                dict(self.pattern, qualified_binding_precedent={}),
            )
        with self.assertRaises(ValueError):
            assess(
                self.console,
                self.runner.replace(self.contract["nonce"], "e" * 32),
                self.contract,
                self.pattern,
            )
