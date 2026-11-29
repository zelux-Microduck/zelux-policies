# need_models — HD1910 运动控制模型集

robotd 实际加载的 ONNX 权重及其伴生文件。

**用途**：新建/更换鸭子、板端模型丢失、或要把模型打包进镜像时

---

## 1. 目录结构

```
need_models/
├── README.md
├── verify.py                     # 完整性 + 哈希核对，Stdlib，跨平台
├── .gitignore                    # 忽略 *.onnx
├── models/                       # 6 个动作槽，目录名 = sha256 前 32 位
│   ├── walk/   ← walk      完整
│   ├── sitstand/   ← sitstand  完整
│   ├── ground_pick/   ← ground_pick 完整
│   ├── roulade/   ← roulade   完整
│   ├── kick_left/   ← kick_left 完整
│   ├── stand/   ← stand（起身老师）完整
│   └── kick_right/   ← kick_right 缺 policy.onnx
└── roller/                       # 4 个滑轮模型，目录名 = 槽名
    ├── swizzle/  crouch/  spin/  standup/   ← 全部缺 policy.onnx
```

## 2. 模型清单

哈希取自各自 `manifest.json` 的 `onnx_sha256`，已与文件实测一致（`verify.py` 全绿项）。

| 槽 | 目录 | 任务 | 轮次 | 大小 | 状态 |
|---|---|---|---|---:|---|
| **walk**（走路/保持/倒地恢复） | `walk` | `Mjlab-VelStand-Rough-Backlash-MicroDuck` | 9600 | 795,454 | ✅ |
| sitstand（坐下/站起） | `sitstand` | `Mjlab-SitStand-Flat-MicroDuck` | 10000 | 793,860 | ✅ |
| ground_pick（低头捡物） | `ground_pick` | `Mjlab-GroundPick-Flat-Backlash-MicroDuck` | 10000 | 795,476 | ✅ |
| roulade（前滚翻） | `roulade` | `Mjlab-Roulade-Flat-MicroDuck` | 10000 | 795,451 | ✅ |
| kick_left（左脚踢） | `kick_left` | `Mjlab-BallKickLeft-Flat-Backlash-MicroDuck` | 10000 | 795,426 | ✅ |
| stand（起身老师） | `stand` | `Mjlab-StandUp-Rough-Backlash-MicroDuck` | 11000 | 795,462 | ⚠️ 见 §5 |
| kick_right（右脚踢球） | `kick_right` | `Mjlab-BallKick-Flat-MicroDuck` | 10000 | — | ❌ 缺权重 |
| roller/swizzle | `swizzle` | `Mjlab-Velocity-Swizzle-Backlash-MicroDuck` | 10000 | — | ❌ 缺权重 |
| roller/crouch | `crouch` | `Mjlab-RollerCrouch-Flat-Backlash-MicroDuck` | 8000 | — | ❌ 缺权重 |
| roller/spin | `spin` | `Mjlab-Spin-Flat-MicroDuck` | 8000 | — | ❌ 缺权重 |
| roller/standup | `standup` | `Mjlab-RollerStandUp-Flat-MicroDuck` | 11000 | — | ❌ 缺权重 |

完整 SHA-256（上机前用它核对，别只看前缀）：

```
walk        1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f
sitstand    1c94934c6421ec72ed48079cea74966868a7a59f7d732e0207d0f7bdaeed3c50
ground_pick b14e3a8b56ddbb8d2d831e727774a168c8f5b00194e3e431ae7593a840498c69
roulade     59e15d7b04d0c40e9b11b8a70bdecae6da87a5e096efc204fb58eea304fcbbac
kick_left   ee0376c927044cdece056ba1d3e6eac77b3e02ee3f701f1feb437c183ed39a6d
stand       a481d9f211f31d9476ab1a319fe362a21ef0879d9fa59442a122845af598268c
kick_right  67ad09d82f4865d222a7ae06f250cf9f77f08c27e4f019ee3f7e431a764419fd   （待补）
swizzle     14195135fcaa60cc45c36181d31542e76f07d873261ecae41dca72c0b795fcc8   （待补）
crouch      82be20b115d925ab5adfd20c12188364dd841a2c533eba3bfd64fb9212fe4aa4   （待补）
spin        621fe9f3ae3463089033c76354f8290e23457898af7e3e78de008af4a7180569   （待补）
standup     2575b5894bcd8e3fdbe005b1a7b90d9491085726df32000c26cf5b92b7a10ebb   （待补）
```

## 3. 每个模型目录里哪些文件必需

`policy.onnx` 单独一个文件是**不可加载**的。robotd 加载时会拿 `manifest.json` 里的 `onnx_sha256` 校验权重身份，再用 `deployment-contract.json` 决定关节顺序、HOME 角、观测归一化和增益。

