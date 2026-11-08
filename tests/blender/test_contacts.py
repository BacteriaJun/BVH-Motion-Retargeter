"""Native contact-copy acceptance; generated controls, no private capture data.

Run with factory startup/disable-autoexec and -- --output NEW_DIRECTORY.
All changes and contact residuals are sampled independently from returned rigs.
"""

import argparse
import copy
import hashlib
import importlib.util
import json
import math
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bvh_to_mixamo.core import vmd_codec as codec
from bvh_to_mixamo.core.animation_utils import iter_action_fcurves
from bvh_to_mixamo.core.bvh_parser import import_bvh
from bvh_to_mixamo.core.contact_blender import solve_contact_copy
from bvh_to_mixamo.core.export_profiles import EXPORT_PROFILE_MIXAMO, export_armature_by_profile
from bvh_to_mixamo.core.vmd_blender import create_preview_armature, export_motion, import_motion

spec = importlib.util.spec_from_file_location("contact_fixture", ROOT / "tests/make_motion_fixture.py")
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def curves(rig):
    return sorted(
        (
            c.data_path,
            c.array_index,
            c.extrapolation,
            c.mute,
            tuple(
                (
                    tuple(k.co),
                    tuple(k.handle_left),
                    tuple(k.handle_right),
                    k.interpolation,
                    k.handle_left_type,
                    k.handle_right_type,
                )
                for k in c.keyframe_points
            ),
        )
        for c in iter_action_fcurves(rig.animation_data.action, rig)
    )


def scene_data():
    return tuple(
        tuple(sorted(x.as_pointer() for x in collection))
        for collection in [bpy.data.objects, bpy.data.armatures, bpy.data.actions]
    )


def root_name(rig):
    return next(b.name for b in rig.data.bones if b.parent is None)


def independent_scale(rig):
    """Rest thigh+knee length, with actual positive uniform object scale."""
    lengths = []
    for side in ["Left", "Right"]:
        names = [side + part for part in ["UpLeg", "Leg", "Foot"]]
        if not all(n in rig.data.bones for n in names):
            names = ["mixamorig:" + n for n in names]
        if all(n in rig.data.bones for n in names):
            a, b, c = [rig.data.bones[n].head_local for n in names]
            lengths.append((a - b).length + (b - c).length)
    if not lengths:
        for side in ["左", "右"]:
            names = [side + part for part in ["足", "ひざ", "足首"]]
            if all(n in rig.data.bones for n in names):
                a, b, c = [rig.data.bones[n].head_local for n in names]
                lengths.append((a - b).length + (b - c).length)
    assert lengths, "QA needs an explicitly recognized rest leg chain"
    axes = [rig.matrix_world.to_3x3().col[i].length for i in range(3)]
    assert min(axes) > 0 and max(axes) - min(axes) <= 1e-5 * max(axes)
    return sum(lengths) / len(lengths) * sum(axes) / 3


def point_at(rig, bone_name, local_point, frame):
    old, sub = bpy.context.scene.frame_current, bpy.context.scene.frame_subframe
    try:
        bpy.context.scene.frame_set(int(frame), subframe=float(frame) - int(frame))
        return rig.matrix_world @ (rig.pose.bones[bone_name].matrix @ Vector(local_point))
    finally:
        bpy.context.scene.frame_set(old, subframe=sub)


def samples(rig, frames):
    old, sub = bpy.context.scene.frame_current, bpy.context.scene.frame_subframe
    values = []
    try:
        for frame in frames:
            bpy.context.scene.frame_set(int(frame), subframe=float(frame) - int(frame))
            values.append(
                {
                    b.name: dict(
                        q=tuple(b.matrix_basis.to_quaternion().normalized()),
                        location=tuple(b.location),
                        rotation_mode=b.rotation_mode,
                        raw_rotation=tuple(b.rotation_quaternion)
                        if b.rotation_mode == "QUATERNION"
                        else tuple(b.rotation_axis_angle)
                        if b.rotation_mode == "AXIS_ANGLE"
                        else tuple(b.rotation_euler),
                        world=tuple(rig.matrix_world @ b.head),
                    )
                    for b in rig.pose.bones
                }
            )
    finally:
        bpy.context.scene.frame_set(old, subframe=sub)
    return values


