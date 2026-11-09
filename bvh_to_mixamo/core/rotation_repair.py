"""Measured rotation paths and explicitly confirmed bracketed rotation repair.

Quaternions are w,x,y,z. A long or fast rotation can be intentional, so path
diagnostics never authorize edits. Repair replaces only an explicitly selected
bad interval between two trusted source poses. No anatomy or video is inferred.
"""

import math

from .motion_math import distance_degrees

MAX_SAMPLES = 100_000
MAX_CANDIDATES = 32


def _positive(value, name):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value <= 0):
        raise ValueError(f"{name} must be finite and positive.")
    return float(value)


def _quaternions(values):
    if not 1 <= len(values) <= MAX_SAMPLES:
        raise ValueError("Rotation tracks require 1–100,000 source samples.")
    result = []
    for value in values:
        try:
            if len(value) != 4 or any(isinstance(v, bool) for v in value):
                raise ValueError
            q = tuple(float(v) for v in value)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError("Rotation samples must be finite nonzero wxyz quaternions.") from exc
        norm = math.hypot(*q)
        if not all(math.isfinite(v) for v in q) or not math.isfinite(norm) or norm < 1e-12:
            raise ValueError("Rotation samples must be finite nonzero wxyz quaternions.")
        result.append(tuple(v / norm for v in q))
    return result


def _path(qs):
    steps = [distance_degrees(a, b) for a, b in zip(qs, qs[1:])]
    prefix = [0.0]
    for step in steps:
        prefix.append(prefix[-1] + step)
    return steps, prefix


def analyze_rotation_track(values, fps, *, speed_threshold_degrees=720.0,
                           loop_window_seconds=1.5, loop_excess_degrees=270.0):
    """Return bounded, sign-invariant measurements; never change a track.

    Each candidate is a sampled window whose accumulated shortest increments
    substantially exceed its endpoint geodesic. This also occurs in valid arm
    circles. Sub-frame turns above the sampling rate cannot be recovered here.
    Work is linear in sample count; candidate output is capped at 32.
    """
    fps = _positive(fps, "fps")
    speed = _positive(speed_threshold_degrees, "speed_threshold_degrees")
    window = _positive(loop_window_seconds, "loop_window_seconds")
    excess = _positive(loop_excess_degrees, "loop_excess_degrees")
    if window > 3.0:
        raise ValueError("Diagnostic windows are limited to three seconds.")
    qs = _quaternions(values)
    steps, prefix = _path(qs)
    fast = [i + 1 for i, step in enumerate(steps) if step > speed / fps]
    half_turn = [i + 1 for i, step in enumerate(steps) if step >= 179.9]
    width = min(len(qs) - 1, max(2, round(min(window * fps, MAX_SAMPLES))))
    peak_speed = max(steps, default=0.0) * fps
    if not math.isfinite(peak_speed):
        raise ValueError("Rotation angular-speed measurement overflow.")
    candidates = []
    maximum_excess = 0.0
    # Keep only the best windows in bounded storage. Each accepted window is
    # useful for inspection, not an automatically selected repair interval.
    if width >= 2:
        for start in range(len(qs) - width):
            end = start + width
            travelled = prefix[end] - prefix[start]
            direct = distance_degrees(qs[start], qs[end])
            extra = max(0.0, travelled - direct)
            maximum_excess = max(maximum_excess, extra)
            if extra + 1e-9 < excess:
                continue
            row = {"start_sample": start, "end_sample": end,
                   "path_degrees": travelled, "endpoint_distance_degrees": direct,
                   "excess_path_degrees": extra, "requires_manual_confirmation": True}
            if len(candidates) < MAX_CANDIDATES:
                candidates.append(row)
            else:
                worst = min(range(len(candidates)), key=lambda i: (
                    candidates[i]["excess_path_degrees"], -candidates[i]["start_sample"]))
                if extra > candidates[worst]["excess_path_degrees"]:
                    candidates[worst] = row
    candidates.sort(key=lambda row: row["start_sample"])
    return {
        "schema": "sampled-rotation-path-diagnostics-v1",
        "samples": len(qs), "fps": fps,
        "path_degrees": prefix[-1],
        "max_step_degrees": max(steps, default=0.0),
        "max_speed_degrees_per_second": peak_speed,
        "speed_threshold_degrees_per_second": speed,
        "fast_step_sample_ids": fast[:256], "fast_step_count": len(fast),
        "near_half_turn_step_sample_ids": half_turn[:256],
        "near_half_turn_step_count": len(half_turn),
        "loop_window_seconds": window, "loop_window_steps": width,
        "loop_excess_threshold_degrees": excess,
        "maximum_window_excess_degrees": maximum_excess,
        "candidates": candidates, "candidate_limit": MAX_CANDIDATES,
        "rotation_samples_changed": False,
        "capture_error_identified": False,
        "scope": "Sampled local SO(3) path measurements; fast or circular motion alone does not identify capture error.",
    }


