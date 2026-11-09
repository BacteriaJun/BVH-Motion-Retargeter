# Arm rotation and spin repair / 手臂旋转修复

The workflow separates representation discontinuities from incorrect captured
poses. A raw Euler jump of 360 degrees can represent almost no physical change;
quaternions q and -q likewise represent the same orientation. Conversely, a real
sequence of incorrect poses can travel a full turn even with continuous channels.

## Blender workflow

Select the affected pose bones, then use **Motion Review / Cleanup → Arm Rotation
/ Spin Repair**. The default operates on selected bones. Disable selected-only to
match recognized shoulder, arm, forearm and wrist names in Mixamo/BVH, UE and VMD
rigs. Imported VMD sessions use only mapped exportable bones.

**Inspect Arm Rotations** records local SO(3) path length, angular speed and
candidate windows. The detector does not infer the actor's intent or authorize
changes. Review candidates against the source video, including genuine arm
circles, turns, expressive gestures and fast motions.

**Create Rotation Continuity Copy** samples all original integer frames plus the
selected channels' original key times. It replaces selected rotation channels by
normalized, continuous-sign quaternion keys with linear component interpolation.
All those sampled orientations are retained; between-key interpolation follows
the quaternion representation. Dense correctly sampled full turns are retained.
It cannot remove a turn already present in the sampled poses.

For incorrect poses, set **First/Last Bad Rotation Frame** and confirm the error.
The frames immediately before and after must be trusted. **Create Rotation Error
Repair Copy** replaces only poses between those trusted boundaries by a
constant-angular-speed shortest SO(3) arc. The default and maximum supported bad
duration is three seconds; near-180-degree trusted endpoint separation is
refused because the intended direction is ambiguous. Repair does not recover
unobserved details or certify joint limits. It differs from the three-degree
denoising/contact edit cap: a confirmed misrecognition may require much larger
rotation changes, which the report records.

Changing interval or scope clears confirmation. Confirmation is also bound to
the source armature name and chosen bone names; changing source/selection needs
confirmation again. A source video is used for human review, not automatic pose
inference. Short bad segments can be handled independently rather than removing
a long interval containing valid motion.

Both operations create a separate armature and Action and redirect copied mesh
objects to it, sharing geometry. The original object and Action stay intact.
All location/scale channels and unselected bone curves retain their keys and
metadata. Selected rotation channels are rebaked across the Action: exterior
integer-frame orientations and original keyed orientations are preserved, but
their old Euler/quaternion component values and exterior subframe interpolation
are not promised identical. Fractional keys inside a repaired trusted bracket
are replaced consistently with that arc. Native writeback is checked at every
sampled time before the result is retained.

Constraints, drivers, active NLA mixing and rotation-curve modifiers need baking
before editing. Source-preserving VMD repair rejects unmapped bones instead of
creating edits that silently disappear in export. Standard VMD preservation and
FBX workflows are used after selecting the result.

## 中文操作要点

1. 进入姿态模式，选中出问题的骨骼，点击“检查手臂旋转”。
2. 整帧姿态正确、插值却多绕圈：使用“创建旋转连续化副本”。
3. 整帧姿态也错：只标记错误帧，两侧各留一个可信帧，确认后创建异常修复副本。
4. 所选旋转轨会重采样为四元数；其他骨骼及所有平移、缩放轨保留。
5. 检查副本后再进行去抖、接触修正和导出。扫描不自动删除正常转臂。

The distinction is consistent with Blender's [Euler discontinuity
filter](https://docs.blender.org/manual/en/latest/editors/graph_editor/channels/editing.html)
and the shortest-arc rotation interpolation described in [SciPy's Slerp
documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.transform.Slerp.html).
The implementation uses the standard library and Blender's bundled mathutils;
SciPy is not a runtime dependency.
