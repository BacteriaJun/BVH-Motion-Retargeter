"""Inspectable local cleanup; original source object and Action stay intact."""

import json

import bpy
from bpy.types import Operator

from ..core.animation_utils import pose_bone_selected
from ..core.i18n import LocalizedOperator, tr, translated_report
from ..core.motion_cleanup import cleanup_rotations, repair_root_gap
from ..core.motion_diagnostics import format_contact_text, format_review_text, format_rotation_text
from ..core.motion_review import review_motion
from .export_fbx import _get_export_armature
from .vmd_io import _save_report


class BVH_OT_audit_motion(LocalizedOperator, Operator):
    bl_idname = "bvh.audit_motion"
    bl_label = "Inspect Motion"
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            result = review_motion(
                context, _get_export_armature(context), start=context.scene.frame_start, end=context.scene.frame_end
            )
            _save_report(result)
            frames = result["suspect_discontinuity_frames"]
            translated_report(
                context,
                self.report,
                {"WARNING"} if frames else {"INFO"},
                "Root discontinuity candidates: " + str(frames[:12])
                if frames
                else "Full-body motion measurements saved. See Motion Report.",
            )
            return {"FINISHED"}
        except Exception as exc:
            translated_report(context, self.report, {"ERROR"}, str(exc))
            return {"CANCELLED"}


class BVH_OT_compare_motion(LocalizedOperator, Operator):
    bl_idname = "bvh.compare_motion"
    bl_label = "Compare with Source"
    bl_description = "Compare aligned source and edited copies over every frame in the review range."
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            source = context.scene.bvh_review_source
            if source is None:
                raise ValueError("Choose the source armature for comparison.")
            result = review_motion(context, source, comparison=_get_export_armature(context),
                                   start=context.scene.frame_start, end=context.scene.frame_end)
            _save_report(result)
            translated_report(context, self.report, {"INFO"}, "Source comparison saved. See Motion Report.")
            return {"FINISHED"}
        except Exception as exc:
            translated_report(context, self.report, {"ERROR"}, str(exc))
            return {"CANCELLED"}


class BVH_OT_view_motion_report(LocalizedOperator, Operator):
    bl_idname = "bvh.view_motion_report"
    bl_label = "View Motion Report"
    bl_description = "Open the latest motion measurements in Blender's Text Editor."
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return context.area is not None and bpy.data.texts.get("BVH_Last_Motion_Report") is not None

    def execute(self, context):
        text = bpy.data.texts["BVH_Last_Motion_Report"]
        report = json.loads(text.as_string())
        if report.get("schema") == "sampled-whole-body-motion-review-v1":
            text = (bpy.data.texts.get("BVH_Motion_Review_Summary")
                    or bpy.data.texts.new("BVH_Motion_Review_Summary"))
            text.clear()
            text.write(format_review_text(report, lambda message: tr(message, context)))
        elif report.get("schema") == "whole-body-contact-copy-v1":
            text = (bpy.data.texts.get("BVH_Contact_Solve_Summary") or bpy.data.texts.new("BVH_Contact_Solve_Summary"))
            text.clear()
            text.write(format_contact_text(report, lambda message: tr(message, context)))
        elif report.get('schema') in {'rotation-track-review-v1', 'rotation-interval-copy-v1'}:
            text = bpy.data.texts.get('BVH_Rotation_Repair_Summary') or bpy.data.texts.new('BVH_Rotation_Repair_Summary')
            text.clear()
            text.write(format_rotation_text(report, lambda message: tr(message, context)))
        context.area.type = "TEXT_EDITOR"
        context.space_data.text = text
        return {"FINISHED"}


class BVH_OT_cleanup_motion(LocalizedOperator, Operator):
    bl_idname = "bvh.cleanup_motion"
    bl_label = "Create Denoised Copy"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        try:
            source = _get_export_armature(context)
            names = (
                [p.name for p in source.pose.bones if pose_bone_selected(p)]
                if scene.bvh_cleanup_selected_bones and source
                else None
            )
            if scene.bvh_cleanup_selected_bones and not names:
                raise ValueError("Select the rotation bones to clean first.")
            armature, result = cleanup_rotations(
                context,
                source,
                window_seconds=scene.bvh_cleanup_window,
                strength=scene.bvh_cleanup_strength,
                cap_degrees=scene.bvh_cleanup_cap,
                bone_names=names,
            )
            scene.bvh_last_output_armature = armature.name
            context.view_layer.objects.active = armature
            _save_report(result)
            translated_report(
                context,
                self.report,
                {"INFO"},
                "Created a bounded rotation-cleanup copy. Translation and default-excluded fingers are retained.",
            )
            return {"FINISHED"}
        except Exception as exc:
            translated_report(context, self.report, {"ERROR"}, str(exc))
            return {"CANCELLED"}


class BVH_OT_repair_root_gap(LocalizedOperator, Operator):
    bl_idname = "bvh.repair_root_gap"
    bl_label = "Create Root Repair Copy"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        try:
            armature, result = repair_root_gap(
                context,
                _get_export_armature(context),
                scene.bvh_gap_start,
                scene.bvh_gap_end,
                confirmed=scene.bvh_gap_video_confirmed,
                root_name=scene.bvh_gap_root_bone or None,
            )
            scene.bvh_last_output_armature = armature.name
            context.view_layer.objects.active = armature
            armature.select_set(True)
            _save_report(result)
            translated_report(
                context,
                self.report,
                {"INFO"},
                "Created a short root-gap repair copy. Review it against the source video.",
            )
            return {"FINISHED"}
        except Exception as exc:
            translated_report(context, self.report, {"ERROR"}, str(exc))
            return {"CANCELLED"}
