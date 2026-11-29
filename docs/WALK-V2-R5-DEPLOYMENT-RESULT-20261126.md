# Walk v2 r5 部署结果（2026-11-26）

目标：microduck@192.168.2.117，Radxa Zero3，aarch64。最新本机源码在192.168.2.110编译，版本为0.15.0+hd1910.walk.v2.20261126.r5，API42。r5是独立候选产物标签，不是运动验收版本；仅生成产物时更新版本元数据，未修改仓库打包脚本或组件锁。

## 构建与校验

493项测试通过，9项忽略，0失败；ARM64 robotd、robotctl、policy-preflight构建通过。200个Rust/Cargo来源摘要与本机源码一致。Git基线6dd947294ddc6fe52b7aa17187dea71158b115a8，包含未提交的归位确认逻辑修复。未提交或推送源码。

运行包：C:/tmp/zelux/zelux-robotd-walk-v2-r5-20261126.tar.gz；远端/home/microduck/同名包。SHA256：3c8162abc149ab77402a30ea9c2a555759d1a0b01d8feeee580568e00d51c924，上传后通过；组件文件逐项校验通过。

离线预检使用新程序、匹配ONNX Runtime及实际实时配置，无舵机I/O，完整结果：

~~~json
{"api_version":42,"latency_ms":{"max":0.962527,"p50":0.477472,"p99":0.7379370000000001},"max_abs_action_rad":0.18443751335144043,"model_sha256":"1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f","profile":"hd1910-walk-v2","schema":"zelux.policy-preflight/v1","scope":"offline synthetic inference; no motor I/O; not motion approval","steps":1000}
~~~

## 备份与切换

原版本/opt/robot/daemon/releases/0.15.0+hd1910.walk.v2.20261126.r4保留。备份/var/lib/zelux/backup/deploy-walk-v2-r5-20261126，包含robot-config、robotd.service、robotd.service.d及runtime.path。

切换前restart.safe=true、policy_enabled=false。仅重启robotd，current原子切换至/opt/robot/daemon/releases/0.15.0+hd1910.walk.v2.20261126.r5。PID264494的exe及加载libonnxruntime.so均来自r5目录。

/etc/robot/robotd.toml与备份逐字节一致，配置差异为零。保留串口、feetech-sts、舵机方向/中位/限位、qingmu-a1及本机IMU标定。Studio、Agent等无新增改动组件未替换。

模型仍为/opt/robot/policies/candidates/0.1.0-hd1910-walk-v2-314e56ee7446/models/walk/policy.onnx，SHA256复核1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f；未下载或替换模型。profile=hd1910-walk-v2，滤波0.5/0.7，action_scale=1，只加载walk。

## 重启后健康及日志

robotctl health：healthy，50.0/50.0Hz，810 ticks，0 missed，bus ok，IMU ready，电压7.69V（68%）。后续快照49.9842Hz、811 ticks、0 missed，总线连续错误0、启动失败0；平滑电压7.68738V、原始7.68V、样本年龄79ms。

policy_enabled=false、driver.armed=false、restore_pending=false、fault=null、state=limp。limp不是物理已卸力证明。

robotd、zeluxd、zelux-fand、zelux-pwm-setupd均active及enabled；Agent健康接口HTTP200、ok=true。

设备本地01:19:17启动日志确认：motor registers already correct、protocol=feetech-sts；IMU为qingmu-a1；walk模型路径正确；stand/sitstand/ground_pick=None、kicks=false、roulade=None、limp_fall=false；policy_loaded=true driving=false。坐姿识别日志不是已执行起身的证明。基础构建字符串仍为0.15.0 (rev unknown)，实际版本以exe路径及摘要确认。

既有updaterd/configd socket不可用和voice bank缺失提示未扩展修复。完整只读结果在备份目录pre-status.json、post-health.txt、post-status.json、post-journal.txt。

## 边界与回退

未执行初始化、卸力、启用策略、手柄控制或运动测试；未做现场物理运动观察。归位确认修复尚未在真机主动触发验收。未回退，旧r4和备份保留；若需要回退，在可靠支撑、停止输入后停止robotd，按runtime.path恢复current和备份配置，再启动并检查健康。部署到此停止，等待另行确认受控测试。
