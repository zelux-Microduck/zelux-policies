# 解耦模型接入：2026-11-25 实现与验证记录

## 阶段总结

1. 来源与模型契约：保留原始模型和训练声明；新增 v2 执行 profile，绑定相同 walk SHA256，采用来源运行覆盖 1/.5/.7。旧 v1 不静默升级。本轮补齐 NOTICE，移除忽略 docs 的规则，避免设计和验收文档遗漏提交。
2. 硬件适配：增加独立 HD1910 原生 RAM 适配模块，由现有总线控制者调用。速度刻度 50、一帧延迟、全关节快照、写后读回、正常卸力恢复及失败保留已实现；不复制上游进程结构，不创建第二个串口拥有者。
3. 安全状态机：启动/初始化/策略启用分离；确认实际 home；异常观测/目标/通信停策略；低压保护区分真实新样本与缓存。默认 native 路径不套用试运行专用行为。
4. 产品状态传递：robotd API 42 增加可选 health.execution；Agent 真实转发且断线清旧；Studio 增加只读执行诊断。未新增通用策略管理页面。
5. 构建：在用户指定的 192.168.2.110 构建机完成 Linux 测试和 ARM64 交叉构建。未连接或操作机器人，未启用策略。

## 实际验证结果

- Linux：cargo test --locked，包 duck-control / robotd-params / duck-ipc-proto / robotd / robotctl，652 通过、14 跳过、0 失败。跳过项不计通过。包含新实际控制循环测试：重启清除启用意图、init 到 home 后仍保持策略关闭。
- policies：18 项单元测试通过；归档校验通过，6 个权重存在、5 个明确缺失；并非全模型可部署。
- Agent：21 项 IMU 管理回归通过，含执行诊断正常转发与陈旧清除。
- Studio：test-policy-execution.mjs 与 test-imu-management-dom.mjs 通过。无真实浏览器或机器人操作验收。
- Rust 格式化及差异空白检查通过。已有 duck-ipc-proto libc 未使用依赖警告未在本任务处理。
- Rust policy-preflight：实际 walk 模型 1000 次合成输入推理通过，API 42；p50 0.018964ms、p99 0.029184ms、最大 0.035161ms，最大绝对输出 0.1844375rad。这是编译机结果，不是 Radxa ARM 延迟。
- Python 模型打包前真实 ONNX 演练通过，并检查训练默认与运行 sidecar 区别、执行目标滤波；不是硬件闭环。
- ARM64 robotd、robotctl、policy-preflight 交叉构建通过，打包检查 ARM64 ELF、固定 ONNX Runtime 1.23.2 wheel 摘要、许可证和文件摘要。
- 下载后再次校验两份归档及所有清单内容；runtime source-provenance 中 Rust/Cargo 输入与本地文件逐项一致。

## 候选产物（不覆盖旧包）

位于 zelux-policies/dist/hd1910-walk-v2-20261125/：

- zelux-robotd-hd1910-walk-v2-arm64-20261125.tar.gz
  - SHA256 afd224cccdfcd2b4fd8e662a1c6bf94485e08ed282bb17a4e10e1719930e729b
- zelux-policies-hd1910-walk-v2-trial-0.1.0.tar.gz
  - SHA256 7b86bd38d7c2659f92b73b60684d1e05349b638eb0a404f0c07a1f058e097548
- 对应 sha256 文件以及 tests-final.log、preflight.log、build-arm.log、build-bins.log。

runtime 基础 Git revision 为 7e0c6fcc979ed072e2028ceb3ed6c5a29e9c0887，包含未提交修改，具体输入以包内 source-provenance 为准。不是已签名正式发布，不包含 Agent/Studio 的安装更新；也尚未接入 device-image 锁定清单。manifest 保持 motion_validated=false。

## 尚不能声明完成的事项

- 当前实物固件模式/速度刻度/P/D/力矩限制与来源代码一致性，需要实机只读诊断和受控确认。
- 尚无上游完整执行器与本执行器的长时间相同输入逐帧 golden 对照，现有观测/顺序/home/摘要测试不等同完整闭环等价证明。
- RAM 快照不是崩溃持久化恢复；强杀/掉电后的恢复流程仍需实机验证。
- 未解决或证明排除供电跌落、噪声、总线校验异常等物理风险；不能以离线通过判断抖动/关机根因已消失。
- 尚未做设备部署、真实 ARM 推理执行和运动验收。统一验收方案见 WALK-V2-VALIDATION.md，必须按无运动诊断、受控关节、可承重零指令的顺序进行。
- 其余策略、通用策略选择界面、跨仓签名发布及 device-image 发布锁定未包含在本次收口。

当前停在“v2 代码及候选构建完成，待统一验收”的边界。未提交、未推送代码。
