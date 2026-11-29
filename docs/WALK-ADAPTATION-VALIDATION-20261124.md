# HD1910 walk 适配验证记录

日期：2026-11-24。

## 已完成

- 独立模型仓库中的 walk 已适配当前 robotd；显式 profile 为 hd1910-walk-v1。
- 已核对 ONNX 图、内嵌元数据、关节顺序、home、观测块顺序、原始上一动作及归一化语义。
- ONNX 内嵌导出契约与 manifest/训练契约均要求滤波 1/1，试运行配置采用该值；历史 sidecar 的 0.5/0.7 不应用。
- P=5 映射、walk-only、配置校验、模型 SHA256 校验、首次试运行命令限制已实现。
- 飞特目标流明确清除 RAM 中的时间/速度限制，不写寄存器 41 或 EEPROM。
- 提供候选配置生成、离线 preflight、ARM64 程序包、模型包和完整回退步骤。

## 验证结果

- Windows：duck-control 库 116 项、robotd-params 113 项、HD1910 契约 2 项通过。
- 编译机 Linux：robotd、robotctl、duck-control、robotd-params 的库/二进制/集成测试共 588 项通过，14 项按原测试条件忽略；未把忽略项计入通过。
- Python：17 项通过，包括归档篡改、缺失文件、越界路径、参数合并、不修改 IMU/舵机方向、协议拒绝及错误权重拒绝。
- ONNX checker 通过，图输入 obs float32[1,61]、输出 actions float32[1,14]。
- Python ONNX Runtime 1.23.2：1000 次合成推理通过，最大动作绝对值约 0.18444 rad、最大目标绝对值约 0.50235 rad。
- 编译机使用当前 Rust 推理链路执行 policy-preflight：1000 次通过，api_version=41，模型 SHA256 正确。编译机 x86_64 的 p50 约 0.022 ms、p99 约 0.033 ms；不代表 Radxa 实际性能。
- robotd、robotctl、policy-preflight 已交叉编译为 ARM64 Linux。包内程序及运行库已检查 ELF 架构。
- 下载后的运行包全部文件 SHA256 校验通过；包内记录的 198 个 Rust/Cargo 源码输入与本地源码逐项一致。
- 原始 40 个模型/元数据文件仍保持不变。

## 本地产物

程序包：zelux-robotd/dist/hd1910-walk-20261124/zelux-robotd-hd1910-walk-api41-arm64.tar.gz

SHA256：7964bb09f5b0d5692a9e38bc4405706446aeaface075b20bf5eaf11ac8bebf41

模型包：zelux-policies/dist/zelux-policies-hd1910-walk-trial-0.1.0.tar.gz

SHA256：9a81888811e489f6f1504541286fad6e2ebbc012abb3a33cf7eb7eef405c323a

ONNX Runtime ARM64 wheel：1.23.2，已与 PyPI 元数据的 SHA256 比对。摘要为 76ff670550dc23e58ea9bc53b5149b99a44e63b34b524f7b8547469aaa0dcb8c。运行包保留原始 LICENSE 与 ThirdPartyNotices。

这些是未签名的台架试运行产物，不是完整设备镜像或已完成运动验收的正式发布。

## 未完成/不作保证

- 未在机器人上安装、执行 ARM 预检或发运动命令。
- 未验证真实硬件上的 50 Hz 推理/总线时延、闭环稳定性和步态。
- 其他 10 项模型未做当前运行时适配；5 项仍缺权重。
- 未实现 Studio 策略选择界面、设备镜像锁定策略包或正式签名发布。
- 未创建远程模型仓库，未提交/推送本轮源码。

## 部署入口

按 [WALK-DEPLOYMENT.md](WALK-DEPLOYMENT.md) 执行。必须先用新程序对本机候选配置离线预检，再备份切换；不更改本机 IMU 标定、中位及软件方向。切换后先零命令短时保持，再受保护地尝试小幅运动。
