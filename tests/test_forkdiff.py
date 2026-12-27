import json
import unittest
from pathlib import Path

from forkdiff.cart import CartService
from forkdiff.compare import canonicalize, compare_runs
from forkdiff.controller import host_check, kernel_ok
from forkdiff.trace import load_trace, run_local
from forkdiff.virtax_adapter import DryRunAdapter, HttpVirtaxAdapter, VirtaxConfig

TRACE = load_trace(Path(__file__).parent.parent / "traces" / "guest_cart_save10.json")


class TestCart(unittest.TestCase):
    def test_save10_math_v1(self):
        s = CartService("v1")
        _, g = s.handle("POST", "/guest")
        gid = g["guest_id"]
        s.handle("POST", "/cart/items", {"guest_id": gid, "sku": "widget", "qty": 2})
        s.handle("POST", "/cart/items", {"guest_id": gid, "sku": "gadget", "qty": 1})
        _, r = s.handle("POST", "/cart/coupon", {"guest_id": gid, "code": "SAVE10"})
        self.assertEqual(r["cart"]["subtotal_cents"], 4500)
        self.assertEqual(r["cart"]["discount_cents"], 450)
        self.assertEqual(r["cart"]["total_cents"], 4050)

    def test_coupon_idempotent_and_errors(self):
        s = CartService("v2")
        _, g = s.handle("POST", "/guest")
        gid = g["guest_id"]
        s.handle("POST", "/cart/items", {"guest_id": gid, "sku": "widget", "qty": 1})
        _, a = s.handle("POST", "/cart/coupon", {"guest_id": gid, "code": "SAVE10"})
        _, b = s.handle("POST", "/cart/coupon", {"guest_id": gid, "code": "SAVE10"})
        self.assertEqual(a, b)  # bug is in rate, not stacking
        self.assertEqual(s.handle("POST", "/cart/coupon",
                                  {"guest_id": gid, "code": "NOPE"})[0], 400)
        self.assertEqual(s.handle("GET", "/cart?guest_id=guest-9999")[0], 404)
        self.assertEqual(s.handle("POST", "/checkout", {"guest_id": "guest-9999"})[0], 404)


class TestForkDiff(unittest.TestCase):
    def test_v1_v1_zero_diff(self):
        diff = compare_runs(run_local("v1", TRACE), run_local("v1", TRACE))
        self.assertTrue(diff["identical"])
        self.assertEqual(diff["diff_count"], 0)
        self.assertIsNone(diff["first_divergence_step"])

    def test_v1_v2_seeded_diff_isolated(self):
        diff = compare_runs(run_local("v1", TRACE), run_local("v2", TRACE))
        self.assertFalse(diff["identical"])
        self.assertTrue(diff["seeded_diff_isolated"])  # isolation marker
        self.assertEqual(diff["first_divergence_name"], "apply_save10")
        for d in diff["diffs"]:
            self.assertTrue(d["path"].endswith(("discount_cents", "total_cents")), d)
        totals = {(d["step_name"], d["a"], d["b"]) for d in diff["diffs"]
                  if d["path"].endswith("total_cents")}
        self.assertIn(("checkout", 4050, 3600), totals)

    def test_deterministic_repeat(self):
        a = json.dumps(run_local("v2", TRACE), sort_keys=True)
        b = json.dumps(run_local("v2", TRACE), sort_keys=True)
        self.assertEqual(a, b)

    def test_canonicalize_strips_volatile_and_sorts(self):
        self.assertEqual(canonicalize({"b": 1, "timestamp": 9, "a": {"request_id": "x", "c": 2}}),
                         {"a": {"c": 2}, "b": 1})


class TestControllerGates(unittest.TestCase):
    def test_kernel_gate(self):
        self.assertTrue(kernel_ok("6.17.0"))
        self.assertTrue(kernel_ok("7.0.0-58-generic"))
        self.assertFalse(kernel_ok("6.16.9"))
        self.assertFalse(kernel_ok("garbage"))

    def test_host_check_no_kvm_fails(self):
        result = host_check(release="6.17.0", kvm_path="/nonexistent/kvm")
        self.assertFalse(result["host_gate_pass"])
        self.assertFalse(result["dev_kvm_present"])

    def test_dry_run_no_fake_point_id(self):
        plan = DryRunAdapter(VirtaxConfig.from_env({})).plan("guest_cart_save10")
        self.assertEqual(plan["proof"], "NOT VIRTAX PROOF")
        self.assertIn("VIRTAX_POINT_ID", plan["missing_env"])
        self.assertIn("unset", plan["point_id"])

    def test_http_adapter_refuses_without_env(self):
        with self.assertRaises(RuntimeError):
            HttpVirtaxAdapter(VirtaxConfig.from_env({}), env={})

    def test_http_adapter_refuses_unverified_endpoints(self):
        cfg = VirtaxConfig(api_url="http://host:1", point_id="from-virtax")
        with self.assertRaises(RuntimeError):
            HttpVirtaxAdapter(cfg, env={})


if __name__ == "__main__":
    unittest.main()

class VersionSwitchTest(unittest.TestCase):
    def test_warm_and_version_switch_preserve_state(self):
        from forkdiff.cart import CartService
        s = CartService("v1")
        self.assertEqual(s.handle("POST", "/__warm", {"marker": "m1"})[1]["warmed"], True)
        s.handle("POST", "/guest", {})
        s.handle("POST", "/cart/items", {"guest_id": "guest-0001", "sku": "widget", "qty": 2})
        s.handle("POST", "/cart/items", {"guest_id": "guest-0001", "sku": "gadget", "qty": 1})
        s.handle("POST", "/cart/coupon", {"guest_id": "guest-0001", "code": "SAVE10"})
        self.assertEqual(s.handle("GET", "/cart?guest_id=guest-0001")[1]["cart"]["total_cents"], 4050)
        status, body = s.handle("POST", "/__version", {"version": "v2"})
        self.assertEqual((status, body["warmed"]), (200, True))
        self.assertEqual(s.handle("GET", "/cart?guest_id=guest-0001")[1]["cart"]["total_cents"], 3600)
        self.assertEqual(s.handle("POST", "/__version", {"version": "v9"})[0], 400)
