"""Native read-only whole-body inspection, comparison and saved UI state."""

import argparse
import importlib.util
import json
import math
import sys
import traceback
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import bvh_to_mixamo as addon
from bvh_to_mixamo.core.animation_utils import iter_action_fcurves
from bvh_to_mixamo.core.i18n import tr
from bvh_to_mixamo.core.motion_review import review_motion
from bvh_to_mixamo.core.vmd_codec import dumps

SPEC = importlib.util.spec_from_file_location("motion_review_fixture", ROOT / "tests/blender/test_operators.py")
FIXTURE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FIXTURE)


def curves(rig):
    return [
        (
            c.data_path,
            c.array_index,
            [
                (
                    tuple(k.co),
                    tuple(k.handle_left),
                    tuple(k.handle_right),
                    k.interpolation,
                    k.handle_left_type,
                    k.handle_right_type,
                )
                for k in c.keyframe_points
            ],
        )
        for c in iter_action_fcurves(rig.animation_data.action, rig)
    ]


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.register()
    path = output / "generated_source.vmd"
    payload = dumps(FIXTURE.fixture())
    path.write_bytes(payload)
    scene = bpy.context.scene
    scene.bvh_vmd_input_path = str(path)
    assert "FINISHED" in bpy.ops.bvh.import_vmd()
    source = bpy.context.view_layer.objects.active
    action, before = source.animation_data.action, curves(source)
    scene.frame_start, scene.frame_end = 1, 31
    scene.frame_set(17, subframe=0.375)
    assert "FINISHED" in bpy.ops.bvh.audit_motion()
    report = json.loads(bpy.data.texts["BVH_Last_Motion_Report"].as_string())
    assert report["frames"] == 31 and report["bone_count"] == len(source.pose.bones)
    assert report["bones"]["頭"]["angular_speed_degrees_per_s"]["maximum"] > 0
    assert scene.frame_current == 17 and abs(scene.frame_subframe - 0.375) < 1e-7
    assert source.animation_data.action is action and curves(source) == before
    checks = {"all_source_frames_and_bones_inspected_without_animation_changes": True}
    scene.bvh_cleanup_strength, scene.bvh_cleanup_cap = 0.5, 2.0
    assert "FINISHED" in bpy.ops.bvh.cleanup_motion()
    edited = bpy.context.view_layer.objects.active
    scene.bvh_review_source = source
    assert "FINISHED" in bpy.ops.bvh.compare_motion()
    comparison = json.loads(bpy.data.texts["BVH_Last_Motion_Report"].as_string())
    assert comparison["frames"] == 31
    assert comparison["comparison"]["root_change_L"]["maximum"] < 1e-6
    assert 0 < comparison["comparison"]["local_rotation_change_degrees"]["maximum"] <= 2.001
    assert curves(source) == before and source.animation_data.action is action
    checks["actual_operator_measures_edit_and_retains_original"] = True
    identity = review_motion(bpy.context, source, comparison=source, start=1, end=31)
    assert identity["comparison"]["local_rotation_change_degrees"]["maximum"] == 0
    assert identity["comparison"]["world_bone_head_change_L"]["maximum"] == 0
    checks["identical_animated_source_is_zero_difference"] = True
    edited.scale.x = 2.0
    try:
        review_motion(bpy.context, source, comparison=edited, start=1, end=31)
        raise AssertionError("nonuniform scale accepted")
    except ValueError as exc:
        assert "uniform object scale" in str(exc)
    finally:
        edited.scale.x = 1.0
    assert scene.frame_current == 17 and abs(scene.frame_subframe - 0.375) < 1e-7
    assert curves(source) == before
    checks["failed_review_restores_frame_and_source"] = True
    old_basis, old_parent = edited.matrix_basis.copy(), edited.parent
    old_inverse = edited.matrix_parent_inverse.copy()
    parent = bpy.data.objects.new("Sheared parent fixture", None)
    scene.collection.objects.link(parent)
    parent.scale = (2.0, 1.0, math.sqrt(2.5))
    edited.parent = parent
    edited.rotation_euler.z = math.pi / 4
    try:
        review_motion(bpy.context, source, comparison=edited, start=1, end=31)
        raise AssertionError("parent-derived shear accepted as uniform scale")
    except ValueError as exc:
        assert "uniform object scale" in str(exc)
    finally:
        edited.parent = old_parent
        edited.matrix_parent_inverse = old_inverse
        edited.matrix_basis = old_basis
        bpy.data.objects.remove(parent, do_unlink=True)
    assert scene.frame_current == 17 and abs(scene.frame_subframe - 0.375) < 1e-7
    checks["parent_derived_world_shear_is_rejected"] = True
    long_action = edited.animation_data.action
    edited.animation_data.action = long_action.copy()
    for c in iter_action_fcurves(edited.animation_data.action, edited):
        for index in reversed(range(len(c.keyframe_points))):
            if c.keyframe_points[index].co.x > 20:
                c.keyframe_points.remove(c.keyframe_points[index], fast=True)
    try:
        review_motion(bpy.context, source, comparison=edited, start=1, end=31)
        raise AssertionError("partial candidate coverage accepted")
    except ValueError as exc:
        assert "cover every frame" in str(exc)
    edited.animation_data.action = long_action
    checks["short_candidate_is_rejected_without_frame_truncation"] = True
    for language, expected in [("zh_CN", "与源动作对比"), ("en_US", "Compare with Source")]:
        scene.bvh_ui_language = language
        assert tr("Compare with Source", bpy.context) == expected
    checks["chinese_english_operator_labels"] = True
    windows = list(bpy.context.window_manager.windows)
    if windows and windows[0].screen.areas:
        area = next(iter(windows[0].screen.areas))
        kind = area.type
        with bpy.context.temp_override(window=windows[0], area=area):
            assert "FINISHED" in bpy.ops.bvh.view_motion_report()
            assert area.type == "TEXT_EDITOR" and area.spaces.active.text.name == "BVH_Motion_Review_Summary"
            assert source.name in area.spaces.active.text.as_string()
            assert "Maximum rotation change from source" in area.spaces.active.text.as_string()
        area.type = kind
        checks["actual_report_view_operator"] = True
    else:
        raise AssertionError("Native test requires an area to verify the report-view operator")
    source_name, edited_name = source.name, edited.name
    saved = output / "review_session.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(saved))
    bpy.ops.wm.open_mainfile(filepath=str(saved))
    assert bpy.context.scene.bvh_review_source.name == source_name
    assert curves(bpy.data.objects[source_name]) == before
    assert json.loads(bpy.data.texts["BVH_Last_Motion_Report"].as_string()) == comparison
    checks["report_and_source_pointer_reopen_with_project"] = True
    addon.unregister()
    assert not hasattr(bpy.types.Scene, "bvh_review_source")
    addon.register()
    addon.unregister()
    checks["register_unregister_has_no_review_property_leak"] = True
    result = {
        "all_passed": all(checks.values()),
        "blender_version": bpy.app.version_string,
        "checks": checks,
        "source_armature": source_name,
        "edited_armature": edited_name,
        "scope": "Generated native VMD workflow and actual registered operators; kinematic measurements, not real-capture repair certification.",
    }
    (output / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    try:
        main(args.output)
    except Exception:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "failure.json").write_text(
            json.dumps({"error": traceback.format_exc(), "blender_version": bpy.app.version_string}, indent=2)
        )
        raise
