# BVH Motion Retargeter

[![Release](https://img.shields.io/github/v/release/BacteriaJun/BVH-Motion-Retargeter)](https://github.com/BacteriaJun/BVH-Motion-Retargeter/releases/latest)
[![CI](https://github.com/BacteriaJun/BVH-Motion-Retargeter/actions/workflows/ci.yml/badge.svg)](https://github.com/BacteriaJun/BVH-Motion-Retargeter/actions/workflows/ci.yml)
[![Blender](https://img.shields.io/badge/Blender-4.2%2B-orange)](https://www.blender.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[English](README.md) | **简体中文**

**BVH Motion Retargeter** 是 Blender 动作处理插件，提供全身接触修正、VMD 精修、BVH 重定向，以及 Mixamo、UE4／UE5 FBX 导出。

## 5.0.0 发布候选版

- **多接触全身时序解算**：在同一次求解中联合调整根位移与接触链上的关节旋转，并平滑修正随时间的变化。
- **可编辑接触轨**：添加足跟、足尖、膝、掌等接触区间；通过骨骼点或 3D 光标捕捉局部点与世界锚点。
- **固定点与平面滑动**：固定一个接触点时允许绕点旋转；平面模式保留沿平面移动的自由度。
- **有界修正副本**：保留原骨架、Action 与非参与通道，限制根位移和局部旋转改动；副本可继续精修并导出 VMD／FBX。
- **视频参考与结果报告**：辅助人工确认区间，记录完整区间及过渡内段的接触误差、最大改动和求解状态。

### 手臂绕圈／旋转异常

在 **动作检查与清理 → 手臂旋转／绕圈修复** 使用。进入姿态模式，选中出问题的上臂、前臂或手腕；默认只处理所选骨骼。关闭此选项可自动匹配双臂骨名。

1. 点击 **检查手臂旋转 → 查看动作报告** 定位角速度和累计旋转异常区间，并对照原视频。
2. 关键帧姿态正常但帧间多转一圈时，使用 **创建旋转连续化副本**；整帧姿态保留，所选旋转轨改用连续符号的四元数关键帧。
3. 关键帧姿态本身识别错误时，设置 **旋转异常开始帧／结束帧**，两侧紧邻帧须为可信姿态。勾选 **已对照视频确认此段旋转错误**，点击 **创建旋转异常修复副本**。区间最长 3 秒。
4. 检查副本，再进行去抖、接触修正或 VMD／FBX 导出。正常完整转臂不会因扫描被自动删除。每次改变来源、骨骼或区间都应重新检查并确认。

详见 [旋转修复](docs/rotation-repair.md)。

### 接触修正

1. 导入／重定向 BVH，或导入可编辑 VMD，选择带有 FK 动作的骨架。
2. 在 **接触修正** 中添加区间，选择接触点所属骨骼。足底、膝垫或掌面点可通过 **3D 光标** 放置；骨骼头部选项用于约束关节点。
3. 在参考帧捕捉锚点，设置起止帧，选择 **固定接触点** 或 **沿平面滑动**，勾选 **使用此接触**。腾空、未知接触区间保持未确认。
4. 设置根位移、关节旋转上限与过渡时间，点击 **创建接触解算副本**。
5. 使用 **与源动作对比 → 查看动作报告** 检查副本。报告区分完整区间与混合内段；未达到目标容差时可调整区间、点位或改动上限，再继续精修。
6. 导出所选修正副本为 VMD、Mixamo 或 UE4／UE5 FBX。保留原 VMD 时，仅修改该会话可输出的骨骼自由度，避免修正静默丢失。

参考视频可在独立拆分的编辑区域打开。视频起始帧只用于起点对齐；原视频与场景 FPS 不同时，按各自时间确认区间。接触点与区间随 `.blend` 保存。

算法、边界混合与输入合同见 [接触解算说明](docs/contact_solver.md)。求解器使用 Blender 自带 NumPy，安装包不需要额外模型权重或 SciPy。

## 4.1.0 开发候选版

- **全身动作检查**：检查所选区间的每一帧、每根骨骼，测量根位移、角速度和旋转增量变化。
- **与源动作对比**：测量局部旋转与世界骨骼头部位置的最大变化、均方根，以及对应骨骼和场景帧号。
- **可读报告**：在 Blender 中打开中文或英文摘要，数值 JSON 和对比设置随工程保存。
- **采样完整性**：拒绝缺帧对比和父级引入的世界剪切变换，标明半转采样的方向歧义。

在 **动作检查与清理 → 对比源骨架** 中选择原始骨架，将修改副本设为活动对象，并保持两者处于同一场景时间轴。点击 **与源动作对比 → 查看动作报告**。对比结果测量相对所选源动作的变化。候选安装包与发布验证记录单独准备，GitHub Releases 提供已发布版本。

## 4.0.0 新增功能

- **VMD 精修闭环**：将骨骼与控制轨道导入 Blender，编辑 Action 后回导；保留未改动的骨骼、表情、相机、光照、阴影和 IK 开关记录。
- **新建 FK VMD**：将映射后的 BVH／Mixamo 动作按 VMD 的 30 Hz 时间基准导出，并设置标准腿部／脚尖 IK 开关。
- **动作清理**：创建有界旋转去抖副本，以及经视频确认的短段 root 修复副本，保留原对象和原 Action。
- **FBX 与 Root Motion**：提供 Mixamo、UE4、UE5 导出配置；按世界坐标分配水平 root 运动，保留采样后的身体轨迹与高度。
- **中英文界面**：在插件内选择自动、简体中文或 English。
- **黑白两个人物模板**：保留黑色、白色 Mixamo 兼容模型，并支持自定义 FBX／VRM／GLB／GLTF 角色。

## 安装与语言切换

环境要求：**Blender 4.2 或更高版本**。本机原生回归已在 macOS arm64 的 **Blender 4.2.0** 和 **5.1.2** 运行。

1. 前往 [GitHub Releases](https://github.com/BacteriaJun/BVH-Motion-Retargeter/releases/latest) 下载安装 ZIP。
2. 在 Blender 打开 **编辑 → 偏好设置 → 插件／扩展 → 从磁盘安装**（**Edit → Preferences → Add-ons / Extensions → Install from Disk**）。
3. 选择 ZIP，启用 **BVH Motion Retargeter**。
4. 在 **3D 视图 → N 侧栏 → BVH Retarget** 打开插件。
5. 在面板顶部的 **界面语言 / Language** 选择 **自动 / Auto**、**简体中文** 或 **English**。自动模式跟随 Blender 界面语言；此设置作用于本插件界面。

## 精修已有 VMD

1. 选择 **VMD** 和源文件。
2. 选择 **参考骨架预览 / Reference Preview** 创建参考骨架，或选择 **所选 MMD 骨架 / Selected MMD Rig** 使用兼容模型骨架。
3. 点击 **导入可编辑 VMD / Import Editable VMD**。
4. 在 Blender 编辑骨骼／控制轨道，或使用 **创建去抖副本 / Create Denoised Copy**。保存 `.blend` 可保留原始 VMD 和编辑会话。
5. 选择 **保留原 VMD 数据 / Preserve Imported VMD**，导出到新文件。

未修改时，导出结果与原始 VMD 字节一致。已修改的映射轨道按 30 Hz 重采样；其余轨道和 VMD 段保留原始记录。全角／半角指骨数字可自动匹配，源名称保留。

参考骨架用于 FK／控制轨道编辑，原始 IK 开关字段予以保留。模型相关的 IK、附加变形、表情和物理效果由对应 MMD／PMX 模型环境呈现。

从其他骨架创建新动作时，选择 **新建 FK 动作 / New FK Motion**，匹配目标 MMD 骨名、静止姿态轴向和单位后导出。新 FK 文件默认关闭标准腿部／脚尖 IK。

映射、采样与导出条件见 [VMD 精修与导出说明](docs/vmd-workflow.md)。

## BVH 重定向与 FBX 导出

1. 选择 `.bvh` 文件，以及内置或自定义 JSON 源骨骼映射。
2. 选择 **Mixamo Standard**、**Unreal Engine 4 Humanoid**、**Unreal Engine 5 Humanoid** 或 **VRM Humanoid Body**。
3. 创建目标骨架、绑定已选兼容骨架，或选择人物模板。
4. 执行重定向与烘焙，生成目标骨架上可继续编辑的 Action。
5. 使用 **Mixamo FBX**、**UE4 FBX**、**UE5 FBX** 或 **Auto** 导出。

插件可将场景帧率与源 BVH 匹配。FBX 配置逐帧采样，并关闭导出器关键帧缩减。Unreal 输出采用通用人形层级与 root，在引擎项目中使用目标 Skeleton 与重定向设置。VRM 只映射人体骨骼，`J_Sec_*` 附件／物理骨骼保留在人体映射之外。

## 动作清理与 Root Motion

- **创建去抖副本 / Create Denoised Copy**：在独立对象／Action 上执行有界 SO(3) 旋转滤波，默认保留 root 位移、手指和 IK 控制旋转，也可只处理选中的 Pose Bones。
- **检查导出区间 / Inspect Export Range**：定位选定范围内的大幅 root 跳变和无效动画数据。
- **创建根运动修复副本 / Create Root Repair Copy**：对经视频确认、两侧有可信样本的 ≤150 ms 异常段进行插值。损坏的尾段需通过审查确定导出范围。
- 新建 Unreal root 位于模型原点，按世界 X／Y 方向分配水平运动，保留身体高度与采样后的身体轨迹；已有 root 保留原静止几何。
- 覆盖已有输出文件需要显式选择。

详见 [Root Motion 与 FBX 验证](docs/root-motion-validation.md)。

## 人物模板

安装包内置 **黑色 / Black** 和 **白色 / White** 两个 Mixamo 兼容角色；**自定义 / Custom** 可加载自己的 FBX、VRM、GLB 或 GLTF 模型。旧版 Default、Pink、Purple、Green 选择会迁移为 White。

源码工程通过 SHA256 校验获取这两个模板：

```sh
python scripts/fetch_templates.py
```

## 开发与构建

```sh
git clone https://github.com/BacteriaJun/BVH-Motion-Retargeter.git
cd BVH-Motion-Retargeter
python -m pip install ruff==0.14.4
python scripts/fetch_templates.py
ruff check .
python -m compileall -q bvh_to_mixamo scripts tests
python -m unittest discover -s tests -v
python scripts/build_release.py
```

安装 ZIP 生成于 `dist/`。运行时代码位于 `bvh_to_mixamo/`；文档、测试、构建工具和 CI 分别维护在 `docs/`、`tests/`、`scripts/` 与工作流目录中。构建会校验两个模板的哈希、包内文件清单和版本一致性，并生成可重复的 ZIP 字节。

CI 配置包含仓库检查，以及 Linux／Windows 上的 Blender 4.2.0／5.1.2 原生回归，覆盖 VMD、动作清理、FBX、重定向、人物绑定、操作器、语言切换、模板迁移和隔离安装。

## 文档

- [用户指南](docs/user-guide.md)
- [VMD 精修与导出](docs/vmd-workflow.md)
- [VMD 格式与插值](docs/vmd-format-notes.md)
- [Root Motion 与 FBX 验证](docs/root-motion-validation.md)
- [发布检查与复现命令](docs/release-readiness.md)
- [更新记录](CHANGELOG.md)
- [参与贡献](CONTRIBUTING.md)

**作者：** Junius Tang / [BacteriaJun](https://github.com/BacteriaJun)

**许可：** [MIT](LICENSE)
