---
name: afp-tow-steering
description: "AFP 铺丝 tow steering 路径几何：回转体模具路径生成、转弯半径校核、间隙重叠分析。"
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [AFP, 铺丝, tow-steering, 复合材料, 路径规划, 回转体]
---

# AFP 变角度铺丝路径几何（回转体模具）

## When to Use

用户做 AFP（自动铺丝）路径几何：回转体模具（圆筒/锥段/椭球封头，解析表达式 ρ(z) 给出）上的变角度丝束转向路径生成、最小转弯半径校核、全铺层间隙/重叠分析、论文用出版级插图（路径分布图、铺放角云图）。模板 `templates/afp_tow_steering.py` 已验证（锥段算例），改模具轮廓和角度律即可复用。用户默认值：丝束宽 6.35mm（1/4"），最小转弯半径 1000mm。

## 数学模型（回转面，不要重新推导）

模具 X(θ,z) = (ρ(z)cosθ, ρ(z)sinθ, z)。α = 路径切线与子午线夹角（0°= 沿子午线）。

- 路径 ODE：dθ/dz = √(1+ρ'²)/ρ · tanα，用 solve_ivp（rtol=1e-10）积分，θ 取**累积角**（可超 360°，展开图横轴即累积角）。
- 测地曲率（Liouville 公式，子午线是测地线故只剩平行圆项）：
  κ_g = sinα/ρ · (dα/dθ + ρ'/√(1+ρ'²))
  α 由角度律显式给出时 dα/dθ 解析可得，不需数值微分。转向约束 |κ_g| ≤ 1/R_min。
- 平行圆测地曲率 κ = ρ'/(ρ√(1+ρ'²))（锥段为常数，符号随收缩方向为负）。
- 全覆盖：相邻 course = 参考路径绕轴旋转固定 Δθ；沿平行圆丝束 footprint 宽 = w/sinα，故间隙(+)/重叠(−)：g(z) = ρ(z)·Δθ − w/sinα(z)。Δθ 按基准截面（通常底圆）相切取，course 数 = round(2π/Δθ)。

## Pitfalls

- matplotlib LineCollection 画按 α 着色的路径：segments 必须是相邻点对 (N-1,2,2)，误写成 (-1,1,2)（单点段）会渲染出**空白面板不报错**；set_array 用段中点均值（长度 N-1）。
- 回转面顶点 ρ→0（封头顶点）：ODE 奇异，zlim 上限留余量（如 0.999·h）；α→90° 时 tanα 爆炸，角度律 clip 到 [5°,175°] 并检查。
- 锥段上 course 向小端汇聚必然产生重叠（g(z)<0 向顶部增大）——这是物理事实不是 bug，报告 max gap / max overlap 两个数。
- 论文插图用英文标注（目标期刊 Composite Structures 等）；中文字体会缺字。含中文 print 的脚本先 sys.stdout.reconfigure(encoding='utf-8')，脚本用 write_file 写。
- 计算用 Python312 全路径运行（numpy/scipy/matplotlib 已装）。视觉服务超时时的备选验证：纯 stdlib 解 PNG（zlib+Paeth）数面板区域彩色像素比例，>5% 即非空白。

## 交付口径

报告 = 模具/工艺参数 + 角度律 + course 数与 Δθ + 最小转向半径（对照 R_min 判定 OK/VIOLATED）+ 最大间隙/重叠 + 三联图（3D 模具路径 / 展开图按 α 着色 / 曲率半径+间隙重叠曲线）。测地线/定角路径是角度律的特例（α=const 即定角；Clairaut ρ·sinα=const 即测地线），需要对比基线时直接改 angle law。