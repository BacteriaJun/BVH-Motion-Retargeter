"""Bounded, source-preserving temporal contact editing using NumPy only.

This is sampled kinematics, not a force or human-dynamics certificate. Root
translation and selected ancestor rotations share one whole-sequence solve.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Skeleton:
    parents: object
    offsets: object
    names: object = None


@dataclass(frozen=True)
class Contact:
    joint: object
    start: int
    end: int
    target: object = None
    local_point: object = (0., 0., 0.)
    mode: str = "POINT"
    normal: object = (0., 0., 1.)
    weight: float = 1.
    confidence: float = 1.
    enabled: bool = True
    confirmed: bool = True


@dataclass(frozen=True)
class SolverOptions:
    fps: float = 30.
    scale: object = None
    max_root_shift: object = None
    max_joint_degrees: float = 3.
    iterations: int = 6
    contact_tolerance: object = None
    transition_seconds: float = .15
    contact_weight: float = 100.
    root_weight: float = 1.
    pose_weight: float = 1.
    velocity_weight: float = .2
    acceleration_weight: float = .05
    pcg_iterations: int = 64
    pcg_tolerance: float = 1e-5
    maximum_seconds: float = 30.


def _number(value, name, zero=False):
    if isinstance(value, (bool, np.bool_)) or not np.isscalar(value):
        raise ValueError(f"{name} must be a finite number")
    value = float(value)
    if not np.isfinite(value) or (value < 0 if zero else value <= 0):
        raise ValueError(f"{name} is outside its finite range")
    return value


def _vector(value, name):
    out = np.array(value, float, copy=True)
    if out.shape != (3,) or not np.isfinite(out).all():
        raise ValueError(f"{name} requires three finite coordinates")
    return out


def _qmul(a, b):
    return np.concatenate((a[..., :1]*b[..., :1]-np.sum(a[..., 1:]*b[..., 1:], axis=-1, keepdims=True),
        a[..., :1]*b[..., 1:]+b[..., :1]*a[..., 1:]+np.cross(a[..., 1:], b[..., 1:])), axis=-1)


def _qexp(v):
    angle = np.linalg.norm(v, axis=-1, keepdims=True)
    ratio = np.empty_like(angle)
    np.divide(np.sin(angle/2), angle, out=ratio, where=angle > 1e-8)
    ratio[angle <= 1e-8] = (.5-angle**2/48)[angle <= 1e-8]
    return np.concatenate((np.cos(angle/2), v*ratio), axis=-1)


def _rotation(q):
    q = q/np.linalg.norm(q, axis=-1, keepdims=True)
    w, x, y, z = np.moveaxis(q, -1, 0)
    return np.stack((1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w),
        2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w),
        2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)), axis=-1).reshape(q.shape[:-1]+(3, 3))


def _hat(v):
    result = np.zeros(v.shape[:-1]+(3, 3))
    result[..., 0, 1], result[..., 0, 2] = -v[..., 2], v[..., 1]
    result[..., 1, 0], result[..., 1, 2] = v[..., 2], -v[..., 0]
    result[..., 2, 0], result[..., 2, 1] = -v[..., 1], v[..., 0]
    return result


def _jr(v):
    angle = np.linalg.norm(v, axis=-1)
    k = _hat(v)
    small = angle < 1e-5
    a, b = np.empty_like(angle), np.empty_like(angle)
    np.divide(1-np.cos(angle), angle**2, out=a, where=~small)
    np.divide(angle-np.sin(angle), angle**3, out=b, where=~small)
    a[small], b[small] = .5-angle[small]**2/24, 1/6-angle[small]**2/120
    return np.eye(3)-a[..., None, None]*k+b[..., None, None]*(k@k)


def _inputs(skeleton, root_xyz, local_quats):
    raw = np.asarray(skeleton.parents)
    if raw.ndim != 1 or not len(raw) or raw.dtype.kind not in "iu":
        raise ValueError("parents require a single integer tree")
    parents = raw.astype(int, copy=True)
    roots = np.flatnonzero(parents == -1)
    if len(roots) != 1 or np.any(parents < -1) or np.any(parents >= len(parents)):
        raise ValueError("exactly one root is required; use a fixed virtual root for a forest")
    children = [[] for _ in parents]
    for j, parent in enumerate(parents):
        if parent >= 0:
            children[parent].append(j)
    order, pending = [], [int(roots[0])]
    for j in pending:
        order.append(j)
        pending.extend(children[j])
        if len(order) > len(parents):
            raise ValueError("cyclic parent graph")
    if len(order) != len(parents):
        raise ValueError("cyclic or disconnected parent graph")
    root = np.array(root_xyz, float, copy=True)
    q = np.array(local_quats, float, copy=True)
    if (root.ndim != 2 or root.shape[1:] != (3,) or len(root) < 1
            or q.shape != (len(root), len(parents), 4)
            or not np.isfinite(root).all() or not np.isfinite(q).all()):
        raise ValueError("finite original-frame root(T,3) and wxyz(T,J,4) required")
    if np.max(abs(np.linalg.norm(q, axis=-1)-1)) > 1e-3:
        raise ValueError("source quaternions must be normalized wxyz")
    offsets = np.array(skeleton.offsets, float, copy=True)
    if offsets.shape not in [(len(parents), 3), (len(root), len(parents), 3)] or not np.isfinite(offsets).all():
        raise ValueError("offsets must be finite (J,3) or read-only source (T,J,3)")
    names = list(skeleton.names) if skeleton.names is not None else [str(i) for i in range(len(parents))]
    if len(names) != len(parents) or len(set(names)) != len(names) or any(not isinstance(n, str) or not n for n in names):
        raise ValueError("one distinct nonempty joint name required")
    return parents, order, offsets, root, q, names


def _fk(order, parents, offsets, root, q):
    frames, joints = q.shape[:2]
    positions, world = np.empty((frames, joints, 3)), np.empty_like(q)
    r = order[0]
    positions[:, r] = root+(offsets[r] if offsets.ndim == 2 else offsets[:, r])
    world[:, r] = q[:, r]
    for j in order[1:]:
        parent = parents[j]
        offset = offsets[j] if offsets.ndim == 2 else offsets[:, j]
        positions[:, j] = positions[:, parent]+np.einsum("tij,tj->ti", _rotation(world[:, parent]),
            np.broadcast_to(offset, (frames, 3)))
        world[:, j] = _qmul(world[:, parent], q[:, j])
    return positions, world


def forward_kinematics(skeleton, root_xyz, local_quats):
    """All original joint heads and wxyz world rotations; root includes OFFSET.

    With absolute world-root input, set the root OFFSET to zero. Per-frame
    offsets are fixed source/control translations, never optimized geometry.
    """
    parents, order, offsets, root, q, _names = _inputs(skeleton, root_xyz, local_quats)
    return _fk(order, parents, offsets, root, q)


class _Problem:
    def __init__(self, skeleton, root_xyz, local_quats, contacts, opt, joint_indices, protected, root_enabled):
        self.parents, self.order, self.offsets, self.root, self.source, self.names = _inputs(
            skeleton, root_xyz, local_quats)
        self.T, self.J = self.source.shape[:2]
        if self.T > 100000 or self.T*self.J > 1000000:
            raise ValueError("contact editing exceeds one million original joint samples; select a shorter range")
        self.opt = opt
        self.fps = _number(opt.fps, "fps")
        self.transition = _number(opt.transition_seconds, "transition_seconds", True)
        self.penalty_time_scale = self.transition if self.transition > 0 else .15
        if type(root_enabled) is not bool:
            raise ValueError("root_translation_enabled must be boolean")
        self.protected = np.zeros(self.T, bool) if protected is None else np.asarray(protected)
        if self.protected.shape != (self.T,) or self.protected.dtype.kind != "b":
            raise ValueError("protected requires one explicit boolean per original frame")
        self.protected = self.protected.copy()
        initial, _ = _fk(self.order, self.parents, self.offsets, self.root, self.source)
        span = float(np.ptp(initial[0], axis=0).max())
        automatic_scale = span if span > 1e-12 else 1.
        self.scale = _number(automatic_scale if opt.scale is None else opt.scale, "scale")
        self.cap_root = _number(.025*self.scale if opt.max_root_shift is None else opt.max_root_shift,
                                "max_root_shift", True)
        self.cap_angle = np.deg2rad(_number(opt.max_joint_degrees, "max_joint_degrees", True))
        if self.cap_angle > np.pi:
            raise ValueError("rotation cap must not exceed180 degrees")
        self.tolerance = _number(self.scale*.001 if opt.contact_tolerance is None else opt.contact_tolerance,
                                 "contact_tolerance", True)
        self.floor = max(1e-12, self.scale*1e-10)
        self.contact_weight = _number(opt.contact_weight, "contact_weight")
        self.root_weight = _number(opt.root_weight, "root_weight")
        self.pose_weight = _number(opt.pose_weight, "pose_weight")
        try:
            self.v_weight = _number(opt.velocity_weight, "velocity_weight", True)*(self.fps*self.penalty_time_scale)**2
            self.a_weight = _number(opt.acceleration_weight, "acceleration_weight", True)*(self.fps*self.penalty_time_scale)**4
        except OverflowError as exc:
            raise ValueError("sampling/smoothness weights exceed finite range") from exc
        if not np.isfinite([self.v_weight, self.a_weight]).all():
            raise ValueError("sampling/smoothness weights exceed finite range")
        if type(opt.iterations) is not int or not 1 <= opt.iterations <= 30:
            raise ValueError("iterations must be an integer1..30")
        if type(opt.pcg_iterations) is not int or not 1 <= opt.pcg_iterations <= 128:
            raise ValueError("pcg_iterations must be an integer1..128")
        _number(opt.pcg_tolerance, "pcg_tolerance")
        _number(opt.maximum_seconds, "maximum_seconds")
        chains = []
        for j in range(self.J):
            chain = []
            while j >= 0:
                chain.append(j)
                j = int(self.parents[j])
            chains.append(set(chain))
        self.contacts, self.ignored = [], []
        endpoint = np.zeros(self.T, bool)
        active_frames = np.zeros(self.T, bool)
        for index, item in enumerate(contacts):
            c = Contact(**item) if isinstance(item, dict) else item
            if not isinstance(c, Contact):
                raise ValueError("contacts must be Contact objects or dictionaries")
            j = self.names.index(c.joint) if isinstance(c.joint, str) and c.joint in self.names else c.joint
            if isinstance(j, (bool, np.bool_)) or not isinstance(j, (int, np.integer)) or not 0 <= j < self.J:
                raise ValueError("contact joint must exist")
            if type(c.start) is not int or type(c.end) is not int or not 0 <= c.start <= c.end < self.T:
                raise ValueError("inclusive contact interval lies outside original frames")
            if type(c.enabled) is not bool or type(c.confirmed) is not bool:
                raise ValueError("enabled/confirmed must be explicit booleans")
            weight, confidence = _number(c.weight, "weight", True), _number(c.confidence, "confidence", True)
            if confidence > 1:
                raise ValueError("confidence must lie in[0,1]")
            if not c.enabled or not c.confirmed or weight*confidence == 0:
                self.ignored.append(index)
                continue
            point, target = _vector(c.local_point, "local_point"), _vector(c.target, "explicit world target")
            mode = c.mode.upper() if isinstance(c.mode, str) else c.mode
            if mode not in ("POINT", "PLANE"):
                raise ValueError("mode must be POINT or PLANE")
            normal = _vector(c.normal, "normal")
            if np.linalg.norm(normal) < 1e-12:
                raise ValueError("normal must be nonzero")
            normal /= np.linalg.norm(normal)
            ids = np.arange(c.start, c.end+1)
            self.contacts.append(dict(index=index, joint=int(j), ids=ids, point=point, target=target,
                projection=np.eye(3) if mode == "POINT" else normal[None], mode=mode,
                gain=np.sqrt(self.contact_weight*weight*confidence), ancestors=chains[j]))
            active_frames[ids] = True
            endpoint[[c.start, c.end]] = True
        if len(self.contacts) > 1000:
            raise ValueError("too many contact intervals")
        used = set().union(*(c["ancestors"] for c in self.contacts)) if self.contacts else set()
        if joint_indices is None:
            joints = sorted(used)
        else:
            joints = list(joint_indices)
            if any(isinstance(j, (bool, np.bool_)) or not isinstance(j, (int, np.integer))
                   or not 0 <= j < self.J for j in joints) or len(set(joints)) != len(joints):
                raise ValueError("joint_indices must be distinct valid integers")
            joints = sorted(set(int(j) for j in joints)&used)
        self.joints = joints if self.cap_angle else []
        self.index = {j: 3+3*k for k, j in enumerate(self.joints)}
        self.D = 3+3*len(self.joints)
        self.free = np.zeros((self.T, self.D), bool)
        values = 0
        for c in self.contacts:
            c["active_joints"] = sorted(c["ancestors"]&self.index.keys())
            values += len(c["ids"])*len(c["projection"])*3*(len(c["active_joints"])+1)
            if root_enabled and self.cap_root:
                self.free[c["ids"], :3] = True
            for j in c["active_joints"]:
                self.free[c["ids"], self.index[j]:self.index[j]+3] = True
        if values > 8000000:
            raise ValueError("contact Jacobian workspace exceeds the64MB block budget; shorten the selected range")
        fixed = ~active_frames | self.protected | endpoint
        self.free[fixed] = False
        self.active_frames, self.endpoint, self.fixed = active_frames, endpoint, fixed
        self.fade = np.zeros(self.T)
        i = 0
        while i < self.T:
            if fixed[i]:
                i += 1
                continue
            end = i+1
            while end < self.T and not fixed[end]:
                end += 1
            distance = np.minimum(np.arange(1, end-i+1), np.arange(end-i, 0, -1))/self.fps
            if self.transition == 0:
                self.fade[i:end] = 1.
            else:
                u = np.clip(distance/self.transition, 0., 1.)
                self.fade[i:end] = u**3*(10-15*u+6*u*u)
            i = end
        self.edges = active_frames[:-1] | active_frames[1:]
        self.centers = np.any(self.free[1:-1], axis=1)
        self.reg = np.r_[np.full(3, self.root_weight), np.full(self.D-3, self.pose_weight)]
        self.temporal_diagonal = np.zeros(self.T)
        self.temporal_diagonal[:-1] += self.v_weight*self.edges
        self.temporal_diagonal[1:] += self.v_weight*self.edges
        self.temporal_diagonal[:-2] += self.a_weight*self.centers
        self.temporal_diagonal[1:-1] += 4*self.a_weight*self.centers
        self.temporal_diagonal[2:] += self.a_weight*self.centers

    def project(self, x):
        x = np.array(x, float, copy=True)*self.free
        norm = np.linalg.norm(x[:, :3], axis=1)
        cap = self.fade*self.cap_root/self.scale
        x[:, :3] *= np.minimum(1., cap/np.maximum(norm, 1e-30))[:, None]
        if self.joints:
            v = x[:, 3:].reshape(self.T, len(self.joints), 3)
            norm = np.linalg.norm(v, axis=2)
            v *= np.minimum(1., self.fade[:, None]*self.cap_angle/np.maximum(norm, 1e-30))[..., None]
        return x

    def decode(self, x):
        root, q = self.root.copy(), self.source.copy()
        moving = np.any(x[:, :3] != 0, axis=1)
        root[moving] += x[moving, :3]*self.scale
        if self.joints:
            vectors = x[:, 3:].reshape(self.T, len(self.joints), 3)
            changed = np.linalg.norm(vectors, axis=2) > 1e-14
            value = _qmul(self.source[:, self.joints], _qexp(vectors))
            value /= np.linalg.norm(value, axis=2, keepdims=True)
            value *= np.where(np.sum(value*self.source[:, self.joints], axis=2) < 0, -1., 1.)[..., None]
            q[:, self.joints] = np.where(changed[..., None], value, self.source[:, self.joints])
        return root, q

    def regularizer(self, x):
        result = self.reg*x
        first = (x[1:]-x[:-1])*(self.v_weight*self.edges)[:, None]
        result[:-1] -= first
        result[1:] += first
        second = (x[2:]-2*x[1:-1]+x[:-2])*(self.a_weight*self.centers)[:, None]
        result[:-2] += second
        result[1:-1] -= 2*second
        result[2:] += second
        return result

    def measure(self, x, jacobian=False):
        root, q = self.decode(x)
        pos, world_q = _fk(self.order, self.parents, self.offsets, root, q)
        world = _rotation(world_q)
        energy = float(np.sum(x*self.regularizer(x)))
        gradient = self.regularizer(x) if jacobian else None
        diagonal = np.broadcast_to(self.reg+self.temporal_diagonal[:, None], (self.T, self.D)).copy() if jacobian else None
        blocks, errors = [], []
        right = {j: _jr(x[:, k:k+3]) for j, k in self.index.items()} if jacobian else {}
        for c in self.contacts:
            ids, j, projection = c["ids"], c["joint"], c["projection"]
            point = pos[ids, j]+np.einsum("tij,j->ti", world[ids, j], c["point"])
            error = (point-c["target"])@projection.T
            errors.append(np.linalg.norm(error, axis=1))
            residual = error*(c["gain"]/self.scale)
            energy += float(np.sum(residual*residual))
            if jacobian:
                pieces = [(0, np.broadcast_to(c["gain"]*projection, (len(ids), len(projection), 3)))]
                for ancestor in c["active_joints"]:
                    k = self.index[ancestor]
                    axes = world[ids, ancestor]@right[ancestor][ids]
                    deriv = -_hat(point-pos[ids, ancestor])@axes
                    pieces.append((k, (projection@deriv)*(c["gain"]/self.scale)))
                for k, matrix in pieces:
                    gradient[ids, k:k+3] += np.einsum("tmi,tm->ti", matrix, residual)
                    diagonal[ids, k:k+3] += np.sum(matrix*matrix, axis=1)
                blocks.append((ids, pieces))
        if jacobian:
            gradient *= self.free
            diagonal = np.maximum(diagonal, 1e-12)
        if not np.isfinite(energy):
            raise ValueError("contact coordinates or weights exceed finite numerical range")
        return energy, errors, blocks, gradient, diagonal

    def normal(self, vector, blocks):
        vector = vector*self.free
        out = self.regularizer(vector)
        for ids, pieces in blocks:
            projected = np.zeros((len(ids), pieces[0][1].shape[1]))
            for k, matrix in pieces:
                projected += np.einsum("tmi,ti->tm", matrix, vector[ids, k:k+3])
            for k, matrix in pieces:
                out[ids, k:k+3] += np.einsum("tmi,tm->ti", matrix, projected)
        return out*self.free


def _pcg(problem, rhs, diagonal, blocks, deadline):
    x = np.zeros_like(rhs)
    residual = rhs.copy()
    initial = float(np.linalg.norm(residual))
    if initial < 1e-14:
        return x, 0, "zero_gradient"
    z = residual/diagonal
    direction = z.copy()
    rz = float(np.sum(residual*z))
    for i in range(problem.opt.pcg_iterations):
        if time.perf_counter() >= deadline:
            return x, i, "time_budget"
        product = problem.normal(direction, blocks)
        denominator = float(np.sum(direction*product))
        if not np.isfinite(denominator) or denominator <= 0:
            return x, i, "numerical_failure"
        alpha = rz/denominator
        x += alpha*direction
        residual -= alpha*product
        if float(np.linalg.norm(residual)) <= problem.opt.pcg_tolerance*initial:
            return x, i+1, "converged"
        z = residual/diagonal
        next_rz = float(np.sum(residual*z))
        direction = z+(next_rz/rz)*direction
        rz = next_rz
    return x, problem.opt.pcg_iterations, "iteration_budget"


def solve_contacts(skeleton, root_xyz, local_quats, contacts, options=None, joint_indices=None,
                   protected=None, root_translation_enabled=True):
    """Return copies and a JSON report for all original samples.

    Contact targets are explicit fixed3D points. PLANE uses only the signed
    normal distance. Source offsets/local_points/targets share length units.
    """
    opt = options or SolverOptions()
    if not isinstance(opt, SolverOptions):
        raise ValueError("options must be SolverOptions")
    start = time.perf_counter()
    p = _Problem(skeleton, root_xyz, local_quats, contacts, opt, joint_indices, protected, root_translation_enabled)
    x = np.zeros((p.T, p.D))
    source_energy, before, _, _, _ = p.measure(x)
    energy = source_energy
    deadline = start+opt.maximum_seconds
    steps, pcg_total, states = 0, 0, []
    if p.contacts and p.free.any():
        for _ in range(opt.iterations):
            if time.perf_counter() >= deadline:
                states.append("time_budget")
                break
            energy, _, blocks, gradient, diagonal = p.measure(x, True)
            delta, count, state = _pcg(p, -gradient, diagonal, blocks, deadline)
            pcg_total += count
            states.append(state)
            if not np.isfinite(delta).all() or state == "numerical_failure":
                break
            improved = False
            for beta in (1., .5, .25, .125, .0625, .03125):
                trial = p.project(x+beta*delta)
                new_energy = p.measure(trial)[0]
                if np.isfinite(new_energy) and new_energy < energy-1e-12*max(1., energy):
                    x, energy, improved = trial, new_energy, True
                    steps += 1
                    break
            if not improved:
                break
    raw = x.copy()
    trials, accepted = [], np.zeros_like(x)
    after = before
    accepted_beta = 0.
    if p.contacts:
        for beta in ((1., .5, .25, .125, .0625, .03125, 0.) if np.any(raw) else (0.,)):
            trial = beta*raw
            e, errors, _, _, _ = p.measure(trial) if beta else (source_energy, before, None, None, None)
            failed = sum(int(np.sum(a > np.maximum(b, p.tolerance)+p.floor)) for a, b in zip(errors, before))
            improves = bool(np.isfinite(e) and e < source_energy-1e-12*max(1., source_energy))
            trials.append(dict(beta=beta, energy=e, failed_contact_samples=failed, improves_source_objective=improves))
            if beta and failed == 0 and improves:
                accepted, after, accepted_beta = trial, errors, beta
                break
    root, q = p.decode(accepted)
    root_shift = np.linalg.norm(root-p.root, axis=1)
    angles = np.zeros((p.T, p.J))
    if p.joints:
        angles[:, p.joints] = np.rad2deg(np.linalg.norm(accepted[:, 3:].reshape(p.T, len(p.joints), 3), axis=2))
    changed = (root_shift > p.floor)|(angles.max(axis=1) > 1e-8)
    entries, strict_count, largest, worst = [], 0, 0., None
    for c, b, a in zip(p.contacts, before, after):
        delta = a-b
        k = int(np.argmax(delta))
        increases = int(np.sum(delta > p.floor))
        strict_count += increases
        if float(delta[k]) > largest:
            largest, worst = float(delta[k]), dict(contact_index=c["index"], frame=int(c["ids"][k]))
        core = p.fade[c["ids"]] >= 1-1e-12
        entries.append(dict(contact_index=c["index"], joint=p.names[c["joint"]], mode=c["mode"],
            start=int(c["ids"][0]), end=int(c["ids"][-1]), sample_count=len(a),
            max_error_before=float(b.max()), max_error_after=float(a.max()),
            worst_frame_before=int(c["ids"][int(np.argmax(b))]), worst_frame_after=int(c["ids"][int(np.argmax(a))]),
            contact_tolerance_satisfied=bool(np.all(a <= p.tolerance+p.floor)),
            core_sample_count=int(core.sum()), core_max_error=None if not core.any() else float(a[core].max()),
            core_tolerance_satisfied=None if not core.any() else bool(np.all(a[core] <= p.tolerance+p.floor)),
            strictly_increased_samples=increases, maximum_strict_error_increase=float(delta.max()),
            worst_increase_frame=int(c["ids"][k])))
    all_tolerance = bool(all(c["contact_tolerance_satisfied"] for c in entries)) if entries else None
    state = "NO_CONTACTS" if not entries else "SOURCE_FALLBACK" if not np.any(accepted) else "SOLVED" if all_tolerance else "PARTIAL"
    if entries and not np.any(accepted) and all_tolerance:
        state = "SOURCE_MATCHES"
    unknown = ~p.active_frames
    report = dict(schema="numpy-temporal-contact-edit-v1", status=state,
        frames=p.T, sample_count=p.T, changed_frames=int(changed.sum()), optimized_frames=int(np.any(p.free, axis=1).sum()),
        scale=p.scale, fps=p.fps, contact_count=len(entries), ignored_contacts=p.ignored,
        contacts=entries, contact_errors=entries, contact_tolerance=p.tolerance, contact_tolerance_satisfied=all_tolerance,
        per_sample_tolerance_guard_passed=bool(all(np.all(a <= np.maximum(b, p.tolerance)+p.floor)
            for a, b in zip(after, before))) if entries else None,
        per_sample_tolerance_guard_rule="after<=max(source_before,user_contact_tolerance)+numerical_floor",
        numerical_floor=p.floor, strictly_increased_contact_samples=strict_count,
        maximum_strict_contact_error_increase=largest, worst_increase=worst,
        max_root_shift=float(root_shift.max()), max_joint_change_degrees=float(angles.max()),
        root_shift_cap=p.cap_root, joint_change_cap_degrees=float(np.rad2deg(p.cap_angle)),
        source_exact_fallback=not bool(np.any(accepted)), exact_source_fallback=not bool(np.any(accepted)),
        accepted_beta=accepted_beta, source_energy=source_energy, returned_energy=p.measure(accepted)[0], trials=trials,
        unknown_no_contact_frames=int(unknown.sum()), unknown_no_contact_exact=bool(np.array_equal(root[unknown], p.root[unknown]) and np.array_equal(q[unknown], p.source[unknown])),
        protected_exact=bool(np.array_equal(root[p.protected], p.root[p.protected]) and np.array_equal(q[p.protected], p.source[p.protected])),
        endpoint_frames=np.flatnonzero(p.endpoint).tolist(), endpoint_source_exact=bool(np.array_equal(root[p.endpoint], p.root[p.endpoint]) and np.array_equal(q[p.endpoint], p.source[p.endpoint])),
        correction_transition_seconds=p.transition, correction_fade_enabled=p.transition > 0,
        temporal_penalty_time_scale_seconds=p.penalty_time_scale,
        temporal_scheme="whole-sequence first/second correction differences; source-fixed endpoints; "
            +("quintic bounded inner fade" if p.transition > 0 else "inner fade disabled"),
        continuous_C2_pose_certified=False, gauss_newton_steps=steps, pcg_iterations=pcg_total,
        pcg_states=states, linear_solver="matrix-free-PCG-diagonal-preconditioner", global_dense_normal_matrix_allocated=False,
        workspace_point_jacobian_values=sum(len(c["ids"])*len(c["projection"])*3*(len(c["active_joints"])+1) for c in p.contacts),
        elapsed_seconds=time.perf_counter()-start, time_budget_scope="checked between full evaluations/PCG iterations; final whole-clip guard adds time",
        actual_repair_accepted=False, force_feasibility_certified=False, human_dynamics_certified=False,
        source_geometry_offsets_modified=False)
    return root, q, report
