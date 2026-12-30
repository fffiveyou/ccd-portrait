# CCD Portrait · 人像工作室

[English](README.md) · **[下载 Beta 5 完整包](https://github.com/fffiveyou/ccd-portrait/releases/download/v0.2.0-beta.5/ccd-portrait-v0.2.0-beta.5.zip)** · [版本与校验文件](https://github.com/fffiveyou/ccd-portrait/releases/tag/v0.2.0-beta.5) · [执行指南](EXECUTION.md) · [开发约定](AGENTS.md)

用直闪、颗粒和柔光调整照片的卡片机质感。你可以只选参数、导出本地任务，也可以把任务交给有图像编辑能力的工具继续处理。

**v0.2.0-beta.5 是公开测试版。** 工作室显示原图，导出的是 JSON 任务文件。只有后续执行编辑并通过检查，才会得到可交付的成片。

[![工作室左侧预览公开日光样片，右侧为九项影像参数，底部可导出任务](assets/studio.png)](assets/studio.png)

截图使用仓库里的[日光合成原图](assets/daylight-source.png)。可先看[三组前后对照](#已批准的公开合成样片)，再决定是否继续编辑。

## 本地人像工作室

解压完整目录，保留 `assets/`。使用 Python 3.10 或更高版本、Tk 和图形桌面。在项目目录用你选好的 Python 环境运行以下命令。

```sh
python -m pip install -r requirements.txt
python -B ccd.py studio
```

1. 点 **选择原图**（`Ctrl+O`）。默认示例只供查看。想用公开样片练习，可手动选择 `assets/daylight-source.png`。
2. 调整场景、面部、肤色、CCD 强度、闪光灯、颗粒、柔光、低像素感和背景压暗。点 **重置参数** 可恢复默认值。
3. 点 **导出任务**（`Ctrl+S`），在项目目录外选一个新文件名。这个步骤在本地运行，不上传照片，也不发起付费调用。

| 面部选项 | 效果与限制 |
| --- | --- |
| 常规 | 可以调整肤色和光影。成片仍须检查五官、手部和背景。 |
| 仅加颗粒 | 锁定原肤色。先用审过的蒙版回填保护区，再按所选强度加颗粒。 |
| 保留原像素 | 锁定原肤色，回填保护区并验证像素。保护区内不会增加直闪或柔光。 |

## 常见问题

- **调了参数，左边怎么没变？** 左侧只显示原图。可先导出任务，再按[执行指南](EXECUTION.md)选择编辑方式。只需要建议时，参考 [SKILL.md](SKILL.md)。
- **为什么导出失败？** 检查是否仍在看默认示例、任务文件是否已存在、原图是否被替换或重新保存。重新选择原图并另取文件名。打开无效照片会清空旧预览，九项参数会保留。
- **换版本会丢参数吗？** 将新版解压到新目录，原图、私人配置、任务和输出独立保留。使用[私人配置与多轮修改](#私人配置与多轮修改)中的方法继承参数，不改写已冻结的计划。
- **会产生费用吗？** 实际编辑可能收费。上传前先核实素材授权、服务和预算。OpenAI 只有有限范围的真实调用记录，Gemini 仅做过离线测试。详见[验收与限制](REPORT.md)。

## 付费前先控制消耗

Agent 对话 Token 与图像 API 费用分别核算。优先隔离配置，先做一个获准试单并核对账单，默认串行、保留结算余量；精简上下文和轮询，不为花完即将过期的余额而增加任务。现有图像账本**不能限制整个账户或宿主 Agent 的费用**，定时提醒也不是自动断费开关。详见 [费用与上下文细则](EXECUTION.md#cost-and-context-controls)。

## 已批准的公开合成样片

三组合成人像均为虚构成年人：每组包含原始合成图与通过检查的 CCD 成片。原尺寸 PNG、参数、种子、文件哈希和生成/验收记录指纹见 [来源清单](assets/provenance.json)。用户已批准展示这六张图；真实摄影测试照片不随包分发。

| 场景 | 合成原图 | CCD 成片 |
|---|---|---|
| 室内 | ![室内原图](assets/indoor-source.png) | ![室内成片](assets/indoor-master.png) |
| 白天 | ![白天原图](assets/daylight-source.png) | ![白天成片](assets/daylight-master.png) |
| 夜景 | ![夜景原图](assets/night-source.png) | ![夜景成片](assets/night-master.png) |

本组为普通保脸、自然肤色、明显直闪、朦胧柔度、强 CCD/低像素感、颗粒 0.3。公开轻颗粒默认仍是 0.6。严格模式不会在保护区内新增这些面部光影。API 生成并非确定性过程；本地种子只保证本地颗粒复现，不能保证再次生成完全相同的脸或光影。

自然语言示例：“用 ccd-portrait 修这张室内合成原片，普通保脸、自然肤色、明显直闪、朦胧一点、低像素感强、颗粒 0.3。”将输入指定到 assets/indoor-source.png 的完整路径；job 和输出存到仓库外。CLI 可按英文 README 的同参数 prepare 命令，然后走共用 start/begin、计划与授权调用、attach/review 流程。仅生成提示词或 job 不算完成修图。任何新的收费调用仍需对应素材与费用授权。

MIT 适用于代码和文档；AI 示例的来源与权利说明见 provenance.json，不宣称模型输出具备排他版权，也不暗示第三方背书。

## 进阶操作与开发

[AI 文档导航](llms.txt) · [执行指南](EXECUTION.md) · [开发与检查](AGENTS.md)

<details><summary>展开查看 Codex 安装、命令行、费用授权、返工与发布检查</summary>

## Codex 安装与调用

将完整项目放在用户级 `~/.agents/skills/ccd-portrait` 或项目级 `.agents/skills/ccd-portrait`，已有同名安装时不要覆盖。本机通过 Windows 目录联接接入工程，后续一轮宿主技能列表已列出 ccd-portrait；复制安装是可选方法，本轮未单独测试。

下面的命令应从 Skill 所在目录执行，或使用脚本的完整路径。原片、job、输出、授权与账本都存放在 Skill 目录外。自然语言调用示例：`用 ccd-portrait 把这张照片修成卡片机直闪风，普通保脸，自然肤色，颗粒 0.3`。仍须先具备所选工具和素材的调用授权。

## 通用指导与可选执行

SKILL.md 是各宿主共用的入口：只有聊天能力时输出修图指导；有图像编辑工具时可尝试普通保脸；严格模式还必须有本地回填和像素验证。具体命令按需读取 [EXECUTION.md](EXECUTION.md)，不用为每个 Agent 复制一套规则。

统一入口为 `python image_api.py --provider openai ...` 或 `--provider gemini`。OpenAI 旧命令和已冻结计划保持兼容；Gemini 是已实现、仅离线测试的实验接口，真实出图及风格尚未验收。Gemini 使用独立密钥、明确的供应商授权和单独预算策略/账本，不能使用 OpenAI 额度。其当前尺寸范围见 EXECUTION.md；不支持的尺寸在付费前停止，不偷偷缩放或切换服务。

CLI 只需要 Python 3.10+、Pillow、NumPy，不依赖 Codex 专属运行环境。已按用户要求撤销 WorkBuddy 专用接入，它不是使用前提，也没有通过宿主验收。其他 Agent 的识别与执行同样需实际测试，不能根据“能读取 Markdown”就宣称兼容。

## 使用

使用 Python 3.10 以上及 Pillow、NumPy。已有隔离运行库与新建临时虚拟环境均已测试，未修改全局 Python。正式安装时，在用户批准的项目虚拟环境中安装这两个依赖。

```powershell
python ccd.py prepare original.png job.json --face-mode normal --skin-tone brighter --scene-mode indoor
python ccd.py prepare original.png next.json --parent job.json --grain medium
python ccd.py finish original.png intermediate.png job.json output-v1 --jpeg
python ccd.py verify original.png intermediate.png job.json output-v1/master.png
python -B -m unittest -v test_ccd test_review test_budget_policy test_workflow
```

prepare 输出给图像编辑工具使用的提示词，记录参数的默认、用户指定或继承来源。原图可带可选参考图。中间图须由实际图像编辑能力产生；本地 finish 负责一次性加颗粒、低清质感和保护区合成。肤色、直闪、柔度等由编辑提示词控制。私有配置可通过 --config 或 CCD_PORTRAIT_CONFIG 加载，首次任务冻结参数，后续按 --parent 继承。

三种模式为 normal、face-grain、pixel-exact。前者允许面部光色修改，后两者保留原片面部光影。严格模式需提供原坐标二值灰度蒙版，并实际检查覆盖范围、对齐和遮挡，再给 finish 加 `--mask core.png --reviewed`。verify 同样传入蒙版。工具可以证明蒙版核心区满足数值规则，覆盖是否正确仍须看图。可通过 propose-mask 起草保护区，实际范围仍须人工检查。

原片经 EXIF 方向校正、嵌入 ICC 转到 sRGB 后冻结为 RGB uint8 基准；无 ICC 时明确按 sRGB 解释。中间图尺寸必须一致。输出 PNG 重开后独立复算预期值；严格模式相对该工作基准像素一致，face-grain 相对基准加预期颗粒一致。JPEG 不承诺像素一致。GPS、相机 EXIF 等不会进入新母版。

输出必须是新目录，包含工作原片、中间图、蒙版（若有）、母版、可选分享图和 QA。将输出放在公开仓库外。已有文件会拒绝覆盖。核对后的技术 PASS 与 HUMAN_REVIEW_PENDING 分开记录。360 px 看风格，原尺寸看眼神、口型、手指、文字、接缝和颗粒边界。

## 自动蒙版草稿

```powershell
python ccd.py propose-mask original.png mask-draft --detector-python 本地含OpenCV的python.exe --model 本地正脸检测模型.xml
```

该步骤仅调用已有的本地 OpenCV，不下载模型、不上传图片。单张明确检测框会生成 core-proposal.png、黄色覆盖预览和哈希记录。草稿是向外扩展的矩形，不是精确的人脸分割；刘海、耳朵、贴脸手指及脸缘仍需逐一检查、必要时修正。置信度记为 NOT_CALIBRATED，状态只能是 DRAFT_REQUIRES_REVIEW。严格保脸边界难以判断时，等待用户确认。

零个人脸或多个候选均返回退出码 2、MANUAL_MASK_REQUIRED，不擅自选主体；检测器报错保留 FAILED 记录。蒙版仍需原坐标，finish 的 --reviewed 仍表示实际检查过覆盖及对齐。检测模型不复制进公开工程。

已使用本机现有 OpenCV 3.4.2 和模型，对空白数组图跑过真实本地检测，结果为 NO_FACE 并要求人工蒙版。真实人像及遮挡覆盖尚未验收，不能据此声称检测准确率通过。

## 私人配置与多轮修改

把 JSON 配置放在公开 Skill 目录之外，用 `prepare --config 路径` 选中，或在执行环境中设置一次 `CCD_PORTRAIT_CONFIG`。显式路径优先。配置只接受 schema、parameters、reference、scenes，不接收 API 密钥，也不会自动搜索私人目录。英文 README 提供可直接修改的结构示例。

首次任务的参数优先级：本次显式参数 → 所选场景配置 → 私人通用配置 → 公开默认值。reference 可写相对于配置文件的本地路径；场景中的 null 表示不用通用参考图。auto 不会凭空选择场景预设：Agent 看图后应把推断结果作为 --scene-mode 传入；尚未确定时使用通用配置并交给编辑模型判断。

`--parent` 继承已冻结的参数、种子和参考图，不因配置文件后来变化而改动未指定项目。可以用 --reference 换参考图，用 --no-reference 移除参考图。续修不能同时传 --parent 和 --config，应逐项覆盖参数。任务只记录配置/参考图的哈希，不记录私人路径。

API 的 plan-edit 和 run 可通过相同 --config 或环境变量找到参考图；若配置已变，则需要显式传入之前冻结的 --reference，仍按文件与 RGB 哈希核对。加载预设不代表照片上传授权，也不代表付费授权。

严格模式将默认或私人预设的肤色设为 original。本次明确要求改肤色，或从普通模式继承了改肤色要求时，会在生成前报冲突；选择 normal，或明确 --skin-tone original 后继续。严格模式的闪光强度仅作用于环境，禁止新增面部与眼部高光。旧的严格任务若 skin_tone 不是 original，需要重新明确准备。

## 收费入口

openai_edit.py 分为免费请求计划和单次执行。plan-generate 为室内、白天或夜景的虚构成年人物准备干净原片，不能接收私人照片；plan-edit 则绑定原片、任务和可选参考图。计划包含模型、尺寸、质量、提示词、素材文件与 RGB 哈希。run 只执行与授权完全匹配的计划，不自动重试。命令见英文 README。

```powershell
python openai_edit.py plan-generate indoor synthetic-plan.json --model gpt-image-2.5-sunburst
python openai_edit.py run synthetic-plan.json generate-auth.json budget.jsonl synthetic-run
python ccd.py prepare synthetic-run/synthetic.png job.json --skin-tone brighter --flash-strength high --scene-mode indoor
python openai_edit.py plan-edit synthetic-run/synthetic.png job.json edit-plan.json --model gpt-image-2.5-sunburst
python openai_edit.py run edit-plan.json edit-auth.json budget.jsonl edit-run --original synthetic-run/synthetic.png --job job.json
```

计划不代表授权。模型可用性随账户与时间变化；历史实测不代表其他账户可用。先确认素材与费用，再在仓库外建立授权 JSON；密钥仅从执行进程的 OPENAI_API_KEY 读取，不在聊天或文件中明文提交。不要把私人授权或账本复制进公开仓库。

授权绑定计划哈希、输入哈希、有效期、稳定的轮次/任务 ID、共享账本和可信的单次费用估算。约束为：单次预留 ≤ 任务额度 ≤ 本轮额度 ≤ 项目总额度；未绑定后续明确授权策略时，项目上限为 15 美元。新的剩余额度授权按下文策略校验，不能重置旧账本。本轮限额跨合成、编辑及不同任务累计；已有轮次不能上调额度。失败、超时保留预留额；每个任务最多首版加两次返工。未知计费不按退款处理，实际费用以供应商账单为准。不得换 ID 或重置账本绕过限制。

合成默认 1024×1536、medium；编辑要求成片尺寸等于方向校正后的原片。当前 API 计划仅接受宽高为 16 的倍数、总像素 655360–8294400、长宽比不超过 3:1、最长边不超过 3840 的尺寸，模型还可能有更严限制。原片尺寸不支持时停止，不能缩放原脸强行对齐。这是当前能力限制。返回尺寸不符的图片保留供诊断，但记为 FAILED。

生成/编辑的网络传输、异常处理和预算保护已有模拟测试；公开合成人像的真实收费调用也已执行，并已有一次真实 API 结果通过共用流程进入视觉未通过状态。OPENAI_API_KEY 缺失时不会建立账本或发起请求。本地数组测试不代表真实人像效果通过。跨入口次数控制已有离线测试，真实任务已验证最多三次后停止，Codex 安装发现已验证，真实照片保护区已获确认并通过像素校验；这些证据不能替代完整成片视觉验收。REPORT.md 记录实际门禁。

柔度另支持 `dreamy`（朦胧）：降低细节对比、增加局部高光柔晕。使用 `--parent previous-job.json --softness dreamy` 继承其余参数和本地颗粒种子。API 生成具有随机性，相同设置不保证面部光影或像素完全一致。

Strict recovery: `prepare --blend-profile wide` uses a broader outside-only transition for image and grain. It preserves all core pixels, inherits on revisions, and is stored in the job. Old jobs without this field use legacy blending. Inspect alignment and seams before --reviewed; widening alone cannot fix shifted anatomy. Retain more original content when necessary; never warp the original face.

GPT Image 1.5 人像编辑建议在 plan-edit 中显式传入 `--input-fidelity high`。省略时保留旧计划兼容行为（供应商默认为 low）。该设置纳入请求授权哈希，通常增加输入费用，不保证五官或几何绝对不变；生成请求及其他模型不接受此选项。

统一交付审核：`python review.py 原片 中间图 job.json 母版PNG visual.json delivery.json [--mask core.png]`。visual.json 绑定原片、成片 SHA-256，记录 360px 和原尺寸审图、审核者及六项视觉观察；字段契约见英文 README 的 Shared delivery review。严格模式还须绑定已审核蒙版哈希。数值正确且视觉六项全通过才返回 DELIVERY_PASS；任何 fail/uncertain 返回 NOT_ACCEPTED（退出码2），不确定不能自动视为通过。视觉内容由实际审图者填写，脚本不伪称自动视觉检测。完整测试命令：`python -B -m unittest -v test_ccd test_review`。

## 数值颗粒控制

`ccd.py prepare ... --grain-strength 0.3` 可指定 0～1.4 的有限数值，优先于颗粒档位。默认轻颗粒仍是 0.6。`--parent` 继承数值；显式指定 `--grain` 会清除继承的数值覆盖，除非同时给出新的 `--grain-strength`。0 仅关闭本地追加噪声，不消除生成中间图已有的纹理。对比时固定原片、中间图和继承的种子，只改变强度。严格像素保脸的保护区仍不添加任何颗粒。

## 剩余额度授权

无新授权策略时，保留原 USD15 总上限。用户明确追加授权后，在公开仓库外保存 schema=1、approved=true 的 JSON：provider=openai、带时区的 expires_at、ledger、baseline_entry_count、baseline_sha256、baseline_reserved_usd、remaining_spend_cap_usd。基准哈希为 `openai_edit.fingerprint(entries[:count])`，绑定完整历史账本前缀；累计上限等于基准预留额加新授权剩余额度，基准之后的全部预留均扣减新额度。这是本地保守记账，不是实时账户余额或结算账单。

每次请求授权增加 budget_policy 路径和 budget_policy_sha256 文件字节哈希。首次预留将策略哈希锁定到账本，之后不能删除策略、静默更换策略或退回旧授权；过期则停止。原有任务 ID、每张最多三次调用和轮次上限继续有效。不得用新任务名包装已耗尽次数的自动返工。

用户已明确批准范围内的持续授权不必逐次再问，但仍须绑定本次具体计划和素材哈希。额度授权不包含私人照片上传、公开发布、充值，也不要求为了花完而空耗。完整离线测试：`python -B -m unittest -q test_ccd test_review test_budget_policy`。

## Agent / CLI 共用返工流程

同一原片和任务共用一个持久 state.json，存放在公开仓库外。禁止另起状态文件或任务 ID 绕过次数。start 拒绝覆盖现有状态，也拒绝将预算账本已有的 API 任务当成新任务重置。

```sh
python workflow.py start state.json original.png job.json --task-id portrait-001 --ledger budget.jsonl
python workflow.py begin state.json job.json --provider openai
# 使用同一任务 ID、账本和已批准的计划调用 openai_edit.py
python workflow.py attach state.json candidate.png attempt1 --receipt provider/receipt.json
# 实际查看 360px 与原尺寸，按 review.py 格式填写 visual.json
python workflow.py review state.json visual.json
```

Agent 原生图像工具使用 --provider agent-image-tool，拿到真实结果后 attach 无需 --receipt。begin 必须在调用前执行；调用失败也计一次。已观察到的调用失败或取消用 `workflow.py fail state.json --reason "真实原因"` 登记；运行中的调用或观察超时不得直接算失败并重发。

attach 执行真实本地合成与 PNG 复核；严格模式需 --mask 和实际审查后的 --reviewed。API 回执必须绑定当前 job、任务、计划预留、图片字节及同一账本，不能拿旧回执充当新调用。review 重算数值并要求六项视觉检查全部通过。

只有 REWORK_ALLOWED 可继续：依据失败原因准备 child job，保持原片和种子，再执行 begin→调用→attach→review；已授权范围内无需逐次确认。总次数三次后 EXHAUSTED，停止自动返工，保留失败证据。不能把自动重试改称新任务以继续调用。待生成、待审查和已通过状态不能另开一次。

该模块管理本地状态，不自行调用视觉模型，也不替代费用、上传和发布授权。底层命令仍可直接运行，因此 Agent/CLI 入口必须遵循这个共用流程。Codex 已发现 Skill，原生工具实际执行了 begin→编辑→attach→review，最终因身份细节不确定到达 EXHAUSTED。调用链路验证不等于成片验收通过。中断后若留下 pending 状态或锁，应先核对进程及文件，不能静默重置。

完整离线测试：`python -B -m unittest -q test_ccd test_review test_budget_policy test_workflow`。

## 发布前工程检查

在已批准的环境内用 `python -m pip install -r requirements.txt` 安装依赖。版本范围只是依赖约束，不代表全组合测试通过；实测环境为 Windows、Python 3.12.14 / Pillow 13.0.0 / NumPy 2.3.5；全新临时环境使用 NumPy 2.5.4 也通过。

执行 `python -B release_check.py 仓库外/audit.json`：只读检查明确的公开文件清单、UTF-8/Python 语法、基本 Skill/MIT 头部、有限的密钥和私人路径模式、运行依赖以及所有 test_*.py 测试。审计结果不能覆盖旧文件或写进公开包。--skip-tests 只能产生未完成状态，不能取得工程 PASS。

PACKAGE_CHECK_PASS 不代表 Beta 完成、完整隐私审计、人脸分割准确、审美验收或允许发布。报告保存各文件 SHA-256 和脚本范围外事项；六张获准合成图按精确哈希、图片格式及元数据检查，来源记录也须匹配。工作室截图单独核对摘要、尺寸与元数据。Git 历史、所有可能的秘密及法律权利并非穷尽核查。合法新增公开文件也须明确加入检查清单。

## 具体返工意见

用 `python ccd.py prepare original.png next.json --parent job.json --revision-note "保留原片杯身图案和视线"` 记录具体缺陷，同时继承其余风格参数。未指定时继承，`--revision-note ""` 清除；最多 2000 字符，非法类型与控制字符会在写入前拒绝。说明进入 job 和请求哈希，变更后必须使用新计划及匹配授权，但不能重置任务次数或覆盖严格保脸约束。说明会发送给提供方，不得包含凭据。

审计中的 `not_evaluated_gates` 表示脚本不检查的事项，不代表这些项目尚未通过。`readiness_assessment=NOT_EVALUATED` 和保守的 false 标志表示脚本不授予 Beta 就绪或发布许可；应以 REPORT.md 及实际验收、授权证据核对，不能用文档中的声明自动授予许可。

## 可选保留拍摄时间

默认导出清除 EXIF。用户明确希望保留时，在 `ccd.py finish` 或 `workflow.py attach` 加 `--keep-capture-time`，仅复制原始拍摄时间、对应小数秒和时区偏移到 PNG/JPEG。GPS、相机型号/序列号、厂商备注等仍移除。缺失时间不编造，格式无效则停止导出。该选项仅影响本地导出元数据，不改变工作像素、颗粒种子或严格保护区校验；工作原图与中间图仍清除 EXIF。

## 供应商优先级（仅规划）

仓库外配置可加入 `"provider_priority": [{"provider":"agent-image-tool"}, {"provider":"openai","model":"已核实的模型名"}]`。先核实原生工具能编辑原图及 API 模型可用，再运行 `python ccd.py route --config private.json --available agent-image-tool --available openai:模型名`；每个已核实能力各传一次 --available。配置顺序决定优先级，显式 --provider/--model 优先；显式选择不可用时停止，不静默换供应商。无配置只考虑已确认的原生工具，不猜测 API 模型。

路由命令不联网，能力清单是调用者的核实声明，密钥存在不等于编辑能力可用。输出含选择、配置哈希及 execution_authorized=false。选择 OpenAI 后将 selected.model 传给 plan-edit --model，再按已有素材、费用及精确计划授权执行；选择原生工具则调用已核实的编辑工具。两条路线继续共用工作流，不能借路由重置次数或扩大上传授权。

## Windows 隔离安装步骤

将完整代码包解压/复制到新的用户或项目 Skill 目录后，从该目录运行以下命令。会创建项目运行环境并下载依赖；Agent 执行前须遵守资源审批要求。不会修改全局 Python，也无需激活脚本或修改 ExecutionPolicy。须预先安装 Python 3.12。已实测全新临时 Windows venv：安装声明的依赖、pip check、当时全部 112 项测试和四个 CLI 的仓库外帮助调用均通过。临时环境 2,454 个文件、82,686,126 字节，测试后已清理；随后新增样片审计测试的结果另见 REPORT.md。

```powershell
$skillDir = (Get-Location).Path # run once from the installed skill folder
$workDir = Join-Path $env:LOCALAPPDATA 'ccd-portrait-work'
New-Item -ItemType Directory -Force -Path $workDir | Out-Null
py -3.12 -m venv (Join-Path $workDir '.venv')
$python = Join-Path $workDir '.venv/Scripts/python.exe'
& $python -m pip install -r (Join-Path $skillDir 'requirements.txt')
& $python -B -m unittest discover -s $skillDir -p 'test_*.py' -q
Set-Location $workDir
& $python (Join-Path $skillDir 'ccd.py') --help
```

后续示例从 $workDir 执行，脚本使用 $skillDir 下的完整路径，解释器使用 $python。例如：`& $python (Join-Path $skillDir "ccd.py") prepare original.png job.json --scene-mode indoor`。相对输入、job 和输出路径均位于工作目录；不得写入公开 Skill 目录。候选 ZIP 包含代码、文档及六张获准合成人像，不含运行库、密钥、真实或私人照片、私人配置及模型文件；依赖适用各自许可证。

### 背景压暗

`ccd.py prepare 原片.png job.json --background-darkening medium`：`off` 关闭（默认）、`light` 轻、`medium` 中、`strong` 强。模拟降低环境曝光、闪光照亮人物，保留白天氛围和可辨认的环境。这是模型提示词的强弱控制，不是精确 EV 数值或本地自动抠图。普通模式可补亮帽檐下脸部、身体和手部，保留微弱立体阴影；严格模式仍禁止改变保护区的肤色、光影和柔度。肤色、闪光、颗粒与柔度独立设置。

参数支持私人配置和多轮继承，显式 `off` 可关闭。旧任务缺少该参数仍可执行，不改写旧提示词和已冻结计划；新建子任务补默认关闭。

API 回执增加 UTC 起止时间与单调计时：`network_seconds` 包含上传、服务等待和完整响应下载；`provider_seconds` 另含请求组装、图片解码；`run_seconds` 另含账本预留和图片落盘。准备、后处理、对照板和审图分别记录，功能开发不计作出图耗时。

</details>
