"""Native rotation-interval repair contracts, using generated motion only.

Run Blender --background --factory-startup --disable-autoexec --python FILE
-- --output DIR. Synthetic truth verifies removal of a declared corrupt loop;
this is separate from capture-quality assessment or automatic classification.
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
from mathutils import Euler, Quaternion, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bvh_to_mixamo.core import vmd_codec as codec
from bvh_to_mixamo.core.animation_utils import (
    action_fcurve_collection,
    iter_action_fcurves,
    set_pose_bone_selected,
)
from bvh_to_mixamo.core.armature_utils import process_bones
from bvh_to_mixamo.core.bone_mapping import get_default_mapping
from bvh_to_mixamo.core.bvh_parser import import_bvh
from bvh_to_mixamo.core.export_profiles import EXPORT_PROFILE_MIXAMO, export_armature_by_profile
from bvh_to_mixamo.core.motion_math import distance_degrees
from bvh_to_mixamo.core.rotation_repair_blender import repair_rotation_interval, stabilize_rotation_representation
from bvh_to_mixamo.core.vmd_blender import create_preview_armature, export_motion, import_motion

spec = importlib.util.spec_from_file_location("rotation_interval_fixture", ROOT / "tests/make_motion_fixture.py")
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
ARM = "mixamorig:LeftArm"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def curves(rig, excluded_rotation_bones=()):
    paths = {
        rig.pose.bones[name].path_from_id(prop)
        for name in excluded_rotation_bones
        for prop in ["rotation_euler", "rotation_quaternion", "rotation_axis_angle"]
    }
    return sorted(
        (c.data_path, c.array_index, c.extrapolation, c.mute,
         tuple((tuple(k.co), tuple(k.handle_left), tuple(k.handle_right), k.interpolation,
                k.handle_left_type, k.handle_right_type, k.easing, k.type)
               for k in c.keyframe_points))
        for c in iter_action_fcurves(rig.animation_data.action, rig) if c.data_path not in paths
    )


def scene_data():
    return tuple(tuple(sorted(x.as_pointer() for x in collection))
                 for collection in [bpy.data.objects, bpy.data.armatures, bpy.data.actions])


def channels(rig, frame):
    integer = math.floor(frame)
    bpy.context.scene.frame_set(integer, subframe=frame - integer)
    return {b.name: dict(q=tuple(b.matrix_basis.to_quaternion().normalized()),
                         location=tuple(b.location), scale=tuple(b.scale),
                         world=tuple(rig.matrix_world @ b.head)) for b in rig.pose.bones}


def sample(rig, frames):
    old, sub = bpy.context.scene.frame_current, bpy.context.scene.frame_subframe
    try:
        return [channels(rig, frame) for frame in frames]
    finally:
        bpy.context.scene.frame_set(old, subframe=sub)


def replace_rotation(rig, name, mode, values):
    action = rig.animation_data.action
    collection = action_fcurve_collection(action, rig)
    bone = rig.pose.bones[name]
    paths = {bone.path_from_id(prop) for prop in ["rotation_euler", "rotation_quaternion", "rotation_axis_angle"]}
    for curve in list(collection):
        if curve.data_path in paths:
            collection.remove(curve)
    bone.rotation_mode = mode
    prop = "rotation_quaternion" if mode == "QUATERNION" else "rotation_euler"
    for frame, rotation in values:
        setattr(bone, prop, rotation)
        bone.keyframe_insert(prop, frame=frame, group=name)
    for curve in collection:
        if curve.data_path == bone.path_from_id(prop):
            for key in curve.keyframe_points:
                key.interpolation = "LINEAR"
            curve.update()


def clean_angle(frame):
    return 0.2 + 0.005 * frame


def corrupted_angle(frame):
    return clean_angle(frame) + 2 * math.pi * min(1.0, max(0.0, (frame - 10) / 20))


def create_rig(directory, name, mode="XYZ"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = directory / (name + ".bvh")
    fixture.write_fixture(path)
    rig, _fps = import_bvh(str(path), True)
    process_bones(rig, get_default_mapping())
    values = [(f, (0.0, 0.0, corrupted_angle(f))) for f in range(1, 62)]
    if mode == "QUATERNION":
        values = [(f, tuple(Euler(value, "XYZ").to_quaternion())) for f, value in values]
    replace_rotation(rig, ARM, mode, values)
    # Explicit selected-bone location/scale curves must remain exact too.
    bone = rig.pose.bones[ARM]
    for frame in [1, 7.25, 30, 61]:
        bone.location = (0.0, 0.0001 * frame, 0.0)
        bone.scale = (1.0, 1.0, 1.0)
        bone.keyframe_insert("location", frame=frame, group=ARM)
        bone.keyframe_insert("scale", frame=frame, group=ARM)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 61
    bpy.context.scene.frame_set(17, subframe=0.375)
    return rig, path


def invoke(rig, names, first=11, last=29, *, representation_only=False):
    original_action = rig.animation_data.action
    original_curves = curves(rig)
    protected_curves = curves(rig, names)
    old_frame, old_sub = bpy.context.scene.frame_current, bpy.context.scene.frame_subframe
    before = sample(rig, range(1, 62))
    if representation_only:
        output, report = stabilize_rotation_representation(bpy.context, rig, bone_names=names)
    else:
        output, report = repair_rotation_interval(bpy.context, rig, first, last, confirmed=True, bone_names=names)
    assert output is not rig and output.data is not rig.data
    assert output.animation_data.action is not original_action
    assert rig.animation_data.action is original_action and curves(rig) == original_curves
    assert curves(output, names) == protected_curves, "Nonselected rotation or location/scale key metadata changed"
    assert bpy.context.scene.frame_current == old_frame and abs(bpy.context.scene.frame_subframe - old_sub) < 1e-7
    assert report["schema"] == "rotation-interval-copy-v1"
    after = sample(output, range(1, 62))
    outside_max = 0.0
    for frame, old, new in zip(range(1, 62), before, after):
        for name in old:
            assert old[name]["location"] == new[name]["location"]
            assert old[name]["scale"] == new[name]["scale"]
            if name not in names:
                assert old[name]["q"] == new[name]["q"], (frame, name)
            elif representation_only or not first <= frame <= last:
                outside_max = max(outside_max, distance_degrees(old[name]["q"], new[name]["q"]))
    assert outside_max < 0.002, outside_max
    return output, report, outside_max


def world_vertices(obj, frames):
    old, sub = bpy.context.scene.frame_current, bpy.context.scene.frame_subframe
    result = []
    try:
        for frame in frames:
            bpy.context.scene.frame_set(math.floor(frame), subframe=frame - math.floor(frame))
            evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            data = evaluated.to_mesh()
            try:
                result.append([tuple(evaluated.matrix_world @ v.co) for v in data.vertices])
            finally:
                evaluated.to_mesh_clear()
        return result
    finally:
        bpy.context.scene.frame_set(old, subframe=sub)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    directory = args.output.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    results = []

    def run(name, function):
        try:
            detail = function() or {}
            results.append(dict(id=name, passed=True, detail=detail))
        except Exception as exc:
            results.append(dict(id=name, passed=False, error=str(exc), traceback=traceback.format_exc()))
        print(name, results[-1]["passed"], results[-1].get("error", ""), flush=True)

    def euler_loop():
        rig, path = create_rig(directory, "Euler360")
        source_sha = digest(path)
        rig.location = (2.0, -3.0, 1.0)
        rig.rotation_euler = (0.31, -0.27, 0.46)
        rig.scale = (1.3,) * 3
        bpy.context.view_layer.update()
        output, report, outside_max = invoke(rig, [ARM])
        assert output.pose.bones[ARM].rotation_mode == "QUATERNION"
        frames = [10 + i / 4 for i in range(81)]
        samples = sample(output, frames)
        errors = [distance_degrees(value[ARM]["q"], tuple(Euler((0.0, 0.0, clean_angle(frame)), "XYZ").to_quaternion()))
                  for frame, value in zip(frames, samples)]
        maximum = max(errors)
        assert maximum < 0.002, (maximum, frames[errors.index(maximum)])
        path_before = sum(distance_degrees(a[ARM]["q"], b[ARM]["q"]) for a, b in zip(sample(rig, range(10, 31)), sample(rig, range(11, 32))))
        path_after = sum(distance_degrees(a[ARM]["q"], b[ARM]["q"]) for a, b in zip(samples, samples[1:]))
        assert path_before > 350.0 and path_after < 6.0, (path_before, path_after)
        assert digest(path) == source_sha
        return dict(synthetic_truth=True, declared_corrupt_Euler_full_turn_removed=True,
                    quarter_frame_boundaries_tested=81, known_clean_max_error_degrees=maximum,
                    outside_integer_rotation_error_degrees=outside_max,
                    source_and_all_nonrotation_curve_metadata_preserved=True,
                    source_Euler_right_boundary_keeps_360_branch=True,
                    source_relative_large_edit_is_explicit=True,
                    repair_report=report)

    def quaternion_sign():
        rig, _path = create_rig(directory, "QuaternionSign", mode="QUATERNION")
        q = Quaternion((1.0, 0.3, -0.2, 0.1)).normalized()
        values = [(f, tuple(v * (-1 if f % 2 else 1) for v in q)) for f in range(1, 62)]
        replace_rotation(rig, ARM, "QUATERNION", values)
        output, report, outside_max = invoke(rig, [ARM], representation_only=True)
        values = sample(output, [10 + i / 4 for i in range(81)])
        maximum = max(distance_degrees(tuple(q), row[ARM]["q"]) for row in values)
        assert maximum < 0.002, maximum
        raw = []
        for frame in range(1, 62):
            bpy.context.scene.frame_set(frame)
            raw.append(tuple(output.pose.bones[ARM].rotation_quaternion))
        assert all(sum(x * y for x, y in zip(a, b)) > 0.999 for a, b in zip(raw, raw[1:]))
        return dict(q_sign_is_not_pose_error=True, continuous_sign_output=True,
                    maximum_orientation_error_degrees=maximum, outside_integer_error_degrees=outside_max,
                    report=report)

    def representation_only():
        rig, _path = create_rig(directory, "EulerBranchRepresentation")
        replace_rotation(rig, ARM, "XYZ", [
            (f, (0.0, 0.0, math.radians(179.0 + 0.1 * (f - 20) if f <= 20 else -179.0 + 0.1 * (f - 21))))
            for f in range(1, 62)
        ])
        source_midpoint = sample(rig, [20.5])[0][ARM]["q"]
        expected_midpoint = tuple(Euler((0.0, 0.0, math.pi), "XYZ").to_quaternion())
        source_error = distance_degrees(source_midpoint, expected_midpoint)
        assert source_error > 170.0, source_error
        output, report, maximum = invoke(rig, [ARM], representation_only=True)
        assert report["mode"] == "REPRESENTATION_ONLY"
        edited_midpoint = sample(output, [20.5])[0][ARM]["q"]
        output_error = distance_degrees(edited_midpoint, expected_midpoint)
        assert output_error < 0.002, output_error

        # The same representation operation must preserve an intentional full
        # circle. It is not an automatic classifier of genuine motion/error.
        rig, _path = create_rig(directory, "IntentionalCircleRepresentation")
        source = sample(rig, range(10, 31))
        output, circle_report, circle_maximum = invoke(rig, [ARM], representation_only=True)
        updated = sample(output, range(10, 31))
        source_path = sum(distance_degrees(a[ARM]["q"], b[ARM]["q"]) for a, b in zip(source, source[1:]))
        output_path = sum(distance_degrees(a[ARM]["q"], b[ARM]["q"]) for a, b in zip(updated, updated[1:]))
        assert source_path > 350.0 and abs(source_path - output_path) < 0.002
        return dict(all_original_integer_orientations_preserved=True,
                    original_Euler_half_frame_error_degrees=source_error,
                    corrected_Euler_half_frame_error_degrees=output_error,
                    maximum_original_integer_pose_error_degrees=max(maximum, circle_maximum),
                    intentional_full_circle_path_degrees=output_path,
                    intentional_full_circle_report=circle_report)

    def refusals():
        rig, _path = create_rig(directory, "Refusals")
        before = curves(rig)
        snapshots = []

        def refuse(first=11, last=29, **options):
            options.setdefault("confirmed", True)
            options.setdefault("bone_names", [ARM])
            data = scene_data()
            old_active = bpy.context.view_layer.objects.active
            old_selected = {o.as_pointer() for o in bpy.context.selected_objects}
            old_frame, sub = bpy.context.scene.frame_current, bpy.context.scene.frame_subframe
            try:
                repair_rotation_interval(bpy.context, rig, first, last, **options)
            except (ValueError, TypeError):
                pass
            else:
                raise AssertionError("Invalid/unconfirmed repair accepted")
            assert scene_data() == data and curves(rig) == before
            assert bpy.context.view_layer.objects.active == old_active
            assert {o.as_pointer() for o in bpy.context.selected_objects} == old_selected
            assert bpy.context.scene.frame_current == old_frame and abs(bpy.context.scene.frame_subframe - sub) < 1e-7
            snapshots.append(True)

        for first, last, options in [(11, 29, {"confirmed": False}), (1, 19, {}), (45, 61, {}),
                                     (29, 11, {}), (11.5, 29, {}), (11, 29, {"max_seconds": 0.1}),
                                     (11, 29, {"bone_names": ["NOT_A_BONE"]}),
                                     (11, 29, {"bone_names": []})]:
            refuse(first, last, **options)
        constraint = rig.pose.bones[ARM].constraints.new("COPY_ROTATION")
        refuse()
        rig.pose.bones[ARM].constraints.remove(constraint)
        track = rig.animation_data.nla_tracks.new()
        refuse()
        rig.animation_data.nla_tracks.remove(track)
        driver = rig.driver_add("location", 0)
        driver.driver.expression = "0.0"
        refuse()
        rig.driver_remove("location", 0)
        return dict(atomic_source_and_scene_preservation_cases=len(snapshots),
                    unsupported_constraints_NLA_drivers_refused=True,
                    true_arm_loop_not_automatically_edited=True)

    def ambiguous_half_turn():
        rig, _path = create_rig(directory, "HalfTurn")
        replace_rotation(rig, ARM, "XYZ", [(f, (0.0, 0.0, 0.0 if f <= 10 else math.pi)) for f in range(1, 62)])
        before, data = curves(rig), scene_data()
        try:
            repair_rotation_interval(bpy.context, rig, 11, 29, confirmed=True, bone_names=[ARM])
        except ValueError:
            pass
        else:
            raise AssertionError("Ambiguous half-turn anchors were silently assigned a direction")
        assert curves(rig) == before and scene_data() == data
        return dict(half_turn_direction_ambiguity_refused=True)

    def skin_fbx():
        rig, _path = create_rig(directory, "SkinnedLoop")
        # This FBX case uses BVH-style rotation-only connected joints. The
        # source/metadata cases above separately exercise nonroot translations;
        # preserving those through repair is distinct from FBX's connected-bone
        # translation transport, which this test does not claim to certify.
        location_path = rig.pose.bones[ARM].path_from_id("location")
        for curve in iter_action_fcurves(rig.animation_data.action, rig):
            if curve.data_path == location_path:
                for key in curve.keyframe_points:
                    key.co.y = 0.0
                curve.update()
        data = bpy.data.meshes.new("RotationQA_triangle")
        head = rig.data.bones[ARM].head_local
        data.from_pydata([tuple(head + Vector(v)) for v in [(0.05, 0.0, 0.0), (0.1, 0.03, 0.0), (0.1, 0.0, 0.03)]], [], [(0, 1, 2)])
        mesh = bpy.data.objects.new("RotationQA_skin", data)
        bpy.context.collection.objects.link(mesh)
        mesh.matrix_world = rig.matrix_world.copy()
        mesh.vertex_groups.new(name=ARM).add([0, 1, 2], 1.0, "REPLACE")
        modifier = mesh.modifiers.new("RotationQA_armature", "ARMATURE")
        modifier.object = rig
        output, report, _outside = invoke(rig, [ARM])
        linked = report["linked_mesh_copies"]
        assert len(linked) == 1
        copied_mesh = bpy.data.objects[linked[0]]
        assert copied_mesh is not mesh and copied_mesh.data is mesh.data
        assert modifier.object is rig
        assert any(m.type == "ARMATURE" and m.object is output for m in copied_mesh.modifiers)
        expected = world_vertices(copied_mesh, range(1, 62))
        path = directory / "rotation_repair_skinned.fbx"
        export_armature_by_profile(output, str(path), EXPORT_PROFILE_MIXAMO, include_mesh=True)
        previous = {o.as_pointer() for o in bpy.data.objects}
        bpy.ops.object.select_all(action="DESELECT")
        bpy.ops.import_scene.fbx(filepath=str(path), use_anim=True, anim_offset=0.0, automatic_bone_orientation=False)
        imported = [o for o in bpy.data.objects if o.as_pointer() not in previous]
        rigs = [o for o in imported if o.type == "ARMATURE"]
        meshes = [o for o in imported if o.type == "MESH"]
        assert len(rigs) == len(meshes) == 1
        start, end = rigs[0].animation_data.action.frame_range
        assert round(end - start) + 1 == 61
        actual = world_vertices(meshes[0], [start + i for i in range(61)])
        maximum = max(math.dist(a, b) for old, new in zip(expected, actual) for a, b in zip(old, new))
        (directory / "rotation_FBX_transport_diagnostic.json").write_text(json.dumps({
            "rotation_only_connected_joint_case": True,
            "maximum_world_vertex_error": maximum,
            "per_frame_maximum_errors": [max(math.dist(a, b) for a, b in zip(old, new)) for old, new in zip(expected, actual)],
            "frames": 61,
            "budget_world_units": 2e-4,
        }, indent=2) + "\n")
        assert maximum < 2e-4, maximum
        return dict(linked_geometry_shared=True, original_modifier_preserved=True,
                    corrected_modifier_points_to_output=True, FBX_reimport_frames=61,
                    FBX_reimport_vertices=3, maximum_world_vertex_error=maximum)

    def vmd_roundtrip():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        rows = []
        for f in range(1, 62):
            angle = corrupted_angle(f)
            rows.extend([codec.BoneFrame("センター", f - 1, (0.001 * f, 0.0, 0.0)),
                         codec.BoneFrame("グルーブ", f - 1, (0.0, 0.002 * math.sin(f / 10), 0.0)),
                         codec.BoneFrame("左腕", f - 1, (0.0, 0.0, 0.0), (0.0, 0.0, math.sin(angle / 2), math.cos(angle / 2))),
                         codec.BoneFrame("右腕", f - 1)])
        motion = codec.Motion(model_name="Rotation QA", bones=rows,
                              morphs=[codec.MorphFrame("笑い", 7, 0.3)],
                              cameras=[codec.CameraFrame(4, distance=-30.0)],
                              lights=[codec.LightFrame(2)],
                              shadows=[codec.ShadowFrame(3)],
                              ik_frames=[codec.IKFrame(0, True, [codec.IKState("左足ＩＫ", False)])],
                              opaque_tail=b"ROTATION_INTERVAL_VENDOR_TAIL")
        source = directory / "rotation_source.vmd"
        codec.write_vmd(source, motion, overwrite=True)
        source_sha = digest(source)
        motion = codec.read_vmd(source)
        rig = create_preview_armature(bpy.context, motion)
        import_motion(bpy.context, source, rig)
        output, report, _outside = invoke(rig, ["左腕"])
        path = directory / "rotation_edited.vmd"
        export_motion(bpy.context, path, output, overwrite=True)
        parsed = codec.read_vmd(path)
        extras_source, extras_output = copy.deepcopy(motion), copy.deepcopy(parsed)
        extras_source.bones, extras_output.bones = [], []
        assert codec.dumps(extras_source) == codec.dumps(extras_output)
        for name in ["センター", "グルーブ", "右腕"]:
            assert [b for b in motion.bones if b.name == name] == [b for b in parsed.bones if b.name == name]
        expected = sample(output, range(1, 62))
        loaded = create_preview_armature(bpy.context, parsed)
        import_motion(bpy.context, path, loaded)
        observed = sample(loaded, range(1, 62))
        maximum = max(math.dist(a[name]["world"], b[name]["world"])
                      for a, b in zip(expected, observed) for name in a)
        assert maximum < 2e-5, maximum
        assert digest(source) == source_sha
        before, data = curves(rig), scene_data()
        try:
            repair_rotation_interval(bpy.context, rig, 11, 29, confirmed=True, bone_names=["左足"])
        except ValueError:
            pass
        else:
            raise AssertionError("Unmapped preserved-session bone was allowed to disappear on export")
        assert curves(rig) == before and scene_data() == data
        return dict(VMD_extras_and_other_tracks_retained=True,
                    all_bone_world_reimport_max_error=maximum,
                    mapped_rotation_exported=True, unmapped_bone_edit_refused=True,
                    source_vmd_sha256=source_sha, report=report)

    def registered_ui_workflow():
        import bvh_to_mixamo as addon

        rig, _path = create_rig(directory, "RegisteredRotationWorkflow")
        addon.register()
        try:
            scene = bpy.context.scene

            def select(obj, name=ARM):
                for selected in bpy.context.selected_objects:
                    selected.select_set(False)
                obj.select_set(True)
                bpy.context.view_layer.objects.active = obj
                for bone in obj.pose.bones:
                    set_pose_bone_selected(bone, bone.name == name)
                obj.data.bones.active = obj.data.bones[name]

            def call(operator, expected="FINISHED", **kwargs):
                try:
                    value = operator(**kwargs)
                except RuntimeError:
                    if expected != "CANCELLED":
                        raise
                    value = {"CANCELLED"}
                assert value == {expected}, (value, expected)

            def refusal_on(obj, name=ARM):
                select(obj, name)
                before = scene_data()
                text = bpy.data.texts["BVH_Last_Motion_Report"].as_string()
                last, review = scene.bvh_last_output_armature, scene.bvh_review_source
                selected = {o.as_pointer() for o in bpy.context.selected_objects}
                call(bpy.ops.bvh.repair_rotations, "CANCELLED")
                assert scene_data() == before
                assert bpy.context.view_layer.objects.active is obj
                assert {o.as_pointer() for o in bpy.context.selected_objects} == selected
                assert scene.bvh_last_output_armature == last and scene.bvh_review_source is review
                assert bpy.data.texts["BVH_Last_Motion_Report"].as_string() == text

            select(rig)
            scene.bvh_rotation_selected_only = True
            source_action = rig.animation_data.action
            original = curves(rig)
            call(bpy.ops.bvh.inspect_rotations)
            analysis = json.loads(bpy.data.texts["BVH_Last_Motion_Report"].as_string())
            assert analysis["schema"] == "rotation-track-review-v1" and analysis["bones"] == [ARM]
            call(bpy.ops.bvh.stabilize_rotations)
            continuous = bpy.context.view_layer.objects.active
            assert continuous is not rig and continuous.animation_data.action is not source_action
            assert scene.bvh_review_source is rig and scene.bvh_last_output_armature == continuous.name
            report = json.loads(bpy.data.texts["BVH_Last_Motion_Report"].as_string())
            assert report["mode"] == "REPRESENTATION_ONLY"
            select(rig)
            scene.frame_set(11)
            call(bpy.ops.bvh.rotation_set_frame, set_start=True)
            scene.frame_set(29)
            call(bpy.ops.bvh.rotation_set_frame, set_start=False)
            assert (scene.bvh_rotation_bad_start, scene.bvh_rotation_bad_end) == (11, 29)
            scene.bvh_rotation_error_confirmed = True
            assert scene.bvh_rotation_confirmation_owner == rig.name
            assert json.loads(scene.bvh_rotation_confirmation_bones) == [ARM]
            scene.bvh_rotation_bad_end = 28
            assert not scene.bvh_rotation_error_confirmed
            scene.bvh_rotation_bad_end = 29
            scene.bvh_rotation_error_confirmed = True
            scene.bvh_rotation_selected_only = False
            assert not scene.bvh_rotation_error_confirmed
            scene.bvh_rotation_selected_only = True
            scene.bvh_rotation_error_confirmed = True
            refusal_on(continuous)
            refusal_on(rig, "mixamorig:LeftForeArm")
            select(rig)
            scene.bvh_rotation_error_confirmed = False
            scene.bvh_rotation_error_confirmed = True
            call(bpy.ops.bvh.repair_rotations)
            output = bpy.context.view_layer.objects.active
            assert output is not rig and output is not continuous
            assert not scene.bvh_rotation_error_confirmed
            assert rig.animation_data.action is source_action and curves(rig) == original
            report = json.loads(bpy.data.texts["BVH_Last_Motion_Report"].as_string())
            assert report["mode"] == "CONFIRMED_INTERVAL"
            assert report["bones"] == [ARM] and report["trusted_frames"] == [10, 30]
            rig_name, output_name = rig.name, output.name
            blend = directory / "rotation_ui_source_and_copy.blend"
            bpy.ops.wm.save_as_mainfile(filepath=str(blend))
            bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False)
            rig, output = bpy.data.objects[rig_name], bpy.data.objects[output_name]
            assert curves(rig) == original
            assert output.animation_data.action is not rig.animation_data.action
            saved = json.loads(bpy.data.texts["BVH_Last_Motion_Report"].as_string())
            assert saved["mode"] == "CONFIRMED_INTERVAL" and saved["result_armature"] == output_name
            assert (bpy.context.scene.bvh_rotation_bad_start, bpy.context.scene.bvh_rotation_bad_end) == (11, 29)
            return dict(actual_registered_buttons_tested=True, inspection_and_both_copy_modes=True,
                        confirmation_binds_owner_and_selected_bones=True,
                        boundary_and_scope_changes_invalidate_confirmation=True,
                        stale_owner_or_selection_refused_atomically=True,
                        source_and_copy_blend_save_reopen_verified=True,
                        report_persisted=True)
        finally:
            addon.unregister()

    for name, function in [
        ("Euler_full_turn_interval_truth_and_protected_channels", euler_loop),
        ("quaternion_sign_continuity_not_pose_error", quaternion_sign),
        ("representation_only_removes_Euler_branch_flip_preserves_true_circle", representation_only),
        ("unconfirmed_invalid_tail_and_unsupported_atomic_refusal", refusals),
        ("half_turn_direction_ambiguity_refused", ambiguous_half_turn),
        ("linked_skin_copy_and_FBX_reimport", skin_fbx),
        ("VMD_preservation_and_mapped_rotation_reimport", vmd_roundtrip),
        ("registered_UI_confirmation_binding_report_and_blend_persistence", registered_ui_workflow),
    ]:
        run(name, function)
    report = dict(blender_version=bpy.app.version_string, schema="native-rotation-interval-verification-v1",
                  checks=results, passed=sum(r["passed"] for r in results), total=len(results),
                  scope="Synthetic corrupt-loop truth, representation continuity, source protection and native format loop; not real-capture support or quality truth.",
                  source_sha256=digest(ROOT / "bvh_to_mixamo/core/rotation_repair_blender.py"))
    (directory / "rotation_repair_verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    assert report["passed"] == report["total"], [(r["id"], r.get("error")) for r in results if not r["passed"]]


if __name__ == "__main__":
    main()
