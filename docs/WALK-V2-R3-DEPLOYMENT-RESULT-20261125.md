# Walk v2 r3 部署结果

日期：2026-11-25。目标：microduck@192.168.2.117，Radxa Zero3，aarch64。
用户已确认可靠支撑。本轮仅部署、必要服务重启及只读检查，未执行初始化、卸力、策略启用或运动测试；未回退，未提交或推送源码。

## 校验与预检

- 原始r3运行包SHA256：15c778ccec5166406ebecd4760c2bcc6e3a49792cfaa55b5f196b0d00b19200d。
- 组件清单SHA256：173b5d76943b607d2f4fb57528609ea9cf042812f580ca27b89056c60ed833a1。
- 远端整包：/home/microduck/zelux-deploy-r3-20261125-174820.tar.gz。
- 上传后SHA256通过：0c837b6ff3acf28f3f997e18cd121519519fb46818e8942dbcc842f3359d01dc。
- 安装后的运行时组件锁验证通过，150个软件文件与上传包SHA256一致，两项PWM overlay清单校验通过。
- 沿用既有v2模型，未上传新模型包或下载其他权重。

新包程序、匹配运行库和现有实时配置的离线预检完整结果（无舵机I/O）：

```json
{"api_version":42,"latency_ms":{"max":1.11683,"p50":0.543394,"p99":0.907115},"max_abs_action_rad":0.18443751335144043,"model_sha256":"1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f","profile":"hd1910-walk-v2","schema":"zelux.policy-preflight/v1","scope":"offline synthetic inference; no motor I/O; not motion approval","steps":1000}
```

## 备份及生效版本

- 原运行目录：/opt/robot/daemon/releases/0.15.0+hd1910.walk.v2.20261125.r2，已保留。
- 备份目录：/var/lib/zelux/backup/deploy-walk-v2-r3-20261125-174820。
- 已备份robot-config、zelux-config、software、robotd.service、robotd.service.d和runtime.path，安装日志install.log。
- 当前/opt/robot/daemon/current指向：/opt/robot/daemon/releases/0.15.0+hd1910.walk.v2.20261125.r3。
- 实际进程PID150997，exe和libonnxruntime.so均来自该r3目录；组件版本0.15.0+hd1910.walk.v2.20261125.r3、API42。
- robotctl health基础构建字符串仍为0.15.0 (rev unknown)，已用实际exe、组件锁和文件摘要确认r3，未仅凭该字符串判断。
- /etc/robot/robotd.toml和/etc/zelux/zelux.toml与备份逐字节一致，配置差异为零。本机串口、feetech-sts、舵机方向/中位/限位、qingmu-a1及IMU标定保留。
- profile=hd1910-walk-v2，head/legs lowpass=0.5/0.7，action_scale=1，只加载walk。
- 模型路径：/opt/robot/policies/candidates/0.1.0-hd1910-walk-v2-314e56ee7446/models/walk/policy.onnx。
- 模型SHA256复核：1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f。

## 重启后状态与日志

robotctl health：healthy；50.0/50.0Hz，1256 ticks、0 missed；bus ok，IMU ready；电池7.87V（79%）。状态快照：实际50.0428Hz、连续总线错误0、启动失败0；电压原始7.8467V、平滑7.8705V、样本年龄838ms。

执行状态：policy_enabled=false、driver.armed=false、restore_pending=false、fault=null、state=limp。limp不是实际已卸力的证明，本轮未测物理力矩。

robotd、zeluxd、zelux-fand、zelux-pwm-setupd均active且enabled。首页、/api/health及策略状态脚本均HTTP200。

关键启动日志（设备本地时间20:39:49）：

```text
starting service="robotd" build=0.15.0 ... exe=/opt/robot/daemon/releases/0.15.0+hd1910.walk.v2.20261125.r3/bin/robotd pid=150997
motor registers already correct protocol="feetech-sts"
IMU-DXL uses sole motor-bus controller driver="zelux.imu.imu-dxl" model="qingmu-a1" mount_profile="qingmu-a1.vertical.v1"
policy loaded mode="walk" ... stand=None sitstand=None ground_pick=None kicks=false roulade=None limp_fall=false
control loop running joints=15 hz=50.0 policy_loaded=true driving=false
```

完整只读结果位于备份目录：post-health.txt、post-imu-status.json、post-robotd-journal.txt。既有提示：updaterd/configd socket不可用；声音库缺失，本轮未扩展修复。

组件检查工具首次拒绝current符号链接，改用实际r3目录后验证通过，未更改部署状态。

## 验收边界

本轮未发送任何运动命令；未进行物理运动观察，不能保证关节实际已卸力。r3初始化关闭屏障、失败清理与故障提示尚未在本机触发验收，步态稳定性及此前抖动/掉电物理根因仍未验证。等待用户另行确认后再安排有支撑的初始化及受控运动测试；部署任务到此停止。
