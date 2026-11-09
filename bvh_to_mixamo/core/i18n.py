"""Per-add-on English/Chinese UI, without changing Blender preferences.

Enum strings are held for the life of this module: Blender keeps references to
Python callback item strings. Only display text is translated; identifiers,
paths, bone names and animation values are never rewritten.
"""

from __future__ import annotations

import re
import string

try:
    import bpy
except ModuleNotFoundError:  # Pure catalog/format tests do not require Blender.
    bpy = None

try:
    from .i18n_errors import ERROR_TRANSLATIONS
except ImportError:
    ERROR_TRANSLATIONS = {}

CONTEXT = "BVH_MOTION_RETARGETER"
DOMAIN = "bvh_to_mixamo.interface"

TRANSLATIONS = {
    "Language / 界面语言": "Language / 界面语言",
    "Choose the language for this add-on only.": "仅切换本插件的界面语言。",
    "1. Source Motion": "1. 源动作",
    "1. VMD Source": "1. VMD 源动作",
    "2. Source Mapping": "2. 源骨骼映射",
    "3. Target Rig Profile": "3. 目标骨架",
    "4. Binding Mode": "4. 绑定方式",
    "5. Retarget Settings": "5. 重定向设置",
    "6. FBX Export": "6. FBX 导出",
    "BVH Motion Retargeter": "BVH 动作重定向",
    "BVH Motion Retargeter {version}": "BVH 动作重定向 {version}",
    "BVH Source File": "BVH 源文件",
    "Source Format": "源格式",
    "Source Mapping": "源骨骼映射",
    "Binding Mode": "绑定方式",
    "Create Target Armature": "新建目标骨架",
    "Bind to Selected Armature": "绑定到所选骨架",
    "Bind to Character Template": "绑定到人物模板",
    "Target Rig Profile": "目标骨架配置",
    "Mixamo Standard": "Mixamo 标准骨架",
    "Unreal Engine 4 Humanoid": "Unreal Engine 4 人形骨架",
    "Unreal Engine 5 Humanoid": "Unreal Engine 5 人形骨架",
    "VRM Humanoid Body": "VRM 人体骨架",
    "Built-in Default Mapping": "内置默认映射",
    "Custom Mapping JSON": "自定义映射 JSON",
    "Character Template": "人物模板",
    "Custom Character File": "自定义人物文件",
    "Custom FBX / VRM": "自定义 FBX / VRM",
    "Default Character": "默认人物",
    "Default White": "白色人物",
    "Default Black": "黑色人物",
    "White": "白色",
    "Black": "黑色",
    "Root Motion Handling": "根运动处理",
    "Root Motion": "根运动",
    "Keep Source Motion": "保留源运动",
    "In-place Animation": "原地动作",
    "Scale by Leg Length": "按腿长缩放",
    "UE5 Root Motion": "UE 根运动",
    "No Root Motion": "固定根骨骼",
    "Root Bone Motion": "根骨骼运动",
    "Pelvis Only": "仅保留骨盆运动",
    "Create UE5 Helper Bones": "生成 UE 辅助骨骼",
    "VRM Leg Axis Correction": "VRM 腿部轴向修正",
    "Left Knee Compensation": "左膝补偿",
    "Right Knee Compensation": "右膝补偿",
    "Left Knee": "左膝",
    "Right Knee": "右膝",
    "FBX Export Preset": "FBX 导出预设",
    "Preset": "预设",
    "Auto": "自动",
    "FBX Output Path": "FBX 输出路径",
    "Auto Export After Convert": "转换后自动导出",
    "Include Mesh": "包含网格",
    "Last Output Armature": "上次输出骨架",
    "Simplify Curves After Bake": "烘焙后精简曲线",
    "Simplify Factor": "曲线精简误差",
    "Match BVH Frame Rate": "匹配 BVH 帧率",
    "VMD Source": "VMD 源文件",
    "VMD Output": "VMD 输出文件",
    "Import To": "导入到",
    "Reference Preview": "参考骨架预览",
    "Selected MMD Rig": "所选 MMD 骨架",
    "VMD Export": "VMD 导出",
    "Preserve Imported VMD": "保留原 VMD 数据",
    "New FK Motion": "新建 FK 动作",
    "FK Mapping": "FK 骨骼映射",
    "Japanese / MMD": "日文 / MMD 骨名",
    "Target Finger Digits": "目标指骨数字格式",
    "Full-width １/２/３": "全角 １/２/３",
    "ASCII 1/2/3": "半角 1/2/3",
    "Blender Units per MMD Unit": "每个 MMD 单位对应的 Blender 单位",
    "Estimate Scale from Reference Legs": "按参考腿长估算比例",
    "Import Start Frame": "导入起始帧",
    "Use VMD 30 FPS": "使用 VMD 30 帧/秒",
    "Overwrite Existing Output": "覆盖已有输出文件",
    "Allow Large Root Discontinuities": "允许根运动大幅跳变",
    "Filter Window (seconds)": "滤波窗口（秒）",
    "Denoise Strength": "去抖强度",
    "Maximum Rotation Change (degrees)": "最大旋转修正（度）",
    "Only Selected Pose Bones": "仅处理选中的姿态骨骼",
    "First Bad Frame": "首个异常帧",
    "Last Bad Frame": "最后异常帧",
    "Root Bone (optional)": "根骨骼（可选）",
    "Confirmed Capture Error in Source Video": "已对照原视频确认捕捉异常",
    "Motion Review / Cleanup": "动作检查与清理",
    "Inspect Export Range": "检查导出区间",
    "Inspect Motion": "检查动作",
    "Motion Review": "动作检查",
    "Source": "源动作",
    "Frame range": "帧区间",
    "Sampled frames": "采样帧数",
    "Bones": "骨骼数",
    "Maximum root step (L)": "最大根位移步长（L）",
    "Maximum root speed (L/s)": "最大根速度（L/秒）",
    "Maximum root acceleration (L/s²)": "最大根加速度（L/秒²）",
    "Compared copy": "对比副本",
    "Compared-copy maximum root speed (L/s)": "副本最大根速度（L/秒）",
    "Compared-copy maximum root acceleration (L/s²)": "副本最大根加速度（L/秒²）",
    "Compared-copy maximum angular speed (degrees/s)": "副本最大角速度（度/秒）",
    "Maximum rotation change from source (degrees)": "相对源动作的最大旋转变化（度）",
    "Maximum bone-head change from source (L)": "相对源动作的最大骨骼头部位移变化（L）",
    "Largest rotation changes from source (bone / degrees / frame)": "旋转变化最大的骨骼（骨名 / 度 / 帧）",
    "Largest sampled angular speeds (bone / degrees per second)": "采样角速度最大的骨骼（骨名 / 度每秒）",
    "Direction-ambiguous half-turn steps": "方向无法判定的半转步数",
    "L is the source reference leg length in world space.": "L 为源骨架在世界空间中的参考腿长。",
    "Measurements describe sampled motion and changes from the selected source.": "测量结果描述采样运动，以及相对所选源动作的变化。",
    "Source for Comparison": "对比源骨架",
    "Compare with Source": "与源动作对比",
    "View Motion Report": "查看动作报告",
    "Choose the original armature; select the edited copy as the active object.": "指定原始骨架，并将修改后的副本设为活动对象。",
    "Compare aligned source and edited copies over every frame in the review range.": "逐帧对比同一时间轴上对齐的原动作与修改副本。",
    "Open the latest motion measurements in Blender's Text Editor.": "在 Blender 文本编辑器中打开最近的动作测量报告。",
    "Full-body motion measurements saved. See Motion Report.": "全身动作测量已保存，可查看动作报告。",
    "Source comparison saved. See Motion Report.": "源动作对比已保存，可查看动作报告。",
    "Choose the source armature for comparison.": "请选择用于对比的原始骨架。",
    "Compare copies with matching bone names and rest hierarchy.": "请对比骨名和静止层级一致的动作副本。",
    "Comparison Action must cover every frame in the review range.": "对比动作需覆盖检查区间的每一帧。",
    "Motion review requires finite, nonzero bone axes.": "动作检查需要有效且非零的骨骼轴。",
    "Bake mirrored or sheared bone transforms before motion review.": "请先烘焙镜像或剪切的骨骼变换，再检查动作。",
    "Create Denoised Copy": "创建去抖副本",
    "Create Root Repair Copy": "创建根运动修复副本",
    "Short Capture Error (up to 150 ms)": "短捕捉异常（最长 150 毫秒）",
    "Import Editable VMD": "导入可编辑 VMD",
    "Export VMD": "导出 VMD",
    "Select VMD Source": "选择 VMD 源文件",
    "Select VMD Output": "选择 VMD 输出文件",
    "Select BVH File": "选择 BVH 文件",
    "Select Character Template": "选择人物模板",
    "Select FBX Output Path": "选择 FBX 输出路径",
    "Select Mapping JSON": "选择映射 JSON",
    "Convert / Retarget BVH": "转换 / 重定向 BVH",
    "Export with Selected Preset": "按所选预设导出",
    "Export Mixamo FBX": "导出 Mixamo FBX",
    "Export UE4 FBX": "导出 UE4 FBX",
    "Export UE5 FBX": "导出 UE5 FBX",
    "Retarget to Selected Armature": "重定向到所选骨架",
    "Retarget to Character Template": "重定向到人物模板",
    "Using built-in default_mixamo_mapping.json": "使用内置 default_mixamo_mapping.json",
    "Built-in mapping file is missing; fallback mapping will be used.": "内置映射文件缺失，将使用默认映射。",
    "Select a custom mapping JSON file.": "请选择自定义映射 JSON 文件。",
    "Built-in character template is missing.": "内置人物模板缺失。",
    "Select the target VRM Armature first.": "请先选择目标 VRM 骨架。",
    "Select a Mixamo-compatible target armature first.": "请先选择兼容 Mixamo 的目标骨架。",
    "Selected VRM armature: {name}": "所选 VRM 骨架：{name}",
    "Selected target: {name}": "所选目标：{name}",
    "Built-in template: {name}": "内置模板：{name}",
    "Last output: {name}": "上次输出：{name}",
    "Solver: Constraint Bake retargeting": "求解方式：约束烘焙重定向",
    "UE profile: root → pelvis → spine_01": "UE 骨架：root → pelvis → spine_01",
    "Optional IK/twist helper bones are non-deforming.": "可选 IK／扭转辅助骨骼不参与网格变形。",
    "VRM profile: Mixamo intermediate rig → J_Bip body bones": "VRM 配置：Mixamo 中间骨架 → J_Bip 人体骨骼",
    "J_Sec secondary hair/skirt/sleeve/accessory bones are ignored.": "不处理 J_Sec 头发、裙摆、袖子和饰物辅助骨骼。",
    "Root travel and default finger tracks are retained.": "保留根位移，默认保留手指轨道。",
    "Needs trusted frames on both sides; no tail prediction.": "异常段前后均需可信帧；不预测缺失的尾段。",
    "FK output: match the actual MMD model rest pose.": "FK 输出需匹配目标 MMD 模型的静止姿态。",
    "Standard leg IK is disabled in new FK files.": "新建 FK 文件会关闭标准腿部 IK。",
    "Reference FK geometry; native MMD IK is not evaluated.": "参考骨架用于 FK 预览，不执行原生 MMD IK。",
    "Use a matching MMD rig for final model proportions.": "使用匹配的 MMD 骨架呈现目标模型比例。",
    "• Stable Constraint Bake retargeting pipeline": "• 约束烘焙重定向",
    "• VMD, Mixamo, UE4/UE5 and VRM Body workflows": "• VMD、Mixamo、UE4/UE5 与 VRM 人体流程",
    "• Black and white Mixamo characters": "• 内置黑、白 Mixamo 人物",
    "• Integrated Mixamo and UE4/UE5 FBX export presets": "• Mixamo 与 UE4/UE5 FBX 导出预设",
    "• VRM body-only mapping with knee compensation controls": "• VRM 人体映射与膝部补偿",
    "Select the source BVH motion capture file.": "选择源 BVH 动捕文件。",
    "Read the BVH frame time and apply the matching frame rate to the Blender scene.": "读取 BVH 帧时长并设置场景帧率。",
    "Choose how the converted motion will be applied.": "选择转换动作的应用方式。",
    "Create a new target-format armature in the current scene.": "在当前场景中新建目标格式骨架。",
    "Retarget the BVH motion to the selected target armature.": "将 BVH 动作重定向到所选目标骨架。",
    "Import a built-in or custom character template and retarget the BVH motion to it.": "导入内置或自定义人物模板并绑定 BVH 动作。",
    "Choose the final target rig naming convention and structure.": "选择目标骨架的命名与层级。",
    "Use the standard mixamorig:* Mixamo bone naming.": "使用标准 mixamorig:* Mixamo 骨名。",
    "UE-style three-spine humanoid for UE4 retargeting; not the Epic mannequin asset.": "使用三节脊柱的 UE 人形骨架进行 UE4 重定向。",
    "Convert to UE-style root/pelvis/spine_01 naming with optional IK/twist helper bones.": "转换为 UE 的 root/pelvis/spine_01 命名，可添加 IK／扭转辅助骨骼。",
    "Retarget to VRM J_Bip body bones while ignoring J_Sec secondary hair, skirt, sleeve, and accessory bones.": "重定向到 VRM J_Bip 人体骨骼，不处理 J_Sec 头发、裙摆、袖子和饰物骨骼。",
    "Choose the source BVH to internal Mixamo mapping configuration.": "选择 BVH 源骨骼到 Mixamo 中间骨架的映射。",
    "Use presets/default_mixamo_mapping.json.": "使用 presets/default_mixamo_mapping.json。",
    "Use a custom BVH-to-Mixamo bone mapping JSON file.": "使用自定义 BVH 到 Mixamo 的骨骼映射 JSON。",
    "Select a custom BVH-to-Mixamo intermediate mapping JSON file.": "选择 BVH 到 Mixamo 中间骨架的自定义 JSON 映射文件。",
    "Choose the character template used by the template-binding workflow.": "选择绑定动作使用的人物模板。",
    "Built-in character template with a white material variant.": "内置白色材质人物模板。",
    "Built-in character template with a black material variant.": "内置黑色材质人物模板。",
    "Built-in white material variant with the same template rig": "共用标准骨架的白色材质人物",
    "Built-in black material variant with the same template rig": "共用标准骨架的黑色材质人物",
    "Use a user-selected FBX, VRM, GLB, or GLTF character template.": "使用自选 FBX、VRM、GLB 或 GLTF 人物模板。",
    "Select a custom FBX, VRM, GLB, or GLTF character file.": "选择自定义 FBX、VRM、GLB 或 GLTF 人物文件。",
    "Control how root/hips translation is transferred during retargeting.": "设置重定向时根骨骼／髋部位移的传递方式。",
    "Keep the original BVH hips translation.": "保留 BVH 原有髋部位移。",
    "Reduce horizontal root motion for loopable game animation.": "减少水平根位移，制作原地循环动作。",
    "Scale root translation using the source/target leg-length ratio.": "按源骨架与目标骨架的腿长比例缩放根位移。",
    "Control root/pelvis translation when converting to the UE5 humanoid profile.": "设置转换为 UE 人形骨架时根骨骼与骨盆的位移。",
    "Keep root stationary while retaining pelvis animation.": "固定根骨骼，保留骨盆动作。",
    "Move horizontal pelvis travel to the root bone.": "将骨盆水平位移分配给根骨骼。",
    "Keep translation on the pelvis without splitting it to the root.": "位移保留在骨盆上，不拆分到根骨骼。",
    "Generate Manny-style IK bones and lightweight twist helper bones. Helper bones are non-deforming by default.": "生成 IK 和轻量扭转辅助骨骼，辅助骨骼默认不参与变形。",
    "Correct VRM thigh front/back local-axis orientation and use knee compensation while preserving the calf and foot chain.": "修正 VRM 大腿前后局部轴向，使用膝部补偿并保留小腿和脚部链。",
    "Fine-tune only the left lower-leg roll to reduce knee seam twisting. Foot and toe bones are preserved.": "微调左小腿轴向，减轻膝部接缝扭转，保留脚与脚趾骨骼。",
    "Fine-tune only the right lower-leg roll. Foot and toe bones are preserved.": "微调右小腿轴向，保留脚与脚趾骨骼。",
    "Choose the FBX export preset. Auto selects Mixamo or UE5 according to the target rig profile.": "选择 FBX 导出预设，自动模式按目标骨架匹配。",
    "Automatically select the export preset from the target rig profile.": "按目标骨架自动选择导出预设。",
    "Use the Mixamo/general FBX export preset.": "使用 Mixamo／通用 FBX 导出设置。",
    "Unreal-oriented animation FBX; retarget to your actual UE4 Skeleton.": "导出 UE 动画 FBX，导入后绑定到项目的 UE4 骨架。",
    "Use Unreal Engine 5 friendly FBX export settings.": "使用适合 Unreal Engine 5 的 FBX 导出设置。",
    "Select the FBX file path used by manual or automatic export.": "设置手动或自动导出的 FBX 文件路径。",
    "Automatically export with the selected FBX preset after a successful conversion.": "转换成功后按所选 FBX 预设自动导出。",
    "Include meshes bound to the armature during FBX export. Disable for animation-only tests.": "导出 FBX 时包含绑定网格；关闭后仅导出动画骨架。",
    "Name of the most recent armature generated or bound by the add-on.": "本插件最近生成或绑定的骨架名称。",
    "Reduce redundant F-curves created by per-frame BVH baking.": "减少 BVH 逐帧烘焙产生的冗余曲线关键帧。",
    "F-curve simplification strength. Higher values produce stronger keyframe reduction.": "曲线减键的允许误差；值越大，保留的关键帧通常越少。",
    "Import editable VMD motion.": "导入可编辑的 VMD 动作。",
    "Convert BVH motion.": "转换 BVH 动作。",
    "Create an explicit generic FK reference; VMD contains no rest skeleton.": "创建通用 FK 参考骨架；VMD 文件不包含静止骨架。",
    "Use Japanese bone names or mmd_bone.name_j on a compatible selected rig.": "按日文骨名或 mmd_bone.name_j 绑定所选兼容骨架。",
    "Patch edited mapped bones, retaining all untouched sections.": "更新已编辑骨轨道，保留未编辑的数据区段。",
    "Create explicit FK channels from a mapped rig; target rest and IK settings must match.": "从已映射骨架创建 FK 轨道，并匹配目标模型的静止姿态与 IK 设置。",
    "Map mixamorig:* or source body bone names.": "映射 mixamorig:* 或源人体骨名。",
    "Use Japanese/VMD-labelled bone names.": "使用日文骨名或骨架声明的 VMD 名称。",
    "Common MMD and supplied capture names.": "使用常见 MMD 全角数字指骨名称。",
    "Use only when these names match the target model.": "选择与目标模型一致的数字命名。",
    "For new FK output only: match source leg length to the generic reference. Calibrate to the actual MMD model for final use.": "用于新建 FK 输出：按参考骨架腿长匹配比例，可按目标模型校准。",
    "Explicitly permit reviewed cuts/teleports in new exports; otherwise severe root steps block export.": "允许已确认的切镜／瞬移；默认阻止严重根运动跳变的导出。",
    "Confirm these short samples are capture errors, with trusted samples on both sides. Actual jumps and camera cuts must not be reconstructed.": "对照原视频确认短段捕捉异常，并确保前后有可信帧；真实跳跃和切镜不进行插值修复。",
    "Select a BVH motion capture file.": "选择 BVH 动捕文件。",
    "Select a custom BVH-to-Mixamo mapping JSON file.": "选择自定义 BVH 到 Mixamo 的 JSON 映射。",
    "Select a custom FBX, VRM, GLB, or GLTF character template.": "选择自定义 FBX、VRM、GLB 或 GLTF 人物模板。",
    "Select the FBX output file path for Mixamo or UE5 export.": "设置 Mixamo 或 UE 的 FBX 输出路径。",
    "Convert BVH motion to Mixamo, UE5, or VRM-compatible target rigs.": "将 BVH 动作转换到 Mixamo、UE4/UE5 或 VRM 兼容骨架。",
    "Export the current or most recent output armature using the selected FBX export preset.": "按所选 FBX 预设导出当前骨架。",
    "Export the current or most recent output armature with the Mixamo/general FBX preset.": "按 Mixamo／通用 FBX 预设导出当前骨架。",
    "Export the current or most recent output armature with the built-in UE5 FBX preset.": "按内置 UE5 FBX 预设导出当前骨架。",
    "Export an Unreal-style humanoid FBX. Retarget to the actual UE4 skeleton in Unreal.": "导出 UE 人形骨架 FBX，并在 Unreal 中绑定目标 UE4 骨架。",
    "Import VMD to an FK reference or selected Japanese-named rig, retaining original sections for export.": "将 VMD 导入参考骨架或所选日文骨架，保留原数据供导出。",
    "Preserve the imported VMD sections, or explicitly create a new mapped FK motion.": "保留原 VMD 数据导出，或从映射骨架创建新的 FK 动作。",
    "Choose an existing .vmd source file.": "请选择已有的 .vmd 源文件。",
    "VMD imported: {count} editable bone tracks. Original extra tracks retained.": "VMD 已导入：{count} 条可编辑骨轨道，其余原始轨道已保留。",
    "VMD exported. See the motion report for retained tracks and FK limits.": "VMD 已导出，保留轨道详情见动作报告。",
    "Root discontinuity candidates: {frames}": "根运动跳变候选帧：{frames}",
    "No large root steps in the export range. See Motion Report.": "导出区间未发现大幅根运动跳变，详情见动作报告。",
    "Created a bounded rotation-cleanup copy. Translation and default-excluded fingers are retained.": "已创建有界旋转去抖副本，保留位移，默认保留手指轨道。",
    "Created a short root-gap repair copy. Review it against the source video.": "已创建短段根运动修复副本，请对照原视频查看。",
    "Create or select an Armature first, or complete one conversion before exporting.": "请先创建或选择骨架，或完成一次动作转换。",
    "Set the FBX output path first.": "请先设置 FBX 输出路径。",
    "{label} FBXexport completed: {path}": "{label} FBX 已导出：{path}",
    "FBX export failed: {error}": "FBX 导出失败：{error}",
    "Select a BVH source file first.": "请先选择 BVH 源文件。",
    "Select a valid .bvh file.": "请选择有效的 .bvh 文件。",
    "VRM retargeting requires a selected VRM Armature.": "请先选择目标 VRM 骨架。",
    "Bind-to-selected mode requires a selected Mixamo-compatible armature.": "绑定到所选骨架时，请先选择兼容 Mixamo 的骨架。",
    "Failed to load bone mapping JSON: {error}": "加载骨骼映射 JSON 失败：{error}",
    "BVH import failed. Check the file path and BVH format.": "BVH 导入失败，请检查文件路径和格式。",
    "The selected mapping does not match the BVH skeleton. Check the preset or custom JSON.": "所选映射与 BVH 骨架不匹配，请检查预设或自定义 JSON。",
    "Critical bone coverage is insufficient. Compatibility score {score}/100": "缺少必要骨骼，兼容性评分 {score}/100。",
    "Animation data may be incomplete. Please inspect the imported BVH.": "动画数据可能不完整，请检查导入的 BVH。",
    "VRM Humanoid Body requires binding to a selected/imported VRM armature; creating an empty VRM rig is not supported.": "VRM 人体模式需要绑定到所选或已导入的 VRM 骨架。",
    "Auto export is enabled, but no FBX output path is set.": "已启用自动导出，请设置 FBX 输出路径。",
    "Created target rig: {name} | Compatibility score {score}/100": "已创建目标骨架：{name}；兼容性评分 {score}/100。",
    "Character template import failed: {error}": "人物模板导入失败：{error}",
    "Missing critical VRM body bones: {names}": "缺少必要的 VRM 人体骨骼：{names}",
    "Target armature is missing some mapped bones; retarget quality may be affected: {count} bones": "目标骨架缺少 {count} 根映射骨骼。",
    "Animation retargeting failed.": "动作重定向失败。",
    "BVH animation retargeted to {name} | Target: {target} | Root: {root}": "BVH 已重定向到 {name}；目标：{target}；根运动：{root}",
    "Processing failed: {error}": "处理失败：{error}",
}

