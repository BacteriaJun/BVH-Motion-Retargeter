# BVH Motion Retargeter 5.0

[![Release](https://img.shields.io/github/v/release/BacteriaJun/BVH-Motion-Retargeter)](https://github.com/BacteriaJun/BVH-Motion-Retargeter/releases/latest)
[![CI](https://github.com/BacteriaJun/BVH-Motion-Retargeter/actions/workflows/ci.yml/badge.svg)](https://github.com/BacteriaJun/BVH-Motion-Retargeter/actions/workflows/ci.yml)
[![Blender](https://img.shields.io/badge/Blender-4.2%2B-orange)](https://www.blender.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[English](README.md) | **简体中文**

在 Blender 中精修捕捉动作：编辑 VMD、修正接触与手臂绕圈、重定向 BVH，并导出 VMD 或 Mixamo、UE4／UE5 FBX。

- **VMD 精修**：导入骨骼与控制轨道，编辑后回导，保留未改动的动作、表情、相机、光照、阴影和 IK 开关记录。
- **接触修正**：根据人工确认的足跟、足尖、膝、掌或自定义接触，联合调整整段时序中的根位移与接触链关节旋转。
- **手臂绕圈修复**：检查旋转轨道，连续化旋转表示，或在可信姿态之间重建已确认的异常区间。
- **动作清理**：创建去抖副本、检查全身动作，并与源动作对比。
- **重定向与角色**：提供 Mixamo、UE4、UE5、VRM 人体工作流、黑白人物模板和自定义角色入口。
- **可继续编辑的副本**：保留原骨架与 Action，使用中英文界面和报告精修结果。

## 安装

需要 **Blender 4.2 或更高版本**。

1. 从 [GitHub Releases](https://github.com/BacteriaJun/BVH-Motion-Retargeter/releases/latest) 下载 `bvh_motion_retargeter_v5.0.0_release.zip`。
2. 打开 **编辑 → 偏好设置 → 插件／扩展 → 从磁盘安装**，选择 ZIP 并启用 **BVH Motion Retargeter**。
3. 在三维视图按 **N**，打开 **BVH Retarget** 侧栏。
4. 在 **Language / 界面语言** 中选择 **自动**、**简体中文** 或 **English**。自动模式跟随 Blender 界面语言。

安装包已包含黑白两个人物模板。

## 常用流程

### 编辑并导出 VMD

1. 选择 **VMD** 和源文件。
2. 选择 **参考骨架预览** 创建参考骨架，或选择 **所选 MMD 骨架** 使用兼容角色骨架。
3. 点击 **导入可编辑 VMD**，编辑动画或使用动作清理工具。
4. 选中最终骨架，选择 **保留原 VMD 数据**，导出到新文件。
5. 保存 `.blend`，保留原始 VMD、编辑会话和修正设置。

未编辑时，导出文件与原 VMD 字节一致。编辑后的映射轨道按 30 Hz 采样，其余记录保留。VMD 保存动作，角色比例和模型相关效果由对应的 MMD／PMX 骨架提供。

将 BVH／Mixamo 动作导出为 VMD 时，选择 **新建 FK 动作**，匹配目标 MMD 骨名、静止姿态轴向和单位。新 FK 文件默认关闭标准腿部／脚尖 IK。详见 [VMD 精修与导出](docs/vmd-workflow.md)。

### BVH 重定向与 FBX 导出

1. 选择 `.bvh` 文件，以及与源骨名匹配的内置或自定义 JSON 映射。
2. 选择 **Mixamo Standard**、**Unreal Engine 4 Humanoid**、**Unreal Engine 5 Humanoid** 或 **VRM Humanoid Body**。
3. 创建目标骨架、绑定兼容骨架，或重定向到人物模板。VRM 使用兼容的角色骨架。
4. 精修生成的 Action，选中最终骨架，使用 **Mixamo FBX**、**UE4 FBX**、**UE5 FBX** 或 **Auto** 导出。

内置黑白模板；自定义角色支持 FBX、VRM、GLB 和 GLTF。Unreal 输出提供人形层级与 root 骨骼，配合项目中的 Skeleton 和重定向设置使用。FBX 配置逐帧采样。

### 接触修正

如需旋转修复或去抖，先完成这些操作，再在准备精修的骨架上标记接触。

1. 在 **动作检查与清理 → 手动接触修正** 添加区间，选择接触点所属骨骼。
2. 停在可信的接触开始帧，用 **三维游标** 指定足底、膝面或掌面点，点击 **记录当前接触并设为开始帧**。选择骨骼头部时约束的是关节点。
3. 设置结束帧，选择 **固定接触点** 或 **沿平面滑动**。对照视频检查区间后，勾选 **确认使用此接触**。
4. 设置根位移、关节旋转上限与过渡时间，点击 **创建接触修正副本**。
5. 使用 **与源动作对比 → 查看动作报告** 检查结果，再导出选中的修正副本。

固定点模式允许围绕该点旋转；平面模式保留沿平面移动的自由度。支撑发生变化时分别标记区间，腾空阶段保持未确认。报告分别显示完整区间与过渡内段残差，接触设置随 `.blend` 保存。

参考视频可在拆分出的编辑区域打开。视频开始帧控制起点对齐；视频与场景帧率不同时，按对应时间确认接触区间。详见 [接触解算说明](docs/contact_solver.md)。

### 手臂绕圈修复

进入姿态模式，选中出问题的上臂、前臂或手腕，在 **动作检查与清理 → 手臂旋转／绕圈修复** 操作，默认处理所选骨骼。

1. 点击 **检查手臂旋转**，对照原视频查看报告。
2. 整帧姿态正确、帧间插值多绕圈时，使用 **创建旋转连续化副本**。整帧姿态保留，所选旋转轨改为连续符号的四元数关键帧。
3. 捕捉姿态本身错误时，设置 **旋转异常开始帧／结束帧**，勾选 **已对照视频确认此段旋转错误**，点击 **创建旋转异常修复副本**。异常区间最长 **3 秒**，紧邻两侧须有可信姿态。
4. 对比副本，再继续去抖、接触修正或导出。

正常完整转臂不会因检查而被自动删除。导出时选中最终修正骨架。详见 [旋转修复](docs/rotation-repair.md)。

## 文档

- [用户指南](docs/user-guide.md)
- [VMD 精修与导出](docs/vmd-workflow.md)
- [接触解算](docs/contact_solver.md)
- [手臂旋转修复](docs/rotation-repair.md)
- [Root Motion 与 FBX](docs/root-motion-validation.md)
- [发布检查](docs/release-readiness.md)
- [更新记录](CHANGELOG.md) · [参与贡献](CONTRIBUTING.md)

## 开发

仓库检查使用 Python 3.12；插件运行时使用 Blender 自带的 Python 和 NumPy。

```sh
git clone https://github.com/BacteriaJun/BVH-Motion-Retargeter.git
cd BVH-Motion-Retargeter
python -m pip install ruff==0.14.4 numpy==2.3.5
python scripts/fetch_templates.py
ruff check .
python -m unittest discover -s tests -v
python scripts/build_release.py
```

构建会校验模板哈希、安装包内容与版本元数据，生成的 ZIP 位于 `dist/`。CI 包含仓库检查及 Linux／Windows 上的 Blender 原生工作流回归。

**作者：** Junius Tang / [BacteriaJun](https://github.com/BacteriaJun) · **许可：** [MIT](LICENSE)