def compare_all(source, output, frames, *, max_root_L, max_joint_degrees, scale=None):
    scale = independent_scale(source) if scale is None else scale
    a, b = samples(source, frames), samples(output, frames)
    maximum = root_max = 0.0
    worst = None
    for frame, old, new in zip(frames, a, b):
        assert set(old) == set(new)
        for name in old:
            qa, qb = old[name]["q"], new[name]["q"]
            norm = math.sqrt(sum(x * x for x in qa) * sum(x * x for x in qb))
            dot = min(1.0, max(0.0, abs(sum(x * y for x, y in zip(qa, qb))) / norm))
            angle = math.degrees(2 * math.acos(dot))
            if angle > maximum:
                maximum, worst = angle, (frame, name)
        root_max = max(root_max, math.dist(old[root_name(source)]["world"], new[root_name(source)]["world"]) / scale)
    # Blender single-precision pose evaluation, not a relaxed user budget.
    assert maximum <= max_joint_degrees + 0.002, (maximum, max_joint_degrees, worst)
    assert root_max <= max_root_L + 2e-5, (root_max, max_root_L)
    return (
        dict(
            all_frames=len(a),
            all_joints=len(source.pose.bones),
            maximum_local_change_degrees=maximum,
            worst_frame_joint=worst,
            maximum_root_shift_L=root_max,
        ),
        a,
        b,
    )


def independent_contact_max(rig, entries):
    errors = []
    for entry in entries:
        if not entry.get("enabled", True) or not entry.get("confirmed", False):
            continue
        target = Vector(entry["target"])
        normal = Vector(entry.get("normal", (0, 0, 1))).normalized()
        for frame in range(entry["start_frame"], entry["end_frame"] + 1):
            delta = point_at(rig, entry["bone_name"], entry.get("local_point", (0, 0, 0)), frame) - target
            errors.append(abs(delta.dot(normal)) if entry.get("mode", "POINT") == "PLANE" else delta.length)
    return max(errors, default=0.0)


def contact(rig, bone, start=1, end=61, *, local_point=(0, 0, 0), anchor_frame=1, mode="POINT", normal=(0, 0, 1)):
    return dict(
        bone_name=bone,
        start_frame=start,
        end_frame=end,
        mode=mode,
        local_point=list(local_point),
        target=list(point_at(rig, bone, local_point, anchor_frame)),
        normal=list(normal),
        weight=1.0,
        enabled=True,
        confirmed=True,
        target_is_captured=True,
        owner_armature=rig.name,
        anchor_frame=anchor_frame,
    )


def invoke(rig, entries, source_path=None, **options):
    action = rig.animation_data.action
    original = curves(rig)
    before = digest(source_path) if source_path else None
    frame, sub = bpy.context.scene.frame_current, bpy.context.scene.frame_subframe
    output, report = solve_contact_copy(bpy.context, rig, entries, **options)
    assert output is not rig and output.data is not rig.data
    assert output.animation_data.action is not action
    assert rig.animation_data.action is action and curves(rig) == original
    assert bpy.context.scene.frame_current == frame and abs(bpy.context.scene.frame_subframe - sub) < 1e-7
    if source_path:
        assert digest(source_path) == before
    assert report["schema"] == "whole-body-contact-copy-v1" and report["source_animation_unchanged"]
    return output, report