TRANSLATIONS.update({
    "Rotation repair limits are at most three seconds and 180 degrees.": "旋转修复区间最长三秒，最大姿态改动为180度。",
    "Confirm the selected rotation interval is a capture error first.": "请先确认所选旋转区间是捕捉错误。",
    "Rotation repair sample IDs must be integers.": "旋转修复帧号需为整数。",
    "Rotation repair needs trusted source samples on both sides; terminal tails are not repaired.": "修复区间两侧需有可信原始帧，不能重建没有后侧参考的尾段。",
    "Confirmed rotation interval exceeds the duration limit.": "确认的旋转异常区间超过时长上限。",
    "Trusted rotation endpoints are near 180 degrees apart; shortest-path direction is ambiguous.": "两侧可信姿态接近相差180度，无法可靠选择旋转方向，请缩小区间并检查参考帧。",
    "Proposed rotation repair exceeds the source-relative angular budget.": "拟议旋转修复超过允许的源相对角度改动。",
    "Rotation tracks require 1–100,000 source samples.": "旋转轨道需包含1至100000个原始采样。",
    "Rotation samples must be finite nonzero wxyz quaternions.": "旋转采样需为有限非零的wxyz四元数。",
    "Rotation repair exceeds the one-million bone-sample budget.": "旋转修复超过一百万骨骼采样预算。",
    "Rotation writeback does not match the requested pose.": "旋转回写姿态与目标不一致。"
})

