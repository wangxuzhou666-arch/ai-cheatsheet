# ESE 650 · Ch6-12 Cheatsheet

> 公式 + 直觉 + 使用场景。不证明、不展开。

---

## Ch6 · LQR / LQG

### 离散 LQR
**问题**：`x_{t+1} = A x_t + B u_t`，cost `= Σ(x'Qx + u'Ru) + x_T' Q_f x_T`

```
P_T = Q_f
K_t = (R + B'P_{t+1}B)^{-1} B'P_{t+1}A
P_t = Q + A'P_{t+1}A − A'P_{t+1}B·K_t
u_t* = −K_t x_t
```

🔑 **直觉**：`P_t` = 剩余代价的 Hessian；`K_t` = 把状态映射到最优动作的线性增益。反向跑是因为终端代价是边界条件。
📍 **场景 example**：**四旋翼悬停** — 在悬停点做动力学线性化，`Q` 惩罚位置偏差，`R` 惩罚电机功耗 → LQR 直接给反馈增益 `K`，上硬件可跑。

### 连续 LQR (CARE)
```
A'P + PA − PBR^{-1}B'P + Q = 0
u* = −R^{-1}B'P·x
```

### HJB 方程
```
−∂V/∂t = min_u { c(x,u) + ∇V·f(x,u) }
```
🔑 **直觉**：Bellman 方程的连续时间 PDE 版本，`V` 是 value function。

### LQG = LQR + Kalman（Certainty Equivalence）
```
u_t* = −K_t · x̂_t     (x̂ 来自 Kalman filter)
```
🔑 **直觉**：控制增益 `K` 和 Kalman 增益 `L` **解耦独立计算**。
📍 **场景 example**：**汽车自适应巡航** — GPS/轮速计带噪声 → Kalman 估实际速度；LQR 算油门/刹车动作。估计与控制互不干扰地各跑各的。

### LQR ↔ Kalman 对偶 ⭐

| LQR（控制）        | Kalman（估计）      |
| ------------- | -------------- |
| A, B, Q, R    | A', C', W, V   |
| Riccati 反向     | Riccati 正向      |
| Gain K        | Gain L         |

### iLQR / MPC
- **iLQR**：对非线性系统局部线性化 → 跑 LQR → 迭代
- **MPC**：每步只执行第一个动作，下一步用新状态重规划（receding horizon）

📍 **iLQR 场景**：**ATLAS 人形机器人后空翻** — 非线性动力学做 trajectory optimization，每次迭代在当前轨迹附近线性化。
📍 **MPC 场景**：**自动驾驶变道** — 每 50ms 基于当前状态规划未来 2s，只执行第一步，下一周期重新规划。

---

## Ch7 · Imitation Learning

### Behavior Cloning (BC)
**MLE 形式**：
```
θ* = argmax_θ Σ log π_θ(a_i | s_i)
```
**KL 形式**（等价）：
```
θ* = argmin_θ  E_{s~d_π*} [ KL(π*(·|s) || π_θ(·|s)) ]
```
🔑 **直觉**：BC 就是监督学习，(s, a) 当样本拟合。
📍 **场景 example**：**端到端自动驾驶（NVIDIA PilotNet）** — 采集 72 小时人类驾驶视频，图像 → 方向盘角度，纯监督。

### 误差累积 ⭐ 必考

| 方法    | 误差界          | 原因                                 |
| ----- | ------------ | ---------------------------------- |
| BC    | **O(T²ε)** | 策略偏离 → 进入未见状态 → 错误复合（distribution shift） |
| DAgger | **O(Tε)**  | 在策略自己访问的状态上 query 专家 → 修正偏离           |

### DAgger 循环
```
① 用 π_θ 跑轨迹收集 states
② 让 expert 标注这些 states
③ 聚合 D ← D ∪ {(s, a_expert)}
④ 重训 π_θ on D
```
🔑 **直觉**：解决 BC 的致命伤——**分布偏移**。
📍 **场景 example**：**四足机器人走崎岖地形** — 先 BC 学平地行走；机器人遇到坑洼摔倒时，让人类示范正确动作，聚合数据重训。

---

## Ch8 · Policy Gradient

### 目标
```
J(θ) = E_{τ~p_θ}[R(τ)]
```

### Likelihood Ratio Trick ⭐ 必会
```
∇J(θ) = E_τ [ R(τ) · ∇log p_θ(τ) ]
      = E_τ [ Σ_t ∇log π_θ(a_t|s_t) · R(τ) ]
```
🔑 **直觉**：不需要环境梯度，**只需策略 log 概率的梯度**。好动作权重上调、坏动作下调。
📍 **场景 example**：**Atari Pong（REINFORCE）** — 策略网络输出 up/down 概率，用整局回报加权 log π 的梯度。

### State-Action 分布形式
```
∇J(θ) = E_{(s,a)~d_θ} [ ∇log π_θ(a|s) · Q^π(s,a) ]
```

