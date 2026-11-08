"""Non-destructive Blender Action adapter for explicitly authored contacts."""

import math
import time

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

from .animation_utils import action_fcurve_collection
from .contact_solve import Skeleton, SolverOptions, forward_kinematics, solve_contacts
from .logger import log_error
from .motion_cleanup import ROOT_NAMES, _copy_for_edit, _discard, _range, _source, _uniform_world_scale, leg_length


def _get(entry, name, default=None):
    return entry.get(name, default) if isinstance(entry, dict) else getattr(entry, name, default)


def _vector(value, field):
    value = tuple(value)
    if len(value) != 3 or not all(math.isfinite(v) for v in value):
        raise ValueError(f"Contact {field} must contain three finite values.")
    return value


def _ordered_bones(armature):
    roots = [b for b in armature.data.bones if b.parent is None]
    result = []

    def visit(bone):
        result.append(bone)
        for child in bone.children:
            visit(child)

    for bone in roots:
        visit(bone)
    if not result or len(result) != len(armature.data.bones):
        raise ValueError("Contact solving needs a finite armature hierarchy.")
    return result


def _entries(armature, entries, a, z):
    used, excluded = [], []
    if entries is None:
        raise ValueError("Add and confirm at least one contact in the selected frame range.")
    for index, entry in enumerate(entries):
        if not _get(entry, 'enabled', True) or not _get(entry, 'confirmed', False) or not _get(entry, 'target_is_captured', False):
            excluded.append(dict(index=index, reason='disabled_or_unconfirmed'))
            continue
        if _get(entry, 'owner_armature', '') != armature.name:
            raise ValueError("Capture contact anchors on the selected source armature first.")
        name = _get(entry, 'bone_name', '')
        if name not in armature.pose.bones:
            raise ValueError(f"Contact bone does not exist: {name}")
        first, last = _get(entry, 'start_frame'), _get(entry, 'end_frame')
        if type(first) is not int or type(last) is not int or first > last:
            raise ValueError("Contact intervals need ordered integer frames.")
        if last < a or first > z:
            excluded.append(dict(index=index, reason='outside_review_range'))
            continue
        mode = _get(entry, 'mode', 'POINT')
        if mode not in {'POINT', 'PLANE'}:
            raise ValueError("Contact mode must be POINT or PLANE.")
        normal = _vector(_get(entry, 'normal', (0., 0., 1.)), 'normal')
        if Vector(normal).length < 1e-10:
            raise ValueError("Contact normal must be nonzero.")
        weight = _get(entry, 'weight', 1.)
        if isinstance(weight, bool) or not math.isfinite(weight) or weight < 0:
            raise ValueError("Contact weight must be finite and nonnegative.")
        used.append(dict(index=index, joint=name, start=max(a, first)-a, end=min(z, last)-a,
            declared_frame_range=[first, last], local_point=_vector(_get(entry, 'local_point', (0., 0., 0.)), 'local point'),
            target=_vector(_get(entry, 'target', (0., 0., 0.)), 'target'), normal=normal, mode=mode, weight=weight))
    if not used or not any(c['weight'] > 0 for c in used):
        raise ValueError("Add and confirm at least one contact in the selected frame range.")
    return used, excluded


def _reference_length(armature, object_scale):
    try:
        return leg_length(armature)*object_scale, 'rest_thigh_knee_ankle_length'
    except ValueError:
        points = [tuple(p) for b in armature.data.bones for p in (b.head_local, b.tail_local)]
        length = float(np.ptp(np.array(points), axis=0).max())*object_scale
        if not math.isfinite(length) or length < 1e-8:
            raise ValueError("Contact solving needs a nonzero reference body length.")
        return length, 'maximum_rest_bone_extent'


