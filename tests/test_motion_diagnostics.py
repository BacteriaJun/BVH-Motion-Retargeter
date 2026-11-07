"""Analytic, sampling-rate and representation checks without Blender."""

import importlib.util
import math
import unittest
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "bvh_to_mixamo/core/motion_diagnostics.py"
SPEC = importlib.util.spec_from_file_location("standalone_motion_review", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def samples(fps, frames, *, scale=1.0, angle=lambda t: t, translation=lambda t: t, sign=False):
    for frame in range(frames):
        t = frame / fps
        a = angle(t) / 2
        q = (math.cos(a), 0.0, 0.0, math.sin(a))
        if sign and frame % 2:
            q = tuple(-v for v in q)
        root = (scale * translation(t), 0.0, 0.0)
        yield {"root": root, "local_rotations": {"arbitrary_joint": q}, "world_positions": {"arbitrary_joint": root}}


class MotionDiagnosticsTests(unittest.TestCase):
    def test_exact_half_turn_sign_is_invariant_and_direction_is_unassessed(self):
        outputs = []
        for last in ((-1.0, 0.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0)):
            rows = list(samples(1, 3, translation=lambda _: 0.0))
            for row, q in zip(rows, ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), last)):
                row["local_rotations"]["arbitrary_joint"] = q
            outputs.append(MODULE.inspect_samples(rows, fps=1.0, length_scale=1.0))
        self.assertEqual(outputs[0], outputs[1])
        metric = outputs[0]["bones"]["arbitrary_joint"]
        self.assertEqual(metric["angular_speed_degrees_per_s"]["samples"], 2)
        self.assertAlmostEqual(metric["angular_speed_degrees_per_s"]["maximum"], 180.0)
        self.assertEqual(metric["angular_increment_change_degrees_per_s2"]["samples"], 0)
        self.assertEqual(outputs[0]["rotation_sampling_ambiguity"]["arbitrary_joint"]["half_turn_steps"], 2)
        self.assertEqual(
            outputs[0]["rotation_sampling_ambiguity"]["arbitrary_joint"]["increment_change_unassessed_samples"], 1
        )

    def test_analytic_rates_across_fps_and_input_units(self):
        for fps in (30.0, 60.0, 120.0):
            for scale in (0.01, 1.0, 100.0):
                r = MODULE.inspect_samples(
                    samples(fps, int(fps) + 1, scale=scale), fps=fps, length_scale=scale, frame_start=-17
                )
                self.assertAlmostEqual(r["root_speed_L_per_s"]["maximum"], 1.0, places=11)
                self.assertAlmostEqual(
                    r["bones"]["arbitrary_joint"]["angular_speed_degrees_per_s"]["rms"], math.degrees(1.0), places=10
                )
                self.assertLess(r["root_acceleration_L_per_s2"]["maximum"], 1e-10)
                self.assertEqual(r["frame_range"], [-17, -17 + int(fps)])

    def test_quaternion_sign_changes_do_not_create_rotation(self):
        r = MODULE.inspect_samples(
            samples(60, 100, angle=lambda _: 0.0, translation=lambda _: 0.0, sign=True), fps=60.0, length_scale=1.0
        )
        self.assertEqual(r["bones"]["arbitrary_joint"]["angular_speed_degrees_per_s"]["maximum"], 0.0)

    def test_twist_change_is_seen_even_with_identical_head_positions(self):
        r = MODULE.inspect_samples(
            samples(30, 31, angle=lambda _: 0.0),
            fps=30.0,
            length_scale=1.0,
            comparison_samples=samples(30, 31, angle=lambda _: math.radians(7.0)),
        )
        c = r["comparison"]
        self.assertAlmostEqual(c["local_rotation_change_degrees"]["maximum"], 7.0, places=11)
        self.assertEqual(c["world_bone_head_change_L"]["maximum"], 0.0)
        self.assertEqual(c["local_rotation_change_degrees"]["samples"], 31)

    def test_identical_fast_motion_remains_zero_difference(self):
        def fast(t):
            return 0.1 * math.sin(2 * math.pi * 17 * t)

        r = MODULE.inspect_samples(
            samples(120, 241, angle=fast),
            fps=120.0,
            length_scale=1.0,
            comparison_samples=samples(120, 241, angle=fast, sign=True),
        )
        self.assertEqual(r["comparison"]["local_rotation_change_degrees"]["maximum"], 0.0)
        self.assertGreater(r["bones"]["arbitrary_joint"]["angular_speed_degrees_per_s"]["maximum"], 500.0)
        self.assertNotIn("capture_error", r)

    def test_angular_direction_changes_and_quadratic_translation(self):
        r = MODULE.inspect_samples(
            samples(30, 31, angle=lambda t: 0.1 * math.cos(math.pi * t * 30), translation=lambda t: 2 * t * t),
            fps=30.0,
            length_scale=1.0,
        )
        self.assertAlmostEqual(r["root_acceleration_L_per_s2"]["rms"], 4.0, places=10)
        self.assertGreater(r["bones"]["arbitrary_joint"]["angular_increment_change_degrees_per_s2"]["maximum"], 10000.0)

    def test_candidate_rates_are_separate_from_source_deviation(self):
        r = MODULE.inspect_samples(
            samples(30, 31, angle=lambda t: 2 * t),
            fps=30.0,
            length_scale=1.0,
            comparison_samples=samples(30, 31, angle=lambda t: t, translation=lambda t: 3 * t),
        )
        c = r["comparison"]
        self.assertAlmostEqual(c["candidate_root_speed_L_per_s"]["rms"], 3.0, places=11)
        self.assertAlmostEqual(
            c["candidate_bone_measurements"]["arbitrary_joint"]["angular_speed_degrees_per_s"]["maximum"],
            math.degrees(1.0),
            places=10,
        )

    def test_frame_count_and_bone_mismatches_are_not_truncated(self):
        with self.assertRaisesRegex(ValueError, "counts must match"):
            MODULE.inspect_samples(samples(30, 4), fps=30.0, length_scale=1.0, comparison_samples=samples(30, 3))
        wrong = list(samples(30, 3))
        wrong[-1]["local_rotations"] = {"other": (1.0, 0.0, 0.0, 0.0)}
        wrong[-1]["world_positions"] = {"other": (0.0, 0.0, 0.0)}
        with self.assertRaisesRegex(ValueError, "names must match"):
            MODULE.inspect_samples(wrong, fps=30.0, length_scale=1.0)

    def test_empty_nonfinite_zero_rotation_and_invalid_time_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.inspect_samples([], fps=30.0, length_scale=1.0)
        for fps in (0.0, -30.0, float("nan"), True):
            with self.assertRaises(ValueError):
                MODULE.inspect_samples(samples(30, 2), fps=fps, length_scale=1.0)
        for q in [(0.0, 0.0, 0.0, 0.0), (1.0, 0.0, float("nan"), 0.0)]:
            bad = list(samples(30, 2))
            bad[0]["local_rotations"]["arbitrary_joint"] = q
            with self.assertRaises(ValueError):
                MODULE.inspect_samples(bad, fps=30.0, length_scale=1.0)


if __name__ == "__main__":
    unittest.main()
