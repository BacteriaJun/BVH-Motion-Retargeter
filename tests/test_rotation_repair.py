"""Manual-error reconstruction and intentional motion counterexamples."""

import importlib.util
import json
import math
import sys
import types
import unittest
from pathlib import Path

CORE = Path(__file__).parents[1] / "bvh_to_mixamo/core"
PACKAGE = "rotation_repair_unit_core"
package = types.ModuleType(PACKAGE)
package.__path__ = [str(CORE)]
sys.modules[PACKAGE] = package
spec = importlib.util.spec_from_file_location(PACKAGE + ".rotation_repair", CORE / "rotation_repair.py")
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)


def qz(degrees):
    a = math.radians(degrees) / 2
    return (math.cos(a), 0.0, 0.0, math.sin(a))


def qaxis(axis, degrees):
    n = math.hypot(*axis)
    a = math.radians(degrees) / 2
    return (math.cos(a), *(math.sin(a) * v / n for v in axis))


class RotationRepairTests(unittest.TestCase):
    def test_confirmed_full_turn_error_reconstructed_and_exterior_exact(self):
        # Independently known stationary reference, with a full false turn.
        values = [qz(0)] * 12 + [qz(i * 12) for i in range(1, 30)] + [qz(360)] * 12
        before = list(values)
        out, report = m.repair_rotation_interval(values, 30, 12, 40, True)
        self.assertEqual(values, before)
        self.assertEqual(out[:12], values[:12])
        self.assertEqual(out[41:], values[41:])
        self.assertLess(max(m.distance_degrees(q, qz(0)) for q in out), 1e-9)
        self.assertEqual(report["changed_samples"], 29)
        self.assertAlmostEqual(report["bracket_path_degrees_before"], 360)
        self.assertLess(report["bracket_path_degrees_after"], 1e-8)
        self.assertTrue(report["endpoint_sign_rephase_needed"])
        json.dumps(report, allow_nan=False)

    def test_legitimate_arm_circle_is_diagnostic_only_and_confirmation_required(self):
        values = [qz(i * 8) for i in range(91)]
        before = list(values)
        report = m.analyze_rotation_track(values, 30)
        self.assertEqual(values, before)
        self.assertGreater(report["maximum_window_excess_degrees"], 270)
        self.assertTrue(report["candidates"])
        self.assertFalse(report["rotation_samples_changed"])
        self.assertFalse(report["capture_error_identified"])
        self.assertTrue(all(r["requires_manual_confirmation"] for r in report["candidates"]))
        with self.assertRaisesRegex(ValueError, "Confirm"):
            m.repair_rotation_interval(values, 30, 20, 45)

    def test_quaternion_sign_and_euler_full_turn_aliases_are_not_motion(self):
        values = [tuple((-1 if i % 2 else 1) * v for v in qz(25)) for i in range(61)]
        report = m.analyze_rotation_track(values, 30)
        self.assertLess(report["path_degrees"], 1e-10)
        self.assertFalse(report["candidates"])
        self.assertFalse(report["fast_step_sample_ids"])
        euler_aliases = [qz(25 + (360 if i % 2 else 0)) for i in range(61)]
        alias = m.analyze_rotation_track(euler_aliases, 30)
        self.assertLess(alias["path_degrees"], 1e-10)
        self.assertFalse(alias["candidates"])

    def test_known_arbitrary_axis_arc_recovered_independently(self):
        axis = (1.0, -2.0, 3.0)
        truth = [qaxis(axis, 2.0 * i) for i in range(41)]
        bad = list(truth)
        for i in range(14, 25):
            bad[i] = qaxis((2.0, 1.0, -1.0), 100 + i)
        out, report = m.repair_rotation_interval(bad, 30, 14, 24, True)
        self.assertLess(max(m.distance_degrees(q, expected) for q, expected in zip(out, truth)), 1e-10)
        self.assertEqual(out[:14], bad[:14])
        self.assertEqual(out[25:], bad[25:])
        self.assertLessEqual(report["bracket_path_degrees_after"], 24.0 + 1e-10)

    def test_half_turn_endpoints_reject_ambiguous_shortest_axis(self):
        values = [qz(0), qz(45), qz(90), qz(180)]
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            m.repair_rotation_interval(values, 30, 1, 2, True)
        near = [qz(0), qz(20), qz(179.95)]
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            m.repair_rotation_interval(near, 30, 1, 1, True)

    def test_cap_rejects_whole_proposal_and_source_is_unchanged(self):
        values = [qz(0), qz(120), qz(0)]
        before = list(values)
        with self.assertRaisesRegex(ValueError, "angular budget"):
            m.repair_rotation_interval(values, 30, 1, 1, True, max_correction_degrees=90)
        self.assertEqual(values, before)

    def test_boundary_or_duration_or_contract_errors(self):
        values = [qz(0)] * 100
        for a, z, confirmed in [(0, 1, True), (98, 99, True), (3, 2, True), (1, 91, True),
                                (True, 4, True), (2.0, 4, True), (2, 4, "yes")]:
            with self.assertRaises(ValueError):
                m.repair_rotation_interval(values, 30, a, z, confirmed)
        for fps in [0, -1, math.nan, math.inf, True]:
            with self.assertRaises(ValueError):
                m.repair_rotation_interval(values, fps, 2, 4, True)
        for kwargs in [{"max_duration_seconds": 4}, {"max_duration_seconds": 0},
                       {"max_correction_degrees": 181}, {"max_correction_degrees": math.nan}]:
            with self.assertRaises(ValueError):
                m.repair_rotation_interval(values, 30, 2, 4, True, **kwargs)
        for bad in [[(0, 0, 0, 0)] * 3, [(1, 0, math.nan, 0)] * 3, [(1, 0, 0)] * 3, []]:
            with self.assertRaises(ValueError):
                m.analyze_rotation_track(bad, 30)

    def test_speed_and_half_turn_diagnostics_are_reported_without_edit(self):
        values = [qz(0), qz(179.95), qz(0)]
        report = m.analyze_rotation_track(values, 30)
        self.assertEqual(report["fast_step_sample_ids"], [1, 2])
        self.assertEqual(report["near_half_turn_step_sample_ids"], [1, 2])
        self.assertFalse(report["rotation_samples_changed"])
        json.dumps(report, allow_nan=False)

    def test_noop_keeps_raw_input_signs_and_nonunit_values(self):
        values = [[2.0 * v for v in qz(0)] for _ in range(7)]
        values[3] = [-v for v in values[3]]
        out, report = m.repair_rotation_interval(values, 30, 2, 4, True)
        self.assertEqual(out, values)
        self.assertEqual(report["status"], "SOURCE_MATCHES")
        self.assertEqual(report["changed_samples"], 0)

    def test_diagnostic_candidate_storage_is_bounded(self):
        values = [qz(i * 30) for i in range(2000)]
        report = m.analyze_rotation_track(values, 30)
        self.assertEqual(len(report["candidates"]), m.MAX_CANDIDATES)
        self.assertEqual(len(report["fast_step_sample_ids"]), 256)
        self.assertEqual(report["fast_step_count"], 1999)


if __name__ == "__main__":
    unittest.main()
