# BVH Motion Retargeter 5.0.0

5.0 connects contact editing, whole-body temporal solving and VMD/FBX output in one Blender workflow.

- Add arm-rotation inspection and two spin-repair modes: continuous rotation representation retains sampled poses; confirmed bad intervals are rebuilt between trusted poses, preserving other bones and translation tracks.
- Add manually confirmed contact tracks with editable owner bones, local points, world anchors, intervals and plane normals, saved in the `.blend`.
- Jointly solve root translation and ancestor rotations across time, with regularized correction velocity and acceleration.
- Use point and sliding-plane modes for heel, toe, knee, palm or custom contacts.
- Capture anchors from a bone head or the 3D Cursor; set root/rotation limits, blend duration and target tolerance.
- Create a separate corrected armature and Action. Linked character mesh objects are copied and redirected to the result while sharing their geometry data.
- Keep preserved-VMD edits within the imported session's exportable bone mapping, retaining other translation tracks and morph, camera, light, shadow and IK-switch sections.
- Open a video reference, inspect English/Chinese summaries and check per-frame limits and actual Action writeback.
- Retain Mixamo, UE4, UE5 and VRM workflows and the black/white character templates.

Add and confirm contacts, create the correction copy, then inspect and refine or export it. Full-interval and blend-interior residuals are reported separately, including samples that remain outside the requested tolerance.

Supports Blender 4.2 and later. The solver uses Blender's bundled NumPy; no additional model weights or SciPy installation is needed.
