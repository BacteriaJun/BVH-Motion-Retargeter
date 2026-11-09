"""Rotation representation and confirmed bad-interval copies for plain FK Actions."""

import math

import bpy
from mathutils import Quaternion

from .animation_utils import action_fcurve_collection, iter_action_fcurves, pose_bone_selected
from .contact_blender import _copy_meshes, discard_contact_copy
from .motion_cleanup import _range, _source
from .motion_math import distance_degrees, normalize
from .rotation_repair import analyze_rotation_track
from .rotation_repair import repair_rotation_interval as repair_track

ARM_NAMES = frozenset({
    "leftshoulder", "rightshoulder", "leftarm", "rightarm", "leftforearm", "rightforearm",
    "lefthand", "righthand", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r",
    "lowerarm_l", "lowerarm_r", "hand_l", "hand_r", "左肩", "右肩", "左腕", "右腕",
    "左ひじ", "右ひじ", "左手首", "右手首", "左腕捩", "右腕捩", "左手捩", "右手捩",
})


def rotation_bones(armature, selected_only=False):
    _source(armature)
    names = [p.name for p in armature.pose.bones if pose_bone_selected(p)] if selected_only else [
        p.name for p in armature.pose.bones if p.name.rsplit(":", 1)[-1].lower() in ARM_NAMES
    ]
    if not selected_only:
        from .vmd_blender import SESSION_KEY, _session
        if _source(armature).get(SESSION_KEY):
            session, _motion, _raw = _session(armature)
            names = [n for n in names if n in set(session['mapping'].values())]
    if not names:
        raise ValueError("Select the affected pose bones, or use a recognized arm skeleton.")
    return names


def _validate(armature, bone_names):
    action = _source(armature)
    names = list(dict.fromkeys(bone_names or []))
    if not names or any(n not in armature.pose.bones for n in names):
        raise ValueError("Select valid rotation bones to repair.")
    from .vmd_blender import SESSION_KEY, _session
    if action.get(SESSION_KEY):
        session, _motion, _raw = _session(armature)
        if any(n not in set(session['mapping'].values()) for n in names):
            raise ValueError("Selected rotation bones are not mapped for preserved VMD export.")
    animation = armature.animation_data
    if (animation.drivers or any(not t.mute for t in animation.nla_tracks)
            or armature.constraints or any(p.constraints for p in armature.pose.bones)
            or getattr(animation, 'action_influence', 1.) != 1.
            or getattr(animation, 'action_blend_type', 'REPLACE') != 'REPLACE'):
        raise ValueError("Bake constraints, drivers and NLA mixing before rotation repair.")
    a, z = _range(armature)
    paths = {armature.pose.bones[n].path_from_id(prop) for n in names
             for prop in ('rotation_euler', 'rotation_quaternion', 'rotation_axis_angle')}
    times = set(range(a, z + 1))
    for curve in iter_action_fcurves(action, armature):
        if curve.data_path not in paths:
            continue
        if curve.modifiers:
            raise ValueError("Bake rotation F-Curve modifiers before rotation repair.")
        for key in curve.keyframe_points:
            value = float(key.co.x)
            if not math.isfinite(value):
                raise ValueError("Rotation key times must be finite.")
            times.add(value)
    if len(times) * len(names) > 1_000_000:
        raise ValueError("Rotation repair exceeds the one-million bone-sample budget.")
    return names, a, z, sorted(times), paths


def _set_time(scene, value):
    integer = math.floor(value)
    scene.frame_set(integer, subframe=value - integer)


def _atomic_copy(context, armature, suffix):
    copied = data = action = None
    try:
        copied = armature.copy()
        data = armature.data.copy()
        copied.data = data
        action = _source(armature).copy()
        copied.animation_data.action = action
        copied.name = armature.name + suffix
        action.name = _source(armature).name + suffix
        context.collection.objects.link(copied)
        return copied
    except Exception:
        if copied is not None:
            bpy.data.objects.remove(copied, do_unlink=True)
        for collection, value in [(bpy.data.actions, action), (bpy.data.armatures, data)]:
            if value is not None and value.users == int(value.use_fake_user):
                value.use_fake_user = False
                collection.remove(value)
        raise


def _pose_quaternion(pose):
    if pose.rotation_mode == 'QUATERNION':
        value = tuple(pose.rotation_quaternion)
    elif pose.rotation_mode == 'AXIS_ANGLE':
        angle, *axis = pose.rotation_axis_angle
        if not all(math.isfinite(v) for v in (angle, *axis)):
            raise ValueError("Rotation channels must be finite.")
        if sum(v*v for v in axis) < 1e-20:
            if abs(angle) > 1e-10:
                raise ValueError("A nonzero axis-angle rotation needs a valid axis.")
            value = (1., 0., 0., 0.)
        else:
            value = tuple(Quaternion(axis, angle))
    else:
        if not all(math.isfinite(v) for v in pose.rotation_euler):
            raise ValueError("Rotation channels must be finite.")
        value = tuple(pose.rotation_euler.to_quaternion())
    return normalize(value)


def inspect_rotations(context, armature, bone_names=None):
    names, a, z, _times, _paths = _validate(armature, bone_names)
    scene = context.scene
    current, subframe = scene.frame_current, scene.frame_subframe
    values = {n: [] for n in names}
    try:
        for frame in range(a, z + 1):
            scene.frame_set(frame)
            for name in names:
                values[name].append(_pose_quaternion(armature.pose.bones[name]))
        fps = scene.render.fps / scene.render.fps_base
        tracks = {n: analyze_rotation_track(v, fps) for n, v in values.items()}
        return dict(schema='rotation-track-review-v1', frame_range=[a, z], fps=fps,
                    source_armature=armature.name, source_action=_source(armature).name,
                    bones=names, tracks=tracks, sample_ids_are_zero_based=True,
                    source_unchanged=True, automatically_confirmed_errors=0)
    finally:
        scene.frame_set(current, subframe=subframe)


