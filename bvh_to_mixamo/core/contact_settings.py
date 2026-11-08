"""Editable manual contact intervals and per-scene solver controls."""

import bpy
from bpy.props import BoolProperty, CollectionProperty, FloatProperty, FloatVectorProperty, IntProperty, StringProperty
from bpy.types import PropertyGroup

from .i18n import localized_enum, localized_property


def invalidate_contact_capture(self, _context):
    self.target_is_captured = False
    self.confirmed = False


def invalidate_contact_confirmation(self, _context):
    self.confirmed = False


class BVHContactInterval(PropertyGroup):
    label: localized_property(StringProperty, name="Contact Label", default="")
    part: localized_enum(
        name="Contact Area",
        description="Use the selected bone and captured point for this contact area.",
        items=[
            ("CUSTOM", "Custom Point", "Place a point on the selected bone."),
            ("HEEL", "Heel", "Place the heel contact point with the 3D Cursor."),
            ("TOE", "Toe", "Place the toe contact point with the 3D Cursor."),
            ("KNEE", "Knee", "Place the knee contact point with the 3D Cursor."),
            ("PALM", "Palm", "Place the palm contact point with the 3D Cursor."),
        ],
        default="CUSTOM",
    )
    bone_name: localized_property(
        StringProperty, name="Contact Bone", default="", update=invalidate_contact_capture,
        description="Choose the bone that owns the contact point.",
    )
    start_frame: localized_property(IntProperty, name="Start Frame", default=1, update=invalidate_contact_confirmation)
    end_frame: localized_property(IntProperty, name="End Frame", default=16, update=invalidate_contact_confirmation)
    mode: localized_enum(
        name="Contact Mode",
        items=[
            ("POINT", "Pin Contact Point", "Keep the captured point at its anchor while allowing bone rotation."),
            ("PLANE", "Slide on Plane", "Keep the captured point on the plane while retaining movement along it."),
        ],
        default="POINT",
        update=invalidate_contact_confirmation,
    )
    local_point: localized_property(
        FloatVectorProperty, name="Bone-local Contact Point", size=3, default=(0., 0., 0.),
        subtype="XYZ", update=invalidate_contact_capture,
        description="Contact point in the selected pose bone's local coordinates.",
    )
    target: localized_property(
        FloatVectorProperty, name="World Anchor", size=3, default=(0., 0., 0.), subtype="XYZ",
        description="World-space anchor for point pinning or a point on the sliding plane.",
        update=invalidate_contact_confirmation,
    )
    target_is_captured: localized_property(BoolProperty, name="Anchor Captured", default=False)
    normal: localized_property(
        FloatVectorProperty, name="World Plane Normal", size=3, default=(0., 0., 1.), subtype="DIRECTION",
        description="World-space normal of the sliding plane.",
        update=invalidate_contact_confirmation,
    )
    enabled: localized_property(BoolProperty, name="Enabled", default=True)
    confirmed: localized_property(
        BoolProperty, name="Confirm Contact", default=False,
        description="Use this manually reviewed contact interval during correction.",
    )
    owner_armature: localized_property(StringProperty, name="Captured Armature", default="")
    anchor_frame: localized_property(IntProperty, name="Anchor Frame", default=0)


CLASSES = (BVHContactInterval,)
SCENE_PROPERTIES = (
    "bvh_contacts", "bvh_contact_index", "bvh_contact_point_source", "bvh_contact_iterations",
    "bvh_contact_max_root_L", "bvh_contact_max_joint_degrees", "bvh_contact_transition_seconds",
    "bvh_contact_tolerance_L", "bvh_contact_show_advanced",
    "bvh_contact_video_path", "bvh_contact_video_start_frame",
)


def register_contact_settings():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.bvh_contacts = CollectionProperty(type=BVHContactInterval)
    bpy.types.Scene.bvh_contact_index = IntProperty(default=0, min=0)
    bpy.types.Scene.bvh_contact_point_source = localized_enum(
        name="Capture Point From",
        items=[
            ("BONE_HEAD", "Bone Head / Joint Point", "Record the selected bone head at the current frame."),
            ("CURSOR", "3D Cursor", "Record the 3D Cursor position as a bone-local contact point and world anchor."),
        ],
        default="BONE_HEAD",
    )
    bpy.types.Scene.bvh_contact_iterations = localized_property(
        IntProperty, name="Solver Iterations", default=6, min=1, max=30,
    )
    bpy.types.Scene.bvh_contact_max_root_L = localized_property(
        FloatProperty, name="Root Shift Limit (Reference L)", default=.025, min=0., max=1.,
        description="Maximum root shift as a multiple of the reference length shown in the report.",
    )
    bpy.types.Scene.bvh_contact_max_joint_degrees = localized_property(
        FloatProperty, name="Joint Rotation Limit (degrees)", default=3., min=0., max=45.,
        description="Maximum local rotation change from the source motion.",
    )
    bpy.types.Scene.bvh_contact_transition_seconds = localized_property(
        FloatProperty, name="Contact Blend (seconds)", default=.15, min=0., max=5.,
    )
    bpy.types.Scene.bvh_contact_tolerance_L = localized_property(
        FloatProperty, name="Contact Target Tolerance (Reference L)", default=.005, min=.000001, max=1.,
    )
    bpy.types.Scene.bvh_contact_show_advanced = localized_property(
        BoolProperty, name="Contact Details", default=False,
    )
    bpy.types.Scene.bvh_contact_video_path = localized_property(
        StringProperty, name="Reference Video", default="", subtype="FILE_PATH",
    )
    bpy.types.Scene.bvh_contact_video_start_frame = localized_property(
        IntProperty, name="Video Start Frame", default=1,
    )


def unregister_contact_settings():
    for name in SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