TRANSLATIONS.update({
    "Arm Rotation / Spin Repair": "手臂旋转／绕圈修复",
    "Only Selected Rotation Bones": "仅处理选中的旋转骨骼",
    "Otherwise process recognized shoulder, arm, forearm and wrist bones.": "未勾选时处理可识别的肩、上臂、前臂和手腕骨骼。",
    "Inspect Arm Rotations": "检查手臂旋转",
    "Create Rotation Continuity Copy": "创建旋转连续化副本",
    "Keep sampled poses; remove rotation representation flips.": "保留采样姿态，消除旋转表示跳变。",
    "First Bad Rotation Frame": "旋转异常开始帧",
    "Last Bad Rotation Frame": "旋转异常结束帧",
    "Current Frame Is First Bad": "当前帧设为异常开始",
    "Current Frame Is Last Bad": "当前帧设为异常结束",
    "Maximum Repair Duration (seconds)": "最长修复区间（秒）",
    "Confirmed Incorrect Rotation in Video": "已对照视频确认此段旋转错误",
    "Create Rotation Error Repair Copy": "创建旋转异常修复副本",
    "Rebuild the marked error between trusted frames on both sides.": "在两侧可信帧之间重建标记的异常旋转。",
    "Set Rotation Error Boundary": "设置旋转异常边界",
    "Rotation measurements saved. Review the source video before replacing a motion interval.": "旋转测量已保存，请对照原视频确认需要替换的区间。",
    "Created a rotation repair copy. Review the result before export.": "已创建旋转修正副本，请检查效果后导出。",
    "Confirm the rotation error on the selected source armature and bones first.": "请先在当前源骨架及骨骼上确认旋转异常。",
    "Measurements identify candidates, not confirmed capture errors.": "测量标记待检查区间，需对照原动作确认。",
    "Peak angular speed (degrees/s)": "峰值角速度（度／秒）",
    "Sampled poses retained": "已保留采样姿态",
    "Rebuilt error interval": "已重建异常区间",
    "Selected rotation channels use continuous quaternion keys; other channels are retained.": "所选旋转轨道已改用连续四元数关键帧，其他轨道保留。",
    "Actual writeback error (degrees)": "实际回写误差（度）",
    "Select the affected pose bones, or use a recognized arm skeleton.": "请选择需要处理的姿态骨骼，或使用可识别的手臂骨架。",
    "Select valid rotation bones to repair.": "请选择有效的旋转骨骼。",
    "Selected rotation bones are not mapped for preserved VMD export.": "所选旋转骨骼不在保留原 VMD 的可导出映射中。",
    "Bake constraints, drivers and NLA mixing before rotation repair.": "请先烘焙约束、驱动和 NLA 混合，再修正旋转。",
    "Bake rotation F-Curve modifiers before rotation repair.": "请先烘焙旋转 F 曲线修改器，再修正旋转。",
    "Rotation interval frames must be integers.": "旋转异常区间需使用整数帧。"
})

