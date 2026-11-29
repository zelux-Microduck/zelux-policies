# Walk v2 最新源码部署结果（2026-11-26）

## 结果与范围

目标 microduck@192.168.2.117，Radxa Zero3，aarch64。最新本机源码已在 Linux 测试机192.168.2.110构建，部署为独立候选版本 0.15.0+hd1910.walk.v2.20261126.r4（API42）。r4为本轮部署产物标签，不代表已完成运动验收的正式发布；打包时仅对生成器内的产物版本元数据赋予新值，未修改仓库源码或根组件锁。

本轮仅更新有新增改动的robotd运行时；现有Studio、Agent、驱动及模型保持原部署。未执行初始化、卸力、策略启用、维护会话、手柄控制或运动测试；未提交/推送源码，未回退。

## 构建与校验

Linux回归：492项通过、9项按原条件忽略、0失败。ARM64 robotd、robotctl、policy-preflight交叉编译通过。首次构建未找到zig，补入现有安装路径后完成，未在机器人安装编译环境。

- 本地运行包：C:/tmp/zelux/zelux-robotd-walk-v2-r4-20261126.tar.gz。
- 远端运行包：/home/microduck/zelux-robotd-walk-v2-r4-20261126.tar.gz。
- SHA256：1a3b86803c2ec54d7467d86cc1d4c8bea3e6505e7f3f25536caea36db1c0a75a；编译机、本地及机器人一致。
- 组件清单SHA256：4f4d16612c33ba0e4fdb3037208268c45334225580bbe60236748cc97293332a。组件文件逐项校验通过。
- 来源Git基线：7e0c6fcc979ed072e2028ceb3ed6c5a29e9c0887；包含本机未提交修改，未声称是干净提交构建。产物记录的200个Rust/Cargo输入摘要与当前本机源码全部一致。

## 离线预检完整结果

使用新程序、包内匹配ONNX Runtime以及现有/etc/robot/robotd.toml。无舵机I/O。

~~~json
{"api_version":42,"latency_ms":{"max":0.8347829999999999,"p50":0.45589300000000005,"p99":0.734445},"max_abs_action_rad":0.18443751335144043,"model_sha256":"1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f","profile":"hd1910-walk-v2","schema":"zelux.policy-preflight/v1","scope":"offline synthetic inference; no motor I/O; not motion approval","steps":1000}
~~~

## 备份、切换与配置

- 原版本：/opt/robot/daemon/releases/0.15.0+hd1910.walk.v2.20261125.r3，保留。
- 备份：/var/lib/zelux/backup/deploy-walk-v2-r4-20261126；包含robot-config、robotd.service、robotd.service.d及runtime.path。
- 新版本：/opt/robot/daemon/releases/0.15.0+hd1910.walk.v2.20261126.r4。
- /opt/robot/daemon/current已原子切换到新版本，PID247248的exe和实际加载libonnxruntime.so均来自r4目录。
- 切换前restart.safe=true且policy_enabled=false；仅重启robotd。
- 实时robotd.toml与备份逐字节一致，配置差异为零。串口、feetech-sts、舵机方向/中位/限位、qingmu-a1及IMU标定均保留。
- 模型路径仍为/opt/robot/policies/candidates/0.1.0-hd1910-walk-v2-314e56ee7446/models/walk/policy.onnx。
- 模型SHA256仍为1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f；未替换/下载模型。
- profile=hd1910-walk-v2，head/legs lowpass=0.5/0.7，action_scale=1，只加载walk。

## 重启后只读检查

robotctl health：healthy，50.0/50.0Hz，762 ticks、0 missed，bus ok，IMU ready，电压约7.91V。紧接的状态快照：50.0431Hz、763 ticks、0 missed、连续总线错误0、启动失败0；电压平滑7.90594V、原始7.87333V、样本年龄59ms。

execution：policy_enabled=false、armed=false、restore_pending=false、fault=null、state=limp。limp不能证明实际舵机已卸力，本轮未做力矩实测。

robotd、zeluxd、zelux-fand、zelux-pwm-setupd均active且enabled；Agent健康接口HTTP200，返回ok=true、version=1.7.0、mode=radxa。

关键启动日志（设备本地11月26日00:38:01，日志内UTC为11月25日16:38:01）：

~~~text
starting service="robotd" build=0.15.0 ... exe=/opt/robot/daemon/releases/0.15.0+hd1910.walk.v2.20261126.r4/bin/robotd pid=247248
motor registers already correct protocol="feetech-sts"
IMU-DXL uses sole motor-bus controller ... model="qingmu-a1"
seated boot detected — will stand up via the sitstand policy deviation="0.46"
policy loaded mode="walk" ... stand=None sitstand=None ground_pick=None kicks=false roulade=None limp_fall=false
control loop running joints=15 hz=50.0 policy_loaded=true driving=false
~~~

坐姿检测提示不代表已执行起身：sitstand=None，driving=false，执行状态未启用。本轮未发送运动指令，也未从现场观察确认物理运动情况。

基础构建字符串仍显示0.15.0 (rev unknown)，已通过exe路径、组件清单与文件摘要确认实际版本。既有updaterd/configd socket不可用及voice bank缺失提示保留，未扩展修复。

完整远端留档在备份目录：pre-status.json、post-health.txt、post-status.json、post-journal.txt。

## 后续与回退

卸力保持/维护交接修复尚未在真机主动触发验收；初始化、策略启用和闭环稳定性也未在本轮测试。部署检查到此停止，后续运动测试需另行确认。

如需回退，在可靠支撑、停止输入后停止robotd，以备份runtime.path恢复current指向并恢复备份配置，再启动和健康检查；不删除r4证据目录。本次未触发回退。
