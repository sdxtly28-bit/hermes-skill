---
name: mechanism-kinematics
description: "并联机构运动学正反解计算（3-PRS/3-RRS类，sympy+scipy）。"
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [robotics, kinematics, sympy, scipy, 并联机构]
---

# 并联机构运动学：sympy 推导 + scipy 求解

## When to Use

用户给出并联机构支链构型（3-PRS、3-RRS、6-SPS/Stewart 等）要求运动学计算：正反解、寄生/伴随运动、可达性/工作空间判断，或问“这个位姿各驱动量是多少”。串联机械臂 DH 建模以外的机构学数值计算也可参照本流程。

Class of task: user gives a parallel-manipulator chain type (3-PRS, 3-RRS, 6-SPS/Stewart, ...) and wants actual numbers — inverse/forward kinematics, parasitic (伴随) motion, reachability. 模板脚本 `templates/parallel_prs_rrs.py` 是已验证的 3-PRS/3-RRS 完整实现，改几何参数即可复用。

## Pipeline（固定顺序）

1. 定构型：静/动平台半径、支链角度（0/120/240°）、杆长，写在脚本顶部。
2. sympy 一次推导：姿态用 x,y,z,α,β,γ 六个符号 + R = Rz·Ry·Rx；每条支链写两个约束——杆长约束 `|P−C|²−L²=0` 和支链平面约束 `P·n=0`（n 为切向转动副轴线；凡 PRS/RRS 类平面支链都有此约束）。把每条支链的方程打印出来给用户看（这是"符号推导"的可见交付物）。
3. `sp.lambdify` 成 numpy 函数。3 条支链 × 2 约束 = 6 方程；未知量 6 位姿 + 3 驱动 = 9。
4. 反解：固定 3 个自由度 (z,α,β)，`scipy.optimize.fsolve` 解出寄生位姿 (x,y,γ) + 3 个驱动量。正解：固定驱动量解 6 位姿。
5. 每个反解结果必须正解回代验证，残差 < 1e-8 才算通过并报告误差。

## Pitfalls

- 寄生运动是解出来的，不是设出来的：(x,y,γ) 必须作为未知量进 fsolve，直接置零会让方程组无解或收敛到错误分支。
- fsolve 沿轨迹链式传递初值（上一位姿的解作下一位姿初值）；单点不收敛时用一组初值重试（RRS 摆角试 60–110°），全部失败则判定该位姿不可达/临奇异并明确报告——这是工作空间边界信息，不是程序 bug。
- 自检两个物理不变量：对称位姿（纯 z 升降、单轴倾斜）寄生 γ=0；相同约束几何下 PRS 与 RRS 的寄生运动完全相同（约束几何决定伴随运动，与驱动方式无关）——两者不符说明方程写错。
- 参数扫描结果全空时，先单点把求解器和指标计算分开调试（fsolve 收敛 ≠ 指标有效，指标里的量纲/归一化错误会让每个点都被筛掉，看起来像 IK 全部失败）；并确认扫描生成器真的覆盖了全部构型——只写了一半网格函数时扫描静默只跑一种构型。
- 约束指标 LCI 若用约束雅可比 G=∂(平面约束)/∂(x,y,γ) 的 σmin/σmax：γ 列量纲是长度（量级~Rm），必须**除以** Rm 无量纲化（误写成乘会让 LCI 掉到 0.03 且全盘筛空）。该定义下 3-PRS/3-RRS 的 LCI 只随倾角变化（0.707@0°→0.782@40°），与 z、构型驱动方式、几何参数无关——结构上限 ~0.78，GCI≥0.9 在此定义下不可达，需在报告中说明口径。
- 3-PRS 约束方程对 z 平移严格不变（滑块跟随），故 LTI/LCI/寄生运动与 z 无关、z 行程不受机构限制（由滑块行程决定）；扫描时 PRS 只需一个 z 截面。3-RRS 无此性质，且 z 行程与大倾角结构性互斥（长臂行程端部前臂拉平、传递指标崩溃）。
- GTW 判定阈值 TH=0.5（LTI/LCI≥0.5）；GTI 达标(≥0.9)靠减小 (Rb−Rm)/L（连杆更直立），名义位姿 LTI=sqrt(1−((Rb−Rm)/L)²)。
- 含中文 print 的脚本先 `sys.stdout.reconfigure(encoding='utf-8')`，脚本本身用 write_file 写（git-bash heredoc 会损坏中文）。
- 计算用 Python312 全路径运行（numpy/scipy/sympy 已装好）。

## 交付口径

报告 = 构型假设 + sympy 推得的支链方程 + 反解表（驱动量+寄生运动）+ 正解验证误差 + 数据里能直接看到的机构学结论（寄生耦合、可达域）。用户是该领域研究者，术语直接用，不必科普。