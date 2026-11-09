"""Streaming sampled motion measurements, independent of Blender and solvers.

Quaternion order is w,x,y,z. Measurements describe supplied samples; neither
rapid motion nor a difference from the source establishes a capture error.
"""

import heapq
import math
from itertools import zip_longest


def _positive(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{label} must be finite and positive")
    return float(value)


def _vector(value, size):
    result = tuple(float(x) for x in value)
    if len(result) != size or not all(math.isfinite(x) for x in result):
        raise ValueError("Motion samples must contain finite matching vectors")
    return result


def _quaternion(value):
    q = _vector(value, 4)
    length = math.hypot(*q)
    if not math.isfinite(length) or length < 1e-12:
        raise ValueError("Motion samples require nonzero quaternions")
    return tuple(x / length for x in q)


def _multiply(a, b):
    w, x, y, z = a
    v, i, j, k = b
    return (
        w * v - x * i - y * j - z * k,
        w * i + x * v + y * k - z * j,
        w * j - x * k + y * v + z * i,
        w * k + x * j - y * i + z * v,
    )


def rotation_step(previous, current):
    """Shortest SO(3) increment in the declared parent coordinate system."""
    q = _multiply(current, (previous[0], -previous[1], -previous[2], -previous[3]))
    dominant = max(q[1:], key=abs)
    if q[0] < -1e-15 or (abs(q[0]) <= 1e-15 and dominant < 0):
        q = tuple(-v for v in q)
    length = math.hypot(*q[1:])
    if length < 1e-15:
        return (0.0, 0.0, 0.0)
    scale = 2 * math.atan2(length, max(0.0, q[0])) / length
    return tuple(scale * v for v in q[1:])


class _Stats:
    def __init__(self, limit):
        self.count, self.scale, self.squares, self.events = 0, 0.0, 0.0, []
        self.limit = limit

    def add(self, value, frame):
        if not math.isfinite(value) or value < 0:
            raise ValueError("Motion measurement overflow")
        self.count += 1
        if value:
            if value > self.scale:
                self.squares = 1 + self.squares * (self.scale / value) ** 2
                self.scale = value
            else:
                self.squares += (value / self.scale) ** 2
        event = (value, -frame)
        if len(self.events) < self.limit:
            heapq.heappush(self.events, event)
        elif event > self.events[0]:
            heapq.heapreplace(self.events, event)

    def report(self):
        return {
            "samples": self.count,
            "maximum": self.scale,
            "rms": self.scale * math.sqrt(self.squares / self.count) if self.count else 0.0,
            "largest_samples": [
                {"frame": -frame, "value": value} for value, frame in sorted(self.events, reverse=True)
            ],
        }


def _sample(sample, names=None):
    if not isinstance(sample, dict) or set(sample) != {"root", "local_rotations", "world_positions"}:
        raise ValueError("Samples require root, local_rotations and world_positions")
    rotations, positions = sample["local_rotations"], sample["world_positions"]
    if (
        not isinstance(rotations, dict)
        or not rotations
        or not isinstance(positions, dict)
        or set(rotations) != set(positions)
        or any(not isinstance(n, str) or not n for n in rotations)
        or (names is not None and set(rotations) != set(names))
    ):
        raise ValueError("Sample bone names must match throughout the range")
    return (
        _vector(sample["root"], 3),
        {n: _quaternion(q) for n, q in rotations.items()},
        {n: _vector(p, 3) for n, p in positions.items()},
    )


def inspect_samples(samples, *, fps, length_scale, frame_start=1, comparison_samples=None, top_events=8):
    """Measure every original sample with bounded per-bone working memory.

    Comparison is aligned by absolute sampled scene frame, never auto-retimed.
    Differences are from the supplied source, not unknown clean motion truth.
    Acceleration is a finite difference of rest-relative rotation increments,
    not an inverse-dynamics or contact/force feasibility measurement.
    """
    fps, length = _positive(fps, "FPS"), _positive(length_scale, "Length scale")
    if type(frame_start) is not int or type(top_events) is not int or not 1 <= top_events <= 100:
        raise ValueError("Integer start frame and 1–100 event capacity required")
    paired = comparison_samples is not None
    sentinel = object()
    iterator = zip_longest(samples, comparison_samples, fillvalue=sentinel) if paired else ((s, None) for s in samples)
    names, previous, velocity, previous_other, other_velocity = None, None, None, None, None
    bones, changes, other_bones, ambiguity, other_ambiguity = {}, {}, {}, {}, {}
    root_step, root_speed, root_accel = (_Stats(top_events) for _ in range(3))
    other_root_speed, other_root_accel = (_Stats(top_events) for _ in range(2))
    root_change, local_change, marker_change = (_Stats(top_events) for _ in range(3))
    count, discontinuities, severe, root_velocity, other_root_velocity = 0, [], [], None, None
    for count, (raw, other) in enumerate(iterator, 1):
        if raw is sentinel or other is sentinel:
            raise ValueError("Source and comparison sample counts must match")
        frame = frame_start + count - 1
        current = _sample(raw, names)
        if names is None:
            names = sorted(current[1])
            bones = {
                n: {
                    key: _Stats(top_events)
                    for key in (
                        "angular_speed_degrees_per_s",
                        "angular_increment_change_degrees_per_s2",
                        "marker_speed_L_per_s",
                    )
                }
                for n in names
            }
            changes = {n: _Stats(top_events) for n in names}
            ambiguity = {
                n: {"half_turn_steps": 0, "increment_change_unassessed_samples": 0, "example_frames": []} for n in names
            }
            if paired:
                other_bones = {n: {key: _Stats(top_events) for key in values} for n, values in bones.items()}
                other_ambiguity = {
                    n: {"half_turn_steps": 0, "increment_change_unassessed_samples": 0, "example_frames": []}
                    for n in names
                }
        other_current = _sample(other, names) if paired else None
        if previous is not None:
            rv = tuple((b - a) * fps / length for a, b in zip(previous[0], current[0]))
            step = math.hypot(*rv) / fps
            root_step.add(step, frame)
            root_speed.add(math.hypot(*rv), frame)
            if step > 0.25:
                discontinuities.append(frame)
            if step > 1:
                severe.append(frame)
            if root_velocity is not None:
                root_accel.add(math.dist(rv, root_velocity) * fps, frame)
            root_velocity = rv
            next_velocity = {}
            for name in names:
                v = tuple(x * fps for x in rotation_step(previous[1][name], current[1][name]))
                half_turn = abs(math.hypot(*v) / fps - math.pi) <= 1e-7
                next_velocity[name] = None if half_turn else v
                if half_turn:
                    ambiguity[name]["half_turn_steps"] += 1
                    if len(ambiguity[name]["example_frames"]) < top_events:
                        ambiguity[name]["example_frames"].append(frame)
                bones[name]["angular_speed_degrees_per_s"].add(math.degrees(math.hypot(*v)), frame)
                bones[name]["marker_speed_L_per_s"].add(
                    math.dist(previous[2][name], current[2][name]) * fps / length, frame
                )
                if velocity is not None and not half_turn and velocity[name] is not None:
                    bones[name]["angular_increment_change_degrees_per_s2"].add(
                        math.degrees(math.dist(v, velocity[name])) * fps, frame
                    )
                elif velocity is not None:
                    ambiguity[name]["increment_change_unassessed_samples"] += 1
            velocity = next_velocity
        if paired:
            root_change.add(math.dist(current[0], other_current[0]) / length, frame)
            for name in names:
                angle = math.degrees(math.hypot(*rotation_step(current[1][name], other_current[1][name])))
                changes[name].add(angle, frame)
                local_change.add(angle, frame)
                marker_change.add(math.dist(current[2][name], other_current[2][name]) / length, frame)
            if previous_other is not None:
                ov = tuple((b - a) * fps / length for a, b in zip(previous_other[0], other_current[0]))
                other_root_speed.add(math.hypot(*ov), frame)
                if other_root_velocity is not None:
                    other_root_accel.add(math.dist(ov, other_root_velocity) * fps, frame)
                other_root_velocity = ov
                next_other_velocity = {}
                for name in names:
                    v = tuple(x * fps for x in rotation_step(previous_other[1][name], other_current[1][name]))
                    half_turn = abs(math.hypot(*v) / fps - math.pi) <= 1e-7
                    next_other_velocity[name] = None if half_turn else v
                    if half_turn:
                        other_ambiguity[name]["half_turn_steps"] += 1
                        if len(other_ambiguity[name]["example_frames"]) < top_events:
                            other_ambiguity[name]["example_frames"].append(frame)
                    other_bones[name]["angular_speed_degrees_per_s"].add(math.degrees(math.hypot(*v)), frame)
                    other_bones[name]["marker_speed_L_per_s"].add(
                        math.dist(previous_other[2][name], other_current[2][name]) * fps / length, frame
                    )
                    if other_velocity is not None and not half_turn and other_velocity[name] is not None:
                        other_bones[name]["angular_increment_change_degrees_per_s2"].add(
                            math.degrees(math.dist(v, other_velocity[name])) * fps, frame
                        )
                    elif other_velocity is not None:
                        other_ambiguity[name]["increment_change_unassessed_samples"] += 1
                other_velocity = next_other_velocity
            previous_other = other_current
        previous = current
    if not count:
        raise ValueError("At least one sampled frame is required")
    return {
        "schema": "sampled-whole-body-motion-review-v1",
        "frame_range": [frame_start, frame_start + count - 1],
        "frames": count,
        "fps": fps,
        "bone_count": len(names),
        "length_scale_world_units": length,
        "root_step_L": root_step.report(),
        "root_speed_L_per_s": root_speed.report(),
        "root_acceleration_L_per_s2": root_accel.report(),
        "suspect_discontinuity_frames": discontinuities,
        "severe_discontinuity_frames": severe,
        "bones": {n: {k: s.report() for k, s in values.items()} for n, values in bones.items()},
        "rotation_sampling_ambiguity": ambiguity,
        "comparison": None
        if not paired
        else {
            "root_change_L": root_change.report(),
            "local_rotation_change_degrees": local_change.report(),
            "world_bone_head_change_L": marker_change.report(),
            "per_bone_rotation_change_degrees": {n: s.report() for n, s in changes.items()},
            "candidate_root_speed_L_per_s": other_root_speed.report(),
            "candidate_root_acceleration_L_per_s2": other_root_accel.report(),
            "candidate_bone_measurements": {
                n: {k: s.report() for k, s in values.items()} for n, values in other_bones.items()
            },
            "candidate_rotation_sampling_ambiguity": other_ambiguity,
        },
        "scope": "Sampled shortest-rotation kinematics and aligned source-relative changes; near-180-degree step directions cannot determine increment acceleration and are counted as unassessed. Not clean-motion error, automatic fault labels, support or dynamics feasibility.",
    }


def format_rotation_text(report, translate=lambda text: text):
    t = translate
    lines = [t('Arm Rotation / Spin Repair'), '',
             f"{t('Source')}: {report['source_armature']} / {report['source_action']}",
             f"{t('Frame range')}: {report['frame_range'][0]}–{report['frame_range'][1]}"]
    if report['schema'] == 'rotation-track-review-v1':
        lines.append(t('Measurements identify candidates, not confirmed capture errors.'))
        for name, track in report['tracks'].items():
            lines.append(f"{name}: {t('Peak angular speed (degrees/s)')} = {track['max_speed_degrees_per_second']:.6g}")
            for candidate in track['candidates'][:8]:
                first, last = candidate['start_sample'], candidate['end_sample']
                lines.append(f"  {report['frame_range'][0]+first}–{report['frame_range'][0]+last}")
    else:
        lines.extend([f"{t('Compared copy')}: {report['result_armature']}",
                      t('Sampled poses retained') if report['mode'] == 'REPRESENTATION_ONLY'
                      else f"{t('Rebuilt error interval')}: {report['bad_frame_range']}"])
        for name, repair in report['repairs'].items():
            lines.append(f"{name}: {repair['bracket_path_degrees_before']:.6g}° → {repair['bracket_path_degrees_after']:.6g}°")
        lines.append(t('Selected rotation channels use continuous quaternion keys; other channels are retained.'))
        lines.append(f"{t('Actual writeback error (degrees)')}: {report['actual_writeback_max_error_degrees']:.6g}")
    return '\n'.join(lines) + '\n'


def format_contact_text(report, translate=lambda text: text):
    """Display contact results in the selected language, retaining numeric JSON."""
    t = translate
    solver = report['solver']
    lines = [t('Whole-body Contact Solve'), '',
        f"{t('Source')}: {report['source_armature']} / {report['source_action']}",
        f"{t('Compared copy')}: {report['output_armature']}",
        f"{t('Frame range')}: {report['frame_range'][0]}–{report['frame_range'][1]}",
        f"{t('Maximum rotation change from source (degrees)')}: {report['maximum_local_change_degrees']:.6g}",
        f"{t('Maximum root correction (L)')}: {report['maximum_root_shift_L']:.6g}",
        f"{t('Full interval maximum contact error (world units)')}: {solver['max_contact_error_after']:.6g}",
        f"{t('Contact target tolerance (world units)')}: {report['contact_tolerance_world']:.6g}",
        t('All interval samples meet target tolerance') if solver['contact_tolerance_satisfied'] else t('Some interval samples exceed target tolerance'),
        t('Original motion retained') if solver.get('source_exact_fallback') else t('A bounded correction copy was created'),
        '', t('Applied contact intervals (bone / mode / frames)')]
    for contact in report['contact_input']:
        first, last = contact['declared_frame_range']
        lines.append(f"{contact['joint']} / {contact['mode']} / {first}–{last}")
    lines.extend(['', t('Blend boundaries retain source motion; full interval and interior errors are recorded separately.')])
    return '\n'.join(lines)+'\n'


def format_review_text(report, translate=lambda text: text):
    """Readable display; canonical numeric JSON remains a separate Text block."""
    t = translate
    lines = [
        t("Motion Review"),
        "",
        f"{t('Source')}: {report.get('source_armature', '')}",
        f"{t('Frame range')}: {report['frame_range'][0]}–{report['frame_range'][1]}",
        f"{t('Sampled frames')}: {report['frames']} / {report['fps']:.6g} FPS",
        f"{t('Bones')}: {report['bone_count']}",
        "",
        f"{t('Maximum root step (L)')}: {report['root_step_L']['maximum']:.6g}",
        f"{t('Maximum root speed (L/s)')}: {report['root_speed_L_per_s']['maximum']:.6g}",
        f"{t('Maximum root acceleration (L/s²)')}: {report['root_acceleration_L_per_s2']['maximum']:.6g}",
    ]
    comparison = report["comparison"]
    if comparison:
        candidate_peak = max(
            (v["angular_speed_degrees_per_s"]["maximum"] for v in comparison["candidate_bone_measurements"].values()),
            default=0.0,
        )
        lines.extend(
            [
                "",
                f"{t('Compared copy')}: {report.get('comparison_armature', '')}",
                f"{t('Compared-copy maximum root speed (L/s)')}: "
                f"{comparison['candidate_root_speed_L_per_s']['maximum']:.6g}",
                f"{t('Compared-copy maximum root acceleration (L/s²)')}: "
                f"{comparison['candidate_root_acceleration_L_per_s2']['maximum']:.6g}",
                f"{t('Compared-copy maximum angular speed (degrees/s)')}: {candidate_peak:.6g}",
                f"{t('Maximum rotation change from source (degrees)')}: "
                f"{comparison['local_rotation_change_degrees']['maximum']:.6g}",
                f"{t('Maximum bone-head change from source (L)')}: "
                f"{comparison['world_bone_head_change_L']['maximum']:.6g}",
                "",
                t("Largest rotation changes from source (bone / degrees / frame)"),
            ]
        )
        ordered = sorted(
            comparison["per_bone_rotation_change_degrees"].items(), key=lambda item: item[1]["maximum"], reverse=True
        )
        for name, values in ordered[:12]:
            frame = values["largest_samples"][0]["frame"] if values["largest_samples"] else "—"
            lines.append(f"{name}: {values['maximum']:.6g} / {frame}")
    lines.extend(["", t("Largest sampled angular speeds (bone / degrees per second)")])
    for name, values in sorted(
        report["bones"].items(), key=lambda item: item[1]["angular_speed_degrees_per_s"]["maximum"], reverse=True
    )[:12]:
        lines.append(f"{name}: {values['angular_speed_degrees_per_s']['maximum']:.6g}")
    ambiguous = sum(v["half_turn_steps"] for v in report["rotation_sampling_ambiguity"].values())
    lines.extend(
        [
            "",
            f"{t('Direction-ambiguous half-turn steps')}: {ambiguous}",
            t("L is the source reference leg length in world space."),
            t("Measurements describe sampled motion and changes from the selected source."),
        ]
    )
    return "\n".join(lines) + "\n"