TRANSLATIONS.update({
    "Manual Contact Correction": "手动接触修正",
    "Contact Interval": "接触区间",
    "Contact Label": "接触名称",
    "Contact Area": "接触部位",
    "Use the selected bone and captured point for this contact area.": "使用所选骨骼和捕捉的接触点表示此部位。",
    "Custom Point": "自定义点",
    "Place a point on the selected bone.": "在所选骨骼上设置接触点。",
    "Heel": "足跟",
    "Toe": "足尖",
    "Knee": "膝部",
    "Palm": "手掌",
    "Place the heel contact point with the 3D Cursor.": "用三维游标放置足跟接触点。",
    "Place the toe contact point with the 3D Cursor.": "用三维游标放置足尖接触点。",
    "Place the knee contact point with the 3D Cursor.": "用三维游标放置膝部接触点。",
    "Place the palm contact point with the 3D Cursor.": "用三维游标放置手掌接触点。",
    "Contact Bone": "接触骨骼",
    "Choose the bone that owns the contact point.": "选择接触点所属的骨骼。",
    "Start Frame": "开始帧",
    "End Frame": "结束帧",
    "Contact Mode": "接触模式",
    "Pin Contact Point": "固定接触点",
    "Keep the captured point at its anchor while allowing bone rotation.": "将接触点保持在锚点位置，允许骨骼旋转。",
    "Slide on Plane": "沿平面滑动",
    "Keep the captured point on the plane while retaining movement along it.": "将接触点保持在平面上，并保留沿平面的运动。",
    "Bone-local Contact Point": "骨骼局部接触点",
    "Contact point in the selected pose bone's local coordinates.": "接触点在所选姿态骨骼局部坐标中的位置。",
    "World Anchor": "世界空间锚点",
    "World-space anchor for point pinning or a point on the sliding plane.": "固定点的世界空间锚点，或滑动平面上的一个点。",
    "Anchor Captured": "已记录锚点",
    "World Plane Normal": "世界空间平面法向",
    "World-space normal of the sliding plane.": "滑动平面在世界空间中的法向。",
    "Enabled": "启用",
    "Confirm Contact": "确认使用此接触",
    "Use this manually reviewed contact interval during correction.": "在修正时使用这个已人工检查的接触区间。",
    "Captured Armature": "记录锚点的骨架",
    "Anchor Frame": "锚点参考帧",
    "Capture Point From": "接触点来源",
    "Bone Head / Joint Point": "骨骼头部／关节点",
    "Record the selected bone head at the current frame.": "记录当前帧所选骨骼的头部位置。",
    "3D Cursor": "三维游标",
    "Record the 3D Cursor position as a bone-local contact point and world anchor.": "将三维游标位置记录为骨骼局部接触点和世界空间锚点。",
    "Solver Iterations": "求解迭代次数",
    "Root Shift Limit (Reference L)": "根位移上限（参考长度倍数）",
    "Maximum root shift as a multiple of the reference length shown in the report.": "根位移最大变化，以报告中的参考长度倍数表示。",
    "Joint Rotation Limit (degrees)": "关节旋转上限（度）",
    "Maximum local rotation change from the source motion.": "相对源动作允许的最大局部旋转变化。",
    "Contact Blend (seconds)": "接触过渡（秒）",
    "Contact Target Tolerance (Reference L)": "接触目标容差（参考长度倍数）",
    "Contact Details": "接触详细设置",
    "Add Contact Interval": "添加接触区间",
    "Add a manually editable contact interval at the current frame.": "在当前帧添加可人工编辑的接触区间。",
    "Remove Contact Interval": "删除接触区间",
    "Set Contact Boundary": "设置接触边界",
    "Set one boundary of the selected interval to the current scene frame.": "将所选区间的一侧边界设为当前场景帧。",
    "Set Start": "设置开始帧",
    "Capture Contact at Current Frame": "记录当前接触并设为开始帧",
    "Record the point and world anchor, and set the interval start to the current frame.": "记录接触点及世界空间锚点，并将当前帧设为区间开始。",
    "Add or select a contact interval first.": "请先添加或选择接触区间。",
    "Select an armature for contact annotation.": "请选择要标注接触的骨架。",
    "Choose a valid contact bone on the active armature.": "请选择当前骨架中有效的接触骨骼。",
    "Contact transforms must be invertible.": "接触点的变换矩阵需可逆。",
    "Contact coordinates must be finite.": "接触点坐标需为有效有限数值。",
    "Contact anchor captured. Review the interval and confirm the contact.": "已记录接触锚点，请检查区间并勾选确认使用。",
    "Start at Current Frame": "当前帧设为开始",
    "End at Current Frame": "当前帧设为结束",
    "Anchor captured at frame {frame}": "已在第 {frame} 帧记录锚点",
    "Capture the contact point before solving.": "请先记录接触点，再进行求解。",
    "Captured on: {name}": "记录时骨架：{name}",
    "Create Contact Correction Copy": "创建接触修正副本",
    "Capture Contact & Set Start": "记录当前接触并设为开始帧",
    "Keep Local Point": "保留局部接触点",
    "Update Anchor & Set Start": "更新锚点并设为开始帧",
    "Reference Video": "参考视频",
    "Video Start Frame": "视频开始帧",
    "Open Reference Video": "打开参考视频",
    "Use the video to mark contact intervals.": "对照视频标记接触区间。",
    "Select Reference Video": "选择参考视频",
    "Open Video Reference": "打开参考视频",
    "Open the reference clip for manual contact review; frame-start alignment does not resample video FPS.": "打开参考片段以人工检查接触；开始帧用于偏移对齐，不改变视频帧率。",
    "Create Contact-Solved Copy": "创建接触修正副本",
    "Solve confirmed contact intervals jointly while retaining the original armature and Action.": "联合求解已确认的接触区间，并保留原骨架和动作。",
    "Contact copy created. Maximum contact residual: {residual:.6f} world units.": "已创建接触修正副本。最大接触残差：{residual:.6f} 世界单位。",
    "Choose an existing reference video file.": "请选择已存在的参考视频文件。",
    "Open the video reference from a Blender editor area.": "请从 Blender 编辑器区域打开参考视频。",
    "Contact {field} must contain three finite values.": "接触{field}需包含三个有效有限数值。",
    "Contact local point must contain three finite values.": "骨骼局部接触点需包含三个有效有限数值。",
    "Contact target must contain three finite values.": "接触目标需包含三个有效有限数值。",
    "Contact normal must contain three finite values.": "接触法向需包含三个有效有限数值。",
    "Contact solving needs a finite armature hierarchy.": "接触求解需要有效的骨架层级。",
    "Capture contact anchors on the selected source armature first.": "请先在所选源骨架上记录接触锚点。",
    "Contact bone does not exist: {name}": "接触骨骼不存在：{name}",
    "Contact intervals need ordered integer frames.": "接触区间需使用按先后排列的整数帧。",
    "Contact mode must be POINT or PLANE.": "接触模式需为固定点或沿平面滑动。",
    "Contact normal must be nonzero.": "接触平面法向不能为零。",
    "Contact weight must be finite and nonnegative.": "接触权重需为有效的非负数值。",
    "Add and confirm at least one contact in the selected frame range.": "请在所选帧范围内添加并确认至少一个接触区间。",
    "Contact solving needs a nonzero reference body length.": "接触求解需要非零的人体参考长度。",
    "Contact solving exceeds one million bone samples. Limit the frame range.": "接触求解超过一百万个骨骼采样点，请缩小帧范围。",
    "Bake bone scale and shear before contact solving.": "请先烘焙骨骼缩放和剪切，再进行接触求解。",
    "Contact correction exceeds the selected change limits.": "接触修正超出所选变化上限。",
    "Bake nonstandard bone inheritance before contact solving.": "请先烘焙非标准骨骼继承关系，再进行接触求解。",
    "The written Action did not match the contact solve. Bake the rig to FK first.": "写入的动作与接触求解结果不一致，请先将骨架烘焙为 FK 动作。",
    "{name} must be a finite number": "{name}需为有效有限数值",
    "{name} is outside its finite range": "{name}超出有效取值范围",
    "{name} requires three finite coordinates": "{name}需要三个有效有限坐标",
    "parents require a single integer tree": "骨骼父级需构成单一有效层级树",
    "exactly one root is required; use a fixed virtual root for a forest": "骨架需有一个根节点；多根骨架需使用固定虚拟根节点",
    "cyclic parent graph": "骨骼父级关系包含循环",
    "cyclic or disconnected parent graph": "骨骼父级关系包含循环或未连接节点",
    "finite original-frame root(T,3) and wxyz(T,J,4) required": "需要完整原始帧的有效根位置和 wxyz 旋转四元数",
    "source quaternions must be normalized wxyz": "源旋转四元数需按 wxyz 顺序归一化",
    "offsets must be finite (J,3) or read-only source (T,J,3)": "骨骼偏移需为有效的固定或只读逐帧源数据",
    "one distinct nonempty joint name required": "每个关节需有独立且非空的名称",
    "contact editing exceeds one million original joint samples; select a shorter range": "接触编辑超过一百万个原始关节采样点，请缩小范围",
    "root_translation_enabled must be boolean": "根位移启用状态需为布尔值",
    "protected requires one explicit boolean per original frame": "每个原始帧需有明确的保护状态",
    "rotation cap must not exceed180 degrees": "旋转上限不能超过180度",
    "iterations must be an integer1..30": "迭代次数需为1至30之间的整数",
    "pcg_iterations must be an integer1..128": "内部迭代次数需为1至128之间的整数",
    "contacts must be Contact objects or dictionaries": "接触条目需为有效的接触对象或字典",
    "contact joint must exist": "接触关节必须存在",
    "inclusive contact interval lies outside original frames": "接触闭区间超出原始帧范围",
    "enabled/confirmed must be explicit booleans": "启用和确认状态需为明确的布尔值",
    "confidence must lie in[0,1]": "置信权重需在0至1之间",
    "mode must be POINT or PLANE": "模式需为固定点或沿平面滑动",
    "normal must be nonzero": "平面法向不能为零",
    "too many contact intervals": "接触区间数量过多",
    "joint_indices must be distinct valid integers": "关节索引需为独立且有效的整数",
    "contact Jacobian workspace exceeds the64MB block budget; shorten the selected range": "接触求解工作区超过64MB分块预算，请缩小所选范围",
    "options must be SolverOptions": "求解设置需为有效的求解选项对象",
})