def _sample(context, armature, bones, a, z):
    names = [b.name for b in bones]
    lookup = {n:i+1 for i, n in enumerate(names)}
    parents = [-1]+[lookup[b.parent.name] if b.parent else 0 for b in bones]
    count, joints = z-a+1, len(bones)+1
    if count*joints > 1_000_000:
        raise ValueError("Contact solving exceeds one million bone samples. Limit the frame range.")
    positions = np.zeros((count, joints, 3))
    worlds = np.zeros((count, joints, 4))
    worlds[:, 0, 0] = 1.
    local = np.zeros_like(worlds)
    local[:, 0, 0] = 1.
    offsets = np.zeros((count, joints, 3))
    locations = np.zeros((count, joints, 3))
    raw_rotations = {}
    object_matrices = []
    object_scale = None
    root_name = next((n for n in ROOT_NAMES if n in lookup), names[0])
    while armature.data.bones[root_name].parent:
        root_name = armature.data.bones[root_name].parent.name
    reference = lookup[root_name]
    for index, frame in enumerate(range(a, z+1)):
        context.scene.frame_set(frame)
        matrix = armature.matrix_world.copy()
        scale = _uniform_world_scale(matrix)
        if object_scale is None:
            object_scale = scale
        elif abs(scale-object_scale) > 1e-5*object_scale:
            raise ValueError("Bake animated object scale before motion audit/export.")
        object_matrices.append(matrix)
        for joint, name in enumerate(names, 1):
            pose = armature.pose.bones[name]
            if not all(math.isfinite(v) for row in pose.matrix for v in row):
                raise ValueError(f"Non-finite bone transform at frame {frame}: {name}")
            axes = pose.matrix.to_3x3()
            if (max(abs(axes.col[k].length-1.) for k in range(3)) > 1e-4
                    or max(abs(axes.col[i].dot(axes.col[j])) for i in range(3) for j in range(i)) > 1e-4
                    or axes.determinant() < .9999):
                raise ValueError("Bake bone scale and shear before contact solving.")
            transform = matrix@pose.matrix
            positions[index, joint] = transform.translation
            worlds[index, joint] = tuple(transform.to_quaternion().normalized())
            locations[index, joint] = tuple(pose.location)
            prop = {'QUATERNION':'rotation_quaternion', 'AXIS_ANGLE':'rotation_axis_angle'}.get(pose.rotation_mode, 'rotation_euler')
            raw_rotations.setdefault(name, []).append(tuple(getattr(pose, prop)))
        positions[index, 0] = positions[index, reference]
        for joint in range(1, joints):
            parent = parents[joint]
            pq, jq = Quaternion(worlds[index, parent]), Quaternion(worlds[index, joint])
            local[index, joint] = tuple(pq.inverted()@jq)
            offsets[index, joint] = pq.inverted()@Vector(positions[index, joint]-positions[index, parent])
    length, length_source = _reference_length(armature, object_scale)
    local /= np.linalg.norm(local, axis=2, keepdims=True)
    worlds /= np.linalg.norm(worlds, axis=2, keepdims=True)
    return dict(names=['__contact_world_reference__']+names, parents=parents, roots=positions[:, 0].copy(),
        local=local, offsets=offsets, world_positions=positions, world_quats=worlds,
        locations=locations, raw_rotations=raw_rotations, object_matrices=object_matrices,
        object_scale=object_scale, scale_world=length, scale_source=length_source)


def _write_samples(collection, path, values, frames, group, changed):
    for component in range(len(values[0])):
        curve = next((c for c in collection if c.data_path == path and c.array_index == component), None)
        if curve is None:
            try:
                curve = collection.new(data_path=path, index=component, action_group=group)
            except TypeError:
                curve = collection.new(data_path=path, index=component, group_name=group)
        retained = {}
        for key in curve.keyframe_points:
            sample = math.floor(key.co.x)-frames[0]
            if not 0 <= sample < len(changed) or not changed[sample]:
                retained[float(key.co.x)] = (tuple(key.co), tuple(key.handle_left), tuple(key.handle_right),
                    key.interpolation, key.handle_left_type, key.handle_right_type, key.easing,
                    key.amplitude, key.back, key.period, key.type)
        for index in reversed(range(len(curve.keyframe_points))):
            key = curve.keyframe_points[index]
            sample = math.floor(key.co.x)-frames[0]
            if 0 <= sample < len(changed) and changed[sample] and abs(key.co.x-round(key.co.x)) > 1e-5:
                curve.keyframe_points.remove(key, fast=True)
        existing = {float(k.co.x):k for k in curve.keyframe_points}
        missing = []
        for frame, value, change in zip(frames, values, changed):
            key = existing.get(float(frame))
            if key is None:
                missing.append((frame, value[component]))
            elif change:
                key.co.y = value[component]
                key.interpolation = 'LINEAR'
        del existing
        for frame, value in missing:
            key = curve.keyframe_points.insert(frame, value, options={'FAST'})
            key.interpolation = 'LINEAR'
        curve.update()
        # Blender's auto-handle update can reach untouched keys. Restore their
        # authored handles after sorting; the copied source remains untouched.
        for key in curve.keyframe_points:
            original = retained.get(float(key.co.x))
            if original is None:
                continue
            co, left, right, interpolation, left_type, right_type, easing, amplitude, back, period, kind = original
            key.co = co
            key.interpolation = interpolation
            key.easing, key.amplitude, key.back, key.period, key.type = easing, amplitude, back, period, kind
            key.handle_left_type, key.handle_right_type = left_type, right_type
            key.handle_left, key.handle_right = left, right


