# User Guide

## Installation

1. Download the latest release ZIP from GitHub Releases.
2. Open Blender 4.2 or later.
3. Go to `Edit > Preferences > Add-ons` or `Extensions`.
4. Install the ZIP package and enable **BVH Motion Retargeter**.
5. Open the 3D Viewport, press `N`, and select the `BVH Retarget` tab.
6. Use **Language / 界面语言** at the top of the panel to select Auto, 简体中文 or English.

## Editable VMD

Select **VMD**, choose a source file and import it to the reference armature or a selected compatible MMD rig. Edit the Action, then choose **Preserve Imported VMD** to export the edited motion while retaining other source records. Saving the Blender project retains the source VMD and editing session.

For new motion from another skeleton, use **New FK Motion** and match the target bone names, rest axes and units. See the [VMD workflow](vmd-workflow.md) for mapping and sampling details.

## Whole-body motion inspection and source comparison

Under **Motion Review / Cleanup**, use **Inspect Export Range** for the active armature. For a before/after comparison, keep the original armature as **Source for Comparison**, make the edited copy active, and select **Compare with Source**. Both rigs must have matching bone names, hierarchy and rest geometry, with Actions covering the selected range on the same scene timeline.

Select **View Motion Report** to open `BVH_Motion_Review_Summary` in a Blender Text Editor. It follows the add-on language selector. Numeric results are stored separately in `BVH_Last_Motion_Report`; save the `.blend` to retain the report and source selection.

The report measures changes relative to the chosen source and identifies discontinuities and under-sampled half-turn increments. Inspection preserves source Actions and restores the scene frame/subframe.

## Arm rotation repair

In Pose Mode, select the affected arm, forearm or wrist bones. Under **Arm Rotation / Spin Repair**, inspect the motion and source video. Use **Create Rotation Continuity Copy** when the sampled poses are correct but interpolation spins between them. For incorrect captured poses, mark the first and last bad frames, confirm the error and choose **Create Rotation Error Repair Copy**. The adjacent frames must be trusted; repair intervals can be up to three seconds.

Both operations create a separate copy. Select that result for further editing or export. See [rotation repair](rotation-repair.md) for the channel and interpolation details.

## Contact correction

Select the animated armature and open **Manual Contact Correction**. Add a contact, choose its bone and place the 3D Cursor at the heel, toe, knee or palm point. At the start frame, capture the contact and world anchor; set the end frame, choose point pinning or sliding-plane mode, then confirm it. Add other simultaneous contacts before selecting **Create Contact Correction Copy**.

Use point mode for a planted point or a toe pivot; use plane mode when movement along the surface should remain. Keep airborne intervals unconfirmed. Compare the result with the source and inspect its motion report before export. Contacts and reports are saved in the `.blend`. See [contact solving](contact_solver.md).

## Basic conversion

1. Select a BVH source file.
2. Keep the built-in mapping unless the BVH uses custom bone names.
3. Choose a target rig profile and binding mode.
4. Select the target armature when using a binding workflow.
5. Click the main retarget button.

Character templates include **White**, **Black** and a **Custom** file option. Retired built-in colour selections migrate to White when an existing project is opened.

## Export

- `Auto` chooses a preset from the target rig profile.
- `Mixamo FBX` creates general Mixamo-compatible output.
- `UE4 FBX` uses Unreal Engine 4 humanoid settings.
- `UE5 FBX` uses Unreal Engine 5-friendly settings.

Enable `Auto Export After Convert` to export immediately after a successful conversion.

## VRM body retargeting

Import the VRM model first, select its armature, and choose `VRM Humanoid Body`. The add-on maps only humanoid body bones and ignores secondary `J_Sec_*` bones.

Use `VRM Leg Axis Correction` and the independent knee controls only when the thigh or knee area needs local-axis correction.
