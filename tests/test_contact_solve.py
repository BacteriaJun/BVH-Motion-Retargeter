"""Whole-sequence temporal, local-degradation and source-copy counterexamples."""

import importlib.util
import json
import math
import sys
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location(
    "product_contact_solve", Path(__file__).parents[1]/"bvh_to_mixamo/core/contact_solve.py")
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)


def identity(frames, joints):
    q = np.zeros((frames, joints, 4))
    q[..., 0] = 1
    return q


def quat_z(angle):
    a = np.asarray(angle)
    return np.stack([np.cos(a/2), a*0, a*0, np.sin(a/2)], axis=-1)


class TemporalContactSolveTests(unittest.TestCase):
    def fixture(self, frames=61):
        sk = m.Skeleton([-1, 0, 0], [[0, 0, 0], [-.4, 0, -1], [.4, 0, -1]],
                        ["root", "left", "right"])
        root = np.tile([.015, 0, .005], (frames, 1))
        q = identity(frames, 3)
        contacts = [m.Contact("left", 0, frames-1, [-.4, 0, -1]),
                    m.Contact("right", 0, frames-1, [.4, 0, -1])]
        return sk, root, q, contacts

    def test_independently_known_nonidentity_arbitrary_order_fk_and_offsets(self):
        offsets = np.array([[1., 0, 0], [0, 2., 0], [.2, .3, .4]])
        sk = m.Skeleton([2, 0, -1], offsets)
        q = identity(2, 3)
        q[:, 2] = quat_z(np.full(2, math.pi/2))
        q[:, 0] = quat_z(np.full(2, -math.pi/2))
        root = np.tile([2., 3., 4.], (2, 1))
        pos, world = m.forward_kinematics(sk, root, q)
        expected = [[2.2, 4.3, 4.4], [2.2, 6.3, 4.4], [2.2, 3.3, 4.4]]
        np.testing.assert_allclose(pos[0], expected, atol=1e-12)
        np.testing.assert_allclose(world[:, 0], identity(2, 1)[:, 0], atol=1e-12)
        dynamic = np.broadcast_to(offsets, (2, 3, 3)).copy()
        dynamic[1, 0, 0] = .7
        moved, _ = m.forward_kinematics(m.Skeleton([2, 0, -1], dynamic), root, q)
        np.testing.assert_allclose(moved[1, :2]-pos[1, :2], [[0, -.3, 0]]*2, atol=1e-12)

    def test_no_evidence_zero_confidence_and_unconfirmed_are_exact_source(self):
        sk, root, q, contacts = self.fixture()
        for events in [[], [replace(contacts[0], confidence=0)], [replace(contacts[0], confirmed=False)],
                       [replace(contacts[0], enabled=False)], [replace(contacts[0], confirmed=False, target=None)]]:
            r, v, report = m.solve_contacts(sk, root, q, events)
            self.assertEqual(r.tobytes(), root.tobytes())
            self.assertEqual(v.tobytes(), q.tobytes())
            self.assertEqual(report["changed_frames"], 0)
            self.assertTrue(report["source_exact_fallback"])
            self.assertIsNone(report["contact_tolerance_satisfied"])
            self.assertFalse(report["actual_repair_accepted"])
            json.dumps(report, allow_nan=False)

    def test_two_contacts_share_one_temporal_root_solution_with_source_endpoints(self):
        sk, root, q, contacts = self.fixture()
        opt = m.SolverOptions(scale=1., contact_weight=1000., contact_tolerance=.001)
        r, v, report = m.solve_contacts(sk, root, q, contacts, opt, joint_indices=[])
        self.assertGreater(report["changed_frames"], 30)
        self.assertLess(np.linalg.norm(r[12:-12], axis=1).mean(), np.linalg.norm(root[12:-12], axis=1).mean()*.2)
        np.testing.assert_array_equal(r[[0, -1]], root[[0, -1]])
        np.testing.assert_array_equal(v, q)
        self.assertTrue(report["endpoint_source_exact"])
        self.assertFalse(report["contact_tolerance_satisfied"])
        self.assertEqual(report["status"], "PARTIAL")
        self.assertTrue(report["per_sample_tolerance_guard_passed"])
        self.assertLessEqual(report["max_root_shift"], .025+1e-12)
        self.assertFalse(report["global_dense_normal_matrix_allocated"])

    def test_future_observation_influences_earlier_correction_not_greedy(self):
        frames = 41
        sk = m.Skeleton([-1], [[0, 0, 0]])
        q = identity(frames, 1)
        root = np.zeros((frames, 3))
        root[25, 0] = .012
        contact = m.Contact(0, 0, frames-1, [0, 0, 0])
        opt = m.SolverOptions(scale=1., contact_tolerance=.02, velocity_weight=2., acceleration_weight=2.)
        r, _, report = m.solve_contacts(sk, root, q, [contact], opt, joint_indices=[])
        self.assertGreater(abs(r[24, 0]), 1e-5)
        self.assertLess(abs(r[25, 0]), .012)
        self.assertGreater(report["strictly_increased_contact_samples"], 0)
        self.assertTrue(report["per_sample_tolerance_guard_passed"])

    def test_conflicting_exact_marker_rejects_locally_worse_global_objective(self):
        frames = 41
        sk = m.Skeleton([-1], [[0, 0, 0]])
        root, q = np.zeros((frames, 3)), identity(frames, 1)
        events = [m.Contact(0, 0, frames-1, [0, 0, 0]), m.Contact(0, 0, frames-1, [.1, 0, 0], weight=10)]
        r, v, report = m.solve_contacts(sk, root, q, events,
            m.SolverOptions(scale=1., contact_tolerance=0.), joint_indices=[])
        np.testing.assert_array_equal(r, root)
        np.testing.assert_array_equal(v, q)
        self.assertTrue(report["source_exact_fallback"])
        self.assertFalse(report["contact_tolerance_satisfied"])
        self.assertTrue(any(t["failed_contact_samples"] > 0 for t in report["trials"]))
        self.assertTrue(any(t["improves_source_objective"] for t in report["trials"]))

    def test_protected_and_uncontacted_frames_and_uninvolved_rotations_remain_exact(self):
        sk, root, q, _ = self.fixture()
        events = [m.Contact(1, 5, 55, [-.4, 0, -1])]
        protected = np.zeros(len(root), bool)
        protected[29:32] = True
        original_root, original_q = root.copy(), q.copy()
        r, v, report = m.solve_contacts(sk, root, q, events, m.SolverOptions(scale=1.),
            protected=protected, joint_indices=[0, 1])
        fixed = protected.copy()
        fixed[:6], fixed[55:] = True, True
        np.testing.assert_array_equal(r[fixed], root[fixed])
        np.testing.assert_array_equal(v[fixed], q[fixed])
        np.testing.assert_array_equal(v[:, 2], q[:, 2])
        np.testing.assert_array_equal(root, original_root)
        np.testing.assert_array_equal(q, original_q)
        self.assertTrue(report["protected_exact"])
        self.assertTrue(report["unknown_no_contact_exact"])

    def test_plane_preserves_tangential_sliding_and_point_preserves_pivot(self):
        frames = 31
        sk = m.Skeleton([-1], [[0, 0, 0]])
        root = np.c_[np.linspace(0, .5, frames), np.sin(np.arange(frames))*.1, np.zeros(frames)]
        q = identity(frames, 1)
        r, v, report = m.solve_contacts(sk, root, q,
            [m.Contact(0, 0, frames-1, [0, 0, 0], mode="PLANE", normal=[0, 0, 1])])
        np.testing.assert_array_equal(r, root)
        np.testing.assert_array_equal(v, q)
        self.assertTrue(report["source_exact_fallback"])
        angles = np.linspace(.1, 1.1, frames)
        q[:, 0] = quat_z(angles)
        root = np.c_[1-.2*np.cos(angles), -.2*np.sin(angles), np.zeros(frames)]
        r, v, report = m.solve_contacts(sk, root, q,
            [m.Contact(0, 0, frames-1, [1, 0, 0], local_point=[.2, 0, 0])])
        np.testing.assert_array_equal(r, root)
        np.testing.assert_array_equal(v, q)
        self.assertTrue(report["contact_tolerance_satisfied"])

    def test_root_frozen_owner_point_can_rotate_and_total_angle_cap_holds(self):
        frames = 51
        sk = m.Skeleton([-1], [[0, 0, 0]])
        root, q = np.zeros((frames, 3)), identity(frames, 1)
        target = [math.cos(.025), math.sin(.025), 0]
        r, v, report = m.solve_contacts(sk, root, q,
            [m.Contact(0, 0, frames-1, target, local_point=[1., 0, 0])],
            m.SolverOptions(scale=1., contact_weight=1000.), root_translation_enabled=False)
        np.testing.assert_array_equal(r, root)
        self.assertGreater(report["max_joint_change_degrees"], .5)
        self.assertLessEqual(report["max_joint_change_degrees"], 3.+1e-10)
        self.assertFalse(np.array_equal(v[25], q[25]))

    def test_dynamic_source_control_offsets_and_virtual_root_rotation_are_unchanged(self):
        sk, root, q, events = self.fixture()
        offsets = np.broadcast_to(sk.offsets, (len(root), 3, 3)).copy()
        offsets[:, 2, 0] += np.linspace(0, .2, len(root))
        before = offsets.copy()
        sk = m.Skeleton(sk.parents, offsets, sk.names)
        r, v, report = m.solve_contacts(sk, root, q, [events[0]],
            m.SolverOptions(scale=1.), joint_indices=[1])
        np.testing.assert_array_equal(v[:, 0], q[:, 0])
        np.testing.assert_array_equal(v[:, 2], q[:, 2])
        np.testing.assert_array_equal(offsets, before)
        self.assertFalse(report["source_geometry_offsets_modified"])
        self.assertTrue(np.isfinite(r).all())

    def test_analytic_cost_gradient_including_owner_point_plane_and_temporal_terms(self):
        sk, root, q, _ = self.fixture(25)
        q[:, 0] = quat_z(np.linspace(.1, .3, len(root)))
        offsets = np.broadcast_to(sk.offsets, (len(root), 3, 3)).copy()
        offsets[:, 2, 1] = .01*np.sin(np.arange(len(root)))
        events = [m.Contact(1, 0, 24, [-.3, .02, -.9], local_point=[.15, .03, -.02]),
                  m.Contact(2, 0, 24, [.3, .02, -.9], mode="PLANE", normal=[.2, .1, 1.])]
        p = m._Problem(m.Skeleton(sk.parents, offsets), root, q, events,
                       m.SolverOptions(scale=1.), [0, 1, 2], None, True)
        rng = np.random.default_rng(500001)
        x = p.project(rng.normal(0, .002, (p.T, p.D)))
        direction = rng.normal(size=x.shape)*p.free
        direction /= np.linalg.norm(direction)
        _, _, blocks, gradient, _ = p.measure(x, True)
        h = 1e-6
        numeric = (p.measure(x+h*direction)[0]-p.measure(x-h*direction)[0])/(2*h)
        self.assertAlmostEqual(numeric, 2*float(np.sum(gradient*direction)), delta=3e-7)
        other = rng.normal(size=x.shape)*p.free
        a = float(np.sum(direction*p.normal(other, blocks)))
        b = float(np.sum(other*p.normal(direction, blocks)))
        self.assertAlmostEqual(a, b, delta=1e-9)
        self.assertGreater(float(np.sum(direction*p.normal(direction, blocks))), 0)

    def test_source_unit_scale_invariance_and_quaternion_sign_invariance(self):
        sk, root, q, events = self.fixture(41)
        opt = m.SolverOptions(scale=1.)
        r, v, report = m.solve_contacts(sk, root, q, events, opt, joint_indices=[])
        scaled = m.Skeleton(sk.parents, np.array(sk.offsets)*100, sk.names)
        events2 = [replace(c, target=np.array(c.target)*100) for c in events]
        r2, v2, _ = m.solve_contacts(scaled, root*100, -q, events2, replace(opt, scale=100), joint_indices=[])
        np.testing.assert_allclose(r2/100, r, atol=1e-10)
        np.testing.assert_array_equal(v2, -v)
        self.assertTrue(report["per_sample_tolerance_guard_passed"])

    def test_short_intervals_and_timeout_keep_all_source_frames(self):
        sk, root, q, _ = self.fixture()
        for events, opt in [([m.Contact(1, 4, 5, [-.4, 0, -1])], m.SolverOptions()),
                            ([m.Contact(1, 0, 60, [-.4, 0, -1])], m.SolverOptions(maximum_seconds=1e-12))]:
            r, v, report = m.solve_contacts(sk, root, q, events, opt)
            np.testing.assert_array_equal(r, root)
            np.testing.assert_array_equal(v, q)
            self.assertEqual(report["frames"], len(root))
            self.assertTrue(report["source_exact_fallback"])
            json.dumps(report, allow_nan=False)

    def test_zero_second_transition_disables_inner_fade_but_preserves_boundaries(self):
        sk, root, q, events = self.fixture(41)
        protected = np.zeros(len(root), bool)
        protected[20] = True
        opt = m.SolverOptions(scale=1., transition_seconds=0.)
        p = m._Problem(sk, root, q, events, opt, [], protected, True)
        np.testing.assert_array_equal(p.fade[[0, 20, 40]], 0.)
        np.testing.assert_array_equal(p.fade[np.r_[1:20, 21:40]], 1.)
        r, v, report = m.solve_contacts(sk, root, q, events, opt, joint_indices=[], protected=protected)
        np.testing.assert_array_equal(r[[0, 20, 40]], root[[0, 20, 40]])
        np.testing.assert_array_equal(v, q)
        self.assertFalse(report["correction_fade_enabled"])
        self.assertGreater(report["pcg_iterations"], 0)
        self.assertTrue(report["per_sample_tolerance_guard_passed"])

    def test_invalid_shapes_caps_masks_and_geometry_fail_before_mutation(self):
        sk, root, q, events = self.fixture()
        for kwargs in [dict(protected=np.ones(len(root))), dict(joint_indices=[True]),
                       dict(root_translation_enabled="false"), dict(options=m.SolverOptions(iterations=True)),
                       dict(options=m.SolverOptions(max_joint_degrees=181)),
                       dict(options=m.SolverOptions(fps=1e200)),
                       dict(options=m.SolverOptions(transition_seconds=-.1))]:
            with self.assertRaises((ValueError, OverflowError)):
                m.solve_contacts(sk, root, q, events, **kwargs)
        with self.assertRaises(ValueError):
            m.solve_contacts(sk, root, q*0, events)
        with self.assertRaises(ValueError):
            m.solve_contacts(sk, root, q, [replace(events[0], confidence=True)])
        with self.assertRaises(ValueError):
            m.forward_kinematics(m.Skeleton([1, 0, -1], [[0, 0, 0]]*3), root, q)


if __name__ == "__main__":
    unittest.main()
