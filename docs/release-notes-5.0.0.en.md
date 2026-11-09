# BVH Motion Retargeter 5.0.0

Edit captured motion, correct contacts and arm spins, and export VMD or FBX from Blender.

- Inspect arm rotations and create a rotation-continuity copy that retains integer-frame poses. Rebuild confirmed capture errors between trusted poses on both sides, for intervals up to **3 seconds**. Inspection leaves normal arm circles unchanged.
- Author manually confirmed heel, toe, knee, palm and custom contact intervals, saved with the `.blend`.
- Jointly solve root translation and contact-chain rotations across time, with smooth changes to the correction.
- Use fixed-point or sliding-plane contacts, with root/rotation limits, blend duration and contact tolerance controls.
- Create separate corrected armatures and Actions, with linked character mesh copies that share geometry.
- Refine imported VMD while preserving untouched tracks and other VMD sections, or create new FK VMD motion.
- Export Mixamo, UE4 and UE5 FBX; retain VRM body retargeting and Black/White character templates.
- Open reference footage, compare with the source and inspect English or Chinese motion reports.

Requires **Blender 4.2 or later**. Download the installation ZIP from [GitHub Releases](https://github.com/BacteriaJun/BVH-Motion-Retargeter/releases/latest), use **Edit → Preferences → Add-ons / Extensions → Install from Disk**, then enable the add-on. Open **3D Viewport → N → BVH Retarget** and choose the interface language.

See the [user workflows](https://github.com/BacteriaJun/BVH-Motion-Retargeter/blob/V5.0.0/README.md#common-workflows) for VMD, BVH/FBX, contacts and arm-spin repair.