# Core validation messages share the interface catalog.
TRANSLATIONS.update(ERROR_TRANSLATIONS)
_ENUM_TABLES = {}
_ENUM_CACHE = {}
_ENUM_CALLBACKS = {}
_ACTIVE_LANGUAGE = None
_REGISTERED = False
_FORMATTER = string.Formatter()


def language(context=None, scene=None):
    if scene is None:
        scene = getattr(context, "scene", None)
    if scene is None and bpy is not None:
        scene = getattr(bpy.context, "scene", None)
    selected = getattr(scene, "bvh_ui_language", "AUTO") if scene is not None else "AUTO"
    if selected in {"zh_CN", "en_US"}:
        return selected
    preferences = getattr(context, "preferences", None)
    if preferences is None and bpy is not None:
        preferences = getattr(bpy.context, "preferences", None)
    locale = getattr(getattr(preferences, "view", None), "language", "en_US")
    if locale in {"DEFAULT", "AUTO", ""} and bpy is not None:
        locale = getattr(bpy.app.translations, "locale", "en_US")
    return "zh_CN" if str(locale).lower().startswith("zh") else "en_US"


def _render(template, values):
    def replace(match):
        field, spec = match.group(1), match.group(2)
        if field not in values:
            return match.group(0)
        value = values[field]
        # Captured rendered values keep their spelling, unit, path and precision.
        if isinstance(value, _Captured):
            return str(value)
        return format(value, spec[1:] if spec else "")

    return re.sub(r"\{([A-Za-z_][A-Za-z_0-9]*)(:[^{}]+)?\}", replace, template)