| 文件 | 必需 | 作用 |
|---|---|---|
| `policy.onnx` | ✅ | 权重本体，61 obs / 14 action / 50 Hz |
| `manifest.json` | ✅ | `onnx_sha256` 身份校验；`task`、`checkpoint` 溯源；`deployment_verified` |
| `deployment-contract.json` | ✅ | 关节顺序、`runtime_home_rad`、观测维度、归一化、`kp_fw`。**换模型最容易在这翻车** |
| `deployment-execution.json` | walk 有 | 运行参数：`action_scale 1.0` / `head_lowpass 0.5` / `legs_lowpass 0.7` |
| `model-info.json` | ❌ 参考 | 显示名，如「行走＋倒地联合 9600 轮」 |
| `deployment-runtime.json` | ❌ 参考 | 导出时记录的命令范围（头部/身体姿态上下限）、训练步数 |

非 ONNX 但同样必需的运行时：`/opt/robot/feetech-ft5-r5/onnxruntime/`（ONNX Runtime 1.28.0，MIT）。`software/image/capture-payload.sh:266` 把它和 `models`、`roller` 一起抓，说明它同级重要。本目录不含它，从板上取。

## 4. 完整性核对

```bash
python need_models/verify.py          # Windows
python3 need_models/verify.py         # Linux / 板子
```

当前结果：**11 个目录中 6 个 OK，5 个 NO_ONNX**，退出码 1（有缺项）。

`NO_ONNX` 不是拷贝出错，是还没有收录这些权重——`packaging/models/`、`packaging/roller/` 只提交了合同、manifest 这类元数据，权重本体被排除在版本库外，由构建时的板上资源填充。`radxa-cubie-a7z/control/prepare_runtime.py:25` 的注释也写了这点：

> The upstream git excludes this test fixture; reuse the existing local resource only.

补齐只能从跑着这些模型的板子上取（`192.168.2.118`，2026-11-24 17:00 实测 ping 66% 丢包、SSH 超时，当时够不着）：

```bash
mkdir -p need_models/_from_board && tar xzf need.tgz -C need_models/_from_board
# 再按 SHA 挑需要的目录回填到 models/ 或 roller/
python need_models/verify.py                    # 回填后必须转 OK
```

## 5. 两条不能踩的线

**① `stand` 那份不要当"站立"用。** 它的 manifest 写着 `teacher_only: true`、`deployment_verified: false`、`entry_pose: "fallen"`、`kind: perpetual`，是**联合训练的起身老师**，不是旧版原地站立模型。按 `docs/superpowers/verification/2026-10-26-local-music-fix.md` 的结论：只列为仿真候选，**未启用或替换** stand 槽。塞进去会影响所有低速/停止姿态。

**② `walk` 槽不能禁用。** `software/studio/studio/models.py:236` 有硬判断：`disabled` 只对 `slot != 'walk'` 成立。少了 walk，整机没有可用的保持策略。

## 6. 上机步骤（不要直接覆盖）

1. **备份**：`sudo cp -a /opt/robot/feetech-ft5-r5/models /opt/robot/feetech-ft5-r5/models.bak-$(date +%F)`
2. **停服务**：`sudo systemctl stop robotd microduck-studio`
3. **确认串口没人占**：`sudo fuser -v /dev/ttyS2`（必须空）
4. 拷贝目标目录，**保持目录名不变**（目录名 = sha256 前 32 位，robotd 按它找）
5. **改属主**：`sudo chown -R root:root <目标目录>`，权限 `755` 目录 / `644` 文件
6. **校验**：`sudo sha256sum <目录>/policy.onnx`，对上 §2 的完整哈希
7. **起服务**：`sudo systemctl start robotd` → `robotd bus-status` 看 `loaded_models`
8. 只在**卸力、机件装齐**的状态下切模型；切完先确认 HOME 和倾斜再谈策略接管

**换模型必须整套换**：`policy.onnx` 和它的 `manifest.json` + `deployment-contract.json` 是绑定的。拿 A 模型的合同配 B 模型的权重，轻则动作错乱，重则一接管就打满行程。

## 7. 不需要的模型

| 文件 | 为什么不要 |
|---|---|
| `velstand.onnx` | 官方 V8，XL330 权重，`pretrained_models.json` 自述「HD1910 尚未适配」 |
| `footsteps.onnx` / `footstepnet.onnx` | 上游步点规划，`policy.footstep_control` 默认 false，飞特候选明确禁用 |
| `encoder.onnx` | 视觉-语言策略配对文件，仍在上游 PR |
| `alpha_standing.onnx` / `alpha_walking.onnx` | 官方旧版保留策略，不在本套 |
| `firmware/test-data/*`、`duck-control/tests/fixtures/*` | 测试夹具，不是可跑策略 |
| `versions/v260/` 的 `flamingo`、`play_dead` | v260 版本线新增，不适配当前 v167 固件 |

## 8. 与主仓库的关系

- 主仓库 `microduck-replica` 刻意保持 **0 个 `.onnx`**（模型是个人非商业许可，且体积大）。本目录是独立的可交付副本。
- 本目录下的 `.gitignore` 忽略 `*.onnx`，防止 `git add .` 把权重带进版本库；确实要提交时用 `git add -f`。
- `manifest.json` / `deployment-contract.json` 这类文本文件可以正常跟踪——它们不含权重，但能说明"该配哪个权重"。

---

维护：模型更新时同步改 §2 表里的哈希，然后跑一次 `verify.py`，全 OK 再提交。
