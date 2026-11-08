# 5.0 temporal contact editor

The editor refines a copied motion using explicitly confirmed contacts. It
retains every original frame and uses NumPy plus the Python standard library;
it does not load research environments, AI weights, SciPy or MuJoCo.

```python
Skeleton(parents, offsets, names=None)
Contact(joint, start, end, target, local_point=(0, 0, 0), mode="POINT",
        normal=(0, 0, 1), weight=1, confidence=1, enabled=True, confirmed=True)
solve_contacts(skeleton, root_xyz, local_quats, contacts, options=None,
               joint_indices=None, protected=None,
               root_translation_enabled=True)
# -> root_copy, quaternion_copy, JSON-compatible report
forward_kinematics(skeleton, root_xyz, local_quats)
# -> joint_heads[T,J,3], world_quaternions[T,J,4]
```

Indices are zero-based and intervals include both endpoints. `joint` may name a
bone. Quaternions use **wxyz**; root rotation is in world coordinates and child
rotation is relative to its parent. There must be one root; a fixed virtual
world root supports multiple original armature roots. The root translation is
**before root OFFSET**. For an absolute world-root position, use a zero root
OFFSET. Offsets may have shape `(J,3)` or `(T,J,3)`. Per-frame offsets are the
unchanged original parent-local head offsets, including existing VMD control
translations; the solver does not optimize offsets or bone length. A caller
using a virtual root should exclude its rotation through `joint_indices`.

Targets and owner-local material-point offsets share the skeleton's length
unit. A POINT fixes only its selected point and allows pivoting about it. A
PLANE penalizes only normal distance and allows tangential sliding. Neither
identifies an entire foot surface or contact force. The target is explicit;
the core never infers a floor, anchor, anatomical correspondence or contact
from a low or stationary bone. `confirmed=False`, `enabled=False`, zero weight
and zero confidence do not activate a constraint. A plain contact declaration
without these flags is an explicit confirmed caller instruction; user-interface
suggestions must be passed with `confirmed=False` until confirmed.

The whole sequence shares one source-relative correction problem. Root
translation and selected contact ancestors use analytic SO(3) material-point
Jacobians. Gauss–Newton steps use a matrix-free normal operator with PCG and a
diagonal preconditioner. The normal operator includes spatial coupling from
simultaneous contacts and temporal first/second differences of corrections.
It does not allocate a global dense `(frames*DOF)^2` matrix or solve greedily
against the preceding corrected frame. A future contact can affect an earlier
correction through the temporal system.

Defaults are six outer iterations, 64 PCG iterations per step, a root shift
cap of `0.025*scale` and a total source-relative local rotation cap of 3 degrees.
`scale` is an explicit characteristic input length; the fallback is the first
frame's skeleton span, with a unit fallback only for degenerate one-point
geometry. No SI body size or mass is assumed. `contact_tolerance` defaults to
`0.001*scale` and is always in input length units. Time penalties use the
actual FPS and a 0.15-second transition duration.

Contact endpoints, protected samples and samples without active contacts retain
the exact source. Each source-fixed boundary has a quintic fade envelope on
correction magnitude inside the editable interval. All enabled contact
endpoints are source-fixed, including boundaries that occur while another
contact is active. Very short intervals can therefore have no editable sample.
The source motion is not low-pass filtered. First/second correction differences
are regularized; this is not a proof that an interpolated animation or the
original motion is continuously C2.

An explicit zero-second transition disables the inner quintic fade. Contact
endpoints, unknown samples and protected samples still retain the source. The
temporal first/second-difference penalties remain active using a 0.15-second
normalization scale; zero fade does not switch to a greedy per-frame solver.

Each candidate is evaluated by the original nonlinear FK. Before returning a
nonzero edit, a fixed beta sequence tests **every contact at every original
frame** using

`after <= max(source_before, user_contact_tolerance) + numerical_floor`.

The floor is `max(1e-12, 1e-10*scale)` in input length units. This is a task
tolerance guard, not a claim that every error decreased: a point already within
tolerance may move within it. Strictly increased sample counts, largest strict
increase and its contact/frame are reported separately. Failure of all tested
nonzero betas returns the exact original source. This finite path is not a
global feasibility search.

`contact_tolerance_satisfied` uses the **full inclusive interval**, so a frozen
endpoint with an original residual remains a real residual. Per-contact
`core_max_error` and `core_tolerance_satisfied` cover only samples beyond the
fade zone; an empty core has `None`, not success. `PARTIAL` means a bounded
guarded edit with remaining interval errors. `SOURCE_FALLBACK`, `NO_CONTACTS`
and `SOURCE_MATCHES` are distinct from a new correction. Nonzero edits are
candidates for animation review; no true clean-pose or physical result is
inferred from source-relative angles or objective reduction.

The core limits source size to 100,000 frames and one million joint samples,
and limits stored contact-Jacobian blocks to eight million float values. Time
budgets are checked between whole-sequence evaluations and PCG iterations;
final complete-sequence checks add time. Every returned array still contains
all original samples, including unmodified and protected samples.

The Blender adapter must validate native source FK, preserve object transforms
and non-root location/scale channels, create a separate Action and validate the
written Action again. Unsupported constraints, nonuniform scale or shear need
an explicit bake/conversion outside this core. It reports no estimated contact
forces, torque limits, balance, collision or human-dynamics certification.
