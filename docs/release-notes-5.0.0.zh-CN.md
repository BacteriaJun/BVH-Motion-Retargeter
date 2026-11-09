# BVH Motion Retargeter 5.0.0

在 Blender 中精修捕捉动作，处理接触与手臂绕圈，并导出 VMD 或 FBX。

- 检查手臂旋转，创建保留整帧姿态的旋转连续化副本；对已确认的捕捉错误，在两侧可信姿态之间重建最长 **3 秒** 的异常区间。正常转臂不会因检查被自动删除。
- 编辑人工确认的足跟、足尖、膝、掌及自定义接触区间，随 `.blend` 保存。
- 联合求解整段时序中的根位移与接触链关节旋转，平滑修正随时间的变化。
- 使用固定点或平面滑动接触，设置根位移、局部旋转上限、过渡时间和接触容差。
- 生成独立修正骨架与 Action，绑定网格对象一并复制并共享几何数据。
- 精修导入的 VMD，保留未改动的轨道及其他 VMD 数据段，也可创建新的 FK VMD 动作。
- 导出 Mixamo、UE4、UE5 FBX，保留 VRM 人体重定向和黑白人物模板。
- 打开参考视频、对比源动作，查看中英文动作报告。

需要 **Blender 4.2 或更高版本**。从 [GitHub Releases](https://github.com/BacteriaJun/BVH-Motion-Retargeter/releases/latest) 下载安装 ZIP，通过 **编辑 → 偏好设置 → 插件／扩展 → 从磁盘安装** 启用插件。在 **三维视图 → N → BVH Retarget** 打开面板并选择界面语言。

VMD、BVH／FBX、接触与手臂绕圈的操作见 [常用流程](https://github.com/BacteriaJun/BVH-Motion-Retargeter/blob/V5.0.0/README_zh-CN.md#%E5%B8%B8%E7%94%A8%E6%B5%81%E7%A8%8B)。
