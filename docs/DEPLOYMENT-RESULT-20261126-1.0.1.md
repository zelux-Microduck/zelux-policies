# 最新代码完整部署报告（2026-11-26）

目标设备：microduck@192.168.2.117，Radxa Zero3，aarch64。部署已完成，当前软件镜像版本1.0.1，robotd运行时版本0.15.0+hd1910.walk.v2.20261126.r6（API42）。

## 构建、测试与包校验

- robotd源码基线：e17afec9a36adac3812d8008e3fbb46b46f4448e，包含等待归位反馈期间持续保持home目标、超时后进入Limp并请求卸力的修复。
- Linux ARM64交叉构建robotd、robotctl、policy-preflight成功。robotd相关Rust测试493通过、9忽略、0失败。
- Studio新增pad输入安全回归与策略状态只读诊断回归均通过。
- Agent专项IMU管理回归21项通过。Agent全量unittest执行238项时，因Linux主机缺少pytest，在test_servo_center_semantics导入处报错；29项按条件跳过。完整Agent suite未宣称通过。
- 机器人运行包SHA256：b75e105117103e79cdc5273314ae22b0467ce0e25c3bc5d575bc781766cf5efc。
- robotd组件清单SHA256：1e13d7de0002dda012f84e3c33fa30bbf02254926745f31c8079e848cd3fa868；安装后组件校验通过。
- 完整离线安装包zelux-duck-1.0.1-arm64.tar.gz SHA256：f84cbf670affcb0c05a7a8e465be507d6733282c5b6e8fb1eef896fb45a889b6；上传校验通过。组件锁为image1.0.1、robotd r6、policies:none。
- r6新程序、匹配ONNX Runtime、设备当前配置的1000步离线预检通过：

~~~json
{"api_version":42,"latency_ms":{"max":0.673498,"p50":0.390565,"p99":0.604369},"max_abs_action_rad":0.18443751335144043,"model_sha256":"1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f","profile":"hd1910-walk-v2","schema":"zelux.policy-preflight/v1","scope":"offline synthetic inference; no motor I/O; not motion approval","steps":1000}
~~~

## 安装切换与备份

- 安装前状态：robotd健康、IMU ready、总线错误0，restart.safe=true，policy_enabled=false、armed=false。
- 标准离线安装器完成升级，备份目录：/var/lib/zelux/backup/20261126-121133；包含34个文件及旧current指向。/etc/robot/robotd.toml和/etc/zelux/zelux.toml均与备份逐字节一致。
- 原Studio/Agent目录/opt/zelux/releases/1.0.0及robotd r5保留。新Studio/Agent完整软件目录/opt/zelux/releases/1.0.1；新robotd目录/opt/robot/daemon/releases/0.15.0+hd1910.walk.v2.20261126.r6。
- 当前指向：/opt/zelux/current -> releases/1.0.1；/opt/robot/daemon/current -> releases/0.15.0+hd1910.walk.v2.20261126.r6。
- 与离线包逐文件比较，已安装的151个软件文件摘要完全匹配。
- 保留既有模型与设备配置：policy SHA256仍为1cbf8730eadd75a5704332c9f3c10f60bfa9412135b907831c9dbd731ce1795f；walk v2、feetech-sts、原串口、舵机方向/中位/限位及qingmu-a1 IMU标定均未改变。

安装器结束时robotd仍为inactive（安装器要求安装前由维护流程停止robotd，且不会替部署者自动启动它）。我检查服务日志后显式启动robotd；当前已正常运行。安装初期健康探测有一次HTTP尚未就绪提示，随后Studio API恢复200。无安装失败，不需要回退。

## 最终只读状态

- robotd、zeluxd、zelux-fand、zelux-pwm-setupd均active且enabled。
- robotctl health：healthy，控制环49.97/50Hz，5234 ticks、0 missed，bus ok，IMU ready，电池约7.74V（71%）。
- imu-status：IMU qingmu-a1 ready、总线连续错误0、启动失败0；策略profile=hd1910-walk-v2，policy_enabled=false、driver.armed=false、restore_pending=false、fault=null、state=limp。
- 实际PID5120的robotd二进制及映射的ONNX Runtime均来自r6目录。启动日志确认feetech-sts、qingmu-a1、policy_loaded=true、driving=false；sitstand模型为None。日志中的“seated boot detected — will stand up via the sitstand policy”只是检测提示，本次没有调用初始化/起身，也没有启用执行。
- 首页、pad.js、imu-management.js、策略诊断脚本均HTTP200；PWM overlay SHA256清单校验通过。
- robotctl仍提示updaterd/configd socket不可用，Agent启动日志也提示内置I²C探测不到IMU/ToF；robotd经实际总线驱动报告IMU ready。本轮未扩展修复这些既有提示。
- 部署后health、imu状态与服务日志已存入上述备份目录的post-health.txt、post-status.json、post-robotd-journal.txt及post-zeluxd-journal.txt。

本轮未执行初始化、卸力、策略启用、手柄输入或运动测试；未观察物理动作，也未回退。运行状态limp不等于物理舵机已卸力。新版本的真实归位超时路径仍需另行测试。
