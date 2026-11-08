"""Manual contact annotation; no video/AI or inferred material bindings."""

import math

from bpy.props import BoolProperty
from bpy.types import Operator
from mathutils import Vector

from ..core.i18n import LocalizedOperator, translated_report
from .export_fbx import _get_export_armature


def active_contact(scene):
    if not scene.bvh_contacts or not 0 <= scene.bvh_contact_index < len(scene.bvh_contacts):
        raise ValueError("Add or select a contact interval first.")
    return scene.bvh_contacts[scene.bvh_contact_index]


def _active_bone_name(armature):
    active = armature.data.bones.active if armature else None
    return active.name if active else ""


class BVH_OT_contact_add(LocalizedOperator, Operator):
    bl_idname = "bvh.contact_add"
    bl_label = "Add Contact Interval"
    bl_description = "Add a manually editable contact interval at the current frame."
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        row = scene.bvh_contacts.add()
        row.bone_name = _active_bone_name(_get_export_armature(context))
        row.start_frame = scene.frame_current
        fps = scene.render.fps / scene.render.fps_base
        row.end_frame = max(row.start_frame, min(scene.frame_end, row.start_frame + round(.5 * fps)))
        scene.bvh_contact_index = len(scene.bvh_contacts) - 1
        return {"FINISHED"}


class BVH_OT_contact_remove(LocalizedOperator, Operator):
    bl_idname = "bvh.contact_remove"
    bl_label = "Remove Contact Interval"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        try:
            active_contact(scene)
            scene.bvh_contacts.remove(scene.bvh_contact_index)
            scene.bvh_contact_index = min(scene.bvh_contact_index, max(0, len(scene.bvh_contacts) - 1))
            return {"FINISHED"}
        except ValueError as exc:
            translated_report(context, self.report, {"ERROR"}, str(exc))
            return {"CANCELLED"}


class BVH_OT_contact_set_frame(LocalizedOperator, Operator):
    bl_idname = "bvh.contact_set_frame"
    bl_label = "Set Contact Boundary"
    bl_description = "Set one boundary of the selected interval to the current scene frame."
    bl_options = {"REGISTER", "UNDO"}

    set_start: BoolProperty(name="Set Start", default=True, options={"HIDDEN"})

    def execute(self, context):
        try:
            row = active_contact(context.scene)
            if self.set_start:
                row.start_frame = context.scene.frame_current
            else:
                row.end_frame = context.scene.frame_current
            row.confirmed = False
            return {"FINISHED"}
        except ValueError as exc:
            translated_report(context, self.report, {"ERROR"}, str(exc))
            return {"CANCELLED"}


class BVH_OT_contact_capture(LocalizedOperator, Operator):
    bl_idname = "bvh.contact_capture"
    bl_label = "Capture Contact & Set Start"
    bl_description = "Record the point and world anchor, and set the interval start to the current frame."
    bl_options = {"REGISTER", "UNDO"}

    keep_local_point: BoolProperty(name="Keep Local Point", default=False, options={"HIDDEN"})

    def execute(self, context):
        try:
            scene = context.scene
            row = active_contact(scene)
            armature = _get_export_armature(context)
            if armature is None:
                raise ValueError("Select an armature for contact annotation.")
            name = row.bone_name or _active_bone_name(armature)
            bone = armature.pose.bones.get(name)
            if bone is None:
                raise ValueError("Choose a valid contact bone on the active armature.")
            context.view_layer.update()
            if self.keep_local_point:
                local = Vector(row.local_point)
                anchor = armature.matrix_world @ bone.matrix @ local
            elif scene.bvh_contact_point_source == "CURSOR":
                anchor = scene.cursor.location.copy()
                matrix = armature.matrix_world @ bone.matrix
                if abs(matrix.determinant()) < 1e-12:
                    raise ValueError("Contact transforms must be invertible.")
                local = matrix.inverted() @ anchor
            else:
                local = Vector((0., 0., 0.))
                anchor = armature.matrix_world @ bone.head
            if not all(math.isfinite(value) for vector in (local, anchor) for value in vector):
                raise ValueError("Contact coordinates must be finite.")
            # All transforms are computed before changing the stored binding.
            row.bone_name = name
            row.local_point = local
            row.target = anchor
            row.owner_armature = armature.name
            row.anchor_frame = scene.frame_current
            row.start_frame = scene.frame_current
            row.end_frame = max(row.start_frame, row.end_frame)
            row.confirmed = False
            row.target_is_captured = True
            translated_report(context, self.report, {"INFO"}, "Contact anchor captured. Review the interval and confirm the contact.")
            return {"FINISHED"}
        except Exception as exc:
            translated_report(context, self.report, {"ERROR"}, str(exc))
            return {"CANCELLED"}


classes = (BVH_OT_contact_add, BVH_OT_contact_remove, BVH_OT_contact_set_frame, BVH_OT_contact_capture)
