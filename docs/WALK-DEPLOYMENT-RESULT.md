# HD1910 walk 部署报告

日期：2026-11-24。部署检查通过，等待用户确认受控运动测试。

## 目标及包校验

- 设备：microduck@192.168.2.117，Radxa Zero 3，Armbian 26.8.1，aarch64 / ARM64。
- 程序包 zelux-robotd-hd1910-walk-api41-arm64.tar.gz：SHA256 7964bb09f5b0d5692a9e38bc4405706446aeaface075b20bf5eaf11ac8bebf41，设备 sha256sum -c OK。
- 模型包 zelux-policies-hd1910-walk-trial-0.1.0.tar.gz：SHA256 9a81888811e489f6f1504541286fad6e2ebbc012abb3a33cf7eb7eef405c323a，设备 sha256sum -c OK。
- 四个指定文件均上传；未换模型、未下载 velstand.onnx，未升级 Studio/Agent，无提交或推送。

## 离线预检完整结果

模型包配置工具从设备 /etc/robot/robotd.toml 生成 /tmp/robotd-hd1910-walk.toml。验证保留 /dev/ttyS2、feetech-sts、qingmu-a1 IMU 型号及安装标定、舵机软件方向。仅 walk 启用，其余策略槽禁用；policies/current 未切换。预检退出码 0，不连接 robotd、不打开串口、不发送运动指令。

```json
{"api_version":41,"latency_ms":{"max":0.758652,"p50":0.478642,"p99":0.7146089999999999},"max_abs_action_rad":0.18443751335144043,"model_sha256":"1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f","profile":"hd1910-walk-v1","schema":"zelux.policy-preflight/v1","scope":"offline synthetic inference; no motor I/O; not motion approval","steps":1000}
```

## 版本、备份与切换

- 原版本/目录：/opt/robot/daemon/releases/0.15.0+servo.v40.direction.20261124。
- 新版本：0.15.0+hd1910.walk.20261124，API41。
- 当前指向：/opt/robot/daemon/current -> /opt/robot/daemon/releases/0.15.0+hd1910.walk.20261124。
- 策略目录：/opt/robot/policies/releases/hd1910-walk-trial-0.1.0。
- 备份：/var/lib/robot/hd1910-walk-backup-20261124；robotd.toml 保存旧配置，runtime.path 保存旧运行指向。旧目录保留。
- 旧配置 SHA256：2d0be443922808464947730877bc8ccef6c5f7106bb33d64d902ecb55c8c009b。新配置：098f81d854b0c042231c258f354176cacb6e6ec8b3ae3cdff003885931730cd9。
- 用户确认可靠支撑、停止手柄输入并授权重启后，按文档备份、停止、安装候选配置、原子切换链接、启动 robotd。未回退。
- runtime-manifest.json 全部八项文件摘要核验通过。实际进程映射新目录 ONNX Runtime 1.23.2 ARM64 库，模型摘要与预检一致。

## robotctl health

```text
robot     healthy
  loop      50.1 of 50.0 Hz · 11598 ticks · 0 missed · last 5 ms ago
  bus       ok
  imu       ready
  battery   8.11 V (94%)
  motors    45 °C max (right_hip_pitch) · 38 °C mean
  cpu       59 °C

software
  updaterd  unavailable — cannot reach updaterd at /run/updaterd.sock: No such file or directory (os error 2)
  robotd    0.15.0 (rev unknown)
  configd   unavailable — cannot reach configd at /run/configd.sock: No such file or directory (os error 2)
```

IMU qingmu-a1 ready，连续总线错误 0；zeluxd、robotd、zelux-fand、zelux-pwm-setupd 均 active。updaterd/configd 不可用是部署前已有状态；本次未改这些服务。

## 相关启动日志

以下为日志关键字段摘录，完整设备记录见备份目录 robotd-journal-after-start.txt、robotd-journal-final.txt。

```text
2026-11-24T22:55:29+08:00 Started robotd.service
2026-11-24T22:55:30+08:00 exe=/opt/robot/daemon/releases/0.15.0+hd1910.walk.20261124/bin/robotd
2026-11-24T22:55:30+08:00 motor registers already correct protocol="feetech-sts"
2026-11-24T22:55:30+08:00 IMU-DXL ... model="qingmu-a1" mount_profile="qingmu-a1.vertical.v1"
2026-11-24T22:55:30+08:00 seated boot detected — will stand up via the sitstand policy deviation="0.62"
2026-11-24T22:55:30+08:00 policy loaded mode="walk" walk=/opt/robot/policies/releases/hd1910-walk-trial-0.1.0/models/walk/policy.onnx stand=None sitstand=None ground_pick=None kicks=false roulade=None limp_fall=false
2026-11-24T22:55:30+08:00 control loop running joints=15 hz=50.0 driving=true
```

已核对代码：启动行 driving=true 对应 controller.is_some()，表示控制器存在，并非收到启用或速度指令；实际策略输出受 snapshot.enabled 等独立条件控制，初始 enabled=false。seated boot 文案不是执行起身的证据，本次 sitstand=None。

## 运动、回退及待测项

没有调用初始化、启用策略、速度、卸力或维护控制命令，没有执行受控运动测试。无法仅凭远端软件记录确认物理上绝无姿态变化，现场运动情况仍需用户观察确认。未回退；当前新版本 healthy。

离线推理和禁用态约50Hz控制环不等于启用推理后的闭环实时性或行走安全验收。试运行包未签名，motion_validated=false；关节方向、中位与模型匹配、受保护的初始化/零速保持、小幅前行、闭环稳定性和长期性能仍待用户确认后测试。不得测试不存在的坐立或其他策略。部署检查到此停止。

备份目录另有 health/status、IMU状态、服务状态、模型/配置摘要及运行包逐文件校验记录。


## 2026-11-28 后续配套部署

已从 r9 / API 42 更新为 r10 / API 43，并同步配套 Agent/Studio，walk v2 模型与本机标定不变。robotd、Agent 启动正常；策略保持关闭，未执行运动测试，未回退。完整当前记录见工作区 `others/ROBOTD-R10-DEPLOYMENT-20261128.md`，前文为 2026-11-24 历史部署记录，不代表当前 API 或目录。