class _Captured(str):
    pass


def _compile_template(template):
    pieces = []
    seen = set()
    for literal, field, _spec, _conversion in _FORMATTER.parse(template):
        pieces.append(re.escape(literal))
        if field is not None:
            if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", field):
                return None
            if field in seen:
                pieces.append(f"(?P={field})")
            else:
                pieces.append(f"(?P<{field}>.+?)")
                seen.add(field)
    return re.compile("^" + "".join(pieces) + "$", re.DOTALL) if seen else None


_TEMPLATE_RULES = []
for _english, _chinese in TRANSLATIONS.items():
    for _source, _target, _target_lang in [
        (_english, _chinese, "zh_CN"),
        (_chinese, _english, "en_US"),
        (_english, _english, "en_US"),
        (_chinese, _chinese, "zh_CN"),
    ]:
        _pattern = _compile_template(_source)
        if _pattern is not None:
            _TEMPLATE_RULES.append((_pattern, _target, _target_lang, len(_source)))
_TEMPLATE_RULES.sort(key=lambda item: item[3], reverse=True)
_REVERSE = {value: key for key, value in TRANSLATIONS.items()}


def tr(message, context=None, **values):
    if not isinstance(message, str):
        message = str(message)
    selected = language(context)
    if selected == "zh_CN":
        template = TRANSLATIONS.get(message)
    else:
        template = _REVERSE.get(message)
    if template is not None:
        return _render(template, values)
    if values:
        return _render(message, values)
    # Report strings from existing f-strings use a bounded catalog template match.
    for pattern, target, target_lang, _length in _TEMPLATE_RULES:
        if target_lang != selected:
            continue
        matched = pattern.fullmatch(message)
        if matched:
            captures = {key: _Captured(value) for key, value in matched.groupdict().items()}
            if "error" in captures:
                captures["error"] = _Captured(tr(str(captures["error"]), context))
            if "label" in captures:
                label = str(captures["label"])
                captures["label"] = _Captured(
                    TRANSLATIONS.get(label, label) if selected == "zh_CN" else _REVERSE.get(label, label)
                )
            return _render(target, captures)
    return message


