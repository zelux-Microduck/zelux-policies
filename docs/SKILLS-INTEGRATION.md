# HD1910 动作模型接入与部署

本轮对齐模型来源工程的执行语义，模型仍来自 kissqy；未修改原始权重、训练契约或来源清单。
代码适配不代表实机动作验收完成。没有自动部署、初始化、启用策略或执行动作。

## 模型如何执行

| 模型 | 命令编码与窗口 | 目标处理 |
| --- | --- | --- |
| walk | 实时速度，松摇杆归零 | 保留已用的 scale=1、头 0.5、腿 0.7 部署覆盖 |
| sitstand | twist 第一个槽为姿态标志：1 坐、0 起；起身 1 秒后返回 walk，坐姿持续保持；坐姿训练 ramp=2 秒 | 模型自身 home 与 scale；头 0.5、腿 0.7 |
| roulade | 零速度、零头/机身命令，单次 1 秒；持键持续刷新可连续翻滚 | 导出声明无目标滤波，不能套 walk 的 0.5/0.7 |
| ground_pick | cos/sin 相位；周期 4 秒，到 0.7 即返回步态 | 使用模型导出 home、scale、零填充及滤波声明 |
| kick_left | 零命令单次 0.5 秒，不连续 | 使用模型导出的 scale=1 与滤波声明 |

roulade 是前滚翻/翻滚，不是任意方向的空翻。kick_right 和轮滑模型缺权重，不启用；stand 是 teacher_only，不作为普通站立模型。
调度优先级保留为一次性动作 > 拾取 > 坐/起 > 站立/行走。每个网络独立持有循环状态，切换时按原有规则重置。
参考实现的动作 EMA 与运行时目标滤波分开处理；观测读取该模型的 home、原始上一帧输出以及声明的头/机身填充。

## 解耦边界

- policies 只存权重、契约、候选配置工具与离线检查工具。
- robotd 读取契约、核验模型 SHA256、调度动作并独占执行器；API 44 新增 `hd1910-skills-v1` 配置能力，不改变已有 RPC 参数。
- Agent 的真实动作路径为 `pad key/skill -> HAL.robot_skill -> RobotdMotion.skill -> robot.do`，不再只更新 train 本地记录，也不走直接写舵机姿势的后备路径。
- 网页动作需要当前控制权与已启用的策略；动作本身不会隐式 init、启用策略或接管另一驾驶者。有效的“模型未加载”拒绝不会关闭正在使用的驾驶连接。
- 原 `hd1910-walk-v2` 保持只允许 walk；不会因为升级程序而自动启用新动作。

## 离线检查与打包

Python 3.11+，推理依赖见 requirements-validation.txt。在 policies 仓库执行：

```sh
python -m unittest discover -s tests -v
python tools/rehearse_skills.py --steps 1000
python tools/build_skills_trial.py --output dist/zelux-policies-hd1910-skills-v1-trial.tar.gz
```

可通过 `--skills sitstand` 只选坐立。生成仅含所选权重、walk 和所需 sidecar 的包；不修改来源 deployment_verified 标志。
包内 bundle.json 记录每个文件的 SHA256、API 下限和 motion_validated=false；包旁保存整体 SHA256。
候选文件与包均独占创建，不静默覆盖已有交付物。

robotd 仓库另有使用生产调度器的离线验证：

```sh
cargo run -p duck-control --example check-export -- /path/to/models/sitstand/policy.onnx
cargo run -p duck-control --example rehearse-skills -- /path/to/zelux-policies
```

第二项需要 ONNX Runtime，包含行走、坐下、起身、拾取、翻滚、左踢及返回行走的 800 帧合成序列。二者均不访问硬件。

## 部署交接

需要配套新的 robotd/robotctl（API 44）、Agent、Studio，以及 skills 模型包，不能只换 ONNX。
部署前停止策略，确认无维护会话并备份现有程序、配置和模型路径。将模型包解压到独立版本目录，先核对包及 bundle 文件校验。
不要把新的模型覆盖到 walk 槽，也不要把当前 walk-only 安装目录直接当作完整技能包。

在设备上生成候选配置，例如：

```sh
python3 /path/to/skills/tools/configure_skills.py \
  --config /etc/robot/robotd.toml \
  --bundle /path/to/skills \
  --skills sitstand \
  --output /path/to/robotd-skills-candidate.toml
```

工具保留整个 bus 表（串口、协议、IMU 型号和标定、逐舵机软件方向、左右腿镜像）及其他非策略配置。
已有自定义 `[[policy.skill]]` 时拒绝自动覆盖，需人工审查。候选不写入实时配置，不重启服务、不启用策略。
由部署者使用候选配置做程序加载预检，确认所选模型均成功加载后，再按既有备份/切换流程安装。不要直接运行 robotd 与现有服务争抢串口。

## 网页操作与验收边界

普通脚 HD1910 的「站起来」发起姿态评估，站稳后另按「开始走」才接受驾驶输入。普通脚零速 walk 的起身能力见[四向倒地闭环复验](HD1910-GROUND-RECOVERY.md)。

动作按键映射：

- 十字下：坐下/站起切换，真实姿态由 robotd 调度，不由网页猜测。
- X/□：前滚翻，点按一轮；长按且页面心跳有效时可连续，松开不再续发。
- A/×：地面拾取。
- L1：左踢；R1 默认右踢，但缺权重时明确拒绝，不冒充执行成功。
- 停止行走：关闭策略，不等同于恢复站姿或卸力；顶栏卸力仍是急停。

先只部署/验证坐立，确认本机方向、中位和左右腿映射正确，再分别验收其他动作。翻滚不能照搬静态站立的托举方式；应准备足够净空和适合动作的保护环境。
出现反馈丢失、IMU 未就绪、异常扭转、持续大电流或电源问题时终止动作排查；不因对齐参考逻辑而绕过这些状态。
离线有限数值和调度验证不能证明实机平衡、动作完成或电源余量。
