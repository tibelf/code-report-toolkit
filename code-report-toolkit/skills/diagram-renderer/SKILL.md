---
name: diagram-renderer
description: Convert natural language diagram descriptions into PNG images via excalidraw. Supports 13 diagram types with templates. Use when given a diagram description and output path to generate a PNG.
---

# 图表渲染 Sub-Skill

将自然语言描述转为 PNG 图片。工作流：**自然语言 → excalidraw JSON → .excalidraw 文件 → 渲染 → PNG**

参考资料（颜色规范、元素写法、各图类型指引）见 `REFERENCE.md`。

---

## 工作流（4 步）

### Step 0：写坐标规划表（必须）

写任何 elements 前先输出规划表，格式固定，后续 Step 2 对照此表自检：

```
节点规划：
  id=node_a  type=rectangle  x=100,y=50,w=180,h=60   label="名称"
  id=node_b  type=rectangle  x=100,y=200,w=180,h=60  label="名称2"

连线规划：
  id=arr1  node_a→node_b  起点(190,80)  points[[0,0],[0,120]]  label="说明"

分支规划：
  branch_1  type=side-branch      from=approve_check  to=approval_ui
  branch_2  type=decision-branch  from=decision_1     main=continue  side=manual_review

边界检查：
  画布范围：x=0~700, y=0~600
  节点间距：node_a↔node_b 垂直间距=140px ✓
  无重叠：✓
```

### Step 1：选图类型，读对应模板

根据输入描述的内容结构选择最合适的模板（输入中不会指定类型，由此步骤判断）。模板位于 `./code-report-toolkit/skills/diagram-renderer/templates/`。

| 类型 | 模板文件 | 适用场景 |
|------|---------|---------|
| 流程图 | `flowchart.excalidraw` | 步骤顺序、工作流、用户旅程闭环 |
| 层级图 | `hierarchy.excalidraw` | 组织结构、架构分层、内容分级 |
| 对比图 | `comparison.excalidraw` | 传统 vs 新方案、方案对照 |
| 矩阵图 | `spectrum.excalidraw` | 双维度分类、产品定位、任务优先级 |
| 思维导图 | `mindmap.excalidraw` | 概念发散、主题分类、灵感捕捉 |
| 关系图 | `relationship.excalidraw` | 依赖/影响/互动关系、取舍因果 |
| 时间线 | `timeline.excalidraw` | 事件发展、项目进度、演化历程 |
| 泳道图 | `business-flow-swimlane.excalidraw` | 多角色协作流程、职责划分 |
| 类图 | `class-diagram.excalidraw` | 类关系、继承结构、接口定义 |
| 时序图 | `sequence-diagram.excalidraw` | 时序交互、API 调用链、消息传递 |
| ER 图 | `er-diagram.excalidraw` | 数据库关系、实体关联 |
| 数据流图 | `data-flow-diagram.excalidraw` | 数据在模块间的流转、输入输出关系 |
| 模式结构图 | `pattern-structure.excalidraw` | 可复用设计模式的结构与循环流转 |

### Step 2：生成 elements，写入 .excalidraw 文件

```bash
python3 << 'PYEOF'
import json
elements = [
    # 在此放置生成的 elements
]
doc = {
    "type": "excalidraw", "version": 2,
    "source": "https://excalidraw.com",
    "elements": elements,
    "appState": {"gridSize": None, "viewBackgroundColor": "#ffffff"},
    "files": {}
}
with open("/tmp/diagram.excalidraw", "w", encoding="utf-8") as f:
    json.dump(doc, f, ensure_ascii=False, indent=2)
print("已写入 /tmp/diagram.excalidraw")
PYEOF
```

生成后对照 Step 0 规划表自检：
- 节点 id 是否全部出现在 elements 中
- 节点数量是否与规划一致
- 每条连线的起点坐标是否匹配对应节点边缘
- 只要出现分支，是否已经先归类为 `side-branch` 或 `decision-branch`

### Step 3：渲染为 PNG

```bash
python ./code-report-toolkit/skills/diagram-renderer/scripts/render_to_png.py \
  --input /tmp/diagram.excalidraw \
  --output <输出路径.png>
```

### Step 4：视觉校验（必须）

用 Read 工具读入渲染结果，检查以下问题：
- 节点重叠或被截断
- 箭头标签被遮挡或看不清
- 文字溢出节点边界
- 整体布局明显偏向一侧

如发现问题，修正 elements 后重新执行 Step 2 和 Step 3，最多重试 **2 次**。
若 2 次后仍有问题，输出当前结果并说明残留问题。

---

## 重要规则（生成 elements 时必须遵守）

1. **fontFamily 必须为 5**（Excalifont）
2. **label 简写**：`"label": {"text": "内容"}` — 脚本自动展开，无需手动建 text 子元素
3. **箭头 points**：`[[0,0],[dx,dy]]` — 终点是相对起点的偏移
4. **id 唯一**：每个元素 id 在整个 elements 数组中唯一
5. **严禁多段折线箭头（3 个以上 points）** — 循环改用 text 元素标注 `"↺ 循环"`
6. **字体下限**：正文/标签 ≥ 16px，注释 ≥ 14px
7. **lineHeight 统一为 1.25**
8. **禁止 Emoji**
9. **boundElements 必须为 `null`**，`updated` 设为 `1`
