"""Explicit rotation-loop workflow, kept separate from small-amplitude denoising."""

import json

import bpy
from bpy.props import BoolProperty
from bpy.types import Operator

from ..core.contact_blender import discard_contact_copy
from ..core.i18n import LocalizedOperator, translated_report
from ..core.rotation_repair_blender import (
    inspect_rotations,
    repair_rotation_interval,
    rotation_bones,
    stabilize_rotation_representation,
)
from .export_fbx import _get_export_armature
from .vmd_io import _save_report


class BVH_OT_inspect_rotations(LocalizedOperator, Operator):
    bl_idname = 'bvh.inspect_rotations'
    bl_label = 'Inspect Arm Rotations'

    def execute(self, context):
        try:
            rig = _get_export_armature(context)
            names = rotation_bones(rig, context.scene.bvh_rotation_selected_only)
            _save_report(inspect_rotations(context, rig, names))
            translated_report(context, self.report, {'INFO'}, 'Rotation measurements saved. Review the source video before replacing a motion interval.')
            return {'FINISHED'}
        except Exception as exc:
            translated_report(context, self.report, {'ERROR'}, str(exc))
            return {'CANCELLED'}


class BVH_OT_rotation_set_frame(LocalizedOperator, Operator):
    bl_idname = 'bvh.rotation_set_frame'
    bl_label = 'Set Rotation Error Boundary'
    bl_options = {'REGISTER', 'UNDO'}
    set_start: BoolProperty(default=True, options={'HIDDEN'})

    def execute(self, context):
        name = 'bvh_rotation_bad_start' if self.set_start else 'bvh_rotation_bad_end'
        setattr(context.scene, name, context.scene.frame_current)
        return {'FINISHED'}


def _create(context, operator, interval):
    scene = context.scene
    copied = report = None
    old_active, selected = context.view_layer.objects.active, list(context.selected_objects)
    old_output, old_review = scene.bvh_last_output_armature, scene.bvh_review_source
    text = bpy.data.texts.get('BVH_Last_Motion_Report')
    previous = text.as_string() if text else None
    try:
        source = _get_export_armature(context)
        names = rotation_bones(source, scene.bvh_rotation_selected_only)
        if interval:
            if (not scene.bvh_rotation_error_confirmed
                    or scene.bvh_rotation_confirmation_owner != source.name
                    or json.loads(scene.bvh_rotation_confirmation_bones or '[]') != names):
                raise ValueError('Confirm the rotation error on the selected source armature and bones first.')
            copied, report = repair_rotation_interval(context, source,
                scene.bvh_rotation_bad_start, scene.bvh_rotation_bad_end,
                confirmed=True, bone_names=names, max_seconds=scene.bvh_rotation_max_seconds)
        else:
            copied, report = stabilize_rotation_representation(context, source, names)
        scene.bvh_last_output_armature = copied.name
        scene.bvh_review_source = source
        _save_report(report)
        scene.bvh_rotation_error_confirmed = False
        translated_report(context, operator.report, {'INFO'}, 'Created a rotation repair copy. Review the result before export.')
        return {'FINISHED'}
    except Exception as exc:
        if copied is not None:
            for name in report.get('linked_mesh_copies', []):
                obj = bpy.data.objects.get(name)
                if obj:
                    bpy.data.objects.remove(obj, do_unlink=True)
            discard_contact_copy(copied)
        scene.bvh_last_output_armature, scene.bvh_review_source = old_output, old_review
        text = bpy.data.texts.get('BVH_Last_Motion_Report')
        if text:
            if previous is None:
                bpy.data.texts.remove(text)
            else:
                text.clear()
                text.write(previous)
        for obj in context.selected_objects:
            obj.select_set(False)
        for obj in selected:
            obj.select_set(True)
        context.view_layer.objects.active = old_active
        translated_report(context, operator.report, {'ERROR'}, str(exc))
        return {'CANCELLED'}


class BVH_OT_stabilize_rotations(LocalizedOperator, Operator):
    bl_idname = 'bvh.stabilize_rotations'
    bl_label = 'Create Rotation Continuity Copy'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        return _create(context, self, False)


class BVH_OT_repair_rotations(LocalizedOperator, Operator):
    bl_idname = 'bvh.repair_rotations'
    bl_label = 'Create Rotation Error Repair Copy'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        return _create(context, self, True)


classes = (BVH_OT_inspect_rotations, BVH_OT_rotation_set_frame, BVH_OT_stabilize_rotations, BVH_OT_repair_rotations)
