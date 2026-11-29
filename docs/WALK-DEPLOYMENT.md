# HD1910 walk：适配、部署与首次试运动

日期：2026-11-24。状态：台架试运行候选，不是已完成运动验证的正式策略发布。

## 本次适配

仅接入 models/walk/policy.onnx。机器人使用飞特 STS 协议，模型指纹固定为 1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f。

- 61 维观测：gyro rad/s、机体重力、14 关节相对 home 的位置、速度、原始上一动作、13 维命令。嘴巴不参与策略。
- 14 维关节顺序和 home 与当前 robotd 一致；动作是 home + raw_action，action_scale=1。
- ONNX 内有归一化，运行端不重复处理。
- ONNX 内嵌的导出契约、manifest 和 deployment-contract 三者一致，要求 head/legs_lowpass=1。试运行显式选择这组三方一致的配置；归档 deployment-execution.json 中 0.5/0.7 不应用、不删除。
- 硬件要求 P=5。配置使用 gain=200、p_scale=0.025，映射为 5；关闭电压动作倍率补偿。不是继续使用默认 P=32，也不是擅自烧写 EEPROM。
- 飞特控制流写目标位置、时间=0、速度=0，清除 Studio 维护遗留的限速；不写加速度寄存器 41。
- 只加载 walk；sitstand、ground_pick、踢球、翻滚、训练老师全部禁用。首次不提供坐下/起身策略或其他动作。
- 明确 profile=hd1910-walk-v1；参数不匹配、模式切到 roller 或模型 SHA 不符都会阻止策略加载，不退回其他模型继续运动。
- 为首次试运行限制命令：vx ±0.05 m/s、vy ±0.03 m/s、yaw ±0.15 rad/s；头部 ±[0.05,0.05,0.07,0.015] rad；body z ±0.005 m、roll/pitch ±0.05 rad。头部依据训练契约的窄范围，不采用历史 runtime sidecar 的宽范围。
- 保留本机串口、舵机软件方向、IMU 型号及安装标定。用户已反馈 IMU 旋转问题不再复现，本次不再以旧问题阻塞适配。

## 产物与边界

需要两个试运行包及各自 .sha256：

1. zelux-robotd-hd1910-walk-api41-arm64.tar.gz：ARM64 robotd、robotctl、离线 policy-preflight 和 ONNX Runtime。
2. zelux-policies-hd1910-walk-trial-0.1.0.tar.gz：walk 权重、原始配套文件、显式试运行 profile、配置生成工具和推理报告。

这不是完整系统镜像，不包含 Studio/Agent 的新版本，不代替现有完整安装。先在已有正常部署的设备上按下文安装；不要只拉模型或在旧 robotd 上写新 profile。原 robotd 的某些版本会忽略未知配置，所以必须先确认新二进制与离线预检成功。

未创建远程公开权重仓库、未执行远程部署、未发送运动命令。模型许可仍需遵守 NOTICE。

## 1. 复制并检查包

将两个包和 .sha256 上传到机器人同一目录。下列命令在机器人上执行。先把机器人放在可靠支撑上，退出 Studio 舵机维护，关闭虚拟手柄与实体手柄输入。

~~~sh
sha256sum -c zelux-robotd-hd1910-walk-api41-arm64.tar.gz.sha256
sha256sum -c zelux-policies-hd1910-walk-trial-0.1.0.tar.gz.sha256
~~~

任一校验失败即停止，不继续安装。

## 2. 安装到新目录，不覆盖旧版本

以下目录首次使用，已经存在时停止并检查，不重复解压覆盖旧试验。新运行目录先复制当前完整发行版，再覆盖本次三项程序及运行库，保留其他既有守护程序。

~~~sh
set -e
RUNTIME=/opt/robot/daemon/releases/0.15.0+hd1910.walk.20261124
POLICY=/opt/robot/policies/releases/hd1910-walk-trial-0.1.0
test -L /opt/robot/daemon/current
sudo mkdir -p /opt/robot/policies/releases
sudo mkdir "$RUNTIME"
sudo cp -a /opt/robot/daemon/current/. "$RUNTIME/"
test ! -L "$RUNTIME/bin"
test ! -L "$RUNTIME/lib"
sudo tar --unlink-first -xzf zelux-robotd-hd1910-walk-api41-arm64.tar.gz -C "$RUNTIME"
sudo mkdir "$POLICY"
sudo tar -xzf zelux-policies-hd1910-walk-trial-0.1.0.tar.gz -C "$POLICY"
~~~

此时未切换 current，也未修改 /etc/robot/robotd.toml。

## 3. 生成候选配置并离线验证

~~~sh
sudo python3 "$POLICY/tools/configure_walk.py" \
  --config /etc/robot/robotd.toml --bundle "$POLICY" \
  --output /tmp/robotd-hd1910-walk.toml