def translated_report(context, reporter, levels, message, **values):
    return reporter(levels, tr(message, context, **values))


def translated_exception(error, context=None):
    return tr(str(error), context)


class LocalizedOperator:
    bl_translation_context = CONTEXT

    @classmethod
    def description(cls, context, properties):
        return tr(getattr(cls, "bl_description", "") or getattr(cls, "bl_label", ""), context)


def localized_enum(*, items, **kwargs):
    """Keep identifiers and numeric values stable while localizing visible items."""
    source = []
    for index, item in enumerate(items):
        if len(item) == 3:
            source.append((*item, index))
        elif len(item) in {4, 5}:
            source.append(tuple(item))
        else:
            raise ValueError("Unsupported enum item shape")
    key = kwargs.get("name", str(len(_ENUM_TABLES)))
    _ENUM_TABLES[key] = tuple(source)
    default = kwargs.get("default")
    if isinstance(default, str):
        matched = next((item for item in source if item[0] == default), None)
        if matched is None:
            raise ValueError("Enum default must name a declared identifier")
        kwargs["default"] = matched[-1]

    def callback(self, context):
        selected = language(context, scene=self if hasattr(self, "bvh_ui_language") else None)
        cache_key = (key, selected)
        if cache_key not in _ENUM_CACHE:
            translated = []
            for item in _ENUM_TABLES[key]:
                identifier, label, description, *rest = item
                visible_label = TRANSLATIONS.get(label, label) if selected == "zh_CN" else _REVERSE.get(label, label)
                visible_description = (
                    TRANSLATIONS.get(description, description)
                    if selected == "zh_CN"
                    else _REVERSE.get(description, description)
                )
                translated.append((identifier, visible_label, visible_description, *rest))
            _ENUM_CACHE[cache_key] = tuple(translated)
        return _ENUM_CACHE[cache_key]

    _ENUM_CALLBACKS[key] = callback
    from bpy.props import EnumProperty

    return EnumProperty(items=callback, translation_context=CONTEXT, **kwargs)