def _compatible_rotation(pose, quaternion, source):
    q = quaternion.copy()
    if pose.rotation_mode == 'QUATERNION':
        if q.dot(Quaternion(source)) < 0:
            q.negate()
        return tuple(q)
    if pose.rotation_mode != 'AXIS_ANGLE':
        return tuple(q.to_euler(pose.rotation_mode, Euler(source, pose.rotation_mode)))
    axis, angle = q.to_axis_angle()
    choices = []
    for sign in (-1., 1.):
        base = sign*angle
        k = round((source[0]-base)/(2*math.pi))
        value = (base+k*2*math.pi, *(sign*axis))
        choices.append(value)
    return min(choices, key=lambda value:sum((x-y)**2 for x,y in zip(value,source)))


def _copy_meshes(context, source, copied):
    meshes = []
    try:
        for obj in list(context.scene.objects):
            if obj.type != 'MESH' or not (obj.parent == source or any(m.type == 'ARMATURE' and m.object == source for m in obj.modifiers)):
                continue
            duplicate = obj.copy()
            meshes.append(duplicate)
            duplicate.name = obj.name+'_ContactSolved'
            if duplicate.parent == source:
                duplicate.parent = copied
            for modifier in duplicate.modifiers:
                if modifier.type == 'ARMATURE' and modifier.object == source:
                    modifier.object = copied
            context.collection.objects.link(duplicate)
    except Exception:
        for obj in meshes:
            bpy.data.objects.remove(obj, do_unlink=True)
        raise
    return meshes


def discard_contact_copy(copied):
    """Remove only the owned copy, including copied VMD fake-user Actions."""
    action_name = copied.animation_data.action.name if copied.animation_data and copied.animation_data.action else None
    data_name = copied.data.name
    _discard(copied)
    for collection, name in [(bpy.data.actions, action_name), (bpy.data.armatures, data_name)]:
        value = collection.get(name) if name else None
        if value is not None and value.users == int(value.use_fake_user):
            value.use_fake_user = False
            collection.remove(value)