### Baseline / Advantage
```
A(s,a) = Q(s,a) − V(s)
∇J(θ) = E [ ∇log π_θ(a|s) · A(s,a) ]
```
🔑 **直觉**：baseline 是 control variate — 告诉你"比平均好多少"而非绝对分数，**方差更小、期望不变**。

### Cross-Entropy Method (CEM)
无梯度：采一批 θ → 留前 k% 精英 → 精英拟合新分布 → 迭代。
📍 **场景 example**：**机械臂抓取 controller 调参** — 采样 1000 组控制器参数，选成功率最高的 10%，重拟合高斯。

### Actor-Critic

| 组件     | 角色       | 学什么               |
| ------ | -------- | ----------------- |
| Actor  | 策略 π_θ   | 策略梯度 + Advantage |
| Critic | 价值 V_φ    | TD 回归目标           |

📍 **场景 example**：**StarCraft unit control（A3C）** — actor 选战术动作，critic 估当前局面胜率，advantage 让更新更稳。

### TRPO / PPO
**Kakade-Langford 恒等式**：
```
J(π') − J(π) = E_{s~d_{π'}} [ A^π(s, π'(s)) ]
```
🔑 **直觉**：用 `d_π ≈ d_{π'}` 近似 + KL/clip 约束 → 稳定更新。

- **TRPO**：信赖域 + 二阶（Fisher 矩阵），理论漂亮但实现复杂
- **PPO**：clip ratio `r = π_θ/π_old`，`min(r·A, clip(r,1±ε)·A)` → 一阶、工程友好

📍 **场景 example**：**OpenAI Five（Dota2）、ChatGPT RLHF** — PPO 是工业 RL 默认选择，clip 避免单步策略剧烈跳变。

---

## Ch9 · Q-Learning

### Bellman 最优性
```
Q*(s,a) = E[r + γ·max_a' Q*(s',a')]
```

### Tabular Q-Learning
```
Q(s,a) ← Q(s,a) + α·[ r + γ·max_a' Q(s',a') − Q(s,a) ]
```

### ε-greedy
```
a = argmax_a Q(s,a)   w.p. 1−ε
a = random            w.p. ε
```

### 终止状态掩码 ⭐ 易错
```
target = r + γ·(1−done)·max_a' Q(s',a')
```

### DQN 七大稳定技巧

| 技巧               | 作用                          |
| ---------------- | --------------------------- |
| Replay Buffer    | 打破样本相关性、重用数据              |
| Target Network   | 防止"追自己的影子"（硬更新 / EMA 软更新） |
| Reward Clipping  | 限到 [−1,1]，跨游戏稳定             |
| Frame Stacking   | 恢复马尔可夫性（单帧看不出速度）           |
| Huber Loss       | 对异常 TD 鲁棒                   |
| ε-Decay          | 从探索过渡到利用                   |
| Double Q (DDQN)  | 修正 max 过估计偏差                 |

📍 **场景 example**：**DeepMind Atari DQN** — CNN 读 4 帧堆叠像素，输出 18 个离散动作的 Q 值，ε 从 1.0 衰减到 0.1。

### DDQN target
```
y = r + γ·Q_target( s', argmax_a Q_online(s',a) )
```
🔑 **直觉**：**选动作**用 online，**估值**用 target → 解耦 max bias。
📍 **场景 example**：同 Atari，DDQN 让分数从 DQN 的约 80% 人类水平拉到约 120%。

### Clipped Double Q (TD3 核心)
```
y = r + γ·min(Q_1_target, Q_2_target)
```

### DDPG（连续动作）
```
∇_θ J = E_s [ ∇_a Q(s,a)|_{a=μ_θ(s)} · ∇_θ μ_θ(s) ]
```
🔑 **直觉**：连续动作无法 argmax → 让策略 `μ_θ` 学出"能让 Q 最大的 a"，链式法则穿过 Q。
📍 **场景 example**：**MuJoCo humanoid** — 17 维连续关节力矩控制，不能枚举动作空间，必须 DDPG/TD3/SAC。

---

## Ch10 · Model-based RL

### Forward / Inverse Model