sudo env ORT_DYLIB_PATH="$RUNTIME/lib/libonnxruntime.so" \
  LD_LIBRARY_PATH="$RUNTIME/lib" \
  "$RUNTIME/bin/policy-preflight" /tmp/robotd-hd1910-walk.toml
~~~

配置工具不会覆盖实时配置，也不会重启服务。输出文件若已存在会拒绝覆盖，先检查原候选文件或使用新文件名。

离线预检不打开串口、不连接 robotd、不发舵机指令。应输出 profile=hd1910-walk-v1、api_version=41 和 steps=1000。错误、非有限输出或模型加载失败均不应继续切换。1000 次合成推理不是闭环仿真或实机安全证明。

配置中存在自定义 [[policy.skill]] 时会拒绝生成；需先审查这些动作，不会偷偷保留或删除它们。

## 4. 备份后手动切换

备份目录若已存在则停止，换一个明确的新备份目录名再执行。支撑好机器人，切换前不要留着手柄持续输入。

~~~sh
BACKUP=/var/lib/robot/hd1910-walk-backup-20261124
sudo mkdir -p /var/lib/robot
sudo mkdir "$BACKUP"
sudo cp -a /etc/robot/robotd.toml "$BACKUP/robotd.toml"
readlink -f /opt/robot/daemon/current | sudo tee "$BACKUP/runtime.path"
sudo systemctl stop robotd
sudo install -m 0644 /tmp/robotd-hd1910-walk.toml /etc/robot/robotd.toml
sudo ln -s "$RUNTIME" /opt/robot/daemon/.current-hd1910-trial
sudo mv -Tf /opt/robot/daemon/.current-hd1910-trial /opt/robot/daemon/current
sudo systemctl start robotd
sudo /opt/robot/daemon/current/bin/robotctl health
sudo journalctl -u robotd -n 80 --no-pager
~~~

若 current 不是符号链接、临时链接已存在、服务失败或健康检查未通过，停止操作并回退；不要反复覆盖。

不需要切换 /opt/robot/policies/current：本次策略配置明确指向新目录，避免影响其他策略来源。现有服务需已具有 ONNX Runtime 的环境配置；此前通过 zelux-device-image 安装的 20-zelux-runtime.conf 已提供。缺失时先补齐服务环境，不要忽略库加载错误。

## 5. 首次运动试验

1. 重启后仅检查状态，不按开始、不发送速度；确认 IMU、新模型加载、总线以及 50 Hz 控制环正常，没有 policy unavailable。
2. 先确认本机每个舵机正方向、中位及机构与模型一致；不导入原作者机器的标定。
3. 用可靠支撑保护机器人，人员可随时断电；不要手指握在连杆、齿轮及夹点附近。
4. 手柄归零，先只执行初始化，再启用策略，观察短时间零速度保持。悬空观察可用于检查关节方向，但不能据此判断行走平衡是否正常。
5. 没有反向、突跳、快速抖动或异常发热后，再在受保护地面短时给很小的前向指令，先不要横移、转弯或操作头部。
6. 任何异常立即停试。停用策略和切断力矩是不同动作；已经支撑好机器人时可以执行下列切断力矩命令，机器人会失去支撑力。严重异常直接断电。

~~~sh
sudo /opt/robot/daemon/current/bin/robotctl robot relax --yes
~~~

本次不要求通过“开始调舵机”来运行策略；该按钮是维护入口。没有 sitstand 模型时也不要测试坐立切换。

## 6. 回退

先支撑好机器人并停止手柄输入。恢复配置和运行目录，不删除试运行目录，便于保留证据。

~~~sh
BACKUP=/var/lib/robot/hd1910-walk-backup-20261124
sudo systemctl stop robotd
sudo cp -a "$BACKUP/robotd.toml" /etc/robot/robotd.toml
OLD_RUNTIME=$(sudo cat "$BACKUP/runtime.path")
test -d "$OLD_RUNTIME" || exit 1
sudo ln -s "$OLD_RUNTIME" /opt/robot/daemon/.current-hd1910-rollback
sudo mv -Tf /opt/robot/daemon/.current-hd1910-rollback /opt/robot/daemon/current
sudo systemctl start robotd
~~~

若旧系统本来缺少策略文件，回退后仍可能恢复为原来的 policy unavailable；回退保证恢复原配置与程序，不保证原版本原本就具备运动能力。

## 构建方式

Python 3.11+，先安装 requirements-validation.txt，再执行：

~~~sh
python -m unittest discover -s tests -v
python tools/rehearse_walk.py
python tools/build_walk_trial.py
~~~

robotd/robotctl 用 Linux 编译机交叉构建 ARM64；另构建 duck-control 的 policy-preflight 示例。最终二进制、运行库和源码摘要见试运行包 runtime-manifest.json 与仓库适配验证记录。文件完整性校验、桌面推理延迟均不等于设备已达到实时要求。
