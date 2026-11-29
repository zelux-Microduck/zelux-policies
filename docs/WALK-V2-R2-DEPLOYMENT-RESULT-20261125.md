# Walk v2 r2 部署结果

目标：microduck@192.168.2.117，ARM64。用户明确授权 v1→v2 配置迁移、服务重启和只读检查；不授权运动测试。

## 产物及配置

- robotd 归档 SHA256：c95800b053b59f0debb33bf470a490c9596fa126e8506638f92b5a4517c30569。清单 SHA256：3169144a23192a06a83cf827f9011280ac167884e0b2ad3962a414e75f2c83ce。
- v2 模型包 SHA256：314e56ee744632addfc1e53805ea080355c95764fa3a9f6ee44d2f9b910c5370。
- 重新装配的整包 SHA256：7cebddb75e22a157a3d997f3da8e121d29c36b5f907f37bb47382c2acf3eecec，设备端校验通过。运行目录全部清单文件摘要复核通过。
- v2 包内工具生成独立候选 /tmp/robotd-hd1910-walk-v2-r2-20261125.toml。整个 bus 树和其他无关字段与原配置一致，包括串口、飞特协议、软件方向、IMU及本机标定；未导入其他机器的中位/限位或标定。
- 差异仅为 profile hd1910-walk-v1→hd1910-walk-v2、模型路径切至下述候选目录、head_lowpass 1→0.5、legs_lowpass 1→0.7。仅 walk 加载，其他槽禁用。
- 实际模型：/opt/robot/policies/candidates/0.1.0-hd1910-walk-v2-314e56ee7446/models/walk/policy.onnx；SHA256：1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f。

## 离线预检完整结果

使用 API42 r2、配套 ONNX Runtime 和最终绝对模型路径；退出码0，无串口IO：

```json
{"api_version":42,"latency_ms":{"max":0.8522770000000001,"p50":0.428472,"p99":0.6941890000000001},"max_abs_action_rad":0.18443751335144043,"model_sha256":"1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f","profile":"hd1910-walk-v2","schema":"zelux.policy-preflight/v1","scope":"offline synthetic inference; no motor I/O; not motion approval","steps":1000}
```

前一轮对原v1配置的预检被拒绝后未切换，待用户授权迁移后才生成v2候选并重新预检。本轮全部阶段成功。

## 备份与实际生效版本

- 原运行目录：/opt/robot/daemon/releases/0.15.0+hd1910.walk.20261124，保留。
- 备份：/var/lib/zelux/backup/deploy-walk-v2-r2-20261125-155901，含 robot-config、zelux-config、software、robotd.service、robotd.service.d、runtime.path、candidate.toml、安装日志和最终健康/IMU/服务日志。
- current：/opt/robot/daemon/releases/0.15.0+hd1910.walk.v2.20261125.r2。实际进程exe匹配；RPC hello 确认 API42，清单版本匹配。
- Agent和Studio最新文件也已装配更新；127个软件文件与整包一致；网页、健康接口、新执行诊断脚本均HTTP200。PWM清单两项通过。配置和Agent配置与候选/备份逐字节比较通过。
- 没有回退；旧版和备份均保留。

## 最终只读状态

- robotctl health：healthy。约50.05Hz，2548 ticks、0 missed；总线连续错误0、启动失败0。
- IMU：qingmu-a1、qingmu-a1.vertical.v1、ready=true，无陈旧块；标定保持。
- 电压：平滑8.1499V，原始8.14V，原始采样年龄419ms。
- execution：profile=hd1910-walk-v2，policy_enabled=false，state=limp，driver.armed=false，restore_pending=false，fault=null。配置policy.enabled=true仅表示允许加载，不表示运行启用。
- robot.state：policy=held，请求/应用速度均[0,0,0]，deadman限制。fallen=true为实际姿态状态，未执行初始化/策略启动来改变它。状态名limp不应被当作全部舵机实际力矩关闭的证明；另一个safety字段limp=false。
- zeluxd、robotd、zelux-fand、zelux-pwm-setupd 均 active/enabled。updaterd/configd仍为原有不可用状态，本轮未变更。
- 启动日志：policy loaded walk=上述路径，stand=None、sitstand=None、ground_pick=None、kicks=false、roulade=None；control loop running policy_loaded=true driving=false。

本轮没有调用初始化、策略启用、速度/虚拟手柄或卸力命令；未进行任何运动测试。没有远端视觉证据，不能据此断言物理上绝无姿态变化。只完成部署及禁用态检查，不构成启用后闭环实时性或行走安全验收。操作至此停止，等待用户确认后续受控测试；未提交或推送源码。
