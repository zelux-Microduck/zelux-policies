# zelux-policies

> 2026-11-25：实机试运行出现快速摆腿、总线错误和低电量关机路径触发，尚未通过运动验收，暂停重复运动。后续设计见 [借鉴上游并保持解耦](docs/DECOUPLED-MODEL-INTEGRATION.md)。以下试运行工具和产物说明保留为历史实现，不代表继续运动的许可。

独立的机器人策略模型仓库，当前版本 0.1.0。存储 HD1910 飞特舵机模型的原始权重、训练来源及部署契约，不包含硬件驱动、robotd 或 Studio。

## 模型来源与致谢

**当前仓库收录的模型均来自 `kissqy`，感谢其提供的模型与相关工作。** 模型通过 `need_models` 目录归档至本仓库；ZELUX 负责解耦集成、运行时适配和部署工具，不将这些模型声明为自行训练的原创模型。

**当前状态：完整归档 + walk 与可用动作模型的代码适配。** 坐立、翻滚、地面拾取和左踢已接入独立模型契约、候选配置和离线打包工具，详见 [动作模型接入与部署](docs/SKILLS-INTEGRATION.md)。这不代表已部署或通过实机运动验收；原始来源标记保持不变。

## 当前模型

| 目录 | 权重 | 用途/状态 |
| --- | --- | --- |
| models/walk | 有 | 已提供当前运行时专用试运行适配，待实机验收 |
| models/sitstand | 有 | 坐立切换；通过配套契约适配，待实机验收 |
| models/ground_pick | 有 | 地面拾取；契约适配，待实机验收 |
| models/roulade | 有 | 前滚翻；契约适配，待实机验收 |
| models/kick_left | 有 | 左脚踢球；契约适配，待实机验收 |
| models/stand | 有 | 起身训练老师，teacher_only，禁止作为普通站立策略部署 |
| models/kick_right | 缺失 | 仅保存元数据 |
| roller/swizzle、crouch、spin、standup | 缺失 | 四项均仅保存元数据 |

共 11 项、6 个 ONNX 权重、5 项缺权重；来源 manifest 全部标记 deployment_verified=false。文件存在不代表已经通过实机验证。

## 文件与校验

- models/、roller/：从 need_models 原样复制的模型及配套文件，未重命名、未改变内容。
- catalog.json：本仓库版本、来源硬件声明、可用性、每个原始文件的 SHA256 和大小。
- docs/SOURCE-README.md：原始说明，保留作为来源证据；其中旧版固件路径和操作命令不应直接用于当前设备。
- docs/INTEGRATION.md：当前约束和后续接入路线。
- docs/NOTICE：模型来源与许可边界。来源称权重为个人非商业许可，未附完整授权文本；确认许可前不要公开上传。

在仓库目录执行（仅需要 Python 3.9+，无需 ONNX Runtime）：

~~~sh
python tools/verify.py
python -m unittest discover -s tests -v
~~~

默认校验接受清单中明确标注的 5 项缺失，检查现有文件完整性，不检查 ONNX 图语义或推理效果。

~~~sh
python tools/verify.py --require-complete
python tools/verify.py --deployment
~~~

后两条当前应返回非零：前者因为缺少 5 个权重，后者因为整个版本仍是未获运行时批准的归档。不要修改标志绕过检查。

ONNX 权重允许进入本地 Git，不沿用来源目录忽略全部 ONNX 的规则。每个权重约 0.8 MB，当前不强制使用 Git LFS。新增/替换文件时需人工审查并同步清单、版本和来源记录；不要在校验时自动重建校验和。

当前候选为 hd1910-walk-v2，模型执行契约从 API 42 引入；本轮虚拟手柄控制权收口需配套 API 43 的 robotd/robotctl/padd、Agent 和 Studio（见相邻 robotd 仓库的 `docs/design/driver-control-session.md`）。模型本身未修改，`motion_validated=false` 不变。实现、边界和统一验收见 [v2 验证方案](docs/WALK-V2-VALIDATION.md)。旧 [部署说明](docs/WALK-DEPLOYMENT.md) 属于 API 41 历史试运行，不应直接用于 v2。不能仅复制 ONNX 后启用。配置生成不自动激活、不覆盖实时配置；独立候选打包与镜像版本锁定已接通，不自动选择或启动模型；正式签名发布与实机运动验收尚未完成。代码收口及最终产物见 [阶段总结](docs/CODE-CLOSURE-20261125.md) 和 [离线验收记录](docs/OFFLINE-RESULTS-20261125.md)。

完整归档校验仅需 Python 3.9+；试运行配置工具及新增测试需要 Python 3.11+。推理和打包还需安装 requirements-validation.txt 中的依赖。