def repair_rotation_interval(values, fps, start, end, confirmed=False, *,
                             max_duration_seconds=3.0, max_correction_degrees=180.0):
    """Interpolate inclusive bad samples between trusted outside source poses.

    Source samples start-1/end+1 must exist and are retained exactly. Interior
    poses follow a constant-angular-speed shortest SO(3) path. There is no claim
    of recovered original intent, force feasibility or derivative continuity.
    A near-half-turn boundary displacement has no reliable shortest-arc axis
    choice, so that interval is rejected rather than choosing one arbitrarily.
    """
    fps = _positive(fps, "fps")
    duration_limit = _positive(max_duration_seconds, "max_duration_seconds")
    cap = _positive(max_correction_degrees, "max_correction_degrees")
    if duration_limit > 3.0 or cap > 180.0:
        raise ValueError("Rotation repair limits are at most three seconds and 180 degrees.")
    if confirmed is not True:
        raise ValueError("Confirm the selected rotation interval is a capture error first.")
    if any(isinstance(i, bool) or not isinstance(i, int) for i in (start, end)):
        raise ValueError("Rotation repair sample IDs must be integers.")
    qs = _quaternions(values)
    if start < 1 or end < start or end + 1 >= len(qs):
        raise ValueError("Rotation repair needs trusted source samples on both sides; terminal tails are not repaired.")
    if (end - start + 1) / fps > duration_limit + 1e-9:
        raise ValueError("Confirmed rotation interval exceeds the duration limit.")
    a, z = start - 1, end + 1
    left, right = qs[a], qs[z]
    dot = sum(x * y for x, y in zip(left, right))
    endpoint_distance = distance_degrees(left, right)
    if endpoint_distance >= 179.9:
        raise ValueError("Trusted rotation endpoints are near 180 degrees apart; shortest-path direction is ambiguous.")
    rephase = dot < 0.0
    if rephase:
        right = tuple(-v for v in right)
        dot = -dot
    dot = max(0.0, min(1.0, dot))
    theta = math.acos(dot)
    sin_theta = math.sin(theta)
    out = list(values)
    changed = 0
    maximum_change = 0.0
    for i in range(start, end + 1):
        u = (i - a) / (z - a)
        if sin_theta < 1e-8:
            q = tuple((1.0 - u) * x + u * y for x, y in zip(left, right))
        else:
            k = math.sin((1.0 - u) * theta) / sin_theta
            m = math.sin(u * theta) / sin_theta
            q = tuple(k * x + m * y for x, y in zip(left, right))
        norm = math.hypot(*q)
        q = tuple(v / norm for v in q)
        change = distance_degrees(qs[i], q)
        maximum_change = max(maximum_change, change)
        if change > cap + 1e-8:
            raise ValueError("Proposed rotation repair exceeds the source-relative angular budget.")
        if change > 1e-8:
            out[i] = q
            changed += 1
    _, before = _path(qs[a:z + 1])
    _, after = _path(_quaternions(out[a:z + 1]))
    return out, {
        "schema": "confirmed-bracketed-rotation-repair-v1",
        "status": "REPAIRED" if changed else "SOURCE_MATCHES",
        "bad_sample_range": [start, end], "trusted_sample_ids": [a, z],
        "bad_duration_seconds": (end - start + 1) / fps,
        "max_duration_seconds": duration_limit,
        "changed_samples": changed, "max_correction_degrees": maximum_change,
        "correction_limit_degrees": cap,
        "boundary_distance_degrees": endpoint_distance,
        "bracket_path_degrees_before": before[-1],
        "bracket_path_degrees_after": after[-1],
        "trusted_endpoints_source_exact": True, "outside_interval_source_exact": True,
        "endpoint_sign_rephase_needed": rephase,
        "quaternion_sign_note": "Exterior raw signs are retained; native quaternion-curve writeback must preserve the intended SO(3) path at both seams.",
        "interpolation": "constant-angular-speed shortest SO(3) path between trusted source samples",
        "source_intent_recovered": False,
    }