def solve_contact_copy(context, armature, entries, *, max_root_L=.025, max_joint_degrees=3.,
                       iterations=6, transition_seconds=.15, tolerance_L=.005, start=None, end=None):
    started = time.perf_counter()
    source_action = _source(armature)
    a, z = _range(armature)
    a = a if start is None else max(a, int(start))
    z = z if end is None else min(z, int(end))
    if z < a:
        raise ValueError("The requested range does not overlap the active Action.")
    contacts, excluded = _entries(armature, entries, a, z)
    old_frame, old_subframe = context.scene.frame_current, context.scene.frame_subframe
    old_active = context.view_layer.objects.active
    copied, meshes = None, []
    try:
        samples = _sample(context, armature, _ordered_bones(armature), a, z)
        scale = samples['scale_world']
        skeleton = Skeleton(samples['parents'], samples['offsets'], samples['names'])
        prepared = []
        active_joints = set()
        for c in contacts:
            joint = samples['names'].index(c['joint'])
            entry = {k:c[k] for k in ['start', 'end', 'target', 'normal', 'mode', 'weight']}
            entry.update(joint=joint, local_point=np.array(c['local_point'])*samples['object_scale'])
            prepared.append(entry)
            ancestor = joint
            while ancestor > 0:
                active_joints.add(ancestor)
                ancestor = samples['parents'][ancestor]
        # Source-preserving VMD export patches only mapped source tracks. Keep
        # unsupported DOFs exact rather than silently losing edits on export.
        root_enabled = max_root_L > 0
        vmd_scope = None
        from .vmd_blender import SESSION_KEY, _session
        if source_action.get(SESSION_KEY):
            session, _motion, _raw = _session(armature)
            mapped = set(session['mapping'].values())
            omitted = [samples['names'][j] for j in sorted(active_joints) if samples['names'][j] not in mapped]
            active_joints = {j for j in active_joints if samples['names'][j] in mapped}
            root_enabled = root_enabled and all(samples['names'][j] in mapped
                for j in range(1,len(samples['names'])) if samples['parents'][j] == 0)
            vmd_scope = dict(mapped_rotation_bones_only=True, root_translation_enabled=root_enabled,
                             unmapped_rotation_bones_retained=omitted)
        protected = np.zeros(z-a+1, bool)
        jumps = np.flatnonzero(np.linalg.norm(np.diff(samples['roots'], axis=0), axis=1) > scale)+1
        for frame in jumps:
            protected[max(0, frame-2):min(len(protected), frame+3)] = True
        opt = SolverOptions(fps=context.scene.render.fps/context.scene.render.fps_base, scale=scale,
            max_root_shift=max_root_L*scale, max_joint_degrees=max_joint_degrees, iterations=iterations,
            contact_tolerance=tolerance_L*scale, transition_seconds=transition_seconds)
        roots, quats, solver = solve_contacts(skeleton, samples['roots'], samples['local'], prepared,
            options=opt, joint_indices=sorted(active_joints), protected=protected,
            root_translation_enabled=root_enabled)
        solver = dict(solver)
        for suffix in ('before', 'after'):
            field = 'max_error_'+suffix
            solver['max_contact_error_'+suffix] = max(
                (c[field] for c in solver['contacts'] if c.get(field) is not None), default=0.)
        positions, world_quats = forward_kinematics(skeleton, roots, quats)
        delta_angle = []
        for first, second in zip(samples['local'].reshape(-1,4), quats.reshape(-1,4)):
            dot = min(1., abs(float(np.dot(first, second))))
            delta_angle.append(2*math.acos(dot)*180/math.pi)
        maximum_angle = max(delta_angle, default=0.)
        maximum_root = float(np.linalg.norm(roots-samples['roots'], axis=1).max())/scale
        if maximum_angle > max_joint_degrees+1e-4 or maximum_root > max_root_L+1e-6:
            raise ValueError("Contact correction exceeds the selected change limits.")
        copied = _copy_for_edit(context, armature, '_ContactSolved')
        copied['bvh_cleanup_quality'] = 'authored_multicontact_spacetime'
        copied['bvh_contact_source_armature'] = armature.name
        copied['bvh_contact_source_action'] = source_action.name
        collection = action_fcurve_collection(copied.animation_data.action, copied)
        frames = list(range(a, z+1))
        changed_curves = 0
        for joint, name in enumerate(samples['names'][1:], 1):
            pose = copied.pose.bones[name]
            is_root = samples['parents'][joint] == 0
            rotation_mask = abs(np.sum(samples['local'][:,joint]*quats[:,joint],axis=1)) < 1-1e-12
            translation_mask = np.linalg.norm(roots-samples['roots'],axis=1) > 1e-12 if is_root else np.zeros(len(frames),bool)
            rotate_changed = np.any(rotation_mask)
            translate_changed = np.any(translation_mask)
            if not rotate_changed and not translate_changed:
                continue
            rotations, locations = [], []
            for index in range(len(frames)):
                transform = samples['object_matrices'][index]
                world = Matrix.LocRotScale(Vector(positions[index,joint]), Quaternion(world_quats[index,joint]),
                                          Vector((samples['object_scale'],)*3))
                target = transform.inverted()@world
                kwargs = {}
                if pose.bone.parent:
                    parent = samples['parents'][joint]
                    parent_world = Matrix.LocRotScale(Vector(positions[index,parent]), Quaternion(world_quats[index,parent]),
                                                     Vector((samples['object_scale'],)*3))
                    kwargs = dict(parent_matrix=transform.inverted()@parent_world,
                                  parent_matrix_local=pose.bone.parent.matrix_local)
                basis = pose.bone.convert_local_to_pose(target, pose.bone.matrix_local, invert=True, **kwargs)
                if not is_root and (basis.translation-Vector(samples['locations'][index,joint])).length > 1e-4*scale/samples['object_scale']:
                    raise ValueError("Bake nonstandard bone inheritance before contact solving.")
                rotations.append(_compatible_rotation(pose, basis.to_quaternion(), samples['raw_rotations'][name][index])
                    if rotation_mask[index] else samples['raw_rotations'][name][index])
                locations.append(tuple(basis.translation) if translation_mask[index] else tuple(samples['locations'][index,joint]))
            if rotate_changed:
                prop = {'QUATERNION':'rotation_quaternion', 'AXIS_ANGLE':'rotation_axis_angle'}.get(pose.rotation_mode,'rotation_euler')
                _write_samples(collection, pose.path_from_id(prop), rotations, frames, name, rotation_mask)
                changed_curves += len(rotations[0])
            if translate_changed:
                _write_samples(collection, pose.path_from_id('location'), locations, frames, name, translation_mask)
                changed_curves += 3
        # Evaluate the actual written Action, including Blender inheritance and slots.
        max_fk_error, max_rotation_error = 0., 0.
        worst_fk, worst_rotation = None, None
        for index, frame in enumerate(frames):
            context.scene.frame_set(frame)
            for joint, name in enumerate(samples['names'][1:],1):
                actual = copied.matrix_world@copied.pose.bones[name].head
                position_error = (actual-Vector(positions[index,joint])).length
                if position_error > max_fk_error:
                    max_fk_error, worst_fk = position_error, (frame, name)
                actual_rotation = (copied.matrix_world@copied.pose.bones[name].matrix).to_quaternion().normalized()
                difference = actual_rotation.inverted()@Quaternion(world_quats[index,joint])
                angular_error = 2*math.atan2(Vector(difference[1:]).length, abs(difference.w))*180/math.pi
                if angular_error > max_rotation_error:
                    max_rotation_error, worst_rotation = angular_error, (frame, name)
        if max_fk_error > max(1e-5*scale, 1e-6) or max_rotation_error > .002:
            log_error(f'Contact write mismatch: position={max_fk_error:.9g} at {worst_fk}; rotation={max_rotation_error:.9g}deg at {worst_rotation}; L={scale:.9g}')
            raise ValueError("The written Action did not match the contact solve. Bake the rig to FK first.")
        meshes = _copy_meshes(context, armature, copied)
        copied['bvh_cleanup_max_angle_degrees'] = maximum_angle
        copied['bvh_contact_max_root_shift_L'] = maximum_root
        context.view_layer.objects.active = copied
        copied.select_set(True)
        return copied, dict(schema='whole-body-contact-copy-v1', source_armature=armature.name,
            source_action=source_action.name, output_armature=copied.name,
            output_action=copied.animation_data.action.name, frame_range=[a,z],
            scale_world=scale, scale_source=samples['scale_source'], source_animation_unchanged=True,
            contact_tolerance_world=tolerance_L*scale, transition_seconds=transition_seconds,
            maximum_local_change_degrees=maximum_angle, maximum_root_shift_L=maximum_root,
            maximum_written_FK_error_world=max_fk_error, contacts_applied=len(prepared),
            maximum_written_rotation_error_degrees=max_rotation_error,
            contacts_excluded=excluded, contact_input=contacts, protected_discontinuity_frames=(jumps+a).tolist(),
            changed_curve_count=changed_curves, linked_mesh_copies=[m.name for m in meshes],
            mesh_geometry_shared=True, translation_scope='common world shift through top-level pose bones; other location tracks retained',
            vmd_export_scope=vmd_scope,
            solver=solver, elapsed_seconds=time.perf_counter()-started)
    except Exception:
        for obj in meshes:
            bpy.data.objects.remove(obj, do_unlink=True)
        if copied is not None:
            discard_contact_copy(copied)
        context.view_layer.objects.active = old_active
        raise
    finally:
        context.scene.frame_set(old_frame, subframe=old_subframe)
