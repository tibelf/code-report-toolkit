# diagram-renderer 参考资料

## 颜色规范

| 层级/语义 | strokeColor | backgroundColor |
|---------|-------------|-----------------|
| 输入/接入层 | `#1971c2` | `#d0ebff` |
| 业务/决策层 | `#2f9e44` | `#ebfbee` |
| 执行/工具层 | `#e67700` | `#fff3bf` |
| 外部/支撑层 | `#9c36b5` | `#f3d9fa` |
| 箭头/连线 | `#495057` | — |
| 标注文字 | `#868e96` | — |
| 危险/警告 | `#c92a2a` | `#ffe3e3` |

---

## 布局要求

- 同层节点水平间距：至少 120px
- 层间垂直间距：至少 100px
- 双行标签盒子高度：至少 70px
- 光谱图水平轴：长度 600~800px，两端有标签，●标记用 text `●` 表示

---

## Elements 写法示例

```json
// 矩形
{"type":"rectangle","id":"box1","x":100,"y":100,"width":180,"height":70,
 "label":{"text":"组件名称\n副标题"},
 "strokeColor":"#1971c2","backgroundColor":"#d0ebff",
 "fillStyle":"solid","strokeWidth":2,"roughness":1,"opacity":100}

// 菱形（判断节点）
{"type":"diamond","id":"dec1","x":100,"y":300,"width":160,"height":80,
 "label":{"text":"判断？"},
 "strokeColor":"#e67700","backgroundColor":"#fff3bf",
 "fillStyle":"solid","strokeWidth":2,"roughness":1,"opacity":100}

// 椭圆（开始/结束）
{"type":"ellipse","id":"start1","x":200,"y":50,"width":120,"height":50,
 "label":{"text":"开始"},
 "strokeColor":"#2f9e44","backgroundColor":"#ebfbee",
 "fillStyle":"solid","strokeWidth":2,"roughness":1,"opacity":100}

// 箭头
{"type":"arrow","id":"arr1","x":190,"y":170,
 "points":[[0,0],[0,80]],"endArrowhead":"arrow",
 "strokeWidth":2,"strokeColor":"#495057","roughness":1,"opacity":100,
 "label":{"text":"条件说明"}}

// 纯文字标签
{"type":"text","id":"lbl1","x":20,"y":50,
 "text":"接入层","fontSize":13,"strokeColor":"#868e96",
 "fontFamily":5,"textAlign":"left"}
```

> 独立 text 居中：`x = 中心x - (字符数 × fontSize × 0.5) / 2`（CJK 字符乘以 1.0）

---

## 各图类型生成指引

### Flowchart（流程图）
```
节点：椭圆(开始) → 矩形(步骤) → 菱形(判断) → 矩形(步骤) → 椭圆(结束)
箭头：从上到下 points [[0,0],[0,h]] 或从左到右 points [[0,0],[w,0]]
判断分支：从菱形引出两条箭头，带 "是"/"否" 标签
循环：图侧添加 text "↺ 继续循环"，禁止绕行折线箭头
```

### Comparison（对比图）
```
左侧：红色矩形组，标题"传统方案" + 痛点列表（每个痛点一个盒子）
中间：大箭头或分隔线
右侧：绿色矩形组，标题"本方案" + 解法列表
```

### Hierarchy（层级图）
```
从上到下分层：
  - 接入层（蓝色 #d0ebff）
  - 决策层（绿色 #ebfbee）
  - 执行层（橙色 #fff3bf）
  - 支撑层（紫色 #f3d9fa）
每层：大背景矩形 + 内部若干小矩形
层标签：text 元素放在每层左侧
```

### Matrix/Spectrum（矩阵/光谱图）
```
定位轴变体：
  - 每维度一条水平长矩形轴
  - 轴两端标签（"灵活" ←→ "约束"）
  - ● 标记用 text "●" 放在轴上
  - 维度间垂直间距 100px
2x2 矩阵变体：建立 X/Y 轴，四象限安置元素
```

### Relationship（关系图）
```
实体：矩形或椭圆
关联：带标签箭头（"依赖"、"影响"、"触发"）
因果/取舍：箭头 "为了A → 放弃B"
```

### Mind Map（思维导图）
```
中心：椭圆/矩形放核心主题
分支：从中心向外放射，每分支一个矩形
子分支：再延伸，字体渐小，放射状对称分布
```

### Timeline（时间线图）
```
水平轴：长箭头从左到右
时间节点：轴上下交替放置矩形（避免重叠）
标签：节点上下方文字说明
```

### Swimlane（泳道图）
```
竖向泳道：每个角色一列，列头矩形标注角色名
流程步骤：各列内部矩形，跨列箭头表示交互
从上到下推进，保持列宽一致（约 180px）
```

### Class Diagram（类图）
```
类块：矩形，分三段：类名（加粗）/ 属性列表 / 方法列表
关系：继承用空心三角箭头，组合用实心菱形，依赖用虚线箭头
接口：在类名上方加 <<interface>> 标注
```

### Sequence Diagram（时序图）
```
参与者：顶部矩形横向排列，间距 200px
生命线：从参与者向下延伸的虚线（用 line 元素）
消息：水平箭头，实线为同步调用，虚线为返回
激活框：生命线上的细长矩形表示执行期间
```

### ER Diagram（ER 图）
```
实体：矩形，内部列出字段（PK 字段加下划线标注）
关系：菱形放中间，两侧连线标注 1/N 等基数
弱实体：双线矩形
```