def create_rig(directory, name, *, slide=False, normal=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = directory / (name + ".bvh")
    fixture.write_fixture(path)
    hierarchy, motion = path.read_text().split("MOTION", 1)
    lines = motion.strip().splitlines()
    for i in range(61):
        row = [float(v) for v in lines[i + 2].split()]
        row[:] = [0.0] * len(row)
        phase = 2 * math.pi * i / 60
        row[:3] = [
            (0.06 if slide else 0.0108) * math.sin(phase),
            1.0 + (0.0108 * math.sin(phase) if slide else 0.0),
            0.0,
        ]
        if normal:
            row[0] = 0.1 * math.sin(phase)
            row[1] = 1.0 + 0.2 * max(0.0, math.sin(phase))
            row[3:6] = [i * 6.0, 0.0, 0.0]
        lines[i + 2] = " ".join(f"{v:.10f}" for v in row)
    path.write_text(hierarchy + "MOTION\n" + "\n".join(lines) + "\n")
    rig, _ = import_bvh(str(path), True)
    assert rig is not None
    bpy.context.scene.frame_set(17, subframe=0.375)
    return rig, path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    args.output.mkdir(parents=True, exist_ok=True)
    directory = args.output
    results = []

    def run(name, function):
        try:
            results.append(dict(id=name, passed=True, detail=function() or {}))
        except Exception as exc:
            results.append(dict(id=name, passed=False, error=str(exc), traceback=traceback.format_exc()))
        print(name, results[-1]["passed"], results[-1].get("error", ""), flush=True)

    def inert():
        rig, path = create_rig(directory, "normal_no_contact", normal=True)
        original, sha = curves(rig), digest(path)
        entry = contact(rig, "LeftFoot")
        entry["confirmed"] = False
        for records in [None, [], [entry]]:
            before = scene_data()
            try:
                solve_contact_copy(bpy.context, rig, records)
            except ValueError:
                pass
            else:
                raise AssertionError("No confirmed contact created an output")
            assert before == scene_data() and curves(rig) == original and digest(path) == sha
        return dict(no_automatic_support=True, legal_flight_and_turn_source_unchanged=True)

    def fullrange():
        rig, path = create_rig(directory, "two_points")
        entries = [contact(rig, n) for n in ["LeftFoot", "RightFoot"]]
        before = independent_contact_max(rig, entries)
        L = independent_scale(rig)
        output, report = invoke(rig, entries, path, max_joint_degrees=0.0, transition_seconds=0.0)
        detail, a, b = compare_all(rig, output, list(range(1, 62)), max_root_L=0.025, max_joint_degrees=0.0)
        after = independent_contact_max(output, entries)
        assert before > 0.009 * L and after < before and after <= 0.0051 * L, (before, after, L)
        assert all(x[n]["raw_rotation"] == y[n]["raw_rotation"] for x, y in zip(a, b) for n in x)
        detail.update(before=before, after=after, report_schema=report["schema"], two_points=True)
        return detail

    def rest_transform():
        rig, path = create_rig(directory, "transformed_nonzero_site")
        rig.rotation_euler = (0.31, -0.27, 0.46)
        rig.location = (2.0, -3.0, 1.0)
        rig.scale = (2.0, 2.0, 2.0)
        bpy.context.view_layer.update()
        mesh_data = bpy.data.meshes.new("Contact_QA_triangle")
        head = rig.data.bones[root_name(rig)].head_local
        mesh_data.from_pydata([tuple(head + Vector(v)) for v in [(0, 0, 0), (0.1, 0, 0), (0, 0.1, 0)]], [], [(0, 1, 2)])
        mesh = bpy.data.objects.new("Contact_QA_skin", mesh_data)
        bpy.context.collection.objects.link(mesh)
        mesh.matrix_world = rig.matrix_world.copy()
        group = mesh.vertex_groups.new(name=root_name(rig))
        group.add([0, 1, 2], 1.0, "REPLACE")
        original_modifier = mesh.modifiers.new("Contact_QA_armature", "ARMATURE")
        original_modifier.object = rig
        local = (0.03, -0.02, 0.04)
        entries = [contact(rig, "LeftFoot", local_point=local)]
        output, report = invoke(rig, entries, path, transition_seconds=0.0)
        detail, _a, _b = compare_all(rig, output, list(range(1, 62)), max_root_L=0.025, max_joint_degrees=3.0)
        before, after = independent_contact_max(rig, entries), independent_contact_max(output, entries)
        assert after < before and after <= 0.0051 * independent_scale(rig), (before, after)
        assert abs(report["scale_world"] - independent_scale(rig)) <= 1e-5 * report["scale_world"]
        linked = report["linked_mesh_copies"]
        assert len(linked) == 1
        copied_mesh = bpy.data.objects[linked[0]]
        assert copied_mesh is not mesh and copied_mesh.data is mesh.data
        assert original_modifier.object is rig
        assert any(m.type == "ARMATURE" and m.object is output for m in copied_mesh.modifiers)
        assert not any(m.type == "ARMATURE" and m.object is rig for m in copied_mesh.modifiers)

        def world_vertices(obj, frames):
            old, sub = bpy.context.scene.frame_current, bpy.context.scene.frame_subframe
            result = []
            try:
                for frame in frames:
                    bpy.context.scene.frame_set(int(frame), subframe=float(frame) - int(frame))
                    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
                    data = evaluated.to_mesh()
                    try:
                        result.append([tuple(evaluated.matrix_world @ v.co) for v in data.vertices])
                    finally:
                        evaluated.to_mesh_clear()
            finally:
                bpy.context.scene.frame_set(old, subframe=sub)
            return result

        expected_mesh = world_vertices(copied_mesh, range(1, 62))
        fbx = directory / "contact_copy_with_skin.fbx"
        export_armature_by_profile(output, str(fbx), EXPORT_PROFILE_MIXAMO, include_mesh=True)
        old_objects = {o.as_pointer() for o in bpy.data.objects}
        bpy.ops.object.select_all(action="DESELECT")
        bpy.ops.import_scene.fbx(filepath=str(fbx), use_anim=True, anim_offset=0.0, automatic_bone_orientation=False)
        imported = [o for o in bpy.data.objects if o.as_pointer() not in old_objects]
        imported_rigs = [o for o in imported if o.type == "ARMATURE"]
        imported_meshes = [o for o in imported if o.type == "MESH"]
        assert len(imported_rigs) == len(imported_meshes) == 1, [(o.name, o.type) for o in imported]
        loaded_mesh, loaded_rig = imported_meshes[0], imported_rigs[0]
        assert len(loaded_mesh.data.vertices) == 3 and len(loaded_mesh.data.polygons) == 1
        assert loaded_mesh.vertex_groups and all(v.groups for v in loaded_mesh.data.vertices)
        assert any(m.type == "ARMATURE" and m.object is loaded_rig for m in loaded_mesh.modifiers)
        start, end = loaded_rig.animation_data.action.frame_range
        assert round(end - start) + 1 == 61
        actual_mesh = world_vertices(loaded_mesh, [start + i for i in range(61)])
        mesh_error = max(math.dist(x, y) for a, b in zip(expected_mesh, actual_mesh) for x, y in zip(a, b))
        assert mesh_error <= 2e-5 * max(1.0, independent_scale(rig)), mesh_error
        assert copied_mesh.data is mesh.data and original_modifier.object is rig
        detail.update(
            nonzero_bone_local_point=list(local),
            nonidentity_world_transform=True,
            before=before,
            after=after,
            contact_copy_mesh_data_shared=True,
            copied_modifier_points_to_output=True,
            original_modifier_retained=True,
            FBX_reimport_weighted_mesh_vertices=3,
            FBX_mesh_all61_frames_max_world_error=mesh_error,
        )
        return detail

    def plane_slide():
        rig, path = create_rig(directory, "plane_slide", slide=True)
        entries = [contact(rig, "LeftFoot", mode="PLANE")]
        output, _ = invoke(rig, entries, path, max_joint_degrees=0.0, transition_seconds=0.0)
        detail, a, b = compare_all(rig, output, list(range(1, 62)), max_root_L=0.025, max_joint_degrees=0.0)
        root = root_name(rig)
        tangent = max(
            math.hypot(x[root]["world"][0] - y[root]["world"][0], x[root]["world"][1] - y[root]["world"][1])
            for x, y in zip(a, b)
        )
        assert tangent <= 2e-5 * independent_scale(rig), tangent
        assert independent_contact_max(output, entries) < independent_contact_max(rig, entries)
        detail.update(tangential_source_slide_retained=True, max_tangent_delta=tangent)
        return detail

    def boundaries():
        rig, path = create_rig(directory, "selected_range")
        entries = [contact(rig, "LeftFoot", 15, 45, anchor_frame=30)]
        output, report = invoke(rig, entries, path, start=20, end=40, transition_seconds=0.15)
        detail, a, b = compare_all(rig, output, list(range(1, 62)), max_root_L=0.025, max_joint_degrees=3.0)
        for frame, x, y in zip(range(1, 62), a, b):
            if not 20 <= frame <= 40:
                assert all(
                    x[n]["location"] == y[n]["location"] and x[n]["raw_rotation"] == y[n]["raw_rotation"] for n in x
                ), frame
        assert report["frame_range"] == [20, 40]
        detail.update(outside_selected_range_exact=True, inclusive_selected_range=[20, 40])
        # Whole Action solve with a local contact must also retain authored
        # fractional/Bezier keys outside that contact, not just selected-range ends.
        rig, path = create_rig(directory, "contact_union_boundary")
        root = rig.pose.bones[root_name(rig)]
        path_name = root.path_from_id("location")
        curve = next(
            c
            for c in iter_action_fcurves(rig.animation_data.action, rig)
            if c.data_path == path_name and c.array_index == 0
        )
        key = curve.keyframe_points.insert(5.5, 0.003)
        key.interpolation = "BEZIER"
        curve.update()

        def outside_keys(armature):
            c = next(
                c
                for c in iter_action_fcurves(armature.animation_data.action, armature)
                if c.data_path == path_name and c.array_index == 0
            )
            return [
                (
                    tuple(k.co),
                    tuple(k.handle_left),
                    tuple(k.handle_right),
                    k.interpolation,
                    k.handle_left_type,
                    k.handle_right_type,
                )
                for k in c.keyframe_points
                if k.co.x < 15 or k.co.x > 45
            ]

        protected_keys = outside_keys(rig)
        output, _ = invoke(
            rig,
            [contact(rig, "LeftFoot", 15, 45, anchor_frame=30)],
            path,
            max_joint_degrees=0.0,
            transition_seconds=0.15,
        )
        full, old, new = compare_all(rig, output, list(range(1, 62)), max_root_L=0.025, max_joint_degrees=0.0)
        for frame, x, y in zip(range(1, 62), old, new):
            if frame < 15 or frame > 45:
                assert x == y, ("outside_contact_union_changed", frame)
        returned_keys = outside_keys(output)
        (directory / "outside_contact_key_metadata.json").write_text(
            json.dumps(
                dict(
                    source=protected_keys,
                    output=returned_keys,
                    fields=[
                        "co",
                        "handle_left",
                        "handle_right",
                        "interpolation",
                        "handle_left_type",
                        "handle_right_type",
                    ],
                ),
                indent=2,
            )
            + "\n"
        )
        assert returned_keys == protected_keys, "Outside contact fractional/Bezier metadata changed"
        detail["full_action_local_contact_outside_preserved"] = full
        return detail

    def conflict_and_invalid():
        rig, path = create_rig(directory, "conflicts")
        one = contact(rig, "LeftFoot")
        two = copy.deepcopy(one)
        two["target"][0] += 0.25 * independent_scale(rig)
        original = curves(rig)
        sha = digest(path)
        before_conflict = scene_data()
        try:
            output, report = invoke(rig, [one, two], path, transition_seconds=0.0)
        except ValueError as exc:
            assert any(
                word in str(exc).lower()
                for word in ["conflict", "infeasible", "incompatible", "cannot satisf", "overlap"]
            ), str(exc)
            assert scene_data() == before_conflict
            conflict = "explicit_refusal"
        else:
            compare_all(rig, output, list(range(1, 62)), max_root_L=0.025, max_joint_degrees=3.0)
            assert independent_contact_max(output, [one, two]) > 0.005 * independent_scale(rig)
            assert report["solver"]["contact_tolerance_satisfied"] is False
            conflict = "bounded_candidate_explicitly_unsatisfied"
        for key, value in [
            ("owner_armature", "WRONG_ARMATURE"),
            ("bone_name", "MISSING_BONE"),
            ("target", [float("nan"), 0.0, 0.0]),
        ]:
            entry = copy.deepcopy(one)
            entry[key] = value
            before = scene_data()
            try:
                solve_contact_copy(bpy.context, rig, [entry])
            except ValueError:
                pass
            else:
                raise AssertionError("Invalid binding/numeric contact accepted: " + key)
            assert before == scene_data() and curves(rig) == original
        assert digest(path) == sha
        return dict(conflict_policy=conflict, invalid_binding_rollback=True)

    def zero_budget():
        rig, path = create_rig(directory, "zero_budget")
        output, report = invoke(
            rig, [contact(rig, "LeftFoot")], path, max_root_L=0.0, max_joint_degrees=0.0, transition_seconds=0.0
        )
        detail, a, b = compare_all(rig, output, list(range(1, 62)), max_root_L=0.0, max_joint_degrees=0.0)
        assert a == b, "Zero total budget changed evaluated channels"
        assert report["solver"]["contact_tolerance_satisfied"] is False
        return detail

    def vmd_nonroot_translation():
        cases = []
        for mapped_root in [True, False]:
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bones = []
            for frame in range(61):
                tracks = [
                    ("センター", (0.05 * math.sin(frame / 10), 0.0, 0.0)),
                    ("グルーブ", (0.0, 0.03 * math.cos(frame / 11), 0.0)),
                    ("左足首", (0.0, 0.0, 0.0)),
                    ("右足首", (0.0, 0.0, 0.0)),
                ]
                if mapped_root:
                    tracks.insert(0, ("全ての親", (0.0, 0.0, 0.0)))
                for name, position in tracks:
                    bones.append(codec.BoneFrame(name, frame, position))
            motion = codec.Motion(
                model_name="Contact QA",
                bones=bones,
                morphs=[codec.MorphFrame("笑い", 7, 0.3)],
                opaque_tail=b"CONTACT_QA_UNKNOWN_TAIL",
            )
            suffix = "mapped_root" if mapped_root else "unmapped_root"
            path = directory / ("contact_source_" + suffix + ".vmd")
            codec.write_vmd(path, motion, overwrite=True)
            # VMD payload stores float32; compare preservation to actual source
            # bytes after decoding rather than the unrounded constructor floats.
            motion = codec.read_vmd(path)
            rig = create_preview_armature(bpy.context, motion)
            import_motion(bpy.context, path, rig)
            bpy.context.scene.frame_set(17, subframe=0.375)
            output, report = invoke(rig, [contact(rig, "左足首")], path, transition_seconds=0.0)
            scope = report["vmd_export_scope"]
            assert scope["mapped_rotation_bones_only"] and scope["root_translation_enabled"] == mapped_root
            detail, old, updated = compare_all(
                rig, output, list(range(1, 62)), max_root_L=0.025 if mapped_root else 0.0, max_joint_degrees=3.0
            )
            root = root_name(rig)
            assert all(x[n]["location"] == y[n]["location"] for x, y in zip(old, updated) for n in x if n != root)
            outpath = directory / ("contact_edited_" + suffix + ".vmd")
            export_motion(bpy.context, outpath, output, overwrite=True)
            parsed = codec.read_vmd(outpath)
            assert parsed.morphs == motion.morphs and parsed.opaque_tail == motion.opaque_tail
            reloaded = create_preview_armature(bpy.context, parsed)
            import_motion(bpy.context, outpath, reloaded)
            loaded_samples = samples(reloaded, list(range(1, 62)))
            maximum_world = max(
                math.dist(expected[name]["world"], actual[name]["world"])
                for expected, actual in zip(updated, loaded_samples)
                for name in expected
            )
            assert maximum_world <= 2e-5 * max(1.0, independent_scale(output)), maximum_world
            detail.update(
                center_groove_nonroot_translation_exact=True,
                VMD_nonbone_sections_retained=True,
                VMD_reimport_all_bone_world_error=maximum_world,
                source_root_track_present=mapped_root,
                vmd_export_scope=scope,
            )
            cases.append(detail)
        return {"mapped_and_unmapped_root_cases": cases}

    for name, function in [
        ("inert_unknown_no_automatic_support", inert),
        ("two_point_full_original_range_root_only", fullrange),
        ("rest_transform_uniform_scale_nonzero_material_point", rest_transform),
        ("plane_normal_correction_preserves_tangential_slide", plane_slide),
        ("inclusive_selected_range_and_outside_exact", boundaries),
        ("conflicting_invalid_binding_atomic_source_preservation", conflict_and_invalid),
        ("zero_root_and_joint_budget_preservation", zero_budget),
        ("VMD_nonroot_center_groove_translations_and_export", vmd_nonroot_translation),
    ]:
        run(name, function)
    report = dict(
        blender_version=bpy.app.version_string,
        checks=results,
        passed=sum(r["passed"] for r in results),
        total=len(results),
        scope="Generated native contact-copy contract, original-frame independent geometry and source preservation; not real-capture truth.",
        source_hashes={
            name: digest(ROOT / "bvh_to_mixamo/core" / name) for name in ["contact_blender.py", "contact_solve.py"]
        },
    )
    (directory / "contact_verification.json").write_text(json.dumps(report, indent=2) + "\n")
    assert report["passed"] == report["total"], [(r["id"], r.get("error")) for r in results if not r["passed"]]


if __name__ == "__main__":
    main()
