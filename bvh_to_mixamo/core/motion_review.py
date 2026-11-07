"""Read-only evaluated Blender motion inspection and aligned-copy comparison."""

import math

from .motion_cleanup import ROOT_NAMES, _range, _source, _uniform_world_scale, leg_length
from .motion_diagnostics import inspect_samples


def _rotation(matrix):
    axes = [matrix.to_3x3().col[i].copy() for i in range(3)]
    if any(not math.isfinite(v) for axis in axes for v in axis) or min(a.length for a in axes) < 1e-8:
        raise ValueError("Motion review requires finite, nonzero bone axes.")
    axes = [a.normalized() for a in axes]
    if (
        max(abs(axes[i].dot(axes[j])) for i in range(3) for j in range(i)) > 1e-4
        or axes[0].cross(axes[1]).dot(axes[2]) < 0.9999
    ):
        raise ValueError("Bake mirrored or sheared bone transforms before motion review.")
    from mathutils import Matrix

    return tuple(Matrix(axes).transposed().to_quaternion())


def _root_name(armature):
    for name in ROOT_NAMES:
        if name in armature.pose.bones:
            return name
    root = next((b for b in armature.pose.bones if b.parent is None), None)
    if root is None:
        raise ValueError("Armature has no root bone.")
    return root.name


def _samples(context, armature, names, a, z, root, scale_record):
    rest = {
        name: (
            (armature.data.bones[name].parent.matrix_local.inverted() @ armature.data.bones[name].matrix_local)
            if armature.data.bones[name].parent
            else armature.data.bones[name].matrix_local.copy()
        ).inverted()
        for name in names
    }
    for frame in range(a, z + 1):
        if context.scene.frame_current != frame or context.scene.frame_subframe:
            context.scene.frame_set(frame)
        evaluated = armature.evaluated_get(context.evaluated_depsgraph_get())
        scale = _uniform_world_scale(evaluated.matrix_world)
        if not scale_record:
            scale_record.append(scale)
        elif abs(scale - scale_record[0]) > 1e-5 * scale_record[0]:
            raise ValueError("Bake animated object scale before motion audit/export.")
        rotations, positions = {}, {}
        for name in names:
            pose = evaluated.pose.bones[name]
            if not all(math.isfinite(v) for row in pose.matrix for v in row):
                raise ValueError(f"Non-finite bone transform at frame {frame}: {name}")
            relative = pose.parent.matrix.inverted() @ pose.matrix if pose.parent else pose.matrix
            rotations[name] = _rotation(rest[name] @ relative)
            positions[name] = tuple(evaluated.matrix_world @ pose.head)
        yield {"root": positions[root], "local_rotations": rotations, "world_positions": positions}


def review_motion(context, armature, *, comparison=None, start=None, end=None):
    """Review selected source frames; candidate coverage must include them all.

    Rest hierarchy and bone names must match for comparison. Source and copy
    remain in their existing scene placement and share the scene time axis.
    """
    _source(armature)
    a, z = _range(armature)
    a = a if start is None else max(a, int(start))
    z = z if end is None else min(z, int(end))
    if z < a:
        raise ValueError("The requested range does not overlap the active Action.")
    names = sorted(b.name for b in armature.data.bones)
    if comparison is not None:
        _source(comparison)
        ca, cz = _range(comparison)
        if ca > a or cz < z:
            raise ValueError("Comparison Action must cover every frame in the review range.")
        if names != sorted(b.name for b in comparison.data.bones):
            raise ValueError("Compare copies with matching bone names and rest hierarchy.")
        for name in names:
            first, second = armature.data.bones[name], comparison.data.bones[name]
            if (first.parent.name if first.parent else None) != (second.parent.name if second.parent else None) or max(
                abs(x - y) for row, other in zip(first.matrix_local, second.matrix_local) for x, y in zip(row, other)
            ) > 1e-6:
                raise ValueError("Compare copies with matching bone names and rest hierarchy.")
    root = _root_name(armature)
    length = leg_length(armature)
    original, subframe = context.scene.frame_current, context.scene.frame_subframe
    source_scale, candidate_scale = [], []
    source = _samples(context, armature, names, a, z, root, source_scale)
    candidate = _samples(context, comparison, names, a, z, root, candidate_scale) if comparison is not None else None
    try:
        # Prime one source sample to measure the evaluated world scale before
        # normalization; the streaming engine still receives that sample once.
        from itertools import chain

        first = next(source)
        result = inspect_samples(
            chain((first,), source),
            fps=context.scene.render.fps / context.scene.render.fps_base,
            length_scale=length * source_scale[0],
            frame_start=a,
            comparison_samples=candidate,
        )
    finally:
        source.close()
        if candidate is not None:
            candidate.close()
        context.scene.frame_set(original, subframe=subframe)
    result.update(
        source_armature=armature.name,
        source_action=armature.animation_data.action.name,
        comparison_armature=comparison.name if comparison is not None else None,
        comparison_action=comparison.animation_data.action.name if comparison is not None else None,
        root_bone=root,
        root_space="world_including_object_motion",
        rotation_space="evaluated_parent_relative_rest_orientation",
        max_root_step_L=result["root_step_L"]["maximum"],
        source_action_frame_range=list(_range(armature)),
        leg_length_world_units=length * source_scale[0],
        original_animation_modified=False,
    )
    return result
