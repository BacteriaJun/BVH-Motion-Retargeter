"""Create an editable contact-constrained copy and open a video reference."""

import json
import os

import bpy
from bpy.props import StringProperty
from bpy.types import Operator

from ..core.contact_blender import discard_contact_copy, solve_contact_copy
from ..core.i18n import LocalizedOperator, translated_report
from .export_fbx import _get_export_armature
from .vmd_io import _save_report


class BVH_OT_solve_contacts(LocalizedOperator, Operator):
    bl_idname = 'bvh.solve_contacts'
    bl_label = 'Create Contact-Solved Copy'
    bl_description = 'Solve confirmed contact intervals jointly while retaining the original armature and Action.'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        copied, report = None, None
        old_active = context.view_layer.objects.active
        old_selected = list(context.selected_objects)
        old_output, old_review = scene.bvh_last_output_armature, scene.bvh_review_source
        previous_text = bpy.data.texts.get('BVH_Last_Motion_Report')
        previous_report = previous_text.as_string() if previous_text else None
        try:
            source = _get_export_armature(context)
            copied, report = solve_contact_copy(context, source, scene.bvh_contacts,
                max_root_L=scene.bvh_contact_max_root_L, max_joint_degrees=scene.bvh_contact_max_joint_degrees,
                iterations=scene.bvh_contact_iterations, transition_seconds=scene.bvh_contact_transition_seconds,
                tolerance_L=scene.bvh_contact_tolerance_L, start=scene.frame_start, end=scene.frame_end)
            message = f"Contact copy created. Maximum contact residual: {report['solver']['max_contact_error_after']:.6f} world units."
            json.dumps(report, ensure_ascii=False)
            scene.bvh_last_output_armature = copied.name
            scene.bvh_review_source = source
            _save_report(report)
            translated_report(context, self.report, {'INFO'}, message)
            return {'FINISHED'}
        except Exception as exc:
            if copied is not None:
                for name in report.get('linked_mesh_copies', []):
                    obj = bpy.data.objects.get(name)
                    if obj:
                        bpy.data.objects.remove(obj, do_unlink=True)
                discard_contact_copy(copied)
            scene.bvh_last_output_armature, scene.bvh_review_source = old_output, old_review
            for obj in context.selected_objects:
                obj.select_set(False)
            for obj in old_selected:
                obj.select_set(True)
            context.view_layer.objects.active = old_active
            text = bpy.data.texts.get('BVH_Last_Motion_Report')
            if text:
                if previous_report is None:
                    bpy.data.texts.remove(text)
                else:
                    text.clear()
                    text.write(previous_report)
            translated_report(context, self.report, {'ERROR'}, str(exc))
            return {'CANCELLED'}


class FILE_OT_select_contact_video(LocalizedOperator, Operator):
    bl_idname = 'file.select_contact_video'
    bl_label = 'Select Reference Video'
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default='*.mp4;*.mov;*.mkv;*.avi;*.webm', options={'HIDDEN'})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        context.scene.bvh_contact_video_path = self.filepath
        return {'FINISHED'}


class BVH_OT_open_contact_video(LocalizedOperator, Operator):
    bl_idname = 'bvh.open_contact_video'
    bl_label = 'Open Video Reference'
    bl_description = 'Open the reference clip for manual contact review; frame-start alignment does not resample video FPS.'
    bl_options = {'REGISTER'}

    def execute(self, context):
        try:
            path = bpy.path.abspath(context.scene.bvh_contact_video_path)
            if not os.path.isfile(path):
                raise ValueError('Choose an existing reference video file.')
            if context.area is None:
                raise ValueError('Open the video reference from a Blender editor area.')
            clip = next((c for c in bpy.data.movieclips if c.get('bvh_contact_reference')
                         and os.path.abspath(bpy.path.abspath(c.filepath)) == os.path.abspath(path)), None)
            if clip is None:
                clip = bpy.data.movieclips.load(path, check_existing=False)
                clip['bvh_contact_reference'] = True
            clip.frame_start = context.scene.bvh_contact_video_start_frame
            context.area.type = 'CLIP_EDITOR'
            context.space_data.clip = clip
            return {'FINISHED'}
        except Exception as exc:
            translated_report(context, self.report, {'ERROR'}, str(exc))
            return {'CANCELLED'}


classes = (BVH_OT_solve_contacts, FILE_OT_select_contact_video, BVH_OT_open_contact_video)