def stabilize_rotation_representation(context, armature, bone_names=None):
    """Keep sampled poses, replacing selected rotation channels by continuous quats."""
    return _make_copy(context, armature, bone_names, None, None, False, 3.)


def repair_rotation_interval(context, armature, first_bad, last_bad, *, confirmed=False,
                             bone_names=None, max_seconds=3.0):
    return _make_copy(context, armature, bone_names, first_bad, last_bad, confirmed, max_seconds)


def _make_copy(context, armature, bone_names, first_bad, last_bad, confirmed, max_seconds):
    names, a, z, times, paths = _validate(armature, bone_names)
    source_action = _source(armature)
    scene = context.scene
    current, subframe = scene.frame_current, scene.frame_subframe
    old_active, selected = context.view_layer.objects.active, list(context.selected_objects)
    copied, meshes = None, []
    interval = first_bad is not None or last_bad is not None
    fps = scene.render.fps / scene.render.fps_base
    sampled = {n: {} for n in names}
    repairs = {}
    try:
        for frame in times:
            _set_time(scene, frame)
            for name in names:
                sampled[name][frame] = _pose_quaternion(armature.pose.bones[name])
        desired = {n: dict(v) for n, v in sampled.items()}
        if interval:
            if type(first_bad) is not int or type(last_bad) is not int:
                raise ValueError("Rotation interval frames must be integers.")
            # All bones validate before any Blender datablock is copied.
            for name in names:
                values = [sampled[name][i] for i in range(a, z + 1)]
                fixed, repairs[name] = repair_track(values, fps, first_bad-a, last_bad-a,
                    confirmed=confirmed, max_duration_seconds=max_seconds)
                desired[name].update({i: fixed[i-a] for i in range(first_bad, last_bad+1)})
                left, right = first_bad-1, last_bad+1
                q0, q1 = Quaternion(sampled[name][left]), Quaternion(sampled[name][right])
                if q0.dot(q1) < 0:
                    q1.negate()
                for t in times:
                    if left < t < right and t != int(t):
                        desired[name][t] = tuple(q0.slerp(q1, (t-left)/(right-left)))
        copied = _atomic_copy(context, armature, '_RotationRepaired' if interval else '_RotationContinuous')
        collection = action_fcurve_collection(copied.animation_data.action, copied)
        for curve in list(collection):
            if curve.data_path in paths:
                collection.remove(curve)
        for name in names:
            bone = copied.pose.bones[name]
            bone.rotation_mode = 'QUATERNION'
            rows, previous = [], None
            for t in times:
                value = normalize(desired[name][t])
                if previous is not None and sum(x*y for x, y in zip(previous, value)) < 0:
                    value = tuple(-v for v in value)
                rows.append(value)
                previous = value
            path = bone.path_from_id('rotation_quaternion')
            for component in range(4):
                try:
                    curve = collection.new(data_path=path, index=component, action_group=name)
                except TypeError:
                    curve = collection.new(data_path=path, index=component, group_name=name)
                curve.keyframe_points.add(len(times))
                for key, t, value in zip(curve.keyframe_points, times, rows):
                    key.co = (t, value[component])
                    key.interpolation = 'LINEAR'
                curve.update()
        context.view_layer.update()
        maximum = 0.
        for t in times:
            _set_time(scene, t)
            for name in names:
                error = distance_degrees(_pose_quaternion(copied.pose.bones[name]), desired[name][t])
                maximum = max(maximum, error)
                if error > .002:
                    raise ValueError("Rotation writeback does not match the requested pose.")
        meshes = _copy_meshes(context, armature, copied)
        for mesh in meshes:
            mesh.name = mesh.name.removesuffix('_ContactSolved') + '_RotationRepaired'
        report = dict(schema='rotation-interval-copy-v1', mode='CONFIRMED_INTERVAL' if interval else 'REPRESENTATION_ONLY',
            source_armature=armature.name, result_armature=copied.name,
            source_action=source_action.name, result_action=copied.animation_data.action.name,
            frame_range=[a, z], bad_frame_range=[first_bad, last_bad] if interval else None,
            trusted_frames=[first_bad-1, last_bad+1] if interval else None, fps=fps, bones=names,
            repairs=repairs, sampled_times=len(times), actual_writeback_max_error_degrees=maximum,
            linked_mesh_copies=[m.name for m in meshes], source_animation_unchanged=True,
            selected_rotation_channels_rebaked=True, output_rotation_mode='QUATERNION',
            outside_interval_integer_poses_preserved=True, original_rotation_key_times_sampled=True,
            unselected_channels_preserved=True, translation_and_scale_channels_preserved=True,
            outside_interval_subframe_interpolation_preserved=False,
            interpolation='normalized linear continuous-sign quaternion keys; shortest-path interval targets',
            inferred_correct_pose=False, automatically_confirmed_errors=0)
        for obj in context.selected_objects:
            obj.select_set(False)
        copied.select_set(True)
        context.view_layer.objects.active = copied
        return copied, report
    except Exception:
        for mesh in meshes:
            bpy.data.objects.remove(mesh, do_unlink=True)
        if copied is not None:
            discard_contact_copy(copied)
        for obj in context.selected_objects:
            obj.select_set(False)
        for obj in selected:
            obj.select_set(True)
        context.view_layer.objects.active = old_active
        raise
    finally:
        scene.frame_set(current, subframe=subframe)