def localized_property(factory, **kwargs):
    return factory(translation_context=CONTEXT, **kwargs)


def sync_translations(context=None, scene=None):
    global _ACTIVE_LANGUAGE, _REGISTERED
    if bpy is None:
        return
    selected = language(context, scene=scene)
    if selected == _ACTIVE_LANGUAGE and _REGISTERED:
        return
    if _REGISTERED:
        bpy.app.translations.unregister(DOMAIN)
    mapping = {(CONTEXT, key): value if selected == "zh_CN" else key for key, value in TRANSLATIONS.items()}
    locales = set(getattr(bpy.app.translations, "locales", ())) | {"en_US", "zh_CN", "zh_HANS", "en_GB"}
    bpy.app.translations.register(DOMAIN, {locale: mapping for locale in locales})
    _ACTIVE_LANGUAGE = selected
    _REGISTERED = True


def language_changed(self=None, context=None):
    sync_translations(context, scene=self if hasattr(self, "bvh_ui_language") else None)
    wm = getattr(context, "window_manager", None) if context is not None else None
    if wm is None and bpy is not None:
        wm = getattr(bpy.context, "window_manager", None)
    for window in getattr(wm, "windows", ()):
        for area in window.screen.areas:
            area.tag_redraw()


def register_i18n():
    sync_translations()


def unregister_i18n():
    global _REGISTERED, _ACTIVE_LANGUAGE
    if bpy is not None and _REGISTERED:
        bpy.app.translations.unregister(DOMAIN)
    _REGISTERED = False
    _ACTIVE_LANGUAGE = None


class TranslatedLayout:
    """Small UILayout proxy; data and operator identifiers pass through intact."""

    def __init__(self, layout, context):
        object.__setattr__(self, "_layout", layout)
        object.__setattr__(self, "_context", context)
        sync_translations(context)

    def __getattr__(self, name):
        return getattr(self._layout, name)

    def __setattr__(self, name, value):
        if name in {"_layout", "_context"}:
            object.__setattr__(self, name, value)
        else:
            setattr(self._layout, name, value)

    def t(self, message, **values):
        return tr(message, self._context, **values)

    def box(self):
        return type(self)(self._layout.box(), self._context)

    def row(self, **kwargs):
        return type(self)(self._layout.row(**kwargs), self._context)

    def column(self, **kwargs):
        return type(self)(self._layout.column(**kwargs), self._context)

    def label(self, *, text="", **kwargs):
        return self._layout.label(text=self.t(text), translate=False, **kwargs)

    def prop(self, data, property, **kwargs):
        if "text" not in kwargs:
            prop = data.bl_rna.properties.get(property)
            kwargs["text"] = getattr(prop, "name", property)
        kwargs["text"] = self.t(kwargs["text"])
        return self._layout.prop(data, property, translate=False, **kwargs)

    def operator(self, identifier, **kwargs):
        if "text" not in kwargs:
            module, name = identifier.split(".", 1)
            try:
                kwargs["text"] = getattr(getattr(bpy.ops, module), name).get_rna_type().name
            except (AttributeError, RuntimeError):
                kwargs["text"] = identifier
        kwargs["text"] = self.t(kwargs["text"])
        return self._layout.operator(identifier, translate=False, **kwargs)