| 模型      | 输入           | 输出    | 损失                 |
| ------- | ------------ | ----- | ------------------ |
| Forward | (s_t, a_t)   | s_{t+1} | ‖f_φ(s,a) − s'‖² |
| Inverse | (s_t, s_{t+1}) | a_t   | ‖g_φ(s,s') − a‖² |

### Bagging Ensemble
```
训练 K 个模型 {f_φ_k}  → 预测方差 = epistemic uncertainty
```
🔑 **直觉**：**分歧大 = 数据稀疏**，规划时避开或谨慎。
📍 **场景 example**：**真实四足机器狗学跑步（PETS/MBPO）** — 机器狗上采 10 分钟数据学 5 个 dynamics net，在模型内 rollout 做规划。

### PILCO
用 **高斯过程** 学动力学 → 解析地传播不确定性。
📍 **场景 example**：**倒立摆硬件控制** — 15 次物理 trial 就学会，因为 GP 内置不确定性量化。

---

## Ch11 · Offline RL

### 外推误差机制 ⭐
```
Q(s, a_OOD) 被高估 → π 选 a_OOD → 目标 = r + γ·max Q(s', a'_OOD) → 爆炸
```
🔑 **直觉**：离线数据没有 OOD 动作的修正信号，bootstrapping 会放大虚高值。

### 三类正则化

| 思路           | 做法                                        |
| ------------ | ----------------------------------------- |
| 约束策略         | π 不能偏离 behavior policy 太远（BCQ/BEAR）      |
| 悲观估值 (**CQL**) | 压低 OOD 动作的 Q 值                            |
| 不确定性惩罚      | 用 ensemble 方差当 penalty                   |

### CQL 目标
```
L_CQL = L_Bellman + α·( log Σ_a exp Q(s,a) − E_{a~β}[Q(s,a)] )
```
📍 **场景 example**：**ICU 败血症治疗策略学习** — 只有历史病例，不能"试错"。CQL 学出的策略只在数据支持的动作上自信，避免推荐罕见/危险处方。

---

## Ch12 · Meta-Learning

### 三类方法对比

| 方法           | 机制                                 | 测试时     |
| ------------ | ---------------------------------- | ------- |
| Fine-tuning  | 预训练 + 下游梯度微调                      | 继续更新参数  |
| Prototypical Net | 每类算原型 `c_k = mean(embed(x))`   | 最近原型分类  |
| **MAML**     | 学一个"易被微调"的初始 `w`                   | 1 步梯度后预测 |

### MAML 目标
```
min_w  Σ_task  ℓ_task( w − α·∇ℓ_task(w) )
```

### MAML 二阶展开 ⭐
```
∇ℓ_MAML(w) ≈ ∇ℓ(w) + 2α·∇²ℓ(w)·∇ℓ(w)
```
🔑 **直觉**：一阶梯度 + Hessian 正则项 → 鼓励**曲率小、易迁移**的方向。First-order MAML 忽略 Hessian。
📍 **场景 example**：**机械臂抓取新物体** — 用 100 种物体做 meta-training；面对没见过的物体，1~5 步梯度更新就能抓。

### ProtoNet 场景
📍 **新药分子分类** — 每个药效类别只有 5 张分子图，算类原型，测试时按欧氏距离分类。

### Meta-RL
引入 **context variable** `z`（从历史 (s,a,r) 编码），策略变为 `π(a|s, z)`，实现 zero-shot 任务适应。

---

## 🎯 五大必背公式

```
1. LQR:     K = (R + B'PB)^{-1} B'PA,    u* = −Kx
2. PG:      ∇J = E[ ∇log π_θ(a|s) · A(s,a) ]
3. Bellman: Q*(s,a) = E[r + γ·max_a' Q*(s',a')]
4. DDPG:    ∇_θ J = E[ ∇_a Q · ∇_θ μ_θ ]
5. MAML:    ∇ℓ_MAML ≈ ∇ℓ + 2α·∇²ℓ·∇ℓ
```

---

## 📊 方法选型速查

| 场景               | 首选                |
| ---------------- | ----------------- |
| 线性系统 + 二次代价       | LQR / LQG         |
| 有专家演示 + 可 query   | DAgger            |
| 仅演示、不能 query      | BC（短 horizon）     |
| 连续动作 + online     | DDPG / TD3 / SAC  |
| 离散动作 + online     | DQN / DDQN        |
| 策略类 online        | PPO（默认首选）         |
| 样本贵（机器人硬件）        | MBRL / PILCO      |
| 只有历史数据集          | Offline RL（CQL）   |
| 少样本新任务           | MAML / ProtoNet   |

---

## 📈 数据效率阶梯（高 → 低）

```
PILCO (GP) > MBRL 集成 > Offline RL > Actor-Critic > PG > 随机搜索
```

---

## ✅ 考前 10 项自检

1. LQR Riccati 正向还是反向？→ **反向**
2. LQR 与 Kalman 关系？→ **对偶**（反向 Riccati vs 正向）
3. BC 误差为何 O(T²ε)？→ **分布偏移复合**
4. 策略梯度怎么降方差？→ **baseline / Advantage**
5. PPO 相对 TRPO 改进？→ **clip 替代 KL 约束，一阶**
6. DQN 为什么要 target network？→ **防止追自己影子**
7. DDQN 怎么解决过估计？→ **选动作和估值用不同网络**
8. DDPG 梯度怎么流？→ **链式：∇Q · ∇μ_θ**
9. Offline RL 核心挑战？→ **OOD 动作外推误差**
10. MAML 核心思想？→ **学一个对梯度步友好的初始化**
