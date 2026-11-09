# BVH Motion Retargeter 5.0

[![Release](https://img.shields.io/github/v/release/BacteriaJun/BVH-Motion-Retargeter)](https://github.com/BacteriaJun/BVH-Motion-Retargeter/releases/latest)
[![CI](https://github.com/BacteriaJun/BVH-Motion-Retargeter/actions/workflows/ci.yml/badge.svg)](https://github.com/BacteriaJun/BVH-Motion-Retargeter/actions/workflows/ci.yml)
[![Blender](https://img.shields.io/badge/Blender-4.2%2B-orange)](https://www.blender.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**English** | [简体中文](README_zh-CN.md)

Refine captured motion in Blender: edit VMD, correct contacts and arm-rotation errors, retarget BVH, and export VMD or Mixamo/UE4/UE5 FBX.

- **VMD editing:** import editable bone/control tracks and preserve untouched motion, morph, camera, light, shadow and IK-switch records on export.
- **Contact correction:** jointly adjust root translation and contact-chain rotations across time using manually confirmed heel, toe, knee, palm or custom contacts.
- **Arm-spin repair:** inspect rotation paths, make rotation channels continuous, or rebuild a confirmed bad interval between trusted poses.
- **Motion cleanup:** create rotation-denoising copies, inspect whole-body motion and compare edits with the source.
- **Retargeting and characters:** Mixamo, UE4, UE5 and VRM body workflows, Black/White templates and custom characters.
- **Editable copies:** retain the original armature and Action; continue refining the result with English or Chinese controls and reports.

## Installation

Requires **Blender 4.2 or later**.

1. Download `bvh_motion_retargeter_v5.0.0_release.zip` from [GitHub Releases](https://github.com/BacteriaJun/BVH-Motion-Retargeter/releases/latest).
2. Open **Edit → Preferences → Add-ons / Extensions → Install from Disk**, select the ZIP and enable **BVH Motion Retargeter**.
3. In the 3D Viewport, press **N** and open **BVH Retarget**.
4. Choose **Auto**, **简体中文** or **English** under **Language / 界面语言**. Auto follows Blender's language.

The installation ZIP includes both character templates.

## Common workflows

### Edit and export VMD

1. Select **VMD** and choose the source file.
2. Choose **Reference Preview** to create a reference armature, or **Selected MMD Rig** to use a compatible character rig.
3. Click **Import Editable VMD**, then edit the animation or use the cleanup tools.
4. Select the final armature, choose **Preserve Imported VMD** and export to a new file.
5. Save the `.blend` to retain the original VMD, edit session and correction settings.

Untouched export is byte-identical to the imported VMD. Edited mapped tracks are sampled at 30 Hz; other records are retained. VMD stores motion; a compatible MMD/PMX rig supplies the character's proportions and model-specific effects.

To export BVH/Mixamo motion as VMD, use **New FK Motion** and match the target MMD bone names, rest axes and units. New FK files disable standard leg/toe IK by default. See [VMD editing and export](docs/vmd-workflow.md).

### Retarget BVH and export FBX

1. Choose the `.bvh` file and a matching built-in or custom JSON source mapping.
2. Select **Mixamo Standard**, **Unreal Engine 4 Humanoid**, **Unreal Engine 5 Humanoid** or **VRM Humanoid Body**.
3. Create a target armature, bind a compatible armature, or retarget to a character template. For VRM, use a compatible character armature.
4. Refine the resulting Action, select the final armature and export with **Mixamo FBX**, **UE4 FBX**, **UE5 FBX** or **Auto**.

Black and White templates are included; Custom supports FBX, VRM, GLB and GLTF characters. Unreal output uses a humanoid hierarchy and root bone for the project's Skeleton and retarget setup. FBX profiles sample every frame.

### Correct contacts

Apply any rotation repair or denoising before marking contacts on the armature you want to refine.

1. Under **Motion Review / Cleanup → Manual Contact Correction**, add an interval and choose its owner bone.
2. At a trusted contact-start frame, use the **3D Cursor** to place a sole, knee or palm point, then click **Capture Contact & Set Start**. Bone Head captures a joint point.
3. Set the end frame and choose **Pin Contact Point** or **Slide on Plane**. Enable **Confirm Contact** after reviewing the interval against the video.
4. Set root/rotation limits and blend duration, then click **Create Contact Correction Copy**.
5. Use **Compare with Source → View Motion Report**, review the motion, and export the selected result.

Point mode retains a fixed point while allowing rotation around it; plane mode allows movement along the plane. Mark separate intervals for changing supports, leaving airborne motion unconfirmed. Reports show full-interval and blend-interior residuals. Contacts persist in the `.blend`.

Open reference footage in a split editor area. Video start frame aligns the origin; when video and scene frame rates differ, use their timestamps to identify the contact interval. See [contact solving](docs/contact_solver.md).

### Repair arm spins

Enter Pose Mode, select the affected upper arm, forearm or wrist, then open **Motion Review / Cleanup → Arm Rotation / Spin Repair**. The default processes selected bones.

1. Click **Inspect Arm Rotations** and review the report against the source video.
2. If sampled poses are correct but interpolation spins, use **Create Rotation Continuity Copy**. It retains integer-frame poses and converts selected rotation tracks to continuous-sign quaternion keys.
3. If captured poses are wrong, set **First/Last Bad Rotation Frame**, confirm the error and click **Create Rotation Error Repair Copy**. The marked interval supports up to **3 seconds**, with a trusted pose immediately before and after it.
4. Compare the copy, then continue cleanup, contact correction or export.

Inspection does not automatically remove normal arm circles. Select the final corrected armature when exporting. See [rotation repair](docs/rotation-repair.md).

## Documentation

- [User guide](docs/user-guide.md)
- [VMD editing and export](docs/vmd-workflow.md)
- [Contact solver](docs/contact_solver.md)
- [Arm rotation repair](docs/rotation-repair.md)
- [Root motion and FBX](docs/root-motion-validation.md)
- [Release checks](docs/release-readiness.md)
- [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## Development

Use Python 3.12 for repository checks. The add-on runs with Blender's bundled Python and NumPy.

```sh
git clone https://github.com/BacteriaJun/BVH-Motion-Retargeter.git
cd BVH-Motion-Retargeter
python -m pip install ruff==0.14.4 numpy==2.3.5
python scripts/fetch_templates.py
ruff check .
python -m unittest discover -s tests -v
python scripts/build_release.py
```

The build verifies template hashes, package contents and version metadata, then writes the installation ZIP to `dist/`. CI covers repository checks and native Blender workflows on Linux and Windows.

**Author:** Junius Tang / [BacteriaJun](https://github.com/BacteriaJun) · **License:** [MIT](LICENSE)
