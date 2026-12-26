# ADeona 独立 QA / 验收报告

> 状态：**最终验收通过 — v4.1@0.79（2026-12-21 23:11 clean APK）**：源模型独立复算 89 PASS / 0 FAIL / 0 WARN；APK 内资产 + 源复算 92 PASS / 0 FAIL / 0 WARN；独立 Gradle 52 tests 全绿；最终模拟器 E2E **21 PASS / 0 FAIL / 0 UNVERIFIED**（1 WARN 为 API34 预期）；QA-14（v3.1 模拟器漏拦）已由 v4.1 修复并端到端复测通过。
> 验收角色：qa-verify（独立于实现）。写入仅限 `scripts/qa/**`、`docs/QA_REPORT.md`、`app/src/androidTest/**`、`app/src/test/java/com/adeona/app/qa/**`，未修改生产代码、Gradle、Manifest。
> 后续迭代（最终 APK 2026-12-22 01:15:21，`01DE11BE…3A77FC`）：常驻防护与漏拦导出验收通过；QA-G01 已关闭，QA-G02（SAF 导出实际文件名追加 `.txt`）已由 MIME 修复并在最终 APK 复测关闭。详见 §12 与 `scripts/qa/artifacts/feature_v2/report.md`。

## 0. 结论摘要（最终，2026-12-21 23:15 +08:00）

| 项目 | 结论 | 证据 |
|---|---|---|
| 模型资产完整性 / ONNX 契约（v4.1 fp32，阈值 0.79，275 条） | PASS（vocab 1,249 tokens 在契约推荐 1000–3000 内；opset 17；输入 `input_ids` INT64[1,160]，输出 `logits` FLOAT[1,2]；无 int8 计算算子；meta 自洽） | `model_verify_v10_v41_source.json` |
| 模型独立复算指标与 `model_meta.metrics` 一致性 | PASS（8 项全部在 5e-4 容差内，实际差值 <5e-7） | `model_verify_v10_v41_source.json` |
| 模型质量验收（275 条 @0.79：recall≥0.85、FPR≤0.05） | **PASS：TP105 / FP2 / TN160 / FN8；accuracy 0.963636、precision 0.981308、recall 0.929204、F1 0.954545、FPR 0.012346、AUC 0.998307** | `model_verify_v10_v41_source.json` |
| 原 269 条 curated 回归（v4 增补不改原集） | PASS：TP101 / FP2 / TN158 / FN8，recall 0.926606、FPR 0.0125、F1 0.952830 | `metrics.original_baseline_regression` |
| 边界用例（13 项） | PASS（空串、超长、URL、长数字、emoji、英文正常、纯数字 OTP、全角、Unicode 数字/空白、广告样例等；正常样本最大 p_ad=.5217 < .79） | `boundary_cases` |
| 最终 APK 资产一致性（v4.1，23:11:18） | PASS：`--apk` **92 PASS / 0 FAIL / 0 WARN**，APK 内 onnx/vocab/meta 与源**字节级一致** | `model_verify_v11_final_apk_v41.json` |
| 构建 / 独立 Gradle 单测 | PASS：`--no-daemon testDebugUnitTest --rerun-tasks`，BUILD SUCCESSFUL in 56s，24 tasks executed；7 suites **52 tests / 0 failures / 0 errors / 0 skipped** | `gradle_unit_test_final_v41_rerun.txt` |
| 最终模拟器端到端（v4.1 APK） | **PASS：21 PASS / 0 FAIL / 0 UNVERIFIED / 1 WARN**（API34 预期） | `scripts/qa/artifacts/emulator_e2e_final_v41/result.json` |
| 通知拦截 + SQLite + 撤销闭环 | PASS：扫描 5 / 拦截 2；广告 promo p_ad=.997821、coupon p_ad=.940641 均 `BLOCKED`（model_version 1.0.0）；3 条正常通知均保留 4200ms；新增 normal 朋友恭喜中奖也放行 | `db_dump.json`、`db_matches.json`、`logcat.txt` |
| UI / 默认阈值 / Shizuku 降级 | PASS：设置页显示“当前阈值 0.79”“默认值 0.79”；首页“Shizuku 未安装 / 通知使用权 已连接”；四页导航正常（节点 52/56/68/50）；无 FATAL / fail-open / OrtException | `ui_settings.xml`、`02_settings.png`、`ui_*.xml`、`logcat_app.txt` |

**阻断 / 未关闭项：无（最终验收范围内）。**

1. **历史阻断已全部关闭**：QA-01 正则崩溃、QA-02 int8 `ConvInteger`、QA-03 v1 召回不足、QA-04 fp32 meta 失配、QA-05 旧 APK meta、QA-11/v2 数据分布、QA-12/v2 边界、QA-14/v3.1 模拟器漏拦均修复并复测。
2. **残余风险（非阻断）**：模型 FN=8（hard_positive 5 条、english_ad 3 条）；hard_positive 召回 30/35、english_ad 17/20。v4.0 曾因召回 .849558 不足 .85 被否决（未打包）；v4.1 采用 275 条（原 269 + 6 条增补）后召回 .929204。v4.1 仍为构造集评测，见 §8。
3. **未验证范围**：Shizuku 真实授权路径（模拟器无 Shizuku，仅降级 UI/进程存活）；真实第三方 App 通知（探针由 `com.android.shell` 发布）；物理机/其他 ROM；Android 15+ 敏感通知权限；长时保活与性能。

## 1. 环境

| 项 | 值 |
|---|---|
| OS | Microsoft Windows 11 专业版 Insider Preview 10.0.28020 |
| Host | 风纹方尊 |
| 工作目录 | `C:\Users\Kai_x\Downloads\ADeona` |
| Java | OpenJDK 21.0.7 LTS (Microsoft) |
| Gradle | 8.7（`.tools\gradle-8.7\bin\gradle.bat`） |
| adb | 1.0.41 / 37.0.1-15733141 |
| Android Emulator | 37.2.12.0 |
| AVD | `mrr2`（android-34 default x86_64，API 34），headless：`-no-window -no-snapshot -gpu swiftshader_indirect -no-audio`，serial `emulator-5554` |
| QA Python | 3.13.0；onnx 1.24.0；onnxruntime 1.32.0（CPUExecutionProvider）；numpy 2.5.5（`scripts/qa/.venv`） |
| 训练 Python | `ml/.venv`，torch 2.16.0+cpu |
| App ORT | `com.microsoft.onnxruntime:onnxruntime-android:1.18.0` |

### 被测 APK 版本

| 构建时间 | 大小 (B) | SHA256 | 内容 / 结果 |
|---|---|---|---|
| 22:01:33 | 68,386,109 | `f0586c092f2e49b2d23dcf6013977ee7d0f5ce7c78b34d6d1683c9c8a73247f4` | int8-dynamic ONNX；Android 加载失败（ConvInteger），fail-open；E2E 16 PASS / 2 FAIL / 1 UNVERIFIED |
| 22:08:14 | 68,952,664 | `0f4b97742712ccc648e9466a396393cb89990c7c44ed2d154690880f815c4cc9` | 首个 fp32 APK；原始脚本 18 PASS / 0 FAIL / 2 UNVERIFIED（广告在首次轮询前已撤销）；旧 meta（recall 0.385321） |
| 22:09:57 | 69,015,880 | `ec05518ab38df4dd48ddbcdafe6d63ef45c888de4037437dcc68490d77d9fc4d` | fp32 + 撤销确认；r2b **20 PASS / 0 FAIL / 0 UNVERIFIED**；APK 内 meta 仍为旧 1.0.1（见 P2） |
| 22:46:40 | 68,972,162 | `8607a02d8ded897e2ce1b64e0e43887671a00dd5c2f449667b67d0b89e4bb591` | v3.1@.79 clean；APK 资产校验 90/0/0；E2E 19 PASS / 1 FAIL（QA-14 ad_coupon 漏拦） |
| 23:11:18 | **68,974,270** | **`0f4640fd04058c9a0c30cb934c4f115e69e25650d54e9ef7e03a5f2c2accc82a`** | **最终 v4.1@.79 clean**；`verify_model --apk` **92/0/0**；Gradle 52 tests 全绿；E2E **21 PASS / 0 FAIL / 0 UNVERIFIED** |
| 2026-12-22 00:48:42 | 69,333,551 | `c2e890d05529f0e4210ce8f74a6e5a5d30461af1c9441a977284fe48410be080` | 常驻防护（QA-G01 修复）+ 未拦截列表 / 漏拦文档导出清空；`verify_model --apk` 92/0/0；新功能 E2E 通过；发现低危 QA-G02（SAF 导出文件名追加 `.txt`），由后续 APK 修复；证据见 `scripts/qa/artifacts/feature_v2/` |
| 2026-12-22 01:15:21 | **69,333,698** | **`01de11be98c7d2b66b38def12b52f240475498b85b47a67347e6ffc2523a77fc`** | **最终后续迭代 APK**：MIME 改为 `application/octet-stream`；`verify_model --apk` 92/0/0；SAF 导出实测落盘 `adeona_missed_20261221_171840.jsonl`（无 `.txt`）、2 行内容一致、pending 清空、新一轮标记通过；无 FATAL；证据见 `scripts/qa/artifacts/feature_v2_g02/` |

更早的无模型预检 APK（21:44 等）仅用于验证 fail-open 与 UI；22:20–23:02 的 v2/v3/v4.0 源资产未作为最终 APK 交付（v4.0 因验证未过被否决，见 §11.2）。最终 APK 快照：`scripts/qa/artifacts/e2e_final_v41/app-debug.apk`（sha256 同上）。

## 2. 可复现命令

```powershell
# 1) 模型 + APK 独立验证（QA venv；最终 v4.1，默认读 meta 阈值 0.79）
scripts/qa/.venv/Scripts/python.exe -X utf8 scripts/qa/verify_model.py `
  --apk scripts/qa/artifacts/e2e_final_v41/app-debug.apk `
  --json-out scripts/qa/artifacts/model_verify_v11_final_apk_v41.json

# 2) E2E 原句离线探针（ad 需 p_ad>=0.85，normal < 0.79）
scripts/qa/.venv/Scripts/python.exe -X utf8 scripts/qa/probe_e2e_cases.py

# 3) 模拟器 E2E（emulator-5554 已启动；-NoStart 复用；5 条通知：2 广告 + 3 正常）
pwsh -NoLogo -NoProfile -NonInteractive -File scripts/qa/smoke_emulator.ps1 `
  -NoStart -Serial emulator-5554 `
  -Apk scripts/qa/artifacts/e2e_final_v41/app-debug.apk `
  -OutDir scripts/qa/artifacts/emulator_e2e_final_v41 `
  -PythonExe scripts/qa/.venv/Scripts/python.exe

# 4) 独立单测（与 lead 协调后单一执行者；强制真正执行，排除 FROM-CACHE）
.tools\gradle-8.7\bin\gradle.bat --no-daemon testDebugUnitTest --rerun-tasks
```

相关脚本（均在 QA 写入范围）：

- `scripts/qa/verify_model.py`：资产存在性、ONNX 检查（输入/输出/opset/dtype/shape/量化算子）、SHA256/大小/vocab 一致性、Python 等价归一化+分词+推理、指标与 `model_meta.metrics` 复算（abs 容差 5e-4）、阈值扫描、边界用例、泄漏/重复检查、原 269 条回归、`--apk` 包内资产字节级对比；阈值默认从 meta 读取；模型缺失时退出码 2 并列出缺失文件；`--json-out` 输出机器可读结果。
- `scripts/qa/probe_e2e_cases.py`：独立复算 smoke 原 4 条通知 + 新增 normal“朋友恭喜中奖”句的 p_ad，作为 E2E 探针门禁（ad p_ad≥0.85，normal < meta 阈值）。
- `scripts/qa/smoke_emulator.ps1`：AVD 启动/复用、`sys.boot_completed`、安装 APK、`pm clear`、通知使用权授权、启动 MainActivity、uiautomator/截图、`cmd notification post` 5 条通知、logcat、`run-as` 拉取 SQLite（含 WAL）解析、Shizuku 降级证据、JSON 报告；广告判定“通知在首次轮询前已撤销且 DB 有对应 BLOCKED 行”，仍存在则 FAIL。
- `scripts/qa/inspect_db.py`：在设备端用 sqlite3 读取各表行，输出 JSON 供 smoke 脚本关联。

> 说明：§3–§8 保留 v1-fp32 / v3.1 早期阶段完整记录（含当时失败项与修复过程）；§9 为 v2，§10 为 v3/v3.1，§11 为最终 APK/单测/E2E 与 v4.1 验收结论。当前最终结论以 §0 与 §11.2 为准。

## 3. 模型独立验证（v1-fp32，meta 22:09:42 更新后）

结果文件：`scripts/qa/artifacts/model_verify_v3.json`、`scripts/qa/artifacts/model_verify_v3_stdout.txt`。
整体：**PASS 83 / FAIL 1 / WARN 1**；唯一 FAIL 为 `acceptance_recall_ge_0.85@0.78`。

### 3.1 资产与 ONNX 契约

| 项 | 实测 | 判定 |
|---|---|---|
| `ad_classifier.onnx` | 824,722 B，SHA256 `c16126eb71367e0bfe94480955b582b07e53d4e61c305e87408cf8584afb7b5f`，与 meta 一致 | PASS |
| 资产总大小 | 0.799 MiB（目标 <4 MiB；ONNX 0.787 MiB <3 MiB） | PASS |
| `vocab.json` | 11,771 B，1072 tokens，唯一，固定 token `['<pad>','<unk>','<url>','<num>']`，maxLength=160 与 meta 一致 | PASS |
| `model_meta.json`（源） | 707 B；version 1.0.0；quantization=fp32；name=AdeonaTinyCNN；embeddingDim=64；threshold=0.78；labels=[normal, ad] | PASS |
| ONNX checker / opset | onnx.checker 通过；ai.onnx opset 17（<=17） | PASS |
| 输入 | `input_ids`，INT64，`[1,160]` | PASS |
| 输出 | `logits`，FLOAT，`[1,2]` | PASS |
| 量化算子 | 无 `ConvInteger`/`MatMulInteger` 等 int8 计算算子（纯 fp32 图） | PASS（Android 实测见 §4） |
| 推理后端 | onnxruntime 1.32.0 CPUExecutionProvider，269 条全部成功、0 error | PASS |
| vocabSize | 1072（契约推荐 3500–6000，非硬性） | WARN |

### 3.2 复算方法（与 docs/CONTRACTS.md 1.4 对应的 Python 等价实现）

- 文本：Unicode NFKC → 小写 → 连续空白/Unicode 空白折叠为单空格并 strip。
- 归一化后匹配 URL（`(?i)\b(?:https?://|www\.)[^\s]+`）→ `<url>`；连续 ≥4 个 Unicode 数字 → `<num>`；正则替换在 Python 中按空白切分后用 `re.sub` 实现与 Kotlin 等价（分词边界差异已在 19 项边界断言中覆盖）。
- 其余逐 Unicode code point 查 vocab（缺失 → `<unk>`），最大 160，`<pad>` 补足到 160；输入 shape `[1,160]` INT64。
- 概率：`softmax(logits)[1]`，阈值取 `model_meta.threshold=0.78`；混淆矩阵正类=广告（label=1）。
- 指标容差：`model_meta.metrics` 通常保留 6 位小数，绝对容差 `5e-4`；超出即判不一致。AUC 用秩和法（Mann-Whitney）独立计算。

边界用例全部 PASS（19 项断言）：空串（p_ad=0.5177 判正常）、超长（截断 160 且补齐）、仅 URL（→`<url>`）、长数字（→`<num>`）、emoji（逐 code point `<unk>`）、英文正常文本（逐字符，p_ad=0.4188 判正常）、纯数字验证码（→`<num>` 后 0.5177 判正常）、空白/符号、全角拉丁（NFKC 后转小写）、CJK 紧邻 URL、阿拉伯-印度数字、NEL 空白等；广告短信样例 p_ad=0.9829 判广告。

### 3.3 真实指标 @ 0.78（269 条：160 正常 / 109 广告）

| 指标 | 独立复算 | model_meta 声明 | 差值 | 容差 5e-4 |
|---|---|---|---|---|
| accuracy | 0.7434944 | 0.743494 | <1e-6 | PASS |
| precision | 0.9761905 | 0.97619 | <1e-6 | PASS |
| recall | 0.3761468 | 0.376147 | <1e-6 | PASS |
| F1 | 0.5430464 | 0.543046 | <1e-6 | PASS |
| macroF1 | 0.6823759 | 0.682376 | <1e-6 | PASS |
| FPR | 0.0062500 | 0.00625 | 0 | PASS |
| FNR | 0.6238532 | 0.623853 | <1e-6 | PASS |
| AUC | 0.9582569 | 0.958257 | <1e-6 | PASS |

**混淆矩阵（阈值 0.78）**：TP=41，FP=1，TN=159，FN=68。即 109 条广告仅识别出 41 条（漏 68 条），160 条正常仅误判 1 条。

**分类型广告召回（fp32）**：`hard_positive` 2/35、`ad_push` 13/28、`ad_sms` 15/26、`english_ad` 11/20。高置信漏判集中在“携程…早鸟可以订了”“瑞幸…生椰拿铁第二杯”“拼多多…水果店…到货”等无显式促销词但语义为营销的硬正例；唯一误判为 `normal_sms`: “【豆瓣】你关注的小组「都市夜跑」有新回复，点击查看。” p_ad=0.8397（阈值 0.78）。

**阈值扫描（fp32）**

| 阈值 | TP/FP/TN/FN | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|
| 0.22 | 95/13/147/14 | 0.8796 | 0.8716 | 0.8756 | 0.0813 |
| 0.30 | 88/8/152/21 | 0.9167 | 0.8073 | 0.8585 | 0.0500 |
| 0.50 | 75/5/155/34 | 0.9375 | 0.6881 | 0.7937 | 0.0313 |
| 0.78（默认） | 41/1/159/68 | 0.9762 | 0.3761 | 0.5430 | 0.0063 |

说明：在 0.78 下无任何阈值能同时达到 recall>=0.85 与 FPR<=0.05（0.30 时 recall 0.807、FPR 0.050；0.22 时 recall 0.872 但 FPR 0.081）。仅调阈值无法同时满足两项验收；需重训/增强 hard positive 或产品确认放宽 FPR。

### 3.4 数据集质量与泄漏

- `ml/test_cases.json`：269 条，269 唯一文本，13 类齐全；标签 160 normal / 109 ad（满足 ≥80 条与双类要求）。
- 与训练/验证池的完全重复/包含关系扫描：**0 重叠**（QA 独立脚本，只对 train 侧文件；早期一次 269 误报是扫描把 `ml/curated_test_cases.json`（测试副本）误当训练池，已修正）。
- 局限：测试集为模板化/手工构造的分布（含 35 hard_positive），非真实设备通知分布；hard_positive 模板化明显，存在过拟合/分布外风险；测试集本身未做对抗改写或跨模板留出评估。
- 无独立隐藏测试集，所有结论均基于开发方提供的 `test_cases.json`；本报告不假设其代表线上分布。

### 3.5 模型迭代历史（QA 发现）

1. **int8-dynamic v1**（221,963 B，sha `5232c24e…`）：桌面 ORT 1.32 正常，独立复算指标与 meta 一致；但 Android ORT 1.18.0 报 `ORT_NOT_IMPLEMENTED: Could not find an implementation for ConvInteger(10) node '/inner/convs.0/Conv_quant'`，运行时 fail-open，所有通知放行（详见 §4 缺陷 QA-02）。
2. **fp32 v1**（824,722 B，sha `c16126eb…`，即当前 v3 验证对象）：张量数值与 int8 有轻微差异，TP 42→41，因此 meta 指标必须按 fp32 重算；ai-model 更新前旧 meta 有 6 项指标超出容差；22:09:42 更新后全部一致。
3. **v2**：待交付。

## 4. 构建与单元测试

- 构建/单测由 lead 统一执行，QA 未并发运行 Gradle（遵守协调要求）。
- lead 回报：21:49 一次 `testDebugUnitTest assembleDebug` BUILD SUCCESSFUL，**52 tests，0 failures**；22:01、22:08、22:09 重建均回报全绿（含 22:09:57 撤销确认版本）。
- 本文档不将 lead 回报表述为 QA 独立执行结果；如最终轮 QA 独立复跑，将在本节追加命令原始输出摘要与耗时。
- 构建命令（由 lead 执行）：`.tools\gradle-8.7\bin\gradle.bat --no-daemon testDebugUnitTest assembleDebug`。
- 已知构建问题：增量构建后 APK 内 `assets/ai/model_meta.json` 为旧版本（P2，见 §6）；最终构建应 clean 并解包校验三项资产 SHA256 与源一致。

## 5. 模拟器端到端（mrr2 / Android 14 API 34）

### 5.1 脚本流程

1. 检查 `emulator-5554` 在线且 `sys.boot_completed=1`（-NoStart 时复用已启动的 headless mrr2；脚本也支持启动 AVD：`-no-window -no-snapshot -gpu swiftshader_indirect -no-audio`，等待 boot 完成）。
2. `adb install -r` 安装被测 APK；`pm clear com.adeona.app` 清数据；`cmd notification allow_listener com.adeona.app/com.adeona.app.service.AdGuardListenerService` 授权；尝试 `appops set … RECEIVE_SENSITIVE_NOTIFICATIONS allow`。
3. `am start -W -n com.adeona.app/.MainActivity`，等 6s；`uiautomator dump` + `screencap`；检查首页/四页 Tab 文本。
4. 用 `adb shell cmd notification post -S bigtext -t '标题' <tag> '正文'` 依次发 4 条通知（2 正常、2 广告），每条约 1.2s 后查 `dumpsys notification --noredact` 是否仍在，广告最多轮询 6s；记录模板/DB。
5. 点按四个底部 Tab 截图、dump；检查 `FATAL EXCEPTION`、`PatternSyntaxException`、`OrtException`、`模型加载失败`、`fail-open` 等 logcat 关键字。
6. `run-as com.adeona.app` 复制 `databases/adeona.db{,-wal,-shm}` 到本机，`inspect_db.py` 解析 SQLite 全表；按 title/body 关联测试通知；读取 `shared_prefs`。
7. 检查 Shizuku 包不存在时的降级 UI 与存活状态。
8. 广告用例判定（最终规则）：通知在首次轮询前已不在 dumpsys **且** SQLite 有对应 `BLOCKED` 行 → PASS；若通知仍存在（`still_present`）→ FAIL。正常通知需在 dumpsys 中保留 ≥4.2s。

### 5.2 v1-fp32（22:09:57 APK，sha `ec05518a…`）最终结果

证据目录：`scripts/qa/artifacts/emulator_e2e_v1fp32_r2b/`（原始 `r2` 保留：18 PASS / 0 FAIL / 2 UNVERIFIED，仅因广告在首次轮询前已撤销），被测 APK 快照：`scripts/qa/artifacts/e2e_v1fp32_r2/app-debug-fp32-r2.apk`。

**汇总：20 PASS / 0 FAIL / 0 UNVERIFIED（1 WARN：API 34 不支持 `RECEIVE_SENSITIVE_NOTIFICATIONS` AppOp，系统预期，非缺陷）。**

| 检查 | 结果 | 证据 |
|---|---|---|
| APK 安装 / `pm clear` / 通知使用权授权 | PASS | `result.json`：`apk_install`、`listener_granted_settings` PASS |
| 首页前台 + 关键文本（ADeona/保护中/Shizuku 未安装/通知使用权 已连接） | PASS | `01_home.png`、`ui_home.xml`（52 nodes） |
| 正常通知 `normal_lunch`（午休提醒） | PASS：dumpsys 中存在，4200ms 后仍 present | `notifications[]` |
| 正常通知 `normal_otp`（验证码 482913） | PASS：dumpsys 中存在，4200ms 后仍 present | `notifications[]` |
| 广告 `ad_promo`（限时特惠，含 URL/促销词） | PASS：首次轮询前已撤销（未出现在 dumpsys）；DB `history` id=1 `action=BLOCKED`，package `com.android.shell`，p_ad=0.980881，reason “AI 判定为广告营销 (p=0.98)”，model_version 1.0.1 | `db_matches.json`、`result.json` |
| 广告 `ad_coupon`（恭喜中奖，回复参与） | PASS：首次轮询前已撤销；DB id=2 `BLOCKED`，p_ad=0.963572，reason “AI 判定为广告营销 (p=0.96)” | `db_matches.json` |
| 模型加载 / 运行时失败日志 | PASS：logcat 0 条 `模型加载失败`/`模型未就绪`/`fail-open`/`OrtException`/`FATAL EXCEPTION`（注：加载成功时应用无正向日志，依据为无 fail-open 且 DB 出现模型概率与 BLOCKED） | `logcat.txt`、`logcat_app.txt` |
| 四页 UI 导航 | PASS：实验室 56 nodes、记录 68 nodes、设置 50 nodes、回首页 52 nodes | `02_lab.png`、`02_history.png`、`02_settings.png`、`02_home2.png` 及对应 `ui_*.xml` |
| 拦截记录页显示 | PASS（目视）：共 2 条拦截记录，显示“恭喜中奖 96%”“限时特惠 98%”、Shell、模型 1.0.1、准确/误拦按钮 | `02_history.png` |
| Shizuku 不可用降级 | PASS：`moe.shizuku.privileged.api` 未安装；首页显示“Shizuku 未安装/未检测到 Shizuku…”，无崩溃 | `result.json` |
| SQLite 全表 | PASS：表 `android_metadata,daily_stats,history`；`history` 2 行；正常通知未入库（按设计 `storeAllowedHistory=false`） | `db_dump.json` |
| AppOp `RECEIVE_SENSITIVE_NOTIFICATIONS` | WARN：`Error: Unknown operation string`（API 34 无此 AppOp，Android 15 才引入；系统预期，不是应用缺陷） | `result.json` |

分类链路说明：`adb shell cmd notification post` 发出的通知包名是 `com.android.shell`，而应用默认监控全部应用，因此 `com.android.shell` 通知被模型分类；DB 中 `package_name=com.android.shell`、`app_label=Shell` 符合此事实，不是缺陷。两条正常通知未出现在 `history` 是因为默认仅记录拦截项（`storeAllowedHistory=false`），其“未被撤销”由 dumpsys 持续存在证明。

### 5.3 历史轮次（缺陷定位证据）

- **无模型预检 APK**（21:44 等，assets/ai 缺失）：应用 fail-open、广告通知全部放行、首页显示模型不可用；发现并推动修复 `PatternSyntaxException` 类正则崩溃（见 QA-01）。证据：`scripts/qa/artifacts/emulator_prebuild_r2/`。
- **int8 v1 APK**（22:01:33）：`OnnxAdClassifier` 初始化抛 `ORT_NOT_IMPLEMENTED … ConvInteger(10) node '/inner/convs.0/Conv_quant'` → 模型未就绪 fail-open，两条广告均放行；E2E 16 PASS / 2 FAIL / 1 UNVERIFIED（QA-02）。证据：`scripts/qa/artifacts/emulator_e2e_v1/`。
- **fp32 首版 APK**（22:08:14）：ad 通知撤销过快，旧脚本规则把“首次轮询已不在”判为 UNVERIFIED；DB 已有 2 条 BLOCKED，后改为“通知不再出现 + DB BLOCKED → PASS”。证据：`scripts/qa/artifacts/emulator_e2e_v1fp32/`。
- **fp32 最新版 APK**（22:09:57，r2b）：最终 20 PASS / 0 FAIL / 0 UNVERIFIED；证据：`scripts/qa/artifacts/emulator_e2e_v1fp32_r2b/`。

### 5.4 截图路径

- `scripts/qa/artifacts/emulator_e2e_v1fp32_r2b/01_home.png`（首页/保护中/Shizuku 未安装/通知使用权已连接）
- `scripts/qa/artifacts/emulator_e2e_v1fp32_r2b/02_lab.png`（实验室：文本输入、示例、离线判断）
- `scripts/qa/artifacts/emulator_e2e_v1fp32_r2b/02_history.png`（拦截记录：2 条，96% / 98%）
- `scripts/qa/artifacts/emulator_e2e_v1fp32_r2b/02_settings.png`（设置：阈值 0.78、监控全部应用、白名单）
- `scripts/qa/artifacts/emulator_e2e_v1fp32_r2b/02_home2.png`（返回首页）
- 早期轮次截图各自保留在 `scripts/qa/artifacts/emulator_e2e_v1/`、`emulator_e2e_v1fp32/`、`emulator_prebuild*/`。

## 6. 缺陷 / 观察清单

| ID | 级别 | 状态 | 描述 | 证据 / 负责 |
|---|---|---|---|---|
| QA-01 | P0 | 已修复并复测 | 无模型/解析路径下部分通知文本触发 `PatternSyntaxException`（正则转义/数字模式问题）导致应用崩溃/异常初始化；android-core 修复 `NotificationPolicy.kt` 空白正则与 `TextTokenizer.kt` 数字处理 | 无模型预检 r1 `FATAL EXCEPTION`；r2 0 FATAL / 0 PatternSyntaxException；lead 构建 + QA r2 复测 PASS |
| QA-02 | P0 | 已修复并复测 | int8 ONNX 使用 `ConvInteger(10)`，Android ORT 1.18.0 无此 kernel → 模型加载失败 → fail-open 全部放行 | `emulator_e2e_v1/logcat.txt`；改 fp32 后 r2b 无 OrtException/ fail-open，2 条广告 BLOCKED |
| QA-03 | P1 | 已关闭（v3） | v1-fp32 默认 0.78 下 recall 0.3761（<0.85）；v2 主指标达标（recall 0.944954 / FPR .05）但 english_normal 边界误判；v3 独立复算 recall 0.917431 / precision 0.990099 / FPR 0.00625 / AUC 0.996846，所有边界通过 | `model_verify_v3.json`、`model_verify_v4.json`、`model_verify_v5_v3.json` |
| QA-04 | P1 | 已修复 | fp32 模型替换 int8 后 meta 仍沿用 int8 指标（6 项超 5e-4 容差）；22:09:42 重算后 v3 一致 | `model_verify_v2_stdout.txt` vs `model_verify_v3_stdout.txt`；ai-model 负责 |
| QA-05 | P2 | **CLOSED**（v4.1 clean APK 复验） | 早期增量构建 APK 内 `assets/ai/model_meta.json` 曾落后于源资产（22:09:57 为旧 861B/1.0.1；v3.1 v1.0.1 → v1.0.0 也出现过旧 meta）。最终 v4.1 APK 经 `verify_model.py --apk` 核验三项资产与源字节级一致（onnx 870,034B / vocab 13,714B / meta 709B） | `model_verify_v11_final_apk_v41.json`、`apk_asset_check`；lead 负责 clean 构建 |
| QA-06 | P3 | CLOSED | v1 的 vocabSize 1072 曾低于旧契约推荐 3500–6000；lead 修订契约为 1000–3000（以语料统计为准），v2 vocabSize=1226、v3 1239 均在区间内，WARN 关闭 | `model_verify_v4.json`、`model_verify_v5_v3.json`；docs/CONTRACTS.md |
| QA-11 | P1 | 已修复并复验（v3） | v2 训练数据分布问题：train 2,376 条 normal_chat 100% 使用冒号（curated 为空格），`点击查看` 487 条全部 label=1，而 `新增了`/`有新回复`/`New episode` 在 train/val/test 均 0 条；导致 8 条正常 FP 中多条高置信误判。v3 数据已改为冒号/空格混合、`点击查看` 正常样本 261、社交更新正常样本 384；v3 这 8 条 FP 全部消失 | QA 独立统计 `ml/data/*.jsonl` + `model_verify_v4.json` / `model_verify_v5_v3.json` |
| QA-12 | P1 | 已关闭（v3） | v2 边界 FAIL：english_normal 英文正常句 p_ad=0.8007@0.78；v3 降至 0.1120，边界全过，默认阈值 0.78 保持不变 | `model_verify_v4.json` → `model_verify_v5_v3.json` |
| QA-13 | P2 | **CLOSED（v4.1）** | v3 唯一 FP 为药房取药提醒（.8562）；v3.1 修掉但出现边际 FP 空调以旧换新（.7842），v3.1@.79 通过阈值排除；v4.1 在 275 条上 FP=2：normal_chat 小猫 .8429、hard_negative 王经理广告投放预算 .7918；均低于 1.0、可通过后续数据增强 | `model_verify_v5_v3.json` / `model_verify_v11_final_apk_v41.json` |
| QA-14 | P1 | **CLOSED（v4.1，E2E 复测通过）** | v3.1@.79 最终 APK 的 `ad_coupon` 通知（“恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！”）在设备上漏拦：独立复算 p_ad=.588247（title+body），低于 .79；应用已扫描（scanned=4）但判正常，非脚本/运行时错误。v4 增补 6 条（4 ad + 2 normal，原 269 逐条不动），v4.0 因全量 recall=.849558（<.85，TP96/FP0/TN162/FN17）被否决、未打包；v4.1 复算 ad_coupon=.940641 ≥.79、E2E DB `BLOCKED`（p=.9406409859657288），正常朋友恭喜中奖句 .039750 放行 | `emulator_e2e_final_v31/`（FAIL 现场）、`model_verify_v11_final_apk_v41.json`、`probe_e2e_v41_source.json`、`emulator_e2e_final_v41/db_dump.json` |
| QA-07 | WARN | 预期 | API 34 无 `RECEIVE_SENSITIVE_NOTIFICATIONS` AppOp，设置命令报 Unknown operation；非应用缺陷 | `result.json`；Android 15 才引入该 AppOp |
| QA-08 | P3 | 已修复（QA 脚本） | smoke 旧规则把“广告在首次轮询前被撤销”误判 UNVERIFIED；已改为“不在 dumpsys + DB BLOCKED → PASS，仍在才 FAIL” | `smoke_emulator.ps1`；r2b 20/0/0 |
| QA-09 | 观察 | — | 2 条历史记录的 model_version 显示 1.0.1（源于 APK 内旧 meta，见 QA-05）；源 meta 更新后需最终构建确认显示 1.0.0 | `db_matches.json`、`02_history.png` |
| QA-10 | 观察 | — | 成功加载模型时应用只静默成功、无显式 “loaded” 日志；QA 以无 fail-open + 模型推理结果落库 + BLOCKED 行为间接证明加载成功 | `logcat_app.txt`；建议 android-core 增加一条 info 日志便于运维 |

## 7. 通过 / 失败 / 未验证总览（v1-fp32 阶段）

**通过**
- 模型资产完整性、ONNX 契约（输入/输出/opset/dtype/shape/无量化算子/大小）、tokenizer 等价性与 19 项边界断言。
- fp32 指标与 model_meta 8 项一致性；AUC 0.9583、FPR 0.00625。
- 模拟器安装/启动/授权/四页 UI/正常通知放行/广告通知即拦即撤 + SQLite BLOCKED/无崩溃/Shizuku 降级。
- QA 脚本可复现、模型缺失时清晰失败（`verify_model.py` 退出码 2）、产物全量证据归档。

**失败**
- 模型质量验收 `recall>=0.85@0.78`（实际 0.3761）；hard_positive 2/35。属 v1-fp32 权重能力，v2 待复测。
- （已关闭）int8 Android 运行时 `ConvInteger`；旧 meta 指标不一致；APK 内旧 meta（最终构建需消除）。

**未验证 / 限制**
- Shizuku 真机授权路径（无 Shizuku 环境的模拟器仅验证了“未安装”降级状态与 UI 文案，未验证授权、受限设置、Shizuku binder 调用、Android 15+ 敏感通知权限）。
- 真实第三方应用通知与真实用户文本分布（仅 4 条 shell 通知；模型评测集为构造集）。
- 其他 Android 版本/厂商 ROM/物理机、低内存/后台杀进程/长时保活、电池白名单/自启动路径。
- 无障碍/通知读取在系统“勿扰/频道被禁/折叠通知”等边界下的行为。
- 实验室页面交互式离线判断（本次仅验证页面渲染与 Tab 文本，未自动化点击“离线判断”并核对结果展示；模型推理通过通知链路与独立 Python 评测验证）。
- Gradle 单测未由 QA 独立执行（lead 回报全绿，52 tests / 0 failures）。

## 8. 遗留风险（最终 v4.1）

1. **构造测试集局限**：`ml/test_cases.json` 现 275 条（v4 在末尾增补 4 ad + 2 normal；原 269 条逐条未改），仍为模板化/手工构造分布，非真实设备通知分布；无独立隐藏测试集。`v4.1@0.79` 全量 R=.929204 / FPR=.012346，但不代表线上分布。
2. **类别不均衡召回**：FN=8，其中 hard_positive 5/35（网易严选 .7654、快手 .6056、拼多多 .7773、京东 .3380、携程早鸟 .6706）、english_ad 3/20（job alerts .5238、Deal of the day .6130、VIP .7881）；hard_positive 召回 30/35、english_ad 17/20，仍是后续增强重点。
3. **误拦边界**：FP=2（normal_chat 小猫 .8429、hard_negative 广告预算 .7918）；阈值 0.79 对边际样本敏感，阈值调到 0.85 时 R=.8938/FPR=0、0.90 时 R=.8496 略低于验收线。
4. **泛化 / 过拟合**：QA-14 暴露模型对模板外措辞漏判；v4.1 修复了该 E2E 原句（探针 p_ad=.940641），但训练/评测仍同源风格，真实 App 通知/新广告话术泛化未验证。
5. **构建一致性**：本次最终 clean APK 已通过包内三项资产字节级校验；资产替换务必先写临时文件再原子替换，避免出现 v4.1 测试中“meta 与 onnx 短暂不同版本”的半写状态。
6. **运行时证据边界**：`cmd notification post` 以 `com.android.shell` 发布、默认监控全部应用故被分类，无法完全代表第三方 App 的重要性/分组/前台/常驻通知；判定依赖 DB 证据是因为撤销可能在首次 dumpsys 之前发生。
7. **未验证范围**：Shizuku 真机授权链路（模拟器仅验证“未安装”降级 UI/存活）；Android 15+ 敏感通知权限；其他 ROM/物理机/长时保活/性能与内存峰值；实验室页面交互式离线判断（仅验证渲染/Tab 文本）。
8. **API34 WARN**：`appops set … RECEIVE_SENSITIVE_NOTIFICATIONS` 返回 `Unknown operation string`（该 AppOp 为 Android 15 引入）；不影响通知使用权监听链路的实际拦截，需在 Android 15+ 镜像补测。

## 9. v2 独立复测记录（历史阶段）

### 9.1 v2 源资产（22:20:08/19 落盘，fp32）

| 文件 | 大小 | SHA256 | 说明 |
|---|---:|---|---|
| `ad_classifier.onnx` | 864,146 B | `343fde75234818ecf6bd7b84525f3b6bc44615aef07d4a5c06b375ca93b5622c` | fp32；ONNX checker / opset 17 / 输入 `input_ids` INT64 [1,160] / 输出 `logits` FLOAT [1,2] 均 PASS；无 int8 计算算子 |
| `vocab.json` | 13,462 B | `7acb161187624892436606105ded85a8ee07a761048d92cbc0f3b262b178d5be` | vocabSize 1226（契约新推荐 1000–3000 内） |
| `model_meta.json` | 705 B | `31361e38805b2bdd30b16ef0e8cd0fe7f30fc24c6bd2589bd883610aea53f14f` | version 1.0.0；quantization fp32；threshold 0.78；modelSha256/sizeBytes 一致 |

`verify_model.py` v4（源资产，不含 `--apk`）：**84 PASS / 1 FAIL / 0 WARN**（`scripts/qa/artifacts/model_verify_v4.json`）。
另对旧 APK（22:09:57）执行 `verify_model.py --apk`（`model_verify_v3_apk_stdout.txt`）：APK 内 3 项资产哈希均与当前源不匹配（旧 onnx 824,722B / vocab 11,771B / meta 861B），属预期（APK 尚未含 v2）。

### 9.2 v2 指标 @ 0.78（269 条：160 正常 / 109 广告）

| 指标 | 独立复算 | model_meta 声明 | 差值 | 容差 5e-4 |
|---|---|---|---|---|
| accuracy | 0.9479554 | 0.947955 | +3.9e-7 | PASS |
| precision | 0.9279279 | 0.927928 | -7.2e-8 | PASS |
| recall | 0.9449541 | 0.944954 | +1.3e-7 | PASS |
| F1 | 0.9363636 | 0.936364 | -3.6e-7 | PASS |
| macroF1 | 0.9461692 | 0.946169 | +2.4e-7 | PASS |
| FPR | 0.0500000 | 0.05 | 0 | PASS |
| FNR | 0.0550459 | 0.055046 | -1.3e-7 | PASS |
| AUC | 0.9776376 | 0.977638 | -3.9e-7 | PASS |

混淆矩阵：**TP=103，FP=8，TN=152，FN=6**。分类型广告召回：hard_positive 31/35、ad_push 27/28、ad_sms 26/26、english_ad 19/20。

**阈值扫描（v2）**

| 阈值 | TP/FP/TN/FN | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|
| 0.50 | 107/24/136/2 | 0.8168 | 0.9817 | 0.8917 | 0.1500 |
| 0.70 | 103/10/150/6 | 0.9115 | 0.9450 | 0.9279 | 0.0625 |
| 0.78（默认） | 103/8/152/6 | 0.9279 | 0.9450 | 0.9364 | 0.0500 |
| 0.79（best F1） | 103/7/153/6 | 0.9364 | 0.9450 | 0.9406 | 0.0438 |
| 0.80 | 101/6/154/8 | 0.9439 | 0.9266 | 0.9352 | 0.0375 |
| 0.85 | 97/6/154/12 | 0.9417 | 0.8899 | 0.9151 | 0.0375 |

**8 条正常误判 @0.78（高置信异常已定位为数据分布问题，见 QA-11）**
- normal_chat `妈妈 冰箱里给你留了汤，回来热一下就能喝。` p=.9615；`王老师 孩子最近上课很认真，这次数学小测进步挺大的。` p=.7861
- normal_sms `【豆瓣】你关注的小组「都市夜跑」有新回复，点击查看。` p=.98；`【知乎】你关注的「机器学习」话题下新增了 3 条回答。` p=.9538
- normal_schedule `日历 每周三晚上 7 点 瑜伽课，教练临时换成 Lily，课程时间不变。` p=.8556
- hard_negative `健身房教练 你上次问的年卡现在有活动，老会员推荐可以减 300，不过你确定要办的话我再帮你问。` p=.9242；`王经理 这个季度的广告投放预算砍了 15%，你把投放计划重新排一下。` p=.7969
- english_normal `Netflix: New episode of Your Show S8E1 is now available to stream.` p=.9083

**6 条广告漏判 @0.78**：hard_positive 快手手工挂面 .6107、携程昆明早鸟 .5356、Uber Eats ramen .2728、Airbnb Kyoto $89 .6051；ad_push 拼多多百亿补贴 iPhone .2841；english_ad Premium $0.99 .6883。

### 9.3 边界用例

19 项断言中 **18 PASS / 1 FAIL**；唯一 FAIL 为 `boundary.label.english_normal`：`Hey, are we still meeting for lunch tomorrow at noon?` p_ad=0.8007 → 判广告（期望正常，阈值 0.78）。其余空串/超长/URL/长数字/emoji/纯数字验证码/CJK 紧邻 URL/全角拉丁等全过。阈值 0.80 时该例 p_ad<0.80，可通过。

### 9.4 数据分布独立统计（QA，22:23）

对 `ml/data/{train,val,test}.jsonl`：
- train normal_chat 2,376 条 **全部含冒号（：或 :）**；val 236 条、test 237 条同样全部含冒号。curated normal_chat 为 `sender 文本` 空格格式（无冒号），构成格式分布差异。
- `点击查看`：train 487 条全部 label=1（ad_sms 249 / ad_push 233 / hard_positive 5）；val 52 条、test 52 条也全部 label=1。
- `新增了`、`有新回复`、`New episode`：train/val/test 均 **0 条**。
- 结论：v2 的 8 条正常 FP 与上述两个训练分布缺口一致；lead 已让 ai-model 做 v3（不动 curated test）修复格式分布、补社交内容更新 normal 家族与对话式促销 hard negative。

## 10. v3 / v3.1 独立复算记录（历史阶段）

### 10.1 v3 源资产（22:30:36/41 落盘，fp32）

| 文件 | 大小 | SHA256 | 说明 |
|---|---:|---|---|
| `ad_classifier.onnx` | 867,474 B | `5d0d9c64701513acc57baa2954b5dcdfe1596737477a6348359901ca0ba70486` | fp32；ONNX checker / opset 17 / 输入 `input_ids` INT64 [1,160] / 输出 `logits` FLOAT [1,2] 全 PASS；无 int8 计算算子 |
| `vocab.json` | 13,604 B | `cbd2cd1dbab3149e…`（完整值见 `model_verify_v5_v3.json`） | vocabSize 1239（契约推荐 1000–3000 内） |
| `model_meta.json` | 708 B | `72d4d0eb30c7ddba…`（完整值见 `model_verify_v5_v3.json`） | version 1.0.0；quantization fp32；threshold 0.78；modelSha256/sizeBytes 一致 |

`verify_model.py`（源资产，不含 `--apk`）：**85 PASS / 0 FAIL / 0 WARN，exit 0**（`scripts/qa/artifacts/model_verify_v5_v3.json`、`model_verify_v5_v3_stdout.txt`）。

### 10.2 v3 指标 @ 0.78（269 条：160 正常 / 109 广告）

| 指标 | 独立复算 | model_meta 声明 | 差值 | 容差 5e-4 |
|---|---|---|---|---|
| accuracy | 0.9628253 | 0.962825 | +2.8e-7 | PASS |
| precision | 0.9900990 | 0.990099 | +9.9e-9 | PASS |
| recall | 0.9174312 | 0.917431 | +1.9e-7 | PASS |
| F1 | 0.9523810 | 0.952381 | -4.8e-8 | PASS |
| macroF1 | 0.9609466 | 0.960947 | -4.3e-7 | PASS |
| FPR | 0.0062500 | 0.00625 | 0 | PASS |
| FNR | 0.0825688 | 0.082569 | -1.9e-7 | PASS |
| AUC | 0.9968463 | 0.996846 | +3.3e-7 | PASS |

混淆矩阵：**TP=100，FP=1，TN=159，FN=9**。分类型广告召回：hard_positive 32/35、ad_push 27/28、ad_sms 25/26、english_ad 16/20。

**阈值扫描（v3）**

| 阈值 | TP/FP/TN/FN | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|
| 0.50 | 108/11/149/1 | 0.9076 | 0.9908 | 0.9474 | 0.0688 |
| 0.59（best F1） | 108/5/155/1 | 0.9558 | 0.9908 | 0.9730 | 0.0313 |
| 0.70 | 103/2/158/6 | 0.9810 | 0.9450 | 0.9626 | 0.0125 |
| 0.78（默认） | 100/1/159/9 | 0.9901 | 0.9174 | 0.9524 | 0.0063 |
| 0.80 | 99/1/159/10 | 0.9900 | 0.9083 | 0.9474 | 0.0063 |
| 0.85 | 93/1/159/16 | 0.9894 | 0.8532 | 0.9163 | 0.0063 |

默认 0.78 已满足全部验收（recall≥0.85、FPR≤0.05），无需调阈值；0.59 虽然 F1/recall 更高且 FPR 仍 ≤0.05，但 precision 降至 0.9558，作为产品权衡项记录。

**唯一正常 FP @0.78**：`english_normal` — `Your prescription is ready for pickup at Walgreens, 123 Main Street.` p_ad=0.8562（药房取药提醒被误判，安全敏感误拦，QA-13）。

**9 条广告漏判 @0.78**：
- hard_positive：星巴克生日月 `.7191`、携程昆明早鸟 `.3103`、Duolingo streak `.6399`
- ad_sms：惠选 Final Sale `.5987`
- ad_push：拼多多百亿补贴 `.6286`
- english_ad：Members save more `.7386`、free trial `.6420`、VIP club `.7764`、new season collection `.6893`

### 10.3 边界用例与 v2→v3 对比

- v3 全部边界断言通过；v2 失败的 `english_normal`（`Hey, are we still meeting for lunch tomorrow at noon?`）**p_ad 从 0.8007 降至 0.1120**；其余边界正常样本最高 p_ad 为空串/纯数字 OTP 的 0.5080（低于 0.78）。
- v2 的 8 条正常误判在 v3 **全部消失**：豆瓣/知乎/Netflix/妈妈留汤/王老师/瑜伽课/健身房教练/王经理均不再误判；FPR 从 .05 降至 .00625，precision 从 .9279 升至 .9901。
- 训练数据修复复核：v3 train normal_chat 2,315 条中冒号 824 条（不再 100%）；`点击查看` train 中广告 559 / 正常 261；`新增了/有新回复/New episode` train 384 条全部正常（normal_sms 266 / english_normal 118）；curated 269 条未改动。

### 10.4 v3.1 定向复测（药房正常族补充）

资产（22:41:04/10 落盘）：ONNX 867,218 B，SHA256 `6f3d0354bf853ff9bed72f5b9c447b4d6b12e31dae93a04c546b35e9feac3c07`；vocab 13,593 B / 1238 tokens；meta 708 B，fp32，threshold 0.78，version 1.0.0（完整哈希见 `model_verify_v6_v31.json`）。`verify_model.py`：**85 PASS / 0 FAIL / 0 WARN，exit 0**。

| 指标 | v3 | v3.1 | 说明 |
|---|---|---|---|
| TP / FP / TN / FN | 100 / 1 / 159 / 9 | 100 / 1 / 159 / 9 | 全局矩阵不变 |
| accuracy | 0.962825 | 0.962825 | 持平 |
| precision | 0.990099 | 0.990099 | 持平 |
| recall | 0.917431 | 0.917431 | 持平（≥0.85） |
| F1 | 0.952381 | 0.952381 | 持平 |
| FPR | 0.00625 | 0.00625 | 持平（≤0.05） |
| AUC | 0.996846 | **0.997133** | 略升；与 meta 差 2.8e-8 |
| 边界 english_normal p_ad | 0.1120 | 0.0900 | 全过 |
| 分类型召回 | hard_positive 32/35、ad_push 27/28、ad_sms 25/26、english_ad 16/20 | hard_positive **34/35**、ad_push 27/28、ad_sms **26/26**、english_ad **13/20** | 英文广告召回下降 |

- **Walgreens 药房 FP 修复确认**：`Your prescription is ready for pickup at Walgreens, 123 Main Street.` p_ad 从 .8562 降至 .0839，判正常。
- **新唯一 FP @0.78**：hard_negative `爸爸 家里的空调坏了，我看网上这几天有以旧换新补贴，周末陪我去看看？` p_ad=0.7842（仅超阈值 0.0042，边际误判）。
- **9 条 FN**：携程早鸟（hard_positive .3261）、拼多多百亿补贴（ad_push .7497）、7 条 english_ad（.4620–.7671：bonus points、waitlist、job alerts、free trial、deal of the day、VIP club、new season invite）。
- 阈值扫描（v3.1）：0.50 → R .9817/FPR .0375；0.70 → R .9541/FPR .0125；0.78 → R .9174/FPR .00625；**0.79 → R .9174 / FPR 0 / P 1.0 / F1 .9569**；0.80 → R .9083 / FPR 0；0.85 → R .8532 / FPR 0。默认 0.78 满足验收；0.79 可作为零误拦候选由产品决策。

### 10.5 最终决策：v3.1 权重 + 默认阈值 0.79（2026-12-21 22:44 lead 决定）

**决策**：权重不变（不重训），Kotlin 默认阈值（AppSettings / Repository / ViewModel / OnnxAdClassifier / AdDecision / SettingsScreen 文案）、`docs/CONTRACTS.md`、README 与 `AdDecisionTest` 默认值断言统一改为 **0.79**；ai-model 重刷 meta/metrics/threshold_scan。**理由**：0.79 在 curated 269 条上 R .917431 与 0.78 持平，但 FPR 从 0.00625 降至 0、precision 从 .990099 升至 1.0、F1 从 .952381 升至 .956938；0.78 下唯一 FP 是“爸爸…以旧换新补贴” p_ad=.7842，被 0.79 排除。lead 报告 val 上 0.79 为 R .9098 / FPR .005 / F1 .9511（0.78 为 .9165/.0068/.9541），生成 test 上 R .876 / FPR .0018，仍远高于验收线。

**QA 脚本调整**：`verify_model.py --threshold` 默认改为 `None`，阈值从 `model_meta.threshold` 读取（缺失回退 0.79）；验收检查名动态为 `acceptance_recall_ge_0.85@{thr}` / `acceptance_fpr_le_0.05@{thr}`，不再硬编码 0.78；per-case 输出 `pred` 与 `pred@<thr>`；新增 `meta_threshold_equals_metrics_threshold`、`primary_threshold_is_meta_threshold`。全脚本已无 `0.78` 字面量。

**v3.1@0.79 最终源资产（meta 22:43:50 刷新后）**

| 文件 | 大小 | SHA256 |
|---|---:|---|
| `ad_classifier.onnx` | 867,218 B | `6f3d0354bf853ff9bed72f5b9c447b4d6b12e31dae93a04c546b35e9feac3c07` |
| `vocab.json` | 13,593 B | `fa531808056d5f448426d5375f6e539eabb38e1ec0e4ee6f9323cac0bfb7a2de` |
| `model_meta.json` | 699 B | `92a63337c7029ff8f198a647c4af3b2540c6d3894ba507664fa80580884d6477`（threshold .79；metrics.threshold .79；version 1.0.0；quantization fp32；vocabSize 1238） |

`verify_model.py`（默认读 meta 阈值，源资产）：**87 PASS / 0 FAIL / 0 WARN，exit 0**（`scripts/qa/artifacts/model_verify_v7_final_source.json`、`model_verify_v7_final_source_stdout.txt`）。

| 指标 @0.79 | 独立复算 | model_meta 声明 | 差值 | 容差 5e-4 |
|---|---|---|---|---|
| accuracy | 0.9665428 | 0.966543 | -1.9e-7 | PASS |
| precision | 1.0000000 | 1.0 | 0 | PASS |
| recall | 0.9174312 | 0.917431 | +1.9e-7 | PASS |
| F1 | 0.9569378 | 0.956938 | -2.2e-7 | PASS |
| macroF1 | 0.9647907 | 0.964791 | -2.6e-7 | PASS |
| FPR | 0.0000000 | 0.0 | 0 | PASS |
| FNR | 0.0825688 | 0.082569 | -1.9e-7 | PASS |
| AUC | 0.9971330 | 0.997133 | +2.8e-8 | PASS |

混淆矩阵：**TP=100，FP=0，TN=160，FN=9**。与 v3.1@0.78 相比，唯一 FP（hard_negative 空调以旧换新 .7842）被阈值 0.79 正确判为正常；FN 仍为 9 条（携程早鸟 1、拼多多百亿补贴 1、english_ad 7 条）。分类型召回：hard_positive 34/35、ad_push 27/28、ad_sms 26/26、english_ad 13/20。边界用例全过，正常样本最大 p_ad=.5217 < .79。

## 11. 最终 APK / E2E / 独立单测记录

### 11.1 v3.1@0.79 clean APK（22:46:40，历史记录，已被 v4.1 取代）

| 项 | 结果 |
|---|---|
| APK | `app/build/outputs/apk/debug/app-debug.apk`，68,972,162 B，mtime 22:46:40，SHA256 `8607a02d8ded897e2ce1b64e0e43887671a00dd5c2f449667b67d0b89e4bb591` |
| 快照 | `scripts/qa/artifacts/e2e_final_v31/app-debug.apk`（sha 同上） |
| APK 内资产 + 源复算 | `verify_model.py --apk` → **90 PASS / 0 FAIL / 0 WARN，exit 0**；三项 APK 内资产与源**字节级一致**（`same=True`）：onnx 867,218 B `6f3d0354…c3c07`、vocab 13,593 B `fa531808…a2de`、meta 699 B `92a63337…d6477`；指标同 §10.5。证据：`model_verify_v8_final_apk.json`、`model_verify_v8_final_apk_stdout.txt` |
| 独立单测（首次） | `gradle.bat --no-daemon testDebugUnitTest` 16s `BUILD SUCCESSFUL`，但 `:app:testDebugUnitTest FROM-CACHE`（仅为缓存恢复，**不作为独立执行结果**）。日志：`gradle_unit_test_final.txt` |
| 独立单测（强制重跑） | `--no-daemon testDebugUnitTest --rerun-tasks` → **BUILD SUCCESSFUL in 53s，24 actionable tasks: 24 executed**；XML 7 suites **52 tests / 0 failures / 0 errors / 0 skipped**。日志：`gradle_unit_test_final_rerun.txt`。套件：TextTokenizerTest 7、FeedbackExporterTest 4、AdDecisionTest 5、NotificationPolicyTest 5、ShizukuCommandsTest 6、NotificationPolicyQaTest 14、TextTokenizerQaTest 11 |
| 最终 E2E（APK 快照，mrr2 API34） | **19 PASS / 1 FAIL / 0 UNVERIFIED / 1 WARN**（FAIL=QA-14，见下）；证据目录 `scripts/qa/artifacts/emulator_e2e_final_v31/`（`result.json`、`db_dump.json`、`db_matches.json`、`logcat.txt`、`logcat_app.txt`、`ui_*.xml`、`01_home.png`、`02_lab.png`、`02_history.png`、`02_settings.png`、`02_home2.png`），汇总 stdout `scripts/qa/artifacts/emulator_e2e_final_v31_stdout.txt` |

**E2E 明细（v3.1 APK）**

- 安装（Streamed Install Success）、`pm clear`、通知使用权授予、MainActivity 启动并前台、通知监听服务存活：PASS；四页 UI 节点 52 / 56 / 53 / 50；无 `FATAL EXCEPTION`（0 行）；Shizuku 包不存在时首页显示“Shizuku 未安装”、应用存活并正常处理通知：PASS。
- 通知探针（原始 4 条）：`normal_lunch` 放行 PASS（4.2s 仍在）；`normal_otp` 放行 PASS；`ad_promo` 首次轮询前已取消，SQLite 有 `history` 行 `action=BLOCKED` → PASS（释放首轮竞态后的 DB 关联）；**`ad_coupon` FAIL：通知在 19.4s 内一直存在**。
- SQLite：`daily_stats scanned=4 blocked=1`；`history` 1 行 `package=com.android.shell`、`title=限时特惠`、`text=【幸福购】双十二狂欢盛典…`、`ad_probability=0.9709460139274597`、`action=BLOCKED`、`reason=AI 判定为广告营销 (p=0.97)`、`model_version=1.0.0`。
- 独立复算：`ad_promo`（title+body）p_ad=**0.970946**（与设备 DB 一致）；`ad_coupon`（标题“恭喜中奖”，正文“恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！”）p_ad=**0.588247**（title+body）、0.615274（仅正文）——**低于 0.79 阈值**，与应用“已扫描（scanned=4）但判正常、不写 blocked history”的行为一致。
- logcat：无模型加载失败、无推理异常、无崩溃；模型为 v3.1 fp32 资产（无 ConvInteger）。
- 设置页：`ui_settings.xml` 与 `02_settings.png` 显示“当前阈值 0.79”“默认值 0.79”；监控全部应用开启、白名单 0 个。首页 UI 截图 `01_home.png` / `02_home2.png`。
- **WARN（API34 已知限制）**：`adb shell cmd appops set … RECEIVE_SENSITIVE_NOTIFICATIONS allow` 返回 `Error: Unknown operation string`；无法在 API34 模拟器验证该 AppOp，应用仍能通过 `cmd notification allow_listener` + 通知使用权实际收到 shell 通知（DB scanned=4 证明监听生效）。真机 Android 15+ 需另行验证。
- **未验证**：Shizuku 真实授权路径（模拟器无 Shizuku）；第三方真实 App 通知（探针均为 `com.android.shell` 包名）；物理机/其他 ROM；无障碍/电池白名单长时保活。

**QA-14（新增，P1，模型泛化漏拦，阻断最终 E2E 全绿）**

- 现象：`ad_coupon` 通知（自然广告文案，无品牌前缀、口语化“获得…优惠券、今日领取立减、回复1立即参与活动”）在设备上未被拦截；独立复算 p_ad=.588247 < .79，应用行为与模型一致，属真实模型漏判，非脚本/运行时问题。
- 定位：该句不在 269 条 curated 用例中；训练集券类模板以“【品牌】您有一张…无门槛券待领取…回复1…”为主，模型对模板外措辞泛化不足。仅降低阈值到 ≤.58 会摧毁 FPR，不可取。
- 处置：lead 已决定做 v4 小步增补（保留原 269 条 curated 逐字不变，末尾新增 4 条 ad + 2 条 normal，重训后仍用 0.79；E2E 原句只做离线探针、不写入训练/测试）。QA 在最终 E2E 脚本原 4 条通知之后追加 1 条 normal“朋友恭喜中奖”用例（标题“周末聚餐”，正文“听说你中奖了，恭喜！周末有空一起吃饭吗？”，expect=allowed），原 4 条通知逐字未改。
- 状态：**已关闭（v4.1，见 §11.2–§11.5）**；v3.1 历史记录保持 19 PASS / 1 FAIL，作为缺陷现场保留；v4.1 最终 E2E 为 21 PASS / 0 FAIL / 0 UNVERIFIED。

### 11.2 QA-14 定位与 v4.0 否决（23:00–23:08）

- **QA-14 定位**：v3.1 APK 的 `ad_coupon` 标题“恭喜中奖”、正文“恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！”；独立复算 p_ad=**.588247**（title+body）、.615274（仅正文），低于 .79。设备 `daily_stats scanned=4 blocked=1`，仅 promo 入库；应用已收到通知但判正常，无模型加载失败/崩溃，属真实模型泛化漏判。变体探查：无品牌“恭喜您获得…” .588–.684 仍漏，带品牌“【幸福购】您有一张…” .9417 可拦，老客户回馈 .8913 可拦，“会员积分已到账，点击查看详情” .1718，正常朋友恭喜 .3902。
- **v4 数据集决策**：原 269 条 curated 逐条逐字不改，末尾新增 6 条（4 ad + 2 normal），共 275 条；E2E 原句不入训练/测试，只作离线探针；阈值保持 0.79。
- **v4.0（23:02:44/53，被否决、未打包）**：onnx 871,058 B，vocab 13,758 B（1253 tokens），meta 698 B。独立复算 `model_verify_v9_v4.json`：**86 PASS / 1 FAIL / 0 WARN**，TP96 / FP0 / TN162 / FN17，recall **.849558 < .85**（仅差 1 个 TP），accuracy .938182、precision 1.0、F1 .918660；hard_positive 召回由 34/35 降至 26/35，english_ad 7 FN（english_ad 13/20）；新 6 条全部正确（4 ad .9705–.9843，2 normal .0339/.1181）；E2E 探针 ad_coupon .877556、ad_promo .981575、正常 3 条 .0155–.1237。降阈值至 .75–.78 可恢复 R≥.85 但会破坏 FPR 余量，lead 明确不降阈值。**处置：否决 v4.0，继续 v4.1。**

### 11.3 v4.1 最终源资产与独立复算（23:09:33/39 落盘）

| 文件 | 大小 | SHA256 | 说明 |
|---|---:|---|---|
| `app/src/main/assets/ai/ad_classifier.onnx` | 870,034 B | `069fbdebb681a0b37f95da088cc29afc5b66d0ac68a4b7eb20dec723403be5e2` | fp32；onnx checker 通过；ai.onnx opset 17；ir_version 8；输入 `input_ids` INT64 [1,160]；输出 `logits` FLOAT [1,2]；54 nodes；无 int8 计算算子 / 无 int8 initializer |
| `app/src/main/assets/ai/vocab.json` | 13,714 B | `f6ca0cd4ddc0f3dfc2c60a5ce88b991e97c19b3e8173bbcceee616e6776e1e69` | vocabSize 1,249（契约推荐 1000–3000 内） |
| `app/src/main/assets/ai/model_meta.json` | 709 B | `d6377dc977731a139da702684f07a2c35227523ae4463abf2c6b1a789dd7465e` | version 1.0.0；quantization fp32；threshold 0.79；testSamples 275；modelSha256/sizeBytes 一致 |

源资产验证：`scripts/qa/artifacts/model_verify_v10_v41_source.json`（stdout `model_verify_v10_v41_source_stdout.txt`），**89 PASS / 0 FAIL / 0 WARN，exit 0**。  
推理：ONNX Runtime 1.32.0 CPUExecutionProvider，275 条全部成功、0 error；总 144.53 ms、均值 0.526 ms/条。测试集：275 条（正常 162 / 广告 113），类别分布 `normal_otp` 等正常类与 `hard_positive`、`ad_sms`、`ad_push`、`english_ad` 广告类。  
（注：23:09:35 一次复算撞上 v4.1 写入中间态——meta 仍为 v4.0——报 11 项一致性 FAIL；meta 更新后重跑 89/0/0，中间态不计入结论。）

**主指标 @0.79（275 条：162 正常 / 113 广告）**

| 指标 | 独立复算 | model_meta 声明 | 差值 | 容差 5e-4 |
|---|---|---|---|---|
| accuracy | 0.9636364 | 0.963636 | +3.6e-7 | PASS |
| precision | 0.9813084 | 0.981308 | +4.1e-7 | PASS |
| recall | 0.9292035 | 0.929204 | -4.6e-7 | PASS |
| F1 | 0.9545455 | 0.954545 | +4.5e-7 | PASS |
| macroF1 | 0.9621212 | 0.962121 | +2.1e-7 | PASS |
| FPR | 0.0123457 | 0.012346 | -3.2e-7 | PASS |
| FNR | 0.0707965 | 0.070796 | +4.6e-7 | PASS |
| AUC | 0.9983066 | 0.998307 | -4.3e-7 | PASS |

- **混淆矩阵**：TP=105，FP=2，TN=160，FN=8（广告召回 105/113，正常放行 160/162）。
- **原 269 条回归**：TP101 / FP2 / TN158 / FN8，recall 0.926606（≥.85）、FPR 0.0125（≤.05）、precision 0.980583、F1 0.952830；原 269 逐条一致（`diff=0`）。
- **分类型广告召回**：`ad_push` 28/28、`ad_sms` 30/30、`hard_positive` **30/35**、`english_ad` **17/20**。
- **FP（2 条）**：normal_chat `闺蜜 我跟你说，今天路上遇到一只超可爱的小猫，拍了照片给你看。` p_ad=.8429；hard_negative `王经理 这个季度的广告投放预算砍了 15%，你把投放计划重新排一下。` p_ad=.7918。
- **FN（8 条）**：hard_positive 5 条——网易严选床品 .7654、快手手工挂面 .6056、拼多多苹果 .7773、京东旧手机估价 .3380、携程昆明早鸟 .6706；english_ad 3 条——job alerts .5238、Deal of the day .6130、VIP club .7881。

**阈值扫描（v4.1，275 条）**

| 阈值 | TP/FP/TN/FN | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|
| 0.50 | 112/4/158/1 | .9655 | .9911 | .9782 | .0247 |
| 0.60 | 111/4/158/2 | .9652 | .9823 | .9737 | .0247 |
| 0.70 | 108/2/160/5 | .9818 | .9558 | .9686 | .0123 |
| 0.78 | 106/2/160/7 | .9815 | .9381 | .9593 | .0123 |
| **0.79（默认）** | **105/2/160/8** | **.9813** | **.9292** | **.9545** | **.0123** |
| 0.80 | 104/1/161/9 | .9905 | .9204 | .9541 | .0062 |
| 0.85 | 101/0/162/12 | 1.0 | .8938 | .9439 | 0 |
| 0.90 | 96/0/162/17 | 1.0 | .8496 | .9187 | 0 |

**边界用例（13 项）全部 PASS**：空串 p_ad=.4787（正常）、超长（截断 160，tokenization 正常）、仅 URL .4787、长数字 .0062、emoji .0302、英文正常句 .0246（正常）、纯数字验证码 .4787、空白/符号 .0066、全角拉丁 .3902、CJK 紧邻 URL .9033、阿拉伯-印度数字 .1596、NEL 空白 .4612、广告短信样例 .9978；正常样本最大 p_ad=.5217 < .79。tokenizer 等价性与边界断言覆盖空串、超长、URL、长数字、emoji、英文、纯数字 OTP、空白、全角、Unicode 数字/空白等。

**E2E 原句离线探针（`scripts/qa/probe_e2e_cases.py`，门禁：广告 p_ad≥.85、正常 < .79）**：`ad_promo` .997821、`ad_coupon` .940641、`normal_lunch` .048689、`normal_otp` .006460、`normal_friend_congrats` .039750 —— **5/5 PASS**（`probe_e2e_v41_source.json`）。

### 11.4 最终 clean APK 与独立单测

| 项 | 结果 |
|---|---|
| APK | `app/build/outputs/apk/debug/app-debug.apk`，**68,974,270 B**，mtime 2026-12-21 23:11:18，SHA256 `0f4640fd04058c9a0c30cb934c4f115e69e25650d54e9ef7e03a5f2c2accc82a`；快照 `scripts/qa/artifacts/e2e_final_v41/app-debug.apk`（sha 相同） |
| APK 资产 + 源复算 | `verify_model.py --apk`（默认读 meta 阈值 0.79）：**92 PASS / 0 FAIL / 0 WARN，exit 0**；三项资产包内/源字节级一致（onnx 870,034B `069f…e5e2`、vocab 13,714B `f6ca…1e69`、meta 709B `d637…465e`，`matchesSource=true`）；指标同 §11.3。证据：`model_verify_v11_final_apk_v41.json`、`model_verify_v11_final_apk_v41_stdout.txt` |
| 独立单测 | lead 确认 Gradle 空闲后，QA 执行 `.tools/gradle-8.7/bin/gradle.bat --no-daemon testDebugUnitTest --rerun-tasks`：**BUILD SUCCESSFUL in 56s，24 actionable tasks: 24 executed**；XML 汇总 **7 suites / 52 tests / 0 failures / 0 errors / 0 skipped**。日志：`scripts/qa/artifacts/gradle_unit_test_final_v41_rerun.txt` |
| 单测套件明细 | `TextTokenizerTest` 7、`FeedbackExporterTest` 4、`AdDecisionTest` 5、`NotificationPolicyTest` 5、`ShizukuCommandsTest` 6、`NotificationPolicyQaTest` 14、`TextTokenizerQaTest` 11 |
| 备注 | 更早一轮 `testDebugUnitTest` 仅 `FROM-CACHE`（16s）不作为独立执行结果；`--rerun-tasks` 已强制实际执行。QA 未并发运行 Gradle，未修改生产代码 / Gradle / Manifest |

### 11.5 最终模拟器端到端（mrr2 / Android 14 API34 / headless）

证据目录：`scripts/qa/artifacts/emulator_e2e_final_v41/`；汇总 stdout：`scripts/qa/artifacts/emulator_e2e_final_v41_stdout.txt`。  
**汇总：21 PASS / 0 FAIL / 0 UNVERIFIED / 1 WARN（API34 预期） / 2 INFO。**

| 检查 | 结果 | 证据 |
|---|---|---|
| APK 安装 / `pm clear` / 通知使用权 / MainActivity 启动前台 / 监听服务存活 | PASS | `result.json`：`apk_install`、`app_data_cleared`、`listener_granted_settings`、`main_activity_launch`、`main_activity_foreground`、`listener_live_service` |
| 首页关键文本（ADeona、保护中、Shizuku 未安装、通知使用权已连接） | PASS（52 nodes）；Shizuku 降级存活 PASS | `ui_home.xml`、`01_home.png`、`result.json` |
| `normal_lunch`（正常午休提醒） | PASS：4200 ms 后仍 present | `result.json` / `notifications[]` |
| `normal_otp`（正常验证码 482913） | PASS：4200 ms 后仍 present | 同上 |
| `normal_friend_congrats`（标题“周末聚餐”，正文“听说你中奖了，恭喜！周末有空一起吃饭吗？”，新增正常探针） | PASS：4200 ms 后仍 present | 同上 |
| `ad_promo`（限时特惠，含 URL/促销词） | PASS：首次轮询前已撤销；SQLite `history` id=1 `package=com.android.shell`、`title=限时特惠`、`ad_probability=0.9978211522102356`、`action=BLOCKED`、`reason=AI 判定为广告营销 (p=1.00)`、`model_version=1.0.0` | `db_dump.json`、`db_matches.json` |
| `ad_coupon`（恭喜中奖，回复 1 参与） | PASS：首次轮询前已撤销；`history` id=2 `ad_probability=0.9406409859657288`、`action=BLOCKED`、`reason=AI 判定为广告营销 (p=0.94)`、`model_version=1.0.0` | 同上 |
| SQLite 全表 | PASS：表 `android_metadata,daily_stats,history`；`daily_stats`：`day=2026-12-21, scanned=5, blocked=2`；`history` 2 行均 `BLOCKED`；3 条正常通知未入库（按设计 `storeAllowedHistory=false`） | `db_dump.json` |
| logcat / 运行时 | PASS：`FATAL EXCEPTION` 0 行；`模型加载失败` / `模型未就绪` / `fail-open` / `OrtException` 0 行；无崩溃 | `logcat.txt`、`logcat_app.txt` |
| 四页 UI 往返 | PASS：首页 52 / 实验室 56 / 记录 68（2 条拦截记录）/ 设置 50 / 返回首页 52 节点 | `ui_*.xml`、`01_home.png`、`02_lab.png`、`02_history.png`、`02_settings.png`、`02_home2.png` |
| 设置页阈值与配置 | PASS（目视 + XML）：显示“当前阈值 **0.79**”“默认值 **0.79**”；监控全部应用开启；应用白名单已选 0 个 | `ui_settings.xml`、`02_settings.png`（sha256 `b2efcfce6acd459ee09ba01c5451700331580cde04b8c605b38ad351b3ff72dc`） |
| `RECEIVE_SENSITIVE_NOTIFICATIONS` AppOp | WARN：`adb shell cmd appops set …` 返回 `Error: Unknown operation string: RECEIVE_SENSITIVE_NOTIFICATIONS`；API34 无此 AppOp（Android 15 引入），非应用缺陷；通知监听实际生效（scanned=5） | `result.json` |

**对 v3.1 E2E 的修复闭环**：v3.1 `ad_coupon` 持续存在 19.4s 未拦、DB blocked=1（§11.1，QA-14）；v4.1 同文案探针 p_ad 从 .588247 提升至 **.940641**，设备 DB 对应行 p=.9406409859657288、`BLOCKED`，通知在首次 dumpsys 前已撤销；正常“朋友恭喜中奖”句 p_ad .039750 且在 dumpsys 保留 4200ms。**QA-14 关闭。**

### 11.6 最终通过 / 失败 / 未验证清单

**通过**
- 模型资产完整性、ONNX 契约（输入/输出/opset/dtype/shape/无量化算子/大小）、tokenizer 等价性、13 项边界断言。
- v4.1 主指标与 meta 8 项一致（差值 <5e-7）；全量 275 条与原始 269 条回归均通过；原 269 条逐条未改。
- 阈值 0.79 验收：recall .929204 ≥ .85、FPR .012346 ≤ .05；AUC .998307。
- 最终 clean APK 包内 onnx/vocab/meta 与源字节一致；`verify_model.py --apk` 92 PASS / 0 FAIL / 0 WARN。
- 独立 Gradle 强制重跑：52 tests / 0 failures / 0 errors / 0 skipped（7 suites，56s）。
- 模拟器 E2E：21 PASS / 0 FAIL / 0 UNVERIFIED；1 WARN 为 API34 appops 预期。
- 5 条通知：3 条正常保留 4.2s；2 条广告通知撤销且 SQLite `BLOCKED`（p=.997821 / .940641）；`daily_stats scanned=5 blocked=2`；`model_version=1.0.0`。
- UI 四页、设置页 0.79 / 默认值 0.79 / 监控全部应用 / 白名单 0；首页 Shizuku 未安装降级；无 FATAL / fail-open / OrtException。
- QA 脚本可复现：模型缺失时 `verify_model.py` 退出码 2 并列出缺失文件；阈值从 meta 读取；`--apk` 可验证包内资产；证据 JSON/日志/截图全归档。

**失败**
- 最终范围 **无**。历史失败均已修复并复测关闭：QA-01（正则崩溃）、QA-02（int8 ConvInteger / fail-open）、QA-03（v1-fp32 recall .3761）、QA-04（fp32 meta 不一致）、QA-05（APK 内旧 meta）、QA-11（v2 数据分布 FP）、QA-12（v2 english_normal 边界）、QA-14（v3.1 ad_coupon 漏拦）；v4.0 因 recall .849558（<.85）被否决未交付。

**未验证 / 限制**
- Shizuku 真机授权路径（无 Shizuku 的模拟器仅验证“未安装”降级 UI/进程存活；未验证授权、受限设置、binder 调用）。
- Android 15+ 敏感通知权限/AppOp；其他 Android 版本、厂商 ROM、物理机。
- 真实第三方 App 通知与真实用户分布（本轮 5 条均为 `com.android.shell`；评测集为构造集）。
- 无障碍/电池白名单授权后的长时保活、后台杀进程、低内存、折叠/勿扰/频道禁用通知。
- 实验室页面交互式离线判断（仅验证渲染与 Tab 文本，未自动化点击“离线判断”）。
- 设备端推理延迟/内存峰值（Python CPU 侧 275 条总 144.53ms、均值 0.526ms，仅作参考）。

### 11.7 最终结论

**v4.1@0.79 在本次 QA 验收范围内通过。** 模型、APK、独立单测与模拟器端到端证据一致，无未关闭阻断项；可交付的残余风险主要是构造测试集泛化、hard_positive/english_ad 召回缺口、阈值 0.79 的边际误拦/漏判、以及模拟器未覆盖的真机 Shizuku/Android 15+/长时运行路径（见 §8）。

## 12. 后续迭代验收：常驻防护修复 + 漏拦导出（最终 APK 01DE11…）

- **最终被测 APK**：69,333,698 B，mtime 2026-12-22 01:15:21，SHA256 `01DE11BE98C7D2B66B38DEF12B52F240475498B85B47A67347E6FFC2523A77FC`；快照 `scripts/qa/artifacts/feature_v2_g02/app-debug.apk`；AVD `mrr2`（API 34，emulator-5554）。
- **前一轮 APK**：69,333,551 B，mtime 00:48:42，SHA256 `C2E890D05529F0E4210CE8F74A6E5A5D30461AF1C9441A977284FE48410BE080`（快照 `scripts/qa/artifacts/feature_v2/app-debug.apk`）；承载 QA-G01、权限拒绝、清空历史、DB 升级、200 上限等完整矩阵证据，并发现 QA-G02。
- 本轮独立模型/APK 资产校验：两版 APK 的 `verify_model.py --apk` 均 **92 PASS / 0 FAIL / 0 WARN**，包内 ONNX/vocab/meta 与源字节一致，指标同 v4.1@0.79（275 条：TP105 FP2 TN160 FN8，recall .929204，FPR .012346）。完整证据见 `scripts/qa/artifacts/feature_v2/report.md`、`scripts/qa/artifacts/feature_v2/`（C2E890）与 `scripts/qa/artifacts/feature_v2_g02/`（01DE11）。
- 下表完整矩阵采集于 C2E890（按 lead/ui-compose 说明，最终 APK 与其仅 MIME 一行差异）；最终 APK `01DE11…` 按 lead 要求重新执行了 SAF 导出并清空全流程与基本启动/无 FATAL 检查，结果见 SAF 行与 §12 末段。

| 项目 | 结果 | 关键证据 |
|---|---|---|
| QA-G01 修复：首次授权 listener 后状态刷新 | **PASS（关闭）**：t=171/275 ms 仍等待，**t=370 ms** 显示“通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 0 条”，未切回 Activity | `g01_initial_allow_timeline.json`、`g01_initial_allow_logcat.txt` |
| QA-G01：disallow → allow | **PASS**：disallow 后“等待通知监听连接”；再 allow 后 **t=571 ms** 恢复就绪文案 | `g01_disallow_allow_timeline.json`、`g01_disallow_allow_logcat.txt` |
| 通知权限拒绝降级 / 重新授权恢复（C2E890 复验） | **PASS**：`granted=false` 时 GuardService 存活、应用无活跃通知记录、首页“保护中”与“通知使用权已生效”；`pm grant` + 重启后 guard 通知 id=1001 恢复；无 FATAL / 模型失败 | `v2_deny_*`、`12_deny_home.png`、`v2_restore_*`、`13_restore_home.png` |
| 放行通知进入“未拦截”列表 | **PASS**：3 正常 + 1 广告 → scanned=4、blocked=1；`allowed_recent` id=1/2/3 p=.048689/.006460/.039750；`history` id=1 广告 BLOCKED p=.940641；UI“已拦截 1 条 · 未拦截 3 条” | `phase_a_db.json`、`phase_a_adeona.db*`、`ui_04_passed.xml` |
| 标记 / 取消 / 再标记漏拦 | **PASS**：标记 id=3 生成 246 B/1 行合法 JSONL（text/label=1/source=missed_ad/app/package/score/timestamp/model_version/notification_id）；取消后 pending 0 B；再标记 id=3+2 得 498 B/2 行 ids `[3,2]`；UI 计数、按钮、Toast 同步 | `pending_01..03`、`validate_pending_01..03.json`、`ui_05_marked1.xml`–`ui_08_marked2_top.xml` |
| SAF 导出并清空（最终 APK） | **PASS（QA-G02 已关闭）**：最终 APK 实际保存 `Download/adeona_missed_20261221_171840.jsonl`（**无 `.txt`**，498 B，2 行，SHA256 `8703FFFD…AE5C90`，与 pending 字节一致）；pending 清空、未拦截列表保留、markedIds 清空；导出后再标记新一轮 246 B/1 行通过。C2E890 上先前的 `.jsonl.txt` 证据保留在 `feature_v2/` | `feature_v2_g02/ui_06_saf_picker.xml`、`exported_adeona_missed_20261221_171840.jsonl`、`validate_exported.json`、`ui_07_after_export.xml`、`pending_after_export.jsonl`、`pending_round2_mark1.jsonl`、`ui_08_round2_marked.xml` |
| 清空已拦截历史 | **PASS**：history/allowed_recent/daily_stats 全部清空；未拦截列表清空；待导出 pending 仍 246 B/1 行保留；确认框与 Toast 文案正确 | `after_clear_db.json`、`pending_06_after_clear_history.jsonl`、`ui_12_clear_dialog.xml`、`ui_13_after_clear.xml` |
| DB v1 → v2 升级 | **PASS**：`user_version=2`；新增空 `allowed_recent`；v1 history 行 11 字段与 daily_stats 7/2 逐项保留；升级后 UI 显示旧记录 | `v1_fixture.db`、`after_upgrade.db*`、`v1_upgrade_db_check.json`、`ui_14_upgrade_history.xml` |
| 未拦截列表 200 上限 | **PASS**：201 条放行通知 scanned=201、blocked=0、allowed_recent=200；id 2..201，id=1（qa_cap_2）淘汰，qa_cap_201 保留；UI“未拦截 200” | `cap_test_db.json`、`ui_15_cap_200.xml`、`10_cap_200.png` |
| 稳定性 | **PASS**：最终 APK `feature_v2_g02/logcat_final.txt`（884 行）`FATAL EXCEPTION` 0、`Process: com.adeona` 0、`模型加载失败|fail-open` 0、`OrtException` 0；应用进程存活、权限 granted=true、guard 文案正确。前一轮 `logcat_final_feature_v2.txt`（4557 行）与拒绝权限阶段日志同为 0 | `feature_v2_g02/logcat_final.txt`、`final_permission.txt`、`final_process.txt`；`feature_v2/logcat_final_feature_v2.txt`、`v2_deny_logcat.txt` |

**缺陷 QA-G02（低危，已修复关闭）**：C2E890 上 `HistoryScreen.kt:128` 使用 `CreateDocument("text/plain")`，默认文件名 `*.jsonl` 被 DocumentsUI 追加 `.txt`。ui-compose 改为 `CreateDocument("application/octet-stream")`，默认名保持 `.jsonl`；在重新构建的最终 APK `01DE11…` 上于 API 34 复测：实际落盘 `adeona_missed_20261221_171840.jsonl`（无 `.txt`），内容/行数/清空/列表保留/新一轮标记全部通过，缺陷关闭。

**说明与限制**：最终 APK 由 lead 构建；构建证据 `scripts/qa/build_feature_v2_g02.log`（BUILD SUCCESSFUL in 34s，`:app:testDebugUnitTest` + `:app:assembleDebug`），`app/build/test-results/testDebugUnitTest/TEST-*.xml` 汇总 9 suites / 72 tests / 0 failures / 0 errors / 0 skipped（前一轮 `scripts/qa/build_feature_v2.log` 同为 72 tests）。QA 未独立重跑 Gradle，独立单测记录仍为 v4.1 轮 52 tests。最终 APK 复测了全新安装/启动、权限与 listener 授权、4 条通知分类、未拦截 2 条标记、SAF 导出并清空、新一轮标记、无 FATAL；QA-G01 时序、权限拒绝、清空历史、DB 升级、200 上限等完整矩阵采集自 C2E890（最终 APK 与其仅 MIME 一行差异）。通知探针由 `com.android.shell` 发布；仅 AVD API 34；Shizuku 仅验证“未安装”降级；未覆盖真实第三方 App、Android 15+、物理机、其他 SAF provider。

## 13. v5 模型独立复核（最终候选 final@0.75；门禁仍 4 项 FAIL）

> 状态：**独立复核、最终 APK 与模拟器 E2E 已完成**；最终候选为 `ml/artifacts/v5_candidate_final`（F 权重 + 默认阈值 0.75）。模型硬门禁仍为 **FAIL**：`verify_v5 --apk` 110 PASS / 4 FAIL / 1 WARN（exit 1），4 个 FAIL 是 old269 AUC、locked600（R/AUC/key normals）与 overall；E2E 为 22 PASS / 0 FAIL / 0 UNVERIFIED / 1 WARN。C/D/E/F 候选试跑记录保留为历史；未修改 `ml/**`、`app/**` 或模型资产。

### 13.1 被测候选 C 与命令

- 候选目录：`ml/artifacts/v5_candidate_C/`（`ad_classifier.onnx` 1,466,906 B，SHA256 `8b6935d12df465cba76136a2a6c8b8906f1eb438bd46b70e1da9c53db9bd6e1e`；`vocab.json` 14,457 B，SHA256 `b10c374b2e08f4f6f01160d96bf62bdb35c921ad2e5561b2e3c3323fe5ac4d5c`，tokens 1319；`model_meta.json` 710 B，SHA256 `73a5f22a3b9ab7956bbb37570f0bff708c3448dcb5807f40bab25a4a7e08838f`，version 5.0.0，threshold .79，fp32，`CharTextCNN(kernels=2,3,4,5,channels=128)`，embeddingDim 96）。
- 资产合计 **1,482,073 B**（预算 4,194,304 B）。ONNX opset 17、输入 `input_ids` INT64 [1,160]、输出 `logits` FLOAT [1,2]、无量化算子/INT8 初始化器；`model_meta.modelSha256/sizeBytes` 与 ONNX 实际一致。
- 独立脚本：`scripts/qa/verify_v5.py`（未 import 任何 `ml/` 模块；自行实现契约 1.4 分词、ORT CPU batch=1 softmax[1]、混淆矩阵/指标/tie-aware AUC、v5 gates、报告/阈值扫描/哈希核对与精确 4-gram Jaccard 泄漏扫描）。
- 命令（QA venv Python 3.13，onnx 1.24.0 / onnxruntime 1.32.0 / numpy 2.5.5 / scipy 1.18.1）：
  `scripts/qa/.venv/Scripts/python.exe scripts/qa/verify_v5.py --candidate ml/artifacts/v5_candidate_C --json-out scripts/qa/artifacts/model_verify_v5_candidate_C.json`
- 结果：**97 PASS / 7 FAIL / 2 WARN / 1 INFO，exit 1，22.21 s**。证据：`scripts/qa/artifacts/model_verify_v5_candidate_C.json`、`scripts/qa/artifacts/model_verify_v5_candidate_C_stdout.txt`。

### 13.2 独立复算指标 @ 0.79（全部与候选 metrics.json 一致，最大差 4.8e-7）

| 数据集 | n | TP | FP | TN | FN | Precision | Recall | F1 | FPR | AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| curated275 | 275 | 102 | 4 | 158 | 11 | .962264 | .902655 | .931507 | .024691 | .989730 |
| old269 | 269 | 98 | 4 | 156 | 11 | .960784 | .899083 | .928910 | .025000 | .989392 |
| locked600 | 600 | 136 | 10 | 394 | 60 | .931507 | .693878 | .795322 | .024752 | .964841 |
| publicEnglishHoldout（469） | 469 | 39 | 1 | 425 | 4 | .975000 | .906977 | .939759 | .002347 | .992357 |
| generated4000Test | 4000 | 2225 | 18 | 1618 | 139 | .991975 | .941201 | .965921 | .011002 | .997278 |
| valCombined（监控项） | 4497 | 2258 | 30 | 2016 | 193 | .986888 | .921257 | .952944 | .014663 | .992802 |

- 候选 `metrics.json` 的 6 组指标、`model_meta.metrics`（curated275）、`locked_eval_report.json`、`public_holdout_report.json`、`threshold_scan.json` @0.79 及候选 `gates.*` 布尔值全部与独立复算一致；`metrics.assets` 哈希/大小一致。
- 契约检查通过：分词边界（14 例 + 特殊 token + 截断/填充 + unk）、ONNX/ORT IO、阈值 .79、fp32、资产预算、app 资产当前仍为 v4.1（INFO）。

### 13.3 v5 门禁真实结果（@0.79，按 task-7/task-8）

| 门禁 | 独立结果 | 详情 |
|---|---|---|
| curated275 R≥.93 / FPR≤.02 / AUC≥.995 | **FAIL（3 项）** | R .902655、FPR .024691、AUC .989730 |
| old269 R≥.93 / FPR≤.02 / AUC≥.995 | **FAIL（3 项）** | R .899083、FPR .025000、AUC .989392 |
| locked600 R≥.90 / FPR≤.03 / AUC≥.995 | **FAIL** | R .693878（<.90）；FPR .024752 通过；AUC .964841（<.995） |
| locked 关键正常类 FPR≤.03 | **FAIL** | bank 0/46、otp 0/35、courier 0/32、work 0/42 均 0；**chat 3/58 FPR .051724** |
| public holdout 英文子集 R≥.90 / FPR≤.02 | **PASS** | R .906977、FPR .002347（469 子集；见 13.4 WARN） |
| generated4000Test R≥.93 / FPR≤.03 | **PASS（按当前候选测试集）** | R .941201、FPR .011002；受 13.4 泄漏发现影响，泛化结论保留 |
| 资产 ≤4MB | **PASS** | 1,482,073 B |
| 总门禁（含 curated275 与 old269） | **FAIL** | 候选 `gates.allPass=false` 复现（候选定义不含 curated275，且 old269 不达标） |

- 候选 `gates.old275` 实际取 old269 计算（非当前 275）；`metrics.json` 没有 curated275 独立 gate 块（WARN）。
- 失败样本与分类型召回详见 JSON `datasetDetails.*.errors` / `byCategory`；例如 locked600 `locked_ad_soft` recall .4、`ad_en` .540541、`ad_edu` .571429、`ad_finance` .625、`ad_tool` .6、`ad_minority` .4、`ad_jobs` .714286。

### 13.4 泄漏核查与发现 QA-V5-01（OPEN）

- **方法**：对 NFKC + lower + 去除全部空白后的文本取去重 4-gram 集合，两两计算 Jaccard；阈值 **0.55**；另统计原样精确重复与规范化精确重复。6 个集合：train 45,981、val 4,497、test 4,000、curated275、locked600、public_holdout 478（共 15 对）。
- **精确重复**：全部 15 对 raw_exact=0、normalized_exact=0。
- **近似重复（Jaccard4 ≥ 0.55）**：
  - **train vs val：16 对，max J = 0.893617 → FAIL**。
  - **train vs test：147 对，max J = 0.878788 → FAIL**。
  - train vs curated275 max .548387（0 对 ≥.55）；train vs locked600 max .443038（0 对）；train vs public_holdout max .5490（0 对）。
  - val/test 对 curated/locked/public 均 0 对 ≥.55（max：val-curated .5362、val-locked .3529、val-public .4839、test-curated .5333、test-locked .5208、test-public .1481）。
- **示例**（来自独立扫描 `leakage.pairs`）：
  - train vs test：`test "did you remember to bring the charger?"` vs `train "Amy: Did you remember to bring the charger?"`，J=.878788。
  - train vs test：`test "【盒马】年终清仓，全场1.5折起，售完即止，点击预约"` vs `train "【粉笔】年终清仓，全场 1.5 折起，售完即止，点击链接领取"`，J=.6。
  - train vs val：`val "WIN URGENT! Your mobile number has been awarded with a £2000 prize GUARANTEED call 09061790121 from land line. claim 3030 valid 12hrs only 150ppm"` vs `train "URGENT! Your Mobile number has been awarded with a £2000 prize GUARANTEED. Call 09061790121 from land line. Claim 3030. Valid 12hrs only 150ppm"`，J=.866142；以及合成模板近重复（途家/顺丰同城、滴滴/滴滴 同模板不同折扣），J=.571429/.714286。
- **原因**：`ml/assemble_v5.py:204-219` 对 train/val/test 互相只查 exact；Jaccard 只对 curated/locked/public guards 计算，未对生成的 train/val/test 互相过滤。`ml/data_v5/leakage_report.json` 的 `generatedValTestInTrain=0` 只表示精确重复为 0，且其 note 只说明 train 对 guard 文本 < .55。
- **影响**：训练/验证/生成测试集之间存在模板级近重复，`generated4000Test` 的 R .941201 / FPR .011002 可能偏乐观；需要 ai-model/lead 决定是否修改 split/过滤（train-vs-val 16，train-vs-test 147）后重新训练/重评，或在交付中明确该限制。QA 不将该项写成通过。
- 其余 WARN：`public_holdout_report.json` protocol 写 “ASCII-only rows with >=3 ASCII letters”，但实际 469 子集为 no-CJK + ≥3 ASCII letters，含 39 条非 ASCII 行（严格 ASCII-only=430）；本次按 469 对齐候选指标，并在 `datasetDetails.publicEnglishHoldout.strictAsciiSensitivity` 记录严格 430 子集敏感性。

### 13.5 后续待办（最终候选冻结后）

1. 以 lead 指定最终候选（C/D 或新版本）重跑 `verify_v5.py`，复核全部 gates、泄漏与报告一致性；若候选有更新则重算上述所有指标并更新本节。
2. assets 切换后运行 `verify_v5.py --candidate <final> --expect-app-assets --apk app/build/outputs/apk/debug/app-debug.apk`，并运行 `verify_model.py --apk`（若 v5 契约差异导致不兼容则扩展 QA 脚本，保持独立复算）。
3. 模拟器 E2E：正常/广告通知、未拦截列表、漏拦标记/导出/清空、常驻文案、无 FATAL/OrtException；结果归档 `scripts/qa/artifacts/emulator_e2e_v5*/` 并补入本报告。

### 13.6 候选 D 试跑（2026-12-22 01:58，非最终冻结）

- 候选 `ml/artifacts/v5_candidate_D/`（01:56:22 落盘）：`ad_classifier.onnx` 2,160,544 B，SHA256 `61f54f6462fcee16b2ef5f258880dc0c498cb79ac803bea7770939f68a69b50a`；vocab 14,457 B，SHA256 `b10c374b…ac4d5c`（同 C）；meta 710 B，SHA256 `96d06a102c217d213ef4fd9668a0ab4681c016ffed06f0914d051a1fe56253aa`；`CharTextCNN(kernels=2,3,4,5,channels=96)`、embeddingDim 64、fp32、threshold .79、version 5.0.0。
- 独立命令同 §13.1（`--candidate ml/artifacts/v5_candidate_D --json-out scripts/qa/artifacts/model_verify_v5_candidate_D.json`）：**96 PASS / 8 FAIL / 2 WARN / 1 INFO，exit 1，25.1 s**；证据 `model_verify_v5_candidate_D.json`、`model_verify_v5_candidate_D_stdout.txt`。6 组指标与候选 metrics、meta、报告、threshold_scan 全部一致（最大差 4.3e-7）。
- D @0.79：curated275 TP103 FP2 TN160 FN10 → R .911504（FAIL < .93）、FPR .012346（通过）、AUC .993663（FAIL < .995）；old269 R .908257 / FPR .0125 / AUC .993349（FAIL）；locked600 TP137 FP8 TN396 FN59 → **R .698980（FAIL < .90）**、FPR .019802 通过、AUC .961141（FAIL < .995），key normals chat 仍 3/58 FPR .051724（FAIL，其余 0）；publicEnglishHoldout 469 TP37 FP0 TN426 FN6 → **R .860465（FAIL < .90）**、FPR 0 通过；generated4000Test TP2251 FP6 TN1630 FN113 → R .952200 / FPR .003667（PASS）；assets 2,175,711 B（PASS）。整体 **FAIL**。
- 泄漏 QA-V5-01 与候选 C 相同（数据集未变）：train-vs-val 16 对、train-vs-test 147 对 ≥ .55，max .8936 / .8788；其余 13 对 0 近似。两项 WARN 同 C（public 469 口径、无 curated275 gate）。D 尚不满足 task-8 门禁，不写成通过。

### 13.7 候选 E 独立复核（2026-12-22 02:19，非最终冻结）

- 被测 `ml/artifacts/v5_candidate_E/`（02:15 落盘）：`ad_classifier.onnx` 2,160,544 B，SHA256 `29eeff31d99abe5a3367247e55467786b76dbb87d5952d3976bf5ae5cb552e15`；vocab 14,457 B，SHA256 `b3e4a4ca0e3e8e720709e9dd72b3b660e3ab2346f69f8b1643d8521f591e4f3d`；meta 712 B，SHA256 `b1b89eedc5a74db803faa54589458f83492e604c76cb1780e6ba44477fd82b15`。meta/ONNX 核对 embeddingDim=128、CharTextCNN 4 层 channels=160、kernels 2/3/4/5、fp32、threshold .79、version 5.0.0、vocabSize 1319、maxLength 160、`input_ids [1,160] int64 → logits [1,2] float`、opset≤17；meta.metrics 与独立复算最大差 4.6e-7；6 组指标与候选 metrics/报告/阈值扫描一致；assets 合计 2,175,713 B（<4 MB）。
- 独立命令：`scripts/qa/.venv/Scripts/python.exe scripts/qa/verify_v5.py --candidate ml/artifacts/v5_candidate_E --json-out scripts/qa/artifacts/model_verify_v5_candidate_E.json`：**102 PASS / 6 FAIL / 2 WARN / 1 INFO，exit 1，55.7 s**；证据 `model_verify_v5_candidate_E.json`、`model_verify_v5_candidate_E_stdout.txt`。6 个 FAIL 全部是门禁项，其余资产/哈希/元数据/报告一致性/泄漏检查全过。
- E @0.79 指标：curated275 TP101 FP1 TN161 FN12 → acc .952727 / P .990196 / **R .893805（FAIL < .93）** / F1 .939535 / FPR .006173（过）/ AUC .993609（FAIL < .995）；old269 R .889908 / FPR .00625 / AUC .993291；locked600 TP142 FP14 TN390 FN54 → **R .724490（FAIL < .90）**、**FPR .034653（FAIL > .03）**、AUC .949674（FAIL < .995）；key normals bank 0/46、otp 0/35、work 0/42 过，**courier 1/32 FPR .03125 FAIL、chat 4/58 FPR .068966 FAIL**；publicEnglishHoldout 469 TP34 FP1 TN425 FN9 → **R .790698（FAIL < .90）**、FPR .002347（过）、AUC .992630；generated4000Test TP2229 FP20 TN1616 FN135 → R .942893 / FPR .012225 / AUC .996518（PASS）；valCombined 4000 TP2024 FP16 TN1795 FN165 → R .924623 / FPR .008835 / AUC .993069；**总门禁 FAIL**（curated275/old269/locked600/key normals/public English FAIL；generated4000 与 assets 预算 PASS）。
- 数据/泄漏：`ml/data_v5/` 最终 split 行数 train 54,863 / val 4,000 / test 4,000，与 `assemble_report.splits` 一致（styleDebias 新增 12,863，train byOrigin synthetic_debiased=12,863）。独立 15 对 4-gram Jaccard（阈值 .55；NFKC+lower+URL/num 占位符规范化）**全部 raw exact=0 / normalized exact=0 / near≥.55=0**；最大 .5484（train-vs-curated）、.5476（train-vs-test）、.5429（train-vs-val）、.5474（train-vs-public）、.4545（train-vs-locked）。12/12 对 `assemble_report.leakage` 的 exactPairs/similarPairs_geThreshold/maxJaccard4 与独立扫描一致；`leakage_report.json` 与 assemble_report 一致（curated exact 0、filterThreshold .55、curatedMaxJaccard4Train .5484）。
- QA 脚本口径修正（不涉及候选改动）：v5 脚本原先硬编码 old 数据行数 45,981/4,497，改为读取 `assemble_report.splits.*.total`；泄漏压缩函数由仅 NFKC+lower+去空白 对齐为合同含 URL/num 占位符归一化（首轮因此与 assemble maxJ 不一致，修正后 12/12 一致），并新增 `independent_leakage_matches_assemble_report`、`legacy_leakage_report_matches_assemble_report` 检查。首轮缺失/中间态不纳入结论。
- 保留 WARN（非阻塞）：public_holdout_report protocol 仍写 “English subset = ASCII-only rows with >=3 ASCII letters”，但 469 子集实际含 39 条非 ASCII 行（严格 ASCII 430 行），指标按 469 复现一致；metrics.gates 无 curated275 块，仅报 old275/old269（QA 独立算 curated275 FAIL）。E 相对 D：FPR 更低、locked 召回 .7245 但 FPR 升到 .03465、public 英文 R .7907；数据泄漏已转为 0 近似对，但核心门禁仍未过，现状不能作为发布候选。

### 13.8 候选 F 独立复核（2026-12-22 02:34，非最终冻结）

- 被测 `ml/artifacts/v5_candidate_F/`（02:31:45 落盘）：`ad_classifier.onnx` 2,160,544 B，SHA256 `E0E48FDFDF0B040DEA922CD5120A6F2EFC382A1D7EA36651030BD7F847F87CEE`；`vocab.json` 14,457 B，SHA256 `193B6479DEA2525F9B0E740EFFC8EF49BB634237C04C2213149064BD9BC89B75`；`model_meta.json` 707 B，SHA256 `1580986C54A6CEDE1C3A3A6ADF7675E8C0FF6A684A3A51A48A7B5AB587261890`。meta：version 5.0.0、embeddingDim 128、CharTextCNN(kernels=2,3,4,5,channels=160)、fp32、threshold .79、vocabSize 1319、maxLength 160、sizeBytes 2160544；meta.metrics 与独立复算最大差 4.69e-7；6 组指标与候选 metrics/报告/阈值扫描一致；assets 合计 2,175,708 B（<4 MB）。
- 训练 split 以候选 `metrics.json → training.args.data_dir = "data_v5_nodebias"` 为准：`ml/data_v5_nodebias/` train 42,000 / val 4,000 / test 4,000；`styleDebias.enabled=false`、added=0；与 `assemble_report.splits` 一致。首轮脚本误扫 `ml/data_v5`（E 的 54,863 行训练集），已改为按候选记录动态选择 split 后重跑；本节只引用重跑结果。
- 独立命令：`scripts/qa/.venv/Scripts/python.exe scripts/qa/verify_v5.py --candidate ml/artifacts/v5_candidate_F --json-out scripts/qa/artifacts/model_verify_v5_candidate_F.json` → **104 PASS / 5 FAIL / 2 WARN / 1 INFO，exit 1，24.05 s**；证据 `model_verify_v5_candidate_F.json`、`model_verify_v5_candidate_F_stdout.txt`。5 个 FAIL 全部是门禁（curated275、old269、locked600、locked key normals、overall），数据/泄漏/资产/一致性检查均 PASS。
- F @0.79 指标：curated275 TP104 FP2 TN160 FN9 → acc .952727 / P .981132 / **R .920354（FAIL < .93）** / F1 .949772 / FPR .012346（通过）/ AUC .995029（通过）；old269 R .917431（FAIL）/ FPR .0125（通过）/ AUC .994782（FAIL < .995）；locked600 TP141 FP10 TN394 FN55 → **R .719388（FAIL < .90）** / FPR .024752（通过）/ AUC .964677（FAIL < .995）；key normals bank 0/46、otp 0/35、work 0/42 通过，**courier 1/32 FPR .03125 FAIL、chat 3/58 FPR .051724 FAIL**；publicEnglishHoldout 469 TP39 FP0 TN426 FN4 → R .906977 / FPR 0 / AUC .994432（PASS）；generated4000Test TP2254 FP4 TN1632 FN110 → R .953469 / FPR .002445 / AUC .998776（PASS）；valCombined 4000 TP2057 FP17 TN1794 FN132 → R .939698 / FPR .009387 / AUC .995403；**总门禁 FAIL**。
- F 泄漏（`data_v5_nodebias`）：独立 15 对 4-gram Jaccard（阈值 .55，NFKC+lower+URL/num 占位符规范化）全部 raw exact=0 / normalized exact=0 / near≥.55=0；max：train-val .5217、train-test .5476、train-curated275 .5484、train-locked600 .4545、train-public_holdout .5474；其余对同 §13.7。`independent_leakage_matches_assemble_report` 12/12 一致、legacy leakage 一致。F 无 QA-V5-01 型近似泄漏。
- 保留 WARN 同 E（public holdout 469 子集口径、metrics.gates 无 curated275 块）。
- 资产状态（02:34 快照）：`app/src/main/assets/ai/` 三文件当前与候选 F 字节/哈希一致（ONNX E0E48F…F87CEE、vocab 193B64…89B75、meta 158098…261890）；此时 `app/build/outputs/apk/debug/app-debug.apk` 不存在。最终发布候选尚未冻结，本节 F 结果不作为最终 APK 验收结论。

### 13.9 最终候选 final@0.75 独立复核（2026-12-22 02:38 冻结）

- **最终候选**：`ml/artifacts/v5_candidate_final/`，采用 F 的权重/vocab（字节未变），仅将默认阈值改为 **0.75** 并重算 meta/metrics/report：
  - `ad_classifier.onnx` 2,160,544 B，SHA256 `E0E48FDFDF0B040DEA922CD5120A6F2EFC382A1D7EA36651030BD7F847F87CEE`；
  - `vocab.json` 14,457 B，SHA256 `193B6479DEA2525F9B0E740EFFC8EF49BB634237C04C2213149064BD9BC89B75`（1,319 tokens）；
  - `model_meta.json` 712 B，SHA256 `EC9A23687479871D94FE3DAD622390AA3BE227124E822A7A5832ABD9DD75CA24`；version 5.0.0、embeddingDim 128、`CharTextCNN(kernels=2,3,4,5,channels=160)`、fp32、threshold 0.75；
  - 资产合计 2,175,713 B（预算 4,194,304 B）；ONNX opset 17、`input_ids` INT64 [1,160] → `logits` FLOAT [1,2]，无量化算子/INT8 初始化器。
  - 训练 split 取 `ml/data_v5_nodebias/`：train 42,000 / val 4,000 / test 4,000（`styleDebias.enabled=false`，added=0）。
- **泄漏核查（独立 15 对）**：raw exact=0、normalized exact=0、near(Jaccard4≥0.55)=0，全部通过；max Jaccard：train-val .5217、train-test .5476、train-curated275 .5484、train-locked600 .4545、train-public_holdout .5474，其余对同 §13.7；与 `nodebias` 的 `assemble_report`/`leakage_report` 12/12 一致。
- **源资产命令与结果**：`scripts/qa/.venv/Scripts/python.exe scripts/qa/verify_v5.py --candidate ml/artifacts/v5_candidate_final --json-out scripts/qa/artifacts/model_verify_v5_final.json` → **105 PASS / 4 FAIL / 1 WARN / 1 INFO，exit 1，25.7 s**（`model_verify_v5_final.json`、`model_verify_v5_final_stdout.txt`）。6 组指标/阈值扫描与候选 metrics/meta 一致（最大绝对差 3.76e-7，≤1e-5）；4 个 FAIL 全部为门禁。首轮 02:37 快照早于候选 metrics 写入完成，已弃用并以稳定后重跑为准。
- **final@0.75 独立指标**：

| 数据集 | n | TP | FP | TN | FN | P | R | F1 | FPR | AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| curated275 | 275 | 107 | 2 | 160 | 6 | .981651 | .946903 | .963964 | .012346 | .995029 |
| old269 | 269 | 103 | 2 | 158 | 6 | .980952 | .944954 | .962617 | .012500 | .994782 |
| locked600 | 600 | 148 | 12 | 392 | 48 | .925000 | .755102 | .831461 | .029703 | .964677 |
| publicEnglishHoldout（469） | 469 | 39 | 0 | 426 | 4 | 1.000000 | .906977 | .951220 | .000000 | .994432 |
| generated4000Test | 4,000 | 2,271 | 6 | 1,630 | 93 | .997365 | .960660 | .978668 | .003667 | .998776 |
| valCombined（监控项） | 4,000 | 2,083 | 25 | 1,786 | 106 | .988140 | .951576 | .969514 | .013805 | .995403 |

- **门禁真实结果（@0.75，不修改阈值/测试集/标签）**：
  - curated275：R .946903 ≥ .93、FPR .012346 ≤ .02、AUC .995029 ≥ .995 → **PASS**（TP107 FP2 TN160 FN6）。
  - old269：R .944954 通过、FPR .0125 通过、**AUC .994782 < .995 → FAIL**（仅差 .000218）。
  - locked600：FPR .029703 ≤ .03 通过，但 **R .755102 < .90**、**AUC .964677 < .995 → FAIL**（TP148 FP12 TN392 FN48；196 条正例漏 48 条）。
  - locked 关键正常类：bank 0/46、otp 0/35、work 0/42 通过；**courier 1/32 FPR .031250 FAIL**、**chat 3/58 FPR .051724 FAIL**（keyNormalsPass=false）。
  - publicEnglishHoldout 469：R .906977 ≥ .90、FPR 0 ≤ .02 → **PASS**。
  - generated4000Test：R .960660 ≥ .93、FPR .003667 ≤ .03 → **PASS**（泄漏检查 0 近似对）。
  - 资产 ≤4MB → **PASS**；**总门禁 overall → FAIL**（4 FAIL 项：gate_old269、gate_locked600、gate_locked_key_normals、gate_overall_v5）。保留 WARN：public holdout 469 子集口径与报告 protocol 文字不符（严格 ASCII 430 条，按 469 对齐候选指标）。

### 13.10 最终 APK 与独立校验（clean 构建）

- **最终被测 APK**：`app/build/outputs/apk/debug/app-debug.apk`，70,224,166 B，mtime 2026-12-22 02:38:06，versionName 1.1.0 / versionCode 2，SHA256 `E4AD232EDDE302D7CE4AA1A10DC2A2FCB7221BDA7BCFAC679BB2F6CED96F69C8`；快照 `scripts/qa/artifacts/v5_final/app-debug-final-v5-t075.apk` 与 `dist/ADeona-v1.1.0-debug.apk` 同大小/同 SHA256；`dist/SHA256SUMS.txt` 中 v1.1.0 条目一致。lead 构建日志 `scripts/qa/artifacts/gradle_final_v5_t075.txt`：`clean :app:testDebugUnitTest :app:assembleDebug` BUILD SUCCESSFUL in 50s（27 executed / 17 cache / 1 up-to-date）；当前测试结果 9 suites / 72 tests / 0 failures / 0 errors / 0 skipped。
- **`verify_v5.py --apk`（不传 `--threshold`）**：`scripts/qa/.venv/Scripts/python.exe scripts/qa/verify_v5.py --candidate ml/artifacts/v5_candidate_final --expect-app-assets --apk scripts/qa/artifacts/v5_final/app-debug-final-v5-t075.apk --json-out scripts/qa/artifacts/model_verify_v5_final_apk.json` → **110 PASS / 4 FAIL / 1 WARN / 0 INFO，exit 1，24.29 s**。artifact 显示 `threshold=0.75`、`thresholdSource=model_meta.threshold`；`app_assets_match_candidate` PASS；APK 内 `assets/ai/ad_classifier.onnx`、`vocab.json`、`model_meta.json` 3 项均与源/候选逐字节一致（ONNX E0E48F…、vocab 193B64…、meta EC9A23…）；4 FAIL 同 §13.9 门禁项，其余全 PASS（含 APK 资产、ONNX IO、分词边界、泄漏 15 对、报告一致性）。
- **旧脚本兼容复核**：`scripts/qa/verify_model.py --apk scripts/qa/artifacts/v5_final/app-debug-final-v5-t075.apk` → **92 PASS / 0 FAIL / 0 WARN，exit 0**（`model_verify_v5_final_oldscript_apk.json`、`_stdout.txt`）；旧脚本的 13 个边界用例/资产/元数据检查对 v5 兼容并读取 meta threshold .75。

### 13.11 最终 APK 模拟器 E2E（mrr2 / Android 14 API 34 / emulator-5554）

#### 13.11.1 首轮 `emulator_e2e_v5_final` 的“活跃 23.6s”与 DB BLOCKED 冲突——根因是 QA 脚本误报，不是 app 缺陷

- 首轮结果：20 PASS / 3 FAIL，ad_promo/ad_coupon 的 `notify_*` 被报 `allowed(present)` 持续 23.6s，但同一轮 DB 明明有 2 条 BLOCKED（见 `emulator_e2e_v5_final/result.json`、`db_dump.json`、`logcat.txt`）。初看像“通知未被撤销”，需要解释。
- 根因（QA 侧，已用 dumpsys 原文和脚本复核）：
  1. `smoke_emulator.ps1` 当时用 `$dump0 -match [regex]::Escape($tag)` 在整个 `dumpsys notification --noredact` 输出里找 tag；该输出除了活跃的 `NotificationRecord`，还永久保留通知管理器历史行（`intercepted: 0|com.android.shell|...|tag=...`）。广告通知被 app 正确 cancel 后，其 tag 仍命中历史行，脚本误判为“仍活跃”。实际上后续 dumpsys 中只有 3 条正常通知的活跃 NotificationRecord，广告 tag 没有活跃 Record；同一轮 `daily_stats` scanned=5 blocked=2，history 两条 BLOCKED（promo p=.9833009、coupon p=.9579009），`allowed_recent` 3 条正常；无 FATAL/OrtException。**app 的撤销确认路径未出现失败证据**，不是时钟/设备状态，也不是撤销确认偶发缺陷。
  2. 首轮 3 个 FAIL 还包括 `db_pull_and_parse`：QA 脚本对 `allowed_recent` 行无条件取 `.reason`，该表无 reason 列，PowerShell StrictMode 抛 `The property 'reason' cannot be found on this object`；属脚本健壮性问题。
- 修复（仅 QA 脚本）：(a) 活跃通知判定改为仅匹配 `NotificationRecord\([^\r\n]*tag=<tag>(?:\s|$)`（三处统一）；(b) reason 通过 `$row.PSObject.Properties['reason']` 空安全读取；(c) 启动前先 `pm grant POST_NOTIFICATIONS` 以保证自动化可重复。修复后重跑 r2 通过，未改 app 代码。
- 首轮证据保留：`scripts/qa/artifacts/emulator_e2e_v5_final/`（含 `result.json`、`db_dump.json`、`logcat.txt`），仅作 harness 误报复盘，不作为最终结果。

#### 13.11.2 r2 运行：22 PASS / 0 FAIL / 0 UNVERIFIED / 1 WARN

- 绑定 APK：`scripts/qa/artifacts/v5_final/app-debug-final-v5-t075.apk`，70,224,166 B，SHA256 `E4AD232EDDE302D7CE4AA1A10DC2A2FCB7221BDA7BCFAC679BB2F6CED96F69C8`；证据目录 `scripts/qa/artifacts/emulator_e2e_v5_final_r2/`，`result.json` 汇总 **PASS 22 / FAIL 0 / UNVERIFIED 0 / WARN 1**，stdout `scripts/qa/artifacts/emulator_e2e_v5_final_r2_stdout.txt`。
- 环境：AVD mrr2（Android 14 / API 34，headless，emulator-5554），`smoke_emulator.ps1 -NoStart -Serial emulator-5554 -Apk <snapshot> -OutDir ... -PythonExe scripts/qa/.venv/Scripts/python.exe -ResultTimeoutSec 25`。
- 五条通知（shell 发布，app 数据先 `pm clear`）：
  - `normal_lunch`（午休提醒/下午三点一起去楼下吃午饭吗？）PASS，4.2s 保留，模型 p_ad=.031933；`allowed_recent` id1；
  - `normal_otp`（验证码/您的登录验证码是 482913…）PASS，4.2s 保留，p_ad=.016102；`allowed_recent` id2；
  - `normal_friend_congrats`（周末聚餐/听说你中奖了，恭喜！…）PASS，4.2s 保留，p_ad=.039662；`allowed_recent` id3；
  - `ad_promo`（限时特惠/全场满300减100，点击立即抢购，仅限今天！）PASS（预期 blocked）：首次轮询前已撤销，DB `history` id1 BLOCKED p=.983300924，reason `AI 判定为广告营销 (p=0.98)`；
  - `ad_coupon`（恭喜中奖/恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！）PASS（预期 blocked）：首次轮询前已撤销，DB `history` id2 BLOCKED p=.957900941，reason `AI 判定为广告营销 (p=0.96)`；即上一版漏拦的券文案在 final@.75 下被正确拦截。
- DB（`db_dump.json`）：`allowed_recent` 3 行（model 5.0.0）、`history` 2 行 BLOCKED（model 5.0.0）、`daily_stats` 2026-12-21 scanned=5 blocked=2；四个页面（首页/实验室/记录/设置）均渲染，节点数 52/56/68/50；设置页显示“当前阈值 0.75”“默认值 0.75”。常驻 guard 通知 id=1001 的 `android.text` 为“通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 2 条”。
- 唯一 WARN：`appops set com.adeona.app RECEIVE_SENSITIVE_NOTIFICATIONS allow` 在 API 34 返回 `Error: Unknown operation string: RECEIVE_SENSITIVE_NOTIFICATIONS`（exit 255）；属 API 34 命令/权限模型预期 WARN，不影响 listener 授权与监听（`enabled_notification_listeners`、绑定服务、通知拦截均证实）。
- 稳定性：`logcat.txt` 0 条 `FATAL EXCEPTION`、无 `Process: com.adeona.app`、无 `OnnxAdClassifier: 模型加载失败` / `OrtException` / fail-open；Shizuku 未安装时首页显示“未安装”且保护/监听正常工作。

#### 13.11.3 最终 APK 功能回归（`scripts/qa/artifacts/v5_feature_e2e/`）

| 项目 | 结果 | 关键证据 |
|---|---|---|
| 未拦截列表读取 | **PASS**：记录页“已拦截 2 条 · 未拦截 3 条”；未拦截 tab 显示周末聚餐(4%,模型5.0.0)、验证码(2%)、午休提醒(3%)，卡片有“标记为漏拦” | `ui_history_initial.xml`、`ui_passed.xml`、`history_initial.png`、`passed_list.png` |
| 漏拦标记 / JSONL 写入 | **PASS**：标记周末聚餐(id3) → pending 247 B/1 行；再标记验证码(id2) → 500 B/2 行 ids [3,2]，字段 `text/label=1/source=missed_ad/app=Shell/package=com.android.shell/score/timestamp/model_version=5.0.0/notification_id` 全部合法，score .039662/.016102；UI“待导出 2 条 · 本机 JSONL”、按钮“已记为漏拦”、Toast 正确 | `pending_01_mark_friend.jsonl`、`pending_02_mark_two.jsonl`、`validate_pending_01.json`、`validate_pending_02.json`、`ui_marked_two.xml` |
| SAF 导出（QA-G02 回归） | **PASS**：picker 建议文件名 `adeona_missed_20261221_184847.jsonl`，实际保存 `/sdcard/Download/adeona_missed_20261221_184847.jsonl`（**无 `.txt`**），500 B，2 行，SHA256 `FD62CF167858A17F0254B4C7ECABBF1E28F6B1EF5F322AAA91DEADB307835C7B`，与 pending 文件字节一致；导出后 Toast“已导出 2 条漏拦记录，原文档已清空”，pending 0 B、未拦截列表仍 3 条、卡片按钮恢复“标记为漏拦” | `ui_saf_picker.xml`、`exported_01_adeona_missed_20261221_184847.jsonl`、`validate_exported_01.json`、`ui_after_export.xml`、`after_export.png` |
| 导出后新一轮 | **PASS**：导出后重新标记 id3 → pending 247 B/1 行；再次导出 `adeona_missed_20261221_184957.jsonl` 247 B 成功，pending 0 B、UI 待导出清空 | `ui_round2_marked_one.xml`、`ui_saf_picker_round2.xml`、`ui_final_history.xml` |
| 清空历史保留 pending | **PASS**：留 pending 1 条时清空拦截记录；确认框写明将删除 2 条已拦截 + 3 条未拦截、漏拦文档保留；确认后 UI“已拦截 0 条 · 未拦截 0 条”、Toast“已清空全部拦截记录”；DB `history/allowed_recent/daily_stats` 行数均 0，pending 仍 247 B/1 行；之后导出该 1 条成功 | `ui_clear_dialog.xml`、`ui_after_clear.xml`、`db_after_clear.json`、`after_clear_adeona.db*`、`ui_final_history.xml` |
| 常驻通知与前台服务 | **PASS**：通知 id=1001、pkg=com.adeona.app、flags=0x6a、importance=2、channel `adeona_guard`；标题“ADeona 常驻防护运行中”，展开文案“通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 0 条”+隐藏说明；GuardService `isForeground=true foregroundId=1001 types=40000000` | `dumpsys_notification_after_clear.txt`、`guard_shade.png`、`ui_guard_shade.xml` |
| 设置页阈值/常驻卡片排版 | **PASS**：设置页“当前阈值 0.75”“默认值 0.75”；滚动后“常驻状态与后台”卡片完整显示，副标题“状态栏可见 · 通常不出现在最近任务列表”，两段说明与“打开通知设置”按钮完整、无覆盖/截断（目视 `settings_guard_card.png` 核对） | `ui_settings_top.xml`、`ui_settings_guard_card.xml`、`settings_guard_card.png`、`settings_top.png` |
| 最近任务隐藏 + 进程/FGS 存活 | **PASS**：返回桌面打开最近任务只显示“Screenshot”入口；打开系统 Settings 后最近任务只显示 Settings 卡片、无 ADeona（目视 `recents_with_settings.png` 核对）；此时 `pidof com.adeona.app`=13270，GuardService 仍 `isForeground=true foregroundId=1001`；`dumpsys activity recents` 仍可能缓存该任务条目（已在上一轮确认以真实 Recents UI + `excludeFromRecents=true` 为准） | `ui_recents_home.xml`、`recents_home.png`、`ui_recents_with_settings.xml`、`recents_with_settings.png` |
| 稳定性（功能回归全程） | **PASS**：`logcat_feature_e2e.txt` 2,341 行，`FATAL EXCEPTION` 0、`Process: com.adeona.app` 0、`模型加载失败|fail-open` 0；UI 状态与 Toast 文案正确 | `logcat_feature_e2e.txt` |

- 限制：本轮 E2E 为 AVD API 34 headless + `com.android.shell` 通知，未覆盖物理机、Android 15+、真实第三方 App、真实 Shizuku 授权/暂停/长时保活；权限拒绝降级、DB v1→v2、200 条上限、通知“暂停保护”动作的完整矩阵采集于前序 APK 轮（§12 与 `feature_v2/report.md`），本轮未重复运行；`pm grant` 代替了系统权限弹窗流程（弹窗路径见 `guard_feature_v1/report.md`）。

### 13.12 最终结论与残余风险（QA 独立意见）

- **可用性/功能**：最终 APK `E4AD232E…F69C8` 启动、监听授权、正常通知放行、广告拦截、未拦截记录、漏拦 JSONL 标记/导出/清空/新一轮、常驻通知、阈值 0.75 展示、最近任务隐藏、无 FATAL/OrtException 均通过实测（E2E r2 **22 PASS / 0 FAIL / 0 UNVERIFIED / 1 WARN**；功能回归矩阵全 PASS）。
- **模型门禁（OPEN / FAIL）**：按 task-8 的严格 v5 门禁，`final@0.75` 仍 **4 FAIL**：old269 AUC .994782（阈值 .995）、locked600 R .755102（阈值 .90）/AUC .964677（阈值 .995）、locked key normals（courier .03125、chat .051724）、overall。`locked600` 196 条广告仅召回 148 条（漏 48 条）；这不是脚本误报，已在 `verify_v5 --apk` 与源资产两次独立复算中复现。不得在发布说明中写成“全部门禁通过”。
- **决策记录**：lead 于 02:36 决定采用 F 权重、将默认阈值由 .79 调至 .75（依据 val F1 而非 locked/holdout/curated 拟合），并据此构建最终 APK；独立 QA 按要求复算并记录真实门禁结果，交付与否由 lead/验收方基于上述残余风险决定。若交付，应将 locked600 召回缺口、关键正常类误拦（courier/chat）与 old269 AUC 边际未达写入 release note / 模型卡。
- **证据归档**：最终证据目录 `scripts/qa/artifacts/v5_final/`（APK、校验 JSON/stdout、`README.md`、`SHA256SUMS.txt`）；E2E 原始证据 `scripts/qa/artifacts/emulator_e2e_v5_final_r2/`（以及首轮误报复盘 `emulator_e2e_v5_final/`）；功能回归 `scripts/qa/artifacts/v5_feature_e2e/`。最终 APK 与 `dist/ADeona-v1.1.0-debug.apk`、build 输出三者 SHA256 相同。

## 14. Lead 补验：v1.1.1 最近任务移除兜底（实现方自测，2026-12-22 09:04 +08:00）

> 性质：实现方（lead）在 **API 34 AVD 模拟器** 上的补充验证，不是独立 QA 复验；模型、数据、v1.1.0 的 QA 结论（§13）不变。

- 变更：Manifest 保留 `excludeFromRecents="true"`；`MainActivity` 运行时对任务 `setExcludeFromRecents(true)`，并在 `onTopResumedActivityChanged(false)`、`onPause`、`onUserLeaveHint`、`onStop` 中调用 `finishAndRemoveTask()`；`ExternalFlowGuard` 保护通知权限、Shizuku 授权、SAF 导出流程，`isInMultiWindowMode` 时保留界面；`onResume` 重置保护并再次标记任务。
- 根因：Android 14 Quickstep 上，直接从应用界面打开最近任务时任务先失去 top-resumed 状态，不会等待 `onPause`/`onUserLeaveHint`；仅声明 `excludeFromRecents` 或只在这几个旧回调中结束任务时仍能看到卡片。
- 版本：versionCode 3 / versionName 1.1.1，模型与 AI 资产同 v1.1.0（v5.0.0 @ 0.75，三项资产字节一致）。最终 APK 70,233,100 B，SHA256 `a78a4d1f77b1606a2f9de11c6750e0092175bad2f1c3d89862af2c106b5a5999`。
- 单测：`:app:testDebugUnitTest :app:assembleDebug --console=plain --no-daemon` BUILD SUCCESSFUL（37s），10 suites / 76 tests / 0 failures / 0 errors / 0 skipped；新增 `ExternalFlowGuardTest` 4 条。日志 `scripts/qa/artifacts/gradle_taskhide_v111_final.log`。
- 模拟器复验（安装 1.1.1 后）：
  - 启动等待 8s → 按最近任务：`topResumedActivity` 变为 launcher，Recents dump/截图无 `ADeona`/`adeona` 卡片；进程仍存活，`GuardService` `isForeground=true foregroundId=1001`。证据 `taskhide_recents_final_v111.xml/.png`。
  - 启动 → 按 Home → 打开最近任务：Recents dump 无 ADeona；进程仍存活。证据 `taskhide_recents_home_v111.xml/.png`（该组为同一代码逻辑的带日志构建验证）。
  - 记录页未拦截列表：发布一条正常通知，标记为漏拦，待导出 1 条；点“导出并清空”进入 DocumentsUI，任务未被结束（`ExternalFlowGuard` 生效）；点 SAVE 回到 App，提示“已导出 1 条漏拦记录，原文档已清空”，`files/missed_ads_pending.jsonl` 为 0 字节，导出 JSONL 1 行（`label=1, source=missed_ad, model_version=5.0.0`）；随后打开最近任务仍无 ADeona，进程存活、前台服务仍在。证据 `taskhide_final_{history,passed,passed2,marked,saf,after}.xml`、`taskhide_recents_final_v111_after_export.xml/.png`。
- 未验证/限制：仅 API 34 AVD；真实 Shizuku 授权弹窗路径仅按 `ExternalFlowGuard` 代码逻辑推断，未装 Shizuku 真机验证；分屏保留、极低内存/厂商 ROM 行为未测；v1.1.1 未重跑完整 22 项 E2E 与 `verify_v5 --apk`（模型资产未变化）。

## 15. ADeona 1.2.0 独立 E2E 与发布资产验证（2026-12-22，task-13）

> 独立 QA（qa-verify）。被测对象为 `scripts/qa/artifacts/adeona_v12_e2e/app-debug-adeona-v1.2.0.apk`：**70,445,177 B**，SHA256 `D220BA3AFD4E5D097B4AE67CC1112AB12760D536594AC58399CF4C230B3E3D81`（与 lead 给定一致）；`aapt2 dump badging` 为 `package com.adeona.app versionCode=4 versionName=1.2.0`，应用名 **ADeona**。安装后从设备拉回 `base.apk` 复核哈希一致（`65_installed_base.apk`）；`BuildConfig.UPDATE_BASE_URL` 为 `https://fastly.jsdelivr.net/gh/kaixuanjun/ADeona@main/update/`（`app/build.gradle.kts:20`）。仅写 `scripts/qa/**` 与 `docs/QA_REPORT.md`，未改生产代码/资产。

### 15.1 环境与范围

- Windows 主机；AVD `mrr2`（Android 14 / API 34，headless，`emulator-5554`）；adb 37.0.1；`scripts/qa/.venv` Python 3.13（onnx 1.24.0、onnxruntime 1.32.0、numpy 2.5.5）。模拟器上无 Shizuku（已装/运行状态为未安装），通知探针使用 `com.android.shell`。
- 发布资产验证脚本：`scripts/qa/verify_adeona_v12_release.py`（新增，独立于生产代码）；证据 `scripts/qa/artifacts/adeona_v12_e2e/release_verify.json`、`release_verify_stdout.txt`、`release_downloads/`。

### 15.2 发布资产与 workflow 静态校验

- **结果：48 PASS / 0 FAIL / 0 WARN / 1 UNVERIFIED / 3 INFO**（exit 0）。唯一 UNVERIFIED 为 `update/client.json` 在 CDN 返回 **HTTP 404**（测试时尚未发布，与 app 更新卡观察一致）；INFO 为 `meta.threshold=0.75`、ONNX 34 个 initializer（13 个 fp32、0 个 int8）与 `feedbackEndpoint` 为空。
- `update/model.json`（CDN）读取到的版本 **5.0.0**、`publishedAt=2026-12-22T03:16:37Z`；三文件经 CDN `repo copy` URL 与 GitHub Release `model-v5.0.0` 下载均 HTTP 200，**字节级 sha256/size 与本地 assets 一致**：
  - `ad_classifier.onnx`：2,160,544 B，`e0e48fdfdf0b040dea922cd5120a6f2efc382a1d7ea36651030bd7f847f87cee`
  - `vocab.json`：14,457 B，`193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`
  - `model_meta.json`：710 B，`86bb5bdb0e58fdc80d6e3e3ba7a1374568515d85269ce93bec824f0d584c2c71`
- 发布脚本/workflow 静态检查（PowerShell 解析、YAML/JSON 结构、文件与路径、manifest 项）均 PASS；`update/client.json` 缺失属发布内容未齐，不是静态脚本错误。

### 15.3 功能 E2E 结果（ADeona 1.2.0）

| # | 项目 | 结果 | 关键证据（均在 `scripts/qa/artifacts/adeona_v12_e2e/`） |
|---:|---|---|---|
| 1 | 安装、包名、应用名 ADeona | **PASS** | `01_install.txt`、`aapt2_badging.txt`、`65_installed_base.apk`、`02_home.png` |
| 2 | 首次启动 Android 13+ 通知权限弹窗 | **PASS**：弹出 `Allow ADeona to send you notifications?`，点 ALLOW 后 `POST_NOTIFICATIONS: granted=true` | `01_permission_dialog.png`、`ui_01_permission_dialog.xml`、`07_package_perms.txt` |
| 3 | 常驻通知 + 前台服务 | **PASS**：id=1001、`adeona_guard`、importance=LOW、flags 0x6a、category=service；标题“ADeona 常驻防护运行中”；GuardService `isForeground=true foregroundId=1001 types=40000000` | `06_notification_after_allow.txt`、`08_guard_service.txt`、`61_final_notification_dump.txt` |
| 4 | 监听授权状态刷新（QA-G01 回归） | **PASS**：disallow 后“等待通知监听连接”；前次 allow 后 292ms 仍旧文案、**562ms** 变为“通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 0 条”，无需切回 Activity | `14_notification_disallowed.txt`、`16_allow_timeline_fixed.json`、`17_allow_again_logcat.txt` |
| 5 | 正常通知放行 | **PASS**：午休/验证码/朋友恭喜 3 条保留；DB `allowed_recent` p=.031933/.016299/.039662，model 5.0.0 | `19_notifications_after_post.txt`、`06_db_dump.json`、`06_adeona.db*`、`ui_06_home_after.xml` |
| 6 | 广告通知拦截 | **PASS**：限时特惠/恭喜中奖两条未留在活跃通知；`history` 2 行 BLOCKED p=.971184/.957901，reason “AI 判定为广告营销”；daily scanned=5 blocked=2 | `19_notifications_after_post.txt`、`06_db_dump.json`、`ui_07_history.xml`、`07_history_blocked.png` |
| 7 | 未拦截列表展示 | **PASS**：“已拦截 2 条 · 未拦截 3 条”；3 张卡显示标题/正文/概率/模型 5.0.0/“标记为漏拦” | `ui_08_passed.xml`、`08_passed_list.png` |
| 8 | 标记为漏拦写 pending JSONL | **PASS**：标记周末聚餐→247 B 单行 id3，字段完整（label=1/source=missed_ad/app=Shell/package=com.android.shell/score=.03975/timestamp/model_version/notification_id=3）；UI“待导出 1 条”、Toast 正确 | `pending_01_mark_friend.jsonl`、`validate_pending_01.json`、`ui_09_marked.xml`、`09_marked_friend.png` |
| 9 | 恢复到未标记 | **PASS**：已标记卡片有明确“恢复到未标记”按钮；点击后 pending 变 0 B、UI 回“暂无待导出/标记为漏拦”、Toast“已取消漏拦，已从待导出文档移除” | `ui_10_marked_wait.xml`、`pending_02_restored.jsonl`、`validate_pending_02.json`、`10_restored_unmarked.png` |
| 10 | 再标记可重新加入 | **PASS**：再标记朋友+验证码→455 B 两行 ids [3,2]，validator 2 行合法；UI“待导出 2 条” | `pending_03_two_marked.jsonl`、`validate_pending_03.json`、`ui_14_two_marked.xml` |
| 11 | 反馈按钮 count=0 禁用 | **PASS**：初始 pending 0 时“导出并清空”“一键反馈”两个可点击节点均为 `enabled=false`（y=1059..1191） | `ui_07_history.xml` |
| 12 | 一键反馈弹窗文案 + 空上传人“匿名” | **PASS**：标题“一键反馈”；明确仅上传已标记；未标记不上传；绝不自动上传；显示“将上传已标记为漏拦的 2 条消息”；输入框 placeholder 灰色“匿名”，空值汇总行“将以上传人「匿名」上传 2 条已标记消息” | `ui_15_feedback_dialog.xml`、`12_feedback_dialog.png`、`ui_17_feedback_focus.xml`、`14_feedback_focus.png` |
| 13 | 反馈失败中文错误 + 文档保留 + 取消 | **PASS**：endpoint 未配置时弹窗红字“反馈上传地址未配置，暂时不能上传；已标记的消息仍保留在本机”；失败前后 pending 均 455 B 且 SHA256 同 `C7A979A3…59CCD8`；取消后文档/卡片不变 | `ui_16_feedback_after.xml`、`13_feedback_unconfigured.png`、`pending_04_after_feedback_fail.jsonl`、`ui_18_after_cancel.xml` |
| 14 | 输入昵称、真实上传并 accepted | **UNVERIFIED**：当前构建 `feedbackEndpoint` 为空、Worker 未就绪；仅验证到“匿名”与失败保留路径，未做真实 POST/响应 | `22_logcat_feedback_empty.txt`、`ui_15_feedback_dialog.xml` |
| 15 | SAF 导出保持 `.jsonl`（QA-G02 回归） | **PASS**：picker 建议 `adeona_missed_20261222_034236.jsonl`，实际保存 `/sdcard/Download/adeona_missed_20261222_034236.jsonl`（**无 `.txt`**），455 B、validator 2 行合法 | `ui_19_saf_picker.xml`、`15_saf_picker.png`、`exported_01_adeona_missed_20261222_034236.jsonl`、`validate_exported_01.json` |
| 16 | 导出后清空 pending、保留经 AI 放行列表 | **PASS**：Toast“已导出 2 条漏拦记录，原文档已清空”；pending 0 B；未拦截仍 3 条；卡片按钮恢复“标记为漏拦” | `pending_05_after_export.jsonl`、`ui_20_after_export.xml`、`16_after_export.png` |
| 17 | 设置页版本/阈值/模型显示 | **PASS**：阈值 0.75（默认 0.75）；关于页 ADeona 1.2.0（Build 4）、模型 5.0.0；自动更新卡正常渲染 | `ui_22_settings_top.xml`、`17_settings_top.png`、`ui_24_settings_low.xml`、`19_settings_low.png`、`ui_26_settings_update_full.xml` |
| 18 | 检查更新读取 CDN `update/model.json` | **PASS**：点击“检查更新”后显示“离线模型 已是最新 / 当前 5.0.0 · 最新 5.0.0”；客户端显示当前 1.2.0、最新版本未获取（因 client.json 404） | `24_settings_after_check2.png`、`ui_29_after_check2.xml`、`24_logcat_check_update.txt`、`25_logcat_check_update2.txt` |
| 19 | 客户端检查更新（client.json） | **UNVERIFIED**：CDN `update/client.json` 测试时 HTTP 404；app 显示“下载失败（HTTP 404）”，无 FATAL | `24_logcat_check_update.txt`、`release_verify.json` |
| 20 | 更新下载/安装真实流程 | **UNVERIFIED**：模型已是最新，“更新模型”不可用；client.json 未发布无新客户端可下载；只验证检查与状态 UI | `24_settings_after_check2.png` |
| 21 | 发布三文件 CDN/Release 下载与一致 | **PASS**：48 PASS 项见 §15.2 | `release_verify.json`、`release_verify_stdout.txt`、`release_downloads/` |
| 22 | 发布脚本/workflow 静态合法 | **PASS** | `release_verify.json` 的 static 检查项 |
| 23 | 常驻通知“暂停保护”动作 + 首页重开 | **PASS**：展开通知有“暂停保护”；点击后 app 通知 0 条、GuardService 记录 0、首页“已暂停”；首页开关重开→通知/服务恢复且文案正确 | `27_guard_shade_expanded.png`、`ui_35_shade_expanded.xml`、`28_notification_after_pause.txt`、`29_service_after_pause.txt`、`28_home_paused.png`、`29_home_resumed.png`、`30_notification_resumed.txt` |
| 24 | 最近任务隐藏（Home/onResume 路径）与存活 | **PASS**：Manifest `excludeFromRecents=true`；Home 后打开 Recents 只显示 Settings，无 ADeona；`dumpsys activity recents` 无 ADeona；pid 16666 存活，GuardService 前台 | `manifest_xmltree.txt`、`25_recents_settings_only.png`、`27_recents_after_home.txt`、`26_guard_service_after_home.txt`、`62_final_package_dump.txt`、`61_final_notification_dump.txt` |
| 25 | 全程 FATAL / 崩溃 / 模型加载失败 | **PASS**：最终 logcat `FATAL EXCEPTION` 0、`Process: com.adeona.app` 0；此前各阶段日志无 FATAL/OrtException/模型加载失败 | `32_logcat_full_e2e.txt`、`60_final_logcat.txt`、`20_logcat_after_post.txt`、`21_logcat_after_restore.txt` |
| 26 | 补充：应用前台直接按最近任务不显示 ADeona | **FAIL（间歇，QA-A01 待定级）**：多次复现当前应用卡片残留在概览；详见 §15.4 | `30_recents_from_app.png`、`37_recents_sample_1.png`、`41_recents_anim_off.png`、`43_recents_anim_off_after4s.png`、`46_recents_reenter.png` |

- **计数**：表 15-3 共 26 项，**PASS 22 / FAIL 1（仅 QA-A01，待定级）/ UNVERIFIED 3**；发布资产校验另计 **48 PASS / 0 FAIL / 0 WARN / 1 UNVERIFIED / 3 INFO**。任务书第 1 项原文限定“最近任务页面不显示 ADeona（onResume/Home 路径）”，该路径 PASS；第 26 项是 QA 额外发现的直接入口路径，单独列出供 lead 定级/决策。

### 15.4 QA-A01（待定级）：从 ADeona 前台直接按最近任务，概览中偶尔残留 ADeona 卡片

- **现象/复现**：启动 ADeona 使其前台（`am start -n com.adeona.app/.MainActivity`），等待 1.2–1.5s 后执行 `adb shell input keyevent KEYCODE_APP_SWITCH`（三键导航的最近任务），等待 0.6–4s 截图。概览中可见 **ADeona 卡片**（显示“保护中 / 今日拦截 2 / 今日扫描 5”等当前界面），持续到该次概览会话结束；而 `dumpsys activity recents` 已无 `com.adeona.app`。
- **实测记录**：
  - 首次直接按最近任务（等待前序操作完成后）：`30_recents_from_app.png` 显示 ADeona 卡片；稍后 UI dump 仅有“Screenshot”，dumpsys recents 0 匹配，pid 16666 存活。
  - 时间线运行 1：`31_recents_t02.png`（约 1.3s）显示 ADeona 卡片；`32_recents_t08.png`（约 2.4s）卡片已消失，只剩 Settings（说明偶发会自动清掉）。
  - 时间线运行 2（短等待）：`37_recents_sample_1.png`（约 0.8–1.2s）与 `37_recents_sample_3.png`（约 2.2–2.7s）均显示 ADeona 卡片；`38_recents_removal_timeline.txt` 从按键后约 67ms 起连续 12 次 `dumpsys activity recents` 均 **0 匹配**。
  - 动画关闭复测：临时把 `window_animation_scale/transition_animation_scale` 设 0（`40_anim_scales_before.txt` 记录原值，已恢复 1.0/1.0/1.0）：按键后 0.6s 与约 4s 截图（`41_recents_anim_off.png`、`43_recents_anim_off_after4s.png`，两者 SHA256 同为 `37ce76e1…4188b5`）仍显示 ADeona 卡片；`42/44` dumpsys recents 均 0 匹配。随后按 Home 再按最近任务，`46_recents_reenter.png` 只显示 Settings 卡片，ADeona 卡片消失。
  - 后续从概览退出、重新启动应用后再按最近任务（等待 1.3s 或 8s）：`48_recents_after8s.png`、`50_shortwait_recents.png`、`52_longwait_recents.png` 均无 ADeona 卡片，dumpsys 0 匹配——说明不是稳定必现，受入口时序/概览会话状态影响。
- **同步状态**：卡片刻度/观测期间进程一直存活（pid 16666），`GuardService isForeground=true foregroundId=1001 types=40000000`；常驻通知正常；最终 `dumpsys activity recents`、`dumpsys package`（excludeFromRecents=true）与源码（`MainActivity.kt:122-183` 在 `onTopResumedActivityChanged(false)/onPause/onUserLeaveHint/onStop` 中 `finishAndRemoveTask()`，`ExternalFlowGuard` 判活）均表明 app 的任务移除逻辑确实执行、系统 recents 数据模型中任务已移除。
- **判断**：这是概览 UI 层面的间歇性残留卡片，发生在“应用前台时直接进入最近任务”；Home/桌面→最近任务路径正常，进程/FGS 不受影响。由于用户可见的最近任务页在本轮多次显示 ADeona 卡片，不能把“最近任务隐藏”整体写成全路径 PASS；当前判为 **QA-A01（待定级）**。根因尚未最终归属：系统 recents 列表已无该任务而 Quickstep 概览仍显示旧卡片（退出再进概览即消失），更像 `finishAndRemoveTask()` 与概览进入动画/快照刷新的时序问题（系统侧或 app 生命周期调用时机），需 Android/UI 负责人复核是否可在 app 侧规避（例如完成移除的时机/任务排除策略）或由 lead 接受为已知限制。**未修改任何生产代码**，设备动画缩放已恢复。

### 15.5 结论与发布建议

- **改名/版本/权限/常驻前台/监听状态/通知分类/未拦截与漏拦导出/反馈失败保留/设置与 CDN 模型读取**均按预期通过；`verify_adeona_v12_release.py` 的 48 项资产/静态校验通过，三件套 CDN 与 Release 均 200 且与 assets 字节一致。
- **OPEN**：① QA-A01 最近任务直接入口间歇性卡片残留（需定级/决策）；② `update/client.json` 尚未发布（客户端检查 404 预期，UNVERIFIED）；③ 真 Worker 上传与 accepted、更新包下载/安装为 UNVERIFIED（受无 endpoint/已是最新限制）。除以上外，未发现 FATAL、崩溃、模型加载失败或数据丢失；最终 logcat 0 FATAL。
- **模型门禁**：ADeona 1.2.0 内置模型与 §13 最终 v5.0.0 权重/资产一致（ONNX sha `e0e48fdf…`，阈值 0.75）；§13 记录的模型硬门禁 4 项 FAIL（old269 AUC、locked600 R/AUC/key normals、overall）仍是既有风险，不因本次 APK 改名/功能升级而消除，发布说明不应写成“全部门禁通过”。

### 15.6 限制

- 仅 API 34 AVD `mrr2`（headless、3 键导航、`com.android.shell` 发通知）；未测物理机、Android 15+、其他厂商 ROM/手势导航、第三方 App 通知、真实 Shizuku 授权与长时后台保活。
- OTP 探针正文经 `adb shell cmd notification post` 传参时被 shell 按空格截断为“验证码 您的登录验证码是”（测试输入现象，非 app 解析/展示问题）；其余探针正文完整。
- 真实反馈上传（Worker）未验证；取消反馈仅通过 UI 状态/文档未变与“endpoint 为空时无请求”观察，未做抓包；`client.json` 404 属发布内容状态，更新下载/安装未实测。
- 最近任务 QA-A01 为间歇现象，测试包含 `KEYCODE_APP_SWITCH` 与关闭动画的辅助复现；未覆盖手势导航/分屏/低内存；未修改 app 生命周期代码。

### 15.7 证据归档

- 目录：`scripts/qa/artifacts/adeona_v12_e2e/`（含 APK 快照 `app-debug-adeona-v1.2.0.apk`、安装包哈希复核 `65_installed_base.apk`）；关键汇总：`release_verify.json`、`release_verify_stdout.txt`、`06_db_dump.json`、`validate_*.json`、`38_recents_removal_timeline.txt`、`60_final_logcat.txt`、`61_final_notification_dump.txt`。
- 截图：`01_permission_dialog.png`、`02_home.png`、`04_home_after_notifications.png`、`07_history_blocked.png`、`08_passed_list.png`、`09_marked_friend.png`、`10_restored_unmarked.png`、`11_two_marked_top.png`、`12_feedback_dialog.png`、`14_feedback_focus.png`、`13_feedback_unconfigured.png`、`15_saf_picker.png`、`16_after_export.png`、`17_settings_top.png`、`19_settings_low.png`、`24_settings_after_check2.png`、`26_guard_shade_clean.png`、`27_guard_shade_expanded.png`、`25_recents_settings_only.png`、`30_recents_from_app.png`、`37_recents_sample_1.png`、`37_recents_sample_3.png`、`41_recents_anim_off.png`、`43_recents_anim_off_after4s.png`、`46_recents_reenter.png`、`48_recents_after8s.png`；对应 XML/日志/DB 文件同目录，共 150+ 文件。
- 复算/校验命令（QA venv）：
  - `scripts/qa/.venv/Scripts/python.exe scripts/qa/verify_adeona_v12_release.py`（48/0/1/3，见 stdout）
  - `scripts/qa/.venv/Scripts/python.exe scripts/qa/inspect_db.py scripts/qa/artifacts/adeona_v12_e2e/06_adeona.db --json-out scripts/qa/artifacts/adeona_v12_e2e/06_db_dump.json`（DB 解析）
  - `scripts/qa/.venv/Scripts/python.exe scripts/qa/validate_missed_jsonl.py <file> --expect-count N`（各 pending/export 文件校验）

## 16. 最终 debug APK 16BA53D0 聚焦复验（2026-12-22 12:18–12:28 +08，前置证据）

### 16.1 被测对象与安装

- APK 快照：`scripts/qa/artifacts/adeona_v12_final/app-debug-adeona-v1.2.0-final.apk`，**70,538,828 B**，SHA-256 `16ba53d0011d03e4431b3038f81945d08e0fa040c89711e5b4c5f9c51e83d0a7`；`aapt2`：com.adeona.app / versionCode 4 / versionName 1.2.0 / ADeona，`excludeFromRecents=true`；笼统的旧 debug 证据见 §15（D220BA3A）。
- 干净安装后撤销通知权限、关闭 listener；启动显示系统通知权限弹窗，点 ALLOW 后 `POST_NOTIFICATIONS: granted=true`；首页保护中。初始常驻通知“ADeona 常驻防护运行中 / 等待开启通知使用权 · 今日已拦截 0 条”，`GuardService isForeground=true foregroundId=1001 types=40000000`；allow_listener 后文案变为“通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 0 条”，UI 通知使用权“已连接”。证据：`01_permission_dialog.png`、`04_disallow_listener.txt`、`07_permission.txt`、`08_guard_service_initial.txt`、`09_notification_after_listener.txt`、`ui_02_home.xml`、`ui_03_home_connected.xml`、`03_home_connected.png`。
- 发正常通知“周末聚餐 / 听说你中奖了，恭喜！周末有空一起吃饭吗？”→首页今日扫描 1/拦截 0；记录页“未拦截 1”；标记得 pending 247 B 单行 id1；UI“待导出 1 条 · 本机 JSONL”。证据：`10_post_normal.txt`、`11_notification_after_normal.txt`、`ui_04_home_after.xml`、`ui_06_passed.xml`、`ui_07_marked.xml`、`13_pending_validate.json`。
- 注意：`13_pending_after_mark.jsonl`（248 B）经 `adb shell cat` 拉取被 PTY 转成 CRLF，validator 报 CR 错误；这是传输问题，改用 `exec-out` 的正确字节以 `20_pending_second_mark.jsonl` 223 B 校验通过。

### 16.2 一键反馈上传与 QA-A02 观察项

- 第一次上传（正常通知 id1，endpoint 为 gcore `update/config.json` 的 `https://adeona-feedback.pages.dev/v1/feedback`）：点“同意并上传”，5 s 后 `14_pending_after_upload.jsonl` 为 **0 B**（`14_pending_validate.json` ok count0），但弹窗仍停留并显示“将以上传人「匿名」上传 0 条已标记消息”；点取消后 UI 回到“暂无待导出的漏拦记录”、未拦截 1 条保留。证据：`07_feedback_dialog.png`、`ui_08_feedback_dialog.xml`、`ui_09_after_upload.xml`、`08_after_upload.png`、`ui_10_after_cancel.xml`。
- 第二次（项目提醒 id2）：`20_pending_second_mark.jsonl` 223 B / id2 校验通过；点同意后 4 s 内弹窗自动关闭，Snackbar“已上传 1 条，原文档已清空”，UI 暂无待导出、未拦截 2 条保留；`21_pending_after_upload2.jsonl` 0 B（`21_pending_validate2.json`）。证据：`ui_18_feedback2_dialog.xml`、`21_feedback2_after_upload.png`、`ui_19_feedback2_after_upload.xml`、`ui_20_feedback2_after_6s.xml`、`22_logcat_upload2.txt`。
- **观察项 QA-A02（轻微 UI 时序，非阻塞）**：第一次上传成功清空 pending 后弹窗未自动关闭，第二次正常。当前源码 `app/src/main/java/com/adeona/app/ui/screens/HistoryScreen.kt:146-153` 的 `LaunchedEffect(missed.count, showUploadDialog)` 条件为 `if (showUploadDialog && missed.count == 0 && !uploadingMissed)`，key 未包含 `uploadingMissed`；当 `missed.count` 先于 `uploadingMissed=false` 变化时 effect 不重跑。`AppViewModel.kt:433-454` 成功才清 pending 并 finally 复位 uploading（pending 0 B 只能来自成功路径）。建议把 `uploadingMissed` 加入 key。release 单次上传未见此现象（§17）。

### 16.3 设置检查更新与最近任务（16BA）

- update 卡初始/点击后：客户端“失败 / 当前 1.2.0 · 最新版本未获取”，离线模型“已是最新 / 当前 5.0.0 · 最新 5.0.0”，错误“下载失败（HTTP 404）”；`16_logcat_update_check.txt` 仅 `W UpdateManager: 检查客户端更新失败: UpdateException: 下载失败（HTTP 404）`。gcore：`update/model.json` 200、`config.json` 200（feedbackEndpoint 已配置）、`client.json` 404。证据：`ui_12/13/14_settings_*.xml`、`10_settings_update_before.png`、`11_settings_checking.png`、`12_settings_after_check.png`、`cdn_config.json.txt`。
- 最近任务 QA-A01 在 16BA 的 API 34 AVD 上仍间歇复现：序列 A 直接 `KEYCODE_APP_SWITCH` 后 1/3/6 s 截图均见 ADeona Home 卡（`18_recents_a1_t1.png`、`19_recents_a1_t3.png`、`20_recents_a1_t6.png`，sha 相同）；之后三次 direct/Home 重进只显示 Settings（`21/22/23/24/25/26`）。force-stop 冷启动后再测：t1 为占位卡（`28_fresh_recents_t1.png`），t3/t6 为 ADeona UI 卡（`29_fresh_recents_t3.png`、`30_fresh_recents_t6.png`），两次 relaunch direct 1/4 s 仍有 ADeona 卡（`31–34`），Home→最近任务 1/4 s 仅 Settings（`35/36`）；所有节点 `dumpsys activity recents` 对 com.adeona.app 0 匹配，焦点/任务列表显示 launcher。最终 FGS 存活（`24_final_fgs_line.txt`），logcat FATAL/崩溃 0、crash buffer 0 B（`23_logcat_crash_buffer.txt`）。
- 源码已含 `setRecentsScreenshotEnabled(false)`、`finishAndRemoveTask()`（`MainActivity.kt:172/181-186`），但未能消除直接入口的间歇卡片；结论维持 QA-A01（API 34 AVD Quickstep 侧残留，Home 路径正常，不阻断常驻防护），不修改生产代码。

### 16.4 证据归档

- `scripts/qa/artifacts/adeona_v12_final/`（89 文件）：APK 快照、`aapt2_badging.txt`、`manifest_xmltree.txt`、UI XML/截图、pending JSONL 与校验 JSON、logcat/更新日志、recents 截图与 `18_recents_fresh_timeline.txt`。

## 17. 最终发布对象：ADeona 1.2.0 固定签名 release APK（25DC4F68，2026-12-22 12:27–12:36 +08）

### 17.1 被测对象、签名与资产

- 交付包：`scripts/qa/artifacts/adeona_v12_release/app-release-adeona-v1.2.0.apk`（原构建输出 `app/build/outputs/apk/release/app-release.apk`），**63,848,033 B**，SHA-256 `25DC4F688E5AB316FF9C961717E6A2CE717449E3573275363ABE24291815B12F`。
- `apksigner verify --verbose --print-certs`：**Verifies**（APK Signature Scheme v2=true；v1/v3=false），Signer #1 `CN=ADeona, O=ADeona, C=CN`，RSA 4096；证书 SHA-256 `24a492b3fba3e917a3768bf2f65b1ef9bc747a6457295cb02567345a25e9fa7f`（`apksigner_verify.txt`）。
- `aapt2`/`dumpsys package`：package com.adeona.app、versionCode 4 / versionName 1.2.0、label ADeona；`pkgFlags=[ HAS_CODE ALLOW_CLEAR_USER_DATA ]`（无 DEBUGGABLE）、targetSdk 34；主进程 ABI x86_64。安装后设备 `/data/app/.../base.apk` 回拉 SHA-256 与交付包完全一致（`installed_release_base.apk`、`29_pm_path.txt`、`30_final_package.txt`）。
- 包内模型资产（`release_apk_assets.json`）：`assets/ai/ad_classifier.onnx` 2,160,544 B `E0E48FDF…87CEE`、`vocab.json` 14,457 B `193B6479…9C89B75`、`model_meta.json` 710 B `86BB5BDB…584C2C71`，三项与本地 `app/src/main/assets/ai` 逐字节一致，allMatch=true；与 §13 最终 v5.0.0 权重一致，阈值 0.75。
- 发布 CDN 探测（`40_gcore_probe.txt`，gcore `@main/update/`）：`model.json` 200 / 823 B / `e1bd1a23…098061`（与本地 `update/model.json` 一致）；`config.json` 200 / 77 B / `1b049a8c…dc9810`，`feedbackEndpoint=https://adeona-feedback.pages.dev/v1/feedback`；`client.json` **404**（74 B，尚未发布）。`update/model.json` 三文件 release URL 及 CDN repo copy 在 §15 的 `release_verify` 中已验证可下载且哈希一致（48 PASS / 0 FAIL / 1 UNVERIFIED / 3 INFO，唯一 UNVERIFIED 为 client.json 404）。

### 17.2 安装、权限、监听与分类（真 release 包）

- 卸载 16BA debug（`Success`，`01_uninstall_debug.txt`）→ 安装 release（`Success`，`02_install_release.txt`）→ 启动显示系统通知权限弹窗（`01_permission_dialog.png`、`ui_01_permission_dialog.xml`）；点 ALLOW 后 `POST_NOTIFICATIONS: granted=true`（`04_permission_version.txt`）。
- `GuardService` 前台：`isForeground=true foregroundId=1001 types=40000000`；初始通知标题“ADeona 常驻防护运行中”、正文“等待开启通知使用权 · 今日已拦截 0 条”；`cmd notification allow_listener` 后正文“通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 0 条”，首页通知使用权“已连接”。证据：`05_guard_initial.txt`、`06_notification_initial.txt`、`07_notification_after_listener.txt`、`08_guard_after_listener.txt`、`09_enabled_listeners.txt`、`02_home_after_allow.png`、`03_home_connected.png`、`ui_03_home_connected.xml`。
- 发正常通知（`项目提醒 / 明天上午十点开会，别迟到`）与广告通知（`限时特惠 / 限时特惠，全场5折，手慢无！`）各 1 条：5 s 后正常通知保留在活跃通知，广告通知不在活跃列表；首页“今日拦截 1 / 今日扫描 2”，累计拦截 1 / 扫描 2，常驻通知“今日已拦截 1 条”。DB（adb root 拉取 `33_adeona.db*`，`inspect_db.py` → `33_db_dump.json`）：`allowed_recent` 1 行 id1 `项目提醒` p=0.025499、`history` 1 行 BLOCKED `限时特惠` p=0.956222（reason `AI 判定为广告营销 (p=0.96)`、model 5.0.0）、`daily_stats` 2026-12-22 scanned=2 blocked=1。证据：`10_post_normal.txt`、`11_post_ad.txt`、`12_notification_after_posts.txt`、`04_home_after_posts.png`、`ui_04_home_after_posts.xml`、`13_guard_after_posts.txt`、`33_db_dump.json`。

### 17.3 漏拦标记、匿名上传弹窗与配置上传

- 记录页→未拦截 Tab（`未拦截 1`，卡片“项目提醒 广告概率 3% 模型 5.0.0 标记为漏拦”）→点击“标记为漏拦”→UI“待导出 1 条 · 本机 JSONL”，卡片胶囊“已记为漏拦 · 已写入待导出文档”，Toast“已记录为漏拦，消息内容已写入本机待导出文档”。证据：`ui_05_history.xml`、`ui_06_passed.xml`、`ui_07_marked.xml`、`05_passed_list.png`。
- release 不可调试：`run-as com.adeona.app cat files/missed_ads_pending.jsonl` 返回 `run-as: package not debuggable: com.adeona.app`（47 B），**不是 app 数据**；该 47 B 输出另存 `14_runas_not_debuggable.txt` / `14_pending_marked.jsonl`（及 14b）。通过 `adb root`（emulator 支持）读取真实 pending：`14c_pending_marked.jsonl` **223 B / 1 行 / id1**，`validate_missed_jsonl.py --expect-count 1` → ok（`14c_pending_validate.json`），内容 `{"text":"项目提醒 明天上午十点开会，别迟到","label":1,"source":"missed_ad","app":"Shell","package":"com.android.shell","score":0.025499,"timestamp":1797913817618,"model_version":"5.0.0","notification_id":1}`。
- 点“一键反馈”：弹窗完整显示标题“一键反馈”、说明“将上传已标记为漏拦的 1 条消息…未标记的消息不会上传，软件也绝不会自动上传任何数据。”、输入框“上传人（选填）”/placeholder“匿名”（未聚焦）、支持文本“留空将匿名上传；填写昵称后会出现在模型更新感谢名单中”、汇总“将以上传人「匿名」上传 1 条已标记消息”、按钮“取消/同意并上传”。证据：`06_feedback_dialog.png`、`ui_08_feedback_dialog.xml`。
- 点“同意并上传”，等待 6 s：弹窗自动关闭，UI 回到记录页“暂无待导出的漏拦记录”、未拦截 1 条仍保留、可重新标记；`15_pending_after_upload.jsonl` **0 B**（`15_pending_validate.json` ok count0）；`33_pending_final.jsonl` 0 B。证据：`07_after_upload.png`、`ui_09_after_upload.xml`、`15_pending_after_upload.jsonl`。**配置 endpoint 的本机上传流程 PASS**：gcore config 已配置非空 HTTPS endpoint，点击同意后 pending 清空且仅成功路径会 `clearMissedDocument()`；**服务端实际接收/落库/感谢名单为 UNVERIFIED**（未抓包，无服务端查询结果）。

### 17.4 设置检查更新

- 设置页顶部“判定阈值 0.75 / 默认值 0.75”（`ui_11_settings_top.xml`、`08_settings_top.png`）；滚至“自动更新”卡（`ui_15_settings_update_after.xml`、`13_settings_update_after.png`）：点击“检查更新”后显示 **客户端 失败 / 当前 1.2.0 · 最新版本未获取**，**离线模型 已是最新 / 当前 5.0.0 · 最新 5.0.0**，错误红字 **下载失败（HTTP 404）**，按钮恢复可用；`12_logcat_update_check.txt` 记录 `W UpdateManager: 检查客户端更新失败: UpdateException: 下载失败（HTTP 404）`，无其它异常。
- 结论：模型清单读取与“已是最新 v5.0.0”判定 PASS；客户端检查因 CDN `update/client.json` 尚未发布而 404（与 gcore 探测一致），客户端新版本下载/安装为 **UNVERIFIED**，不判 app 缺陷。

### 17.5 最近任务路径（QA-A01 在 release 的复测）

- 首次 release 直接路径（`am start` 1.2 s → `KEYCODE_APP_SWITCH`，1.2/3.4/6.4 s）：`20/21/22_recents_direct_t*` 仅显示 Settings 卡片，无 ADeona；`dumpsys activity recents` 0 匹配（`20_recents_direct_dumpsys.txt`）。Home 路径（app→Home→再次 APP_SWITCH）：`24_recents_after_home_path.png` 仅 Settings（sha 与 22 相同）。
- 第二次 release 对照（先确认 `mCurrentFocus=com.adeona.app/.MainActivity`，截图 `25_app_before_direct.png` 显示 ADeona 首页，再 `KEYCODE_APP_SWITCH`）：`26_recents_direct2_t1.png`（1.3 s）与 `27_recents_direct2_t3.png`（3.5 s）均显示 **ADeona 卡片**（“保护中 / 今日拦截 1 / 今日扫描 2 / 通知使用权已连接”）；同时 `25_recents_direct2_dumpsys.txt` 中 `com.adeona.app` **0 匹配**，焦点在 `QuickstepLauncher`。随后 Home→启动→Home→最近任务：`28_recents_after_home2.png` 仅 Settings（`26_recents_home2_dumpsys.txt` 0 匹配）。
- 结论：**QA-A01 间歇现象在 release 上也复现**（release 直接入口 2 次中 1 次在概览中保留 ADeona 卡片 1.3–3.5 s+；另一次及 Home 路径 2/2 无卡片）；任务已从系统 recents 移除、进程与 FGS 继续存活（`27_guard_final.txt`）。维持 §15.4 的 API 34 AVD Quickstep 限制/非阻塞定级，不因签名或截图开关变化而彻底消除；UI 负责人/lead 可决定是否后续在 app 侧调整移除时机。

### 17.6 日志、完整性及最终结论

- 日志：release 证据目录内 4 个 `*logcat*.txt`（含 `12_logcat_update_check.txt`、`16_logcat_upload.txt`、`28_logcat_release_final.txt` 856 行）汇总扫描 `FATAL EXCEPTION|ANR in com.adeona|OrtException|Process: com.adeona.app|模型加载失败` 命中 **0**；crash buffer 0 B（`28b_logcat_crash.txt`）。最终设备状态：POST_NOTIFICATIONS granted=true、enabled listener 含 `com.adeona.app/com.adeona.app.service.AdGuardListenerService`、GuardService isForeground=true id1001 types40000000、常驻通知“通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 1 条”（`30_final_package.txt`、`31_final_listeners.txt`、`32_final_notifications.txt`、`27_guard_final.txt`）。
- **最终验收对象**：`app-release.apk` / 快照 `adeona_v12_release/app-release-adeona-v1.2.0.apk`，63,848,033 B，SHA-256 `25DC4F688E5AB316FF9C961717E6A2CE717449E3573275363ABE24291815B12F`，v2 签名证书 SHA-256 `24a492b3fba3e917a3768bf2f65b1ef9bc747a6457295cb02567345a25e9fa7f`。§15（D220BA3A）与 §16（16BA53D0）debug 证据作为前置迭代证据保留，不替代本 release 对象。
- **结论（固定签名 release）**：安装/启动、通知权限、常驻前台服务、通知监听就绪文案、正常通知保留与广告通知拦截（p=0.0255 allowed / p=0.9562 BLOCKED）、未拦截标记与 pending JSONL、匿名上传弹窗与本机上传清空、设置页阈值/版本与模型更新检查、Home 路径最近任务清理、无 FATAL 均 **PASS**。**OPEN/UNVERIFIED**：① QA-A01 最近任务直接入口间歇性卡片残留（API34 AVD，任务已从系统移除、防护不中断，非阻塞）；② `update/client.json` 仍 404，客户端更新下载/安装未验证（UNVERIFIED）；③ 反馈真实服务端接收/落库未抓包验证（本机成功路径与 pending 清空 PASS，服务端 UNVERIFIED）；④ QA-A02 反馈弹窗关闭时序（16BA 第一次复现，源码 key 未含 uploadingMissed，release 单次正常，建议修复为非阻塞轻微 UI 观察项）。模型硬门禁 4 项 FAIL 沿用 §13（old269 AUC、locked600 R/AUC、locked key normals、overall），本次验收不改变该结论，发布说明不得写“全部门禁通过”。
- **证据归档**：`scripts/qa/artifacts/adeona_v12_release/`（95+ 文件，含 release APK 快照、`apksigner_verify.txt`、`aapt2_badging.txt`、`release_apk_assets.json`、`40_gcore_probe.txt`、UI XML/截图、pending JSONL/校验、DB 与 `33_db_dump.json`、4 份 logcat 与 crash buffer）；`scripts/qa/artifacts/adeona_v12_final/`（89 文件，16BA 前置复验）。

## 18. CI Release 固定签名对象补验：`client-v1.2.0` / ADeona v1.2.0 APK（46CF57F5，2026-12-22 13:15–13:28 +08，task-15）

### 18.1 被测对象、签名、Manifest 与内置资产

- 最终 CI Release 产物：`scripts/qa/artifacts/adeona_v12_ci_release/ADeona-v1.2.0.apk`（63,848,033 B，SHA-256 `46cf57f5bdb8023f6e723462bb52ab66e558fc4a92d2b43d2c1b0825e7a0bb62`）；与 `dist/ADeona-v1.2.0.apk` 字节一致，与 gcore/fastly `update/client.json`（均 200/325 B；versionCode 4、versionName 1.2.0、sizeBytes 63848033、sha256 `46cf…0bb62`、apkUrl `https://github.com/kaixuanjun/ADeona/releases/download/client-v1.2.0/ADeona-v1.2.0.apk`）逐项一致。证据 `apk_sha256.txt`、`gcore_update_client.json`、`host_cdn_probe_1327.txt`。
- `apksigner verify --verbose --print-certs` 退出 0：`Verifies`，v2=true（v1/v3=false）；证书 DN `CN=ADeona, O=ADeona, C=CN`，SHA-256 `24a492b3fba3e917a3768bf2f65b1ef9bc747a6457295cb02567345a25e9fa7f`，与 §17 固定签名 release 25DC4F68 的证书相同。证据 `apksigner_verify.txt`。
- `aapt2`：package `com.adeona.app`，versionCode 4 / versionName 1.2.0，label ADeona，launchable-activity `com.adeona.app.MainActivity`，minSdk 26 / targetSdk 34，无 debuggable 标志；`excludeFromRecents=true`、GuardService `foregroundServiceType=0x40000000`。证据 `aapt2_badging.txt`、`manifest_xmltree.txt`。
- 内置三项模型资产与 assets 源、`update/model.json` 逐字节一致（`apk_assets_check.json`，apk 内无其他 assets/ai 条目）：`ad_classifier.onnx` 2,160,544 B `e0e48fdf…f87cce`；`vocab.json` 14,457 B `193b6479…9bc89b75`；`model_meta.json` 710 B `86bb5bdb…584c2c71`。
- dex URL 字符串（`apk_config_strings.json`）：`gcore.jsdelivr.net` 1、`fastly.jsdelivr.net` 0、`adeona-feedback.pages.dev/v1/feedback` 1、`kaixuanjun/ADeona@main/update/` 1；CI 构建绑定 gcore 更新源并内置反馈兜底 endpoint。

### 18.2 安装、首启授权与常驻/监听服务

- 卸载旧包后安装成功（`install_output.txt`）；`pm clear`、撤销 POST_NOTIFICATIONS、关闭 listener 后冷启动，系统权限弹窗 `Allow ADeona to send you notifications?` 正常出现（`ci_01_launch_permission.png`、`ci_04_launch_ui.xml`），点 ALLOW 后 `POST_NOTIFICATIONS: granted=true`（`ci_05_permission_after_allow.txt`、`ci_02_home_after_allow.png`）。
- 监听关闭阶段 GuardService 已为前台：`isForeground=true foregroundId=1001 types=40000000`；常驻通知 id=1001/channel `adeona_guard`/flags 0x6a，title `ADeona 常驻防护运行中`，text `等待开启通知使用权 · 今日已拦截 0 条`（`ci_05_service_before_listener.txt`、`ci_05_notif_before_listener.txt`）。
- `cmd notification allow_listener com.adeona.app/com.adeona.app.service.AdGuardListenerService` 后 1.5 s：listener ServiceRecord 存在，常驻通知刷新为 `通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 0 条`（`ci_06_service_after_listener.txt`、`ci_06_notif_after_listener.txt`），无需切回 Activity（QA-G01 保持关闭）。

### 18.3 通知拦截基本路径（2 正常保留 / 2 广告拦截）

- 测试工具注意：首次以 adbd root(uid 0) 调 `cmd notification post` 被系统拒绝（`NameNotFoundException: root`），不是 app 缺陷，失败日志已删除；`adb unroot` 回到 shell(uid 2000) 后重新发布成功（`ci_08_notifications_after_post.txt`、`ci_08_logcat_after_post.txt`）。
- 发布 2 正常 + 2 广告 5 s 后：正常 tags `ci_v12_normal`（同事消息…）、`ci_v12_otp`（验证码 482913）仍在活跃 NotificationRecord；广告 tags `ci_v12_ad_promo`（限时特惠）、`ci_v12_ad_coupon`（100元无门槛优惠券）不在活跃记录；首页显示 `今日拦截 2 / 今日扫描 4 / 累计拦截 2 · 累计扫描 4 · 已反馈 0`（`ci_08_home_ui.xml`、`ci_03_home_after_intercept.png`）。
- DB 快照（`ci_02_db_dump.json`）：allowed_recent 2 行（同事消息 p=0.029762486、验证码 p=0.022489961，均 model 5.0.0）；history 2 行 BLOCKED（限时特惠 p=0.970640123、恭喜中奖 p=0.955417813，reason `AI 判定为广告营销 (p=0.97/0.96)`）；daily_stats `2026-12-22 scanned=4/blocked=2`；全部 model_version 5.0.0。

### 18.4 设置页检查更新

- 设置页阈值 0.75 / 默认 0.75；更新卡初始与点击“检查更新”后（400 ms/4 s）均显示：客户端 `已是最新 · 当前 1.2.0 · 最新 1.2.0 · 60.9 MB`，离线模型 `已是最新 · 当前 5.0.0 · 最新 5.0.0`，`上次检查：05:22`，无 HTTP 404/错误红字（`ci_06_settings_update_initial.png`、`ci_08_settings_after_check.png`、`ci_09_settings_update_ui.xml`、`ci_10_after_check_ui.xml`）。`ci_10_logcat_update_check.txt` 无 `UpdateManager` 失败/404、FATAL 0。客户端更新检查 PASS（§17 的 404 已随 `client.json` 发布消除）。
- 观察 WARN（非阻塞、非 CI APK 缺陷）：13:27 现场抓取 `host_cdn_probe_1327.txt`，gcore `config.json` 200/77 B（endpoint `https://adeona-feedback.pages.dev/v1/feedback`）而 fastly `config.json` 仍 200/29 B（`feedbackEndpoint: ""`，Age 7176 s）；gcore/fastly `client.json` 均已是 1.2.0。CI APK 内更新源为 gcore 且内置反馈 endpoint，实测更新与上传均正常；fastly 旧缓存可后续清洗/等待过期。

### 18.5 标记 → 一键反馈 → pending 清空 → KV 收到

- 未拦截列表标记 1 条验证码 → UI `待导出 1 条 · 本机 JSONL`、胶囊 `已记为漏拦 · 已写入待导出文档`；`files/missed_ads_pending.jsonl` 255 B，SHA-256 `293a2b19f51bd744dccda77fb8f2cb6a6d61df128083b90c1947030fcea61c90`；单行 id=2，text `验证码 您的登录验证码是482913，五分钟内有效，请勿告诉他人`，label=1/source=missed_ad/app=Shell/package=com.android.shell/score=0.02249/model_version=5.0.0；validator `ok=true,count=1,notification_ids=[2],errors=[]`（`ci_03_pending_marked.jsonl`、`ci_03_validate_pending.json`、`ci_11_marked.png`、`ci_12_marked_ui.xml`）。
- 一键反馈弹窗（`ci_12_feedback_dialog.png`、`ci_13_feedback_dialog_ui.xml`）：标题 一键反馈；说明含“未标记的消息不会上传，软件也绝不会自动上传任何数据”；上传人（选填）/placeholder 匿名/说明文字；汇总 `将以上传人「匿名」上传 1 条已标记消息`；按钮 取消/同意并上传。
- 点“同意并上传”，6 s 后弹窗关闭，UI 回到记录页，`已拦截 2 条 · 未拦截 2 条` 仍在，`暂无待导出的漏拦记录`；`pending` 文件 0 B，validator `ok=true,count=0`（`ci_13_after_feedback.png`、`ci_14_after_feedback_ui.xml`、`ci_04_pending_after_feedback.jsonl`、`ci_04_validate_pending_after_feedback.json`）。
- Worker KV 只读复核（系统 python `scripts/qa/kv_feedback_probe.py`，未调用 `/v1/ack`，仅 GET `/v1/export?limit=100`）：基线 3 个信封 `20261222-042139-0bcd28`、`20261222-042714-58769d`、`20261222-043157-0fe5a9`（`kv_before.json`）；上传后 4 个信封，唯一新增 `inbox:20261222-052517-b1567a`（`kv_after_verify.json`）。新增信封 AES-256-GCM 解密成功：uploader `匿名`、clientVersion `1.2.0`、modelVersion `5.0.0`、line_count 1、all_label1_missed_ad=true、expected_text_match=true（文本精确命中）、is_new_key=true；旧 3 个信封保留。**端到端（App 标记→弹窗→上传→KV 落库）PASS**。

### 18.6 日志、最终设备状态与完整性

- 成功阶段 logcat（`ci_08_logcat_after_post.txt`、`ci_10_logcat_update_check.txt`、`ci_14_logcat_feedback.txt`）扫描 `FATAL EXCEPTION|OrtException|ANR in com.adeona.app|Process: com.adeona.app.*died` 命中 0。
- 最终设备状态（`ci_final_state.txt`）：pid 22007；`POST_NOTIFICATIONS` granted；enabled listeners 含旧的 `com.adkiller.app` 条目及 `com.adeona.app/com.adeona.app.service.AdGuardListenerService`；GuardService `isForeground=true foregroundId=1001 types=40000000`；pending 0 B；常驻通知就绪且显示已拦截 2 条。
- CI Release 证据目录 `scripts/qa/artifacts/adeona_v12_ci_release/`（APK、静态校验 JSON/txt、CDN 抓取、UI XML/截图、DB、pending/validate、KV before/after、logcat、`ci_final_state.txt`、`SHA256SUMS.txt`、本报告副本 `report.md`）；冗余别名目录 `scripts/qa/artifacts/adeona_v12_ci/` 含同一完整 APK 副本。

### 18.7 结论与残余

- **task-15 范围内 PASS（18 项）：** APK size/sha 与 client.json 一致；v2 签名与固定证书一致；versionCode/Name/manifest/debuggable/FGS/excludeFromRecents；3/3 资产字节一致；dex gcore/反馈 endpoint；安装与权限弹窗；GuardService 与常驻通知；listener 就绪文案；2 正常保留 + 2 广告拦截；DB/UI 模型 5.0.0 与计数；客户端更新已是最新（无 404）；模型最新；pending 255 B/合法 JSONL；反馈弹窗文案与匿名默认；上传后 pending 0 B/UI 清空；KV 新增信封解密且文本匹配；日志无 FATAL/OrtException/ANR。**0 FAIL。**
- **WARN（1，非阻塞）：** fastly `config.json` 仍旧空 endpoint（gcore 正常，CI APK 使用 gcore 且上传成功）。
- **UNVERIFIED（2）：** 客户端 APK 实际下载/安装更新流程（本轮只核对“已是最新”检查，无新版本可下载）；Worker 收到后的感谢名单/训练触发链路（仅核对 KV 落库与解密，未跑后台后续流程）。
- 沿用且不改变的前置结论：模型硬门禁 4 项 FAIL 见 §13（old269 AUC、locked600 R/AUC、key normals、overall），最近任务直接入口 QA-A01 间歇残留见 §17（本轮未重测，不宣称已修复）。发布说明不得写“全部门禁通过”。

---

## 19. ADeona v1.2.1：常驻通知消失与监听断连自愈（Lead 自测）

### 19.1 问题现象与定位

用户反馈（m07170）：使用一段时间后常驻通知消失，软件内提示“通知使用权已开启，但监听服务尚未连接”。检查确认：
- 旧实现只在 `guardStatusLine` 文案变化时调用 `notify`，因此 Android 14 / 部分厂商 ROM 允许划掉前台服务通知后，即使 `GuardService` 仍在前台运行，通知也不会再出现。
- 监听被系统解绑时没有任何主动重绑路径；仅刷新 UI 不会让系统重新绑定 `NotificationListenerService`。

### 19.2 修改内容

- 新增 `app/src/main/java/com/adeona/app/service/ListenerConnection.kt`：`isEnabled(context)`、`requestRebind(context, force)`（10 秒节流，调用 `NotificationListenerService.requestRebind(ComponentName(AdGuardListenerService::class.java))`）、`reconnectIfNeeded(context, force)`（仅在权限开启且 `dashboard.listenerConnected == false` 时请求重绑）。
- `GuardService`：启动时立即检查监听连接；每 60 秒调用 `reconnectIfNeeded` 并强制 `repostNotification` 重发常驻通知（绕过状态文案去重）；`onDestroy` 取消健康检查 Job。
- `AdGuardListenerService`：`onListenerDisconnected` 立即请求重绑并按 2 s / 8 s / 20 s 退避重试；`onDestroy` 在权限仍开启时再次请求重绑；`onListenerConnected` 调 `GuardService.sync()` 以确保进程被重建后常驻通知恢复。
- `BootReceiver`：开机/应用更新后调用 `ListenerConnection.reconnectIfNeeded(force = true)`。
- `AppViewModel.refreshSystemStatus()`：刷新后调用 `ListenerConnection.reconnectIfNeeded(force = true)`。
- `DashboardScreen`：未连接提示说明系统重连会自动请求；刷新按钮文案改为“重新连接”。
- 版本：`versionCode 5 / versionName 1.2.1`。

### 19.3 验证结果（Lead 自测，API 34 AVD `emulator-5554`）

- `:app:testDebugUnitTest :app:assembleDebug` 与 `:app:testDebugUnitTest :app:assembleRelease` 均 BUILD SUCCESSFUL；JVM 单测 **14 个测试类 / 110 tests / 0 failure / 0 error / 0 skipped**（日志 `scripts/qa/artifacts/gradle_reconnect_v121_r3.log`、`gradle_reconnect_release_v121.log`）。
- 本地 Release APK：`app/build/outputs/apk/release/app-release.apk`，63,848,033 B，SHA-256 `A27514CEDA53334526CF2BE39E45A293D3069BE51DE3D5279CBA2BA7C906563D`，`apksigner verify` 证书 SHA-256 `24a492b3fba3e917a3768bf2f65b1ef9bc747a6457295cb02567345a25e9fa7f`，`versionCode=5 / versionName=1.2.1`，非 debuggable。
- GitHub CI：`release-client.yml` run `51004581353` success（5m29s），Release `client-v1.2.1` 资产 `ADeona-v1.2.1.apk` 为 63,848,033 B、SHA-256 `81ec450dfc81ebe2de5ff29439dd03db463f511a19f0aaa9a6239dc62c10064e`（与 `update/client.json` 一致），目标提交 `a13bcd2`；工作流随后提交 `update/client.json`（versionCode 5 / 1.2.1），jsDelivr purge 成功。实际分发以 CI 资产为准。
- 模拟器全新安装 release 并授权 `POST_NOTIFICATIONS`、通知使用权后：首页“通知使用权 / 已连接 / 通知使用权已生效，ADeona 正在监听通知”；`dumpsys activity services` 显示 `GuardService isForeground=true foregroundId=1001 types=40000000`、`AdGuardListenerService` 已绑定；常驻通知 ID 1001 存在（`rel121_home.xml`）。
- 划掉常驻通知：展开通知栏，`input swipe` 划掉 `ADeona 常驻防护运行中`，UI 树中该通知消失（`rel121_notif_before.xml` / `rel121_notif_before.png`，`rel121_notif_after_swipe.xml` / `.png`）；等待约 65 秒后再次抓取，通知重新出现（`rel121_notif_repost.xml` / `.png`），期间 `GuardService isForeground=true foregroundId=1001 types=40000000`（`dumpsys activity services`）。**划掉后通知自动恢复：PASS。**
- 监听重绑路径：启动/恢复周期内 logcat 出现 `ListenerConnection: 已请求系统重新绑定通知监听服务 (force=true)`，系统保持/恢复绑定并显示“已连接”；但 API 34 AVD 上 `am stopservice ...AdGuardListenerService` 不会解除系统的 listener 绑定，未能稳定制造“通知使用权仍开启、监听被系统解绑”的长时状态，因此自动重连的断连复现标记为 **未完全验证**，不宣称已实测所有 ROM 的断连恢复。参考 `scripts/qa/artifacts/adeona_reconnect_ui.xml`（debug 构建的“已连接”页面）。

### 19.4 结论与残余

- 已修复两个可复现/可解释的根因：前台通知被划掉后不再重发；监听断开后没有 `requestRebind` 自愈。release 上划掉通知后的自动恢复已验证。
- 残余：真实 OEM 深度休眠、强行停止、手动撤销通知使用权属于系统级状态，应用无法绕过；此时仍需要用户允许后台运行或在系统设置中重新开关通知使用权。监听断连自动重绑依赖系统 `requestRebind` 行为，不同厂商 ROM 的实测覆盖仍需真机验证。
- 不改变的前置结论：模型硬门禁 4 项 FAIL 与 QA-A01 最近任务偶尔残留仍未在本轮解决。

### 19.5 发布与 CDN 缓存观察

- GitHub CI run `51004581353` 已发布 `client-v1.2.1` / `ADeona-v1.2.1.apk`（63,848,033 B、SHA-256 `81ec450dfc81ebe2de5ff29439dd03db463f511a19f0aaa9a6239dc62c10064e`），并自动提交 `update/client.json`（versionCode 5/1.2.1，commit `eddb3f7`）。
- 发布后探测：`gcore.jsdelivr.net` / `fastly.jsdelivr.net` 的 `@main/update/client.json` 在多个 purge 请求（均返回 `status: finished`、CF/FY true）后仍返回 1.2.0（响应 `Age ≈ 11320 s`，`Cache-Control s-maxage=43200`）；`testingcf.jsdelivr.net`、`quantil.jsdelivr.net`、`originfastly.jsdelivr.net` 与 commit-pinned URL `@eddb3f7` 返回 1.2.1。`?x=` 查询参数不绕过分支缓存。
- 影响：已安装 1.2.0 的客户端使用 gcore/fastly 分支清单，自动更新检查在缓存过期前可能仍显示 1.2.0；这是分发层缓存，不是 1.2.1 APK 缺陷。首次升级建议从 GitHub Release `client-v1.2.1` 直接下载；后续可考虑改用可可靠 purge 的清单源或缩短缓存周期。未改变 APK 内的版本/哈希。
- 产物归档：`dist/ADeona-v1.2.1.apk`（与 CI 资产字节一致，63,848,033 B，SHA-256 `81ec…`），`dist/SHA256SUMS.txt` 已加入该条目。

---

## 20. ADeona v1.3.0（versionCode 6 / 模型 5.1.0）最终 APK 独立验收（task-21）

### 20.1 被测对象、声明与模型门禁背景

- 本轮按 lead 指示验收**本地 release APK**：`scripts/qa/artifacts/adeona_v13_qa/final51/ADeona-v1.3.0-model5.1.0-local-release.apk`，63,848,429 B，SHA-256 `723624194518f55ddf51e1a95dbcc7b506ccfeb580c8670ae95780ce6338a6a9`（`00_apk_identity.txt`）。旧 APK `EAD26F3C…` 的结果仅作前置记录（`adeona_v13_qa` 旧文件），不作为最终结论。lead 另通报 CI `release-client` run `51072508358` 已发布 `client-v1.3.0` / `ADeona-v1.3.0.apk`（63,848,429 B，SHA-256 `9bca9f02a6c4eca358f8d1aca9f40240000df7031fe2af86bab9a497a7d442e5`，`update/client.json` commit `f7dc67b`）；该 CI APK 不是本轮测试对象，未在本轮下载/验收。
- `aapt2 dump badging/xmltree`：package `com.adeona.app`，versionCode **6** / versionName **1.3.0**，minSdk 26 / targetSdk 34，launchable-activity `MainActivity`，`android:excludeFromRecents=true`，`GuardService` `foregroundServiceType=0x40000000`；manifest 无 `debuggable`（`00_aapt2_badging.txt`、`00_manifest_xmltree.txt`）。`apksigner verify --verbose --print-certs`：v2=true（v1/v3/v3.1/v4=false），单签名者 DN `CN=ADeona`，证书 SHA-256 `24a492b3fba3e917a3768bf2f65b1ef9bc747a6457295cb02567345a25e9fa7f`（`00_apksigner_certs.txt`）。
- APK 内 `assets/ai/` 由 QA 自行提取到 `extracted_assets/`（`00_apk_assets_sha256.txt`）：`ad_classifier.onnx` 2,160,544 B SHA-256 `c5d6b2d36bf1ddde0b8eac2c4963530b91b4d892b129a4934cbb6243dc5044b8`；`vocab.json` 14,457 B `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`；`model_meta.json` 709 B `41e7cf2465d6cdacf928048d46b75b1c8a716d94a64a9ede3159e21db28bf14b`。meta：name `AdeonaTinyCNN`、version **5.1.0**、threshold **0.75**、maxLength 160、vocabSize 1319、embeddingDim 128、CharTextCNN(kernels=2,3,4,5,channels=160)、quantization `fp32`、modelSha256=`c5d6…`、sizeBytes=2,160,544；与 lead 声明逐项一致。
- **模型自动门禁背景（不得省略）**：`ml/artifacts/v5.1_candidate_E/gate_report.json`（AI 侧报告，阈值 0.75）为 `allPass=false`，`failed=["locked600"]`：`locked600` recall 0.785714（门限 0.85，未过）、AUC 0.971105（门限 0.99，未过）、FPR 0.017327（门限 0.03，过）；`old275`（含 old269 / curated275）、`publicHoldoutEnglish`（recall 0.906977 / FPR 0 / AUC 0.995687）、`generatedTest`（recall 0.958122 / FPR 0.014059 / AUC 0.998281）及资产检查通过。QA 本轮**未重新运行完整模型评测**；这是 lead 在知情下的手动发布决策，本节的 APK 功能验收 PASS **不表示**模型自动门禁全部通过，也不得在发布说明中写“全部门禁通过”。

### 20.2 全新安装、权限、监听、常驻与通知回归（API 34 AVD `emulator-5554`）

- `adb uninstall com.adeona.app` 后全新 `adb install -r` 成功（`01_uninstall_old.txt`、`01_install_final.txt`、`01_package_dump_after_install.txt`：versionCode 6 / 1.3.0、dataDir `/data/user/0/com.adeona.app`）。安装后撤销 `POST_NOTIFICATIONS` 并 `cmd notification disallow_listener`，再启动（`01_revoke_notif.txt`、`01_disallow_listener.txt`、`01_launch.txt`）。
- 首次启动显示系统通知权限弹窗 `Allow ADeona to send you notifications?`（`01_permission_dialog.png/xml`）；点 ALLOW 后 `POST_NOTIFICATIONS: granted=true`（`02_package_perms_after_allow.txt`）。初始首页：ADeona / 保护中 / 今日拦截 0 / 今日扫描 0 / 通知使用权 未授权 / Shizuku 未安装（`02_home_initial.png/xml`）。`GuardService` 已是前台服务：`isForeground=true foregroundId=1001 types=40000000`，常驻通知 id=1001、channel `adeona_guard`、flags `0x6a`、importance 2，初始文案 `等待开启通知使用权 · 今日已拦截 0 条`（`02_guard_service_initial.txt`、`02_notification_initial.txt`）。
- 授权监听：`cmd notification allow_listener com.adeona.app/com.adeona.app.service.AdGuardListenerService` 成功；轮询 **403 ms** 后常驻通知变为 `通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 0 条`，首页显示“通知使用权 已连接”（`03_allow_listener.txt`、`03_allow_timeline.json`、`03_notification_connected.txt`、`03_home_connected.png/xml`、`03_logcat_allow.txt`）。
- 以 `adb unroot` 的 shell（uid 2000）经 `cmd notification post -S bigtext` 发布 6 条通知（root 下发布会被 Android 拒绝，见 §17 记录；命令与完整文本见 `04_post_commands.txt`）：
  - 正常：午休提醒/`中午一起吃饭吗？`、阿杰/`我去牛逼`、小敏/`你是独立使用dpsk做的吗`；
  - 广告：限时特惠/`全场满200减100，今日最后一天，点击领取优惠券`、恭喜中奖/`恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！`；
  - 误拦样例（水果店）：王阿姨/`楼下新开的水果店开业酬宾，买一送一，一起去看看`。
- 5 s 后 `dumpsys notification`：3 条正常通知仍在活跃 NotificationRecord，3 条广告/误拦样例均被撤销（`04_notifications_after_post.txt`、`04_after_post.png`）。重新前台后首页：**今日拦截 3 / 今日扫描 6，累计拦截 3 · 累计扫描 6 · 已反馈 0**，通知使用权 已连接（`04_home_after_post.png/xml`、`04_relaunch_home.txt`）。
- 离线探针（QA 用 `verify_v5` 的独立 ContractTokenizer + 提取的 ONNX 重算，`probe_scores_v51.json`）与实机 DB 一致：午休提醒 `0.016480`、阿杰 `0.021819`、小敏 `0.059598`、限时特惠 `0.954076`、恭喜中奖 `0.971618`、王阿姨水果店 `0.827267`（阈值 0.75）。
- DB 快照（`05_adeona.db*`、`05_db_after_post.json`、`05_db_after_post_pretty.txt`、`05_db_summary.txt`）：`history` 3 行全部 `BLOCKED`/`model_version=5.1.0`/`feedback=NONE`：id1 限时特惠 p=0.9540761709213257 reason `AI 判定为广告营销 (p=0.95)`；id2 恭喜中奖 p=0.9716182351112366（p=0.97）；id3 王阿姨水果店 p=0.8272671103477478（p=0.83）。`allowed_recent` 3 行：id1 午休提醒 p=0.016479976、id2 阿杰 p=0.021819303、id3 小敏 p=0.059597842，均 model 5.1.0。`daily_stats` 2026-12-22 scanned=6 / blocked=3。`allowed_recent`、`history`、`daily_stats` 计数均与 UI 一致。未标记前 `files/missed_ads_pending.jsonl` 不存在（`05_app_data_listing.txt`、`05_files_listing.txt`），符合预期。
- 说明：通知经 `com.android.shell` 发布，DB/training 行 `app=Shell`/`package=com.android.shell` 是测试来源标识；旧 QA 遗留的其他 shell 通知仍可见于 `dumpsys`，不是本应用产生，也未计入本轮 6 次扫描。

### 20.3 三类训练记录、恢复/替换测试与 SAF 导出

- 记录页初态（`06_records_initial.xml/png`、`06_records_scrolled.xml`）：标题“拦截记录”，副标题“已拦截 3 条 · 未拦截 3 条，全部保存在本机”；训练记录文档卡“暂无待导出的记录”，“导出并清空”“一键反馈”均 disabled，并显示提示“先在「未拦截」标记漏拦，或在「已拦截」标记「准确 / 误拦」，才有可导出或反馈的内容。”；已拦截列表筛选“全部 3 / 未反馈 3 / 误拦 0”；卡片 label 模型 5.1.0。
- 按顺序标记三类（Android UI 实测）：
  1. **误拦**：王阿姨水果店卡片点“误拦” → `07_mark_fp_fruit.xml/png`；卡片出现“已加入训练文档 · 误拦”+“恢复到未标记”+“信任此发送方”，筛选“未反馈 2 / 误拦 1”；`07_pending_1.jsonl` 252 B 1 行 `source=feedback,label=0,notification_id=3`，validator ok（`07_pending_1_validation.json`）。
  2. **准确**：恭喜中奖卡片点“准确” → `08_mark_correct_coupon.xml/png`（“已加入训练文档 · 准确”）；`08_pending_2.jsonl` 529 B 2 行（feedback:0 id3 + feedback:1 id2），validator ok（`08_pending_2_validation.json`）。
  3. **漏拦**：切到未拦截 tab，对午休提醒点“标记为漏拦” → `10_mark_missed_lunch.xml/png`（“已记为漏拦 · 已写入待导出文档”）；`10_pending_3.jsonl` 739 B 3 行，字段 `source/label/notification_id/app/package/text/score/model_version=5.1.0/timestamp` 齐全；三类校验 `missed_ad:1=1, feedback:0=1, feedback:1=1` 通过（`10_pending_3_validation.json`）；顶部卡片 `10_records_top_three.xml/png`：“待导出 3 条 · 漏拦 1 / 误拦 1 / 准确 1”。
- 恢复与原地替换：
  - 对水果店点“恢复到未标记” → `11_restored_fruit.xml/png`，卡片恢复按钮，Snackbar“已恢复到未标记，已从待导出文档移除”；`11_pending_after_restore.jsonl` 487 B 2 行（missed_ad id1 + feedback:1 id2），validator ok（`11_pending_after_restore_validation.json`）；DB `11_db_after_restore.json`：history feedback `[NONE, CORRECT, NONE]`。
  - 对恭喜中奖点“误拦”（原为准确）→ `12_changed_coupon_to_fp.xml/png`；`12_pending_after_change.jsonl` 仍 487 B 2 行（missed_ad id1 + feedback:0 id2），原地替换、无重复，validator ok（`12_pending_after_change_validation.json`）；DB `12_db_after_change.json`：`[NONE, FALSE_POSITIVE, NONE]`。
  - 恭喜中奖点回“准确”，再对水果店点“误拦” → `13_coupon_restored_accurate.xml`、`13_final_three_blocked.xml`；`13_pending_final_3.jsonl` 739 B 3 行（missed_ad id1 + feedback:0 id3 + feedback:1 id2），validator ok（`13_pending_final_3_validation.json`）；DB `13_db_final_3.json`：history feedback `[NONE, CORRECT, FALSE_POSITIVE]`，history 3 / allowed_recent 3 / daily_stats 1；顶部 `13_records_top_final.xml/png` 再次确认“待导出 3 条 · 漏拦 1 / 误拦 1 / 准确 1”。
- SAF 导出（`14_saf_picker.xml/png`、`15_export_listing.txt`）：点“导出并清空” → DocumentsUI 默认文件名 `adeona_missed_20261222_134504.jsonl`（无 `.txt`）→ SAVE → `/sdcard/Download/adeona_missed_20261222_134504.jsonl` 739 B，拉回 `15_exported_training.jsonl`。其 SHA-256 `8d4202463b4a9e3d2f8eddcdeee925620927b260b2350d0312ca44a4fb2a2357`，与导出前 `13_pending_final_3.jsonl` **逐字节一致**；validator 3 行三类通过（`15_exported_validation.json`）。
- 导出后：UI `15_after_export_ui.xml` / `15_after_export.png` 显示“暂无待导出的记录”、两按钮 disabled+提示，列表保留 3 条且反馈标签已清（全部 3 / 未反馈 3 / 误拦 0），Snackbar“已导出 3 条训练记录，原文档已清空”；`15_pending_after_export.jsonl` **0 B**（validator ok count=0，`15_pending_after_export_validation.json`）；DB `15_db_after_export.json` 中 history 3 行 feedback 全部 NONE，`history=3 / allowed_recent=3 / daily_stats=1` 保留（`15_adeona.db*`）。

### 20.4 第二轮重标 → 一键反馈上传 → KV 解密 → 只 ack 本次信封

- 导出清零后重新标记同样三类（王阿姨误拦、恭喜中奖准确、午休提醒漏拦）：`19_pending_3_upload.jsonl` 739 B 3 行校验通过（`19_pending_3_upload_validation.json`，SHA-256 `c676aeff…ee50a`），UI `19_remark_top3.xml/png` 再次显示“待导出 3 条 · 漏拦 1 / 误拦 1 / 准确 1”。
- 点“一键反馈” → 弹窗 `20_feedback_dialog.xml/png`：标题“一键反馈”；正文“将上传已标记为漏拦、误拦或准确的 3 条消息，用于帮助 ADeona 训练和更新模型。请确认这些标记都是你愿意分享的数据；未标记的消息不会上传，软件也绝不会自动上传任何数据。”；上传人（选填）/支持文本“留空将匿名上传；填写昵称后会出现在模型更新感谢名单中”；汇总“将以上传人「匿名」上传 3 条已标记消息”；按钮“取消 / 同意并上传”。
- 点“同意并上传”（753,1671）后实测：**350 ms** 截图仍是弹窗内的“正在上传…”（按钮带 spinner，`20_upload_350ms.png`）；**1050 ms** 截图弹窗已消失、记录页回到“暂无待导出的记录”，Snackbar“已上传 3 条，原文档已清空”（`20_upload_1050ms.png`）；`20_after_upload_2750ms.png`、`20_after_upload_ui.xml` 与 `20_logcat_after_upload.txt` 一致。**QA-A02（上传成功后弹窗不关闭）在最终 APK 上已修复：PASS。**
- 上传后拉取：`21_pending_after_upload.jsonl` **0 B**（SHA-256 `e3b0c442…`，validator ok count=0，`21_pending_after_upload_validation.json`）；DB `21_db_after_upload.json`：history 3 行 feedback 全部 NONE（id1/2/3，model 5.1.0）、`allowed_recent=3`、`history=3`、`daily_stats=1`（scanned 6 / blocked 3）保留（`21_adeona.db*`、`21_files_after_upload.txt`）。
- Worker KV 基线（`16_kv_before.json`，导出前；`16_kv_before_stdout.txt`）：`/v1/export?limit=100` HTTP 200，`envelope_count=0`，`keys=[]`（干净基线）。
- 上传后只读复核（系统 Python，`scripts/qa/feedback_kv_verify_v13.py`，证据 `21_kv_after.json`、`21_kv_after_stdout.txt`）：HTTP 200，`envelope_count=1`，唯一新增 `inbox:20261222-135139-18af1d`（id `20261222-135139-18af1d`），AES-256-GCM 解密 `decrypt_ok=true`；`uploader=匿名`、`clientVersion=1.3.0`、`modelVersion=5.1.0`、`line_count=3`、`by_source_label={missed_ad:1:1, feedback:0:1, feedback:1:1}`；与 `19_pending_3_upload.jsonl` 逐行匹配（`matches_expected_rows=true`、`missing_expected_count=0`、`extra_row_count=0`、`matched_notification_ids=[1,2,3]`、`row_problems=[]`）；rows/uploader/client/model/expected 全部 checks=true，`all_checks_pass=true`、`is_new_key=true`。
- 仅 ack 本次测试信封（`scripts/qa/feedback_kv_ack_v13.py --key inbox:20261222-135139-18af1d --before 16_kv_before.json`，`22_kv_after_ack.json`、`22_kv_ack_stdout.txt`）：ack 前当前 export 含该 key 且基线不含；`POST /v1/ack` HTTP 200，响应 `{"ok":true,"deleted":1}`；ack 后 export 0 个信封，`keys_removed=["inbox:20261222-135139-18af1d"]`、`baseline_keys_preserved=true`、`ok=true`。最终再查 `22_kv_final.json` / `22_kv_final_stdout.txt`：`envelope_count=0`。未操作任何基线/他人信封。**App 标记→反馈弹窗→匿名上传→KV 加密落库→逐行解密核对→只 ack 本次信封：端到端 PASS。**

### 20.5 设置页、版本展示与更新检查（CDN 缓存）

- 设置页顶部阈值显示 `0.75` / 默认值 `0.75`（`23_settings_top.xml/png`）。设置页底部 About（`24_settings_about.png`、`24_settings_scrolled.xml`）：`ADeona 版本 1.3.0（Build 6）`、`端侧模型：AdeonaTinyCNN 5.1.0`。**APK 版本与内置模型版本显示 5.1.0：PASS。**
- 自动更新卡（`25_settings_update_full.xml`、`25_settings_update_before.png`）：客户端 `已是最新` / `当前 1.3.0 · 最新 1.2.0 · 60.9 MB`；离线模型 `已是最新` / `当前 5.1.0 · 最新 5.0.0`；`上次检查：13:36`。点“检查更新”（276,1105）后 `上次检查` 更新为 `13:54` → 再次检查更新为 `13:56`，卡面仍为上述“最新 1.2.0 / 5.0.0”，客户端/模型均为“已是最新”，无错误红字、无 FAILED（`26_checking_250ms.xml`、`26_after_check.xml/png`、`26_logcat_check_update.txt`、`28_check_retry_300ms.xml`、`28_check_retry_after.xml/png`、`28_logcat_check_retry.txt`；日志未出现 `UpdateManager` 失败或 FATAL）。
- 原因核实（不是 app 失败）：APK 的 `BuildConfig.UPDATE_BASE_URL` 取自 `app/build.gradle.kts:26-27` 默认值 `https://gcore.jsdelivr.net/gh/kaixuanjun/ADeona@main/update/`。21:59 取证（`29_cdn_gcore_*.json` 及 `.headers.txt`、`29_cdn_fastly_*.json`）：**gcore** 返回 `client.json` = **1.2.0 / code 4**（Age≈32315 s）、`model.json` = **5.0.0**（onnx `e0e4…`，Age≈38425 s）、`config.json` = endpoint 正常（Age≈34993 s）；**fastly** 返回 client 1.2.1 / code 5、model 5.1.0（onnx `c5d6…`，Age≈798 s）。因此 app 按 gcore 实际下发的旧清单比较当前 1.3.0 / 5.1.0，标记为“已是最新”，并显示 gcore 下发的旧“最新”版本号，属分发 CDN 缓存滞后。lead 通报的 CI `client-v1.3.0` / `update/client.json` commit `f7dc67b` 在该时刻尚未被 gcore/fastly 分支 URL 返回（CDN 缓存 `s-maxage=43200` 的历史现象同 §19.5），本轮未观察到“检查到 1.3.0 / 下载安装更新”的线上实测；记为 UNVERIFIED/WARN，非 app 缺陷。
- 观察（WARN，非 task-21 失败项）：上传成功后首页显示“累计拦截 3 条 · 累计扫描 6 条 · **已反馈 0 条**”。`AppRepository.kt:902-916` 表明该计数是 history 表中当前仍带 `CORRECT/FALSE_POSITIVE` 标签的行数；上传成功后 history feedback 全部重置为 NONE，因此降为 0。文案可能让用户误以为反馈未成功，但上传 Snackbar 与 KV 核对均已证明成功；属于统计口径/文案可改进点，不阻断验收。

### 20.6 日志、最终设备状态与归档

- 全量 logcat 扫描（`final51` 内 5 个 `*logcat*.txt`：`03_logcat_allow.txt`、`04_logcat_after_post.txt`、`20_logcat_after_upload.txt`、`26_logcat_check_update.txt`、`28_logcat_check_retry.txt`）匹配 `FATAL EXCEPTION|ANR in |OrtException|ORT erro|模型加载失败|fail-open`：**0 命中**（`20_logcat_after_upload.txt` 中的 `AndroidRuntime` 行均为 `uiautomator` shell 进程，不是 app 崩溃）。
- 终态（`29_package_final.txt`、`29_listeners_final.txt`、`29_service_final.txt`、`29_notification_final.txt`、`29_home_final.xml/png`）：包 `com.adeona.app` versionCode 6 / versionName 1.3.0；`POST_NOTIFICATIONS: granted=true`；enabled notification listener 含 `com.adeona.app/com.adeona.app.service.AdGuardListenerService`；`GuardService isForeground=true foregroundId=1001 types=40000000`；常驻通知 id=1001 / channel `adeona_guard` / flags `0x6a` / importance 2；首页“保护中 / 今日拦截 3 / 今日扫描 6 / 累计拦截 3 · 累计扫描 6 · 已反馈 0 / 通知使用权 已连接”；pending 0 B。未出现静默失效或 fail-open。
- 归档：`scripts/qa/artifacts/adeona_v13_qa/final51/`（含本报告副本 `report.md`、`README.md`、`SHA256SUMS.txt` 与全部最终 APK/截图/日志/DB/JSONL/KV 证据；完整文件清单与哈希以 `SHA256SUMS.txt` 为准）；旧 APK 前置证据仍留在父目录 `scripts/qa/artifacts/adeona_v13_qa/` 其余文件中，不属于最终结论。

### 20.7 task-21 验收清单、结论与残余

- **PASS（26 项，0 FAIL）**：1) 最终 APK 大小/SHA 与 lead 声明一致；2) release 签名 v2 + 证书 `24a4…9fa7f` + 非 debuggable；3) package/versionCode 6/versionName 1.3.0/FGS 0x40000000/excludeFromRecents；4) 三模型资产 hash/size 与 v5.1.0 meta（.75/fp32）逐项一致；5) 卸载旧包后全新安装成功；6) `POST_NOTIFICATIONS` 弹窗出现且授权成功；7) `GuardService` 前台 + 常驻通知 1001/频道/flags/importance/初始文案；8) 监听授权后 403 ms 就绪且首页“已连接”；9) 3 条正常通知保留、2 条广告 + 1 条误拦样例拦截；10) DB/UI 模型 5.1.0、计数 6 扫描/3 拦截与离线分数一致；11) 记录页初态文档为空/按钮 disabled/提示正确；12) 三类标记生成 739 B 3 行合法 JSONL，UI 计数漏拦1/误拦1/准确1；13) 恢复到未标记后文档 2 行且 DB 对应 feedback NONE；14) 准确→误拦原地替换无重复且 DB=FALSE_POSITIVE；15) 恢复准确+误拦后 3 行合法且 DB 状态正确；16) SAF 导出 `.jsonl` 739 B、与导出前 pending 字节一致、3 行合法；17) 导出后 pending 0 B/UI 清空/DB feedback 全 NONE 且历史与计数保留；18) 第二轮重标 3 类有效且弹窗文案为三类+匿名默认；19) 上传成功弹窗自动关闭（350 ms 上传中 → 1050 ms 已关闭），Snackbar“已上传 3 条，原文档已清空”，QA-A02 修复；20) 上传后 pending 0 B/DB feedback 重置/历史保留；21) KV 仅 1 个新信封且 AES-GCM 解密、匿名/1.3.0/5.1.0/3 行三类全部匹配；22) 只 ack 本次 key，1→0、基线/他人不受影响，最终 export 0；23) 设置阈值 0.75、About 版本 1.3.0(Build 6)、模型 5.1.0；24) “检查更新”可完成、上次检查时间刷新、无错误；25) 终态监听/权限/前台服务/通知完整；26) 5 份 logcat 0 FATAL/ANR/Ort/模型失败/fail-open。
- **FAIL：0**（task-21 APK 端到端验收范围；未把模型门禁列入 pass）。
- **WARN（2，非阻塞）**：① gcore CDN 缓存滞后（client 1.2.0 / model 5.0.0，Age≈32315 s/38425 s；fastly 已 1.2.1/5.1.0；lead 通报 CI 已发布 1.3.0 但测试时 CDN 分支仍返回旧清单），更新卡显示“已是最新”但“最新 1.2.0/5.0.0”；② 首页“已反馈”计数在上传清空后回到 0，口径为 DB 当前反馈标签数，文案有歧义（非功能失败）。
- **UNVERIFIED（2）**：① 线上 gcore 被刷新后检测到客户端 1.3.0 及 APK 下载/安装更新全流程（CDN 缓存未过期前无法触发）；② Shizuku 增强授权路径（测试设备未安装 Shizuku）。不改变：模型自动门禁 `v5.1_candidate_E` 的 `locked600` FAIL（allPass=false，见 20.1）；最近任务直接入口 QA-A01 本轮未重测，仍以 §17 记录为准，不宣称已修复。
- **任务结论**：task-21 最终 APK（本地 release `7236…a6a9`，v1.3.0 / 模型 5.1.0）功能端到端验收通过：26 PASS / 0 FAIL / 2 WARN / 2 UNVERIFIED；模型门禁 `locked600` 未过为已知前置事实，发布决策按 lead 的知情手动发布记录，验收结论不得写成“模型全门禁通过”。

## 21. ADeona v1.3.1（Pages 更新源）聚焦验收（task-22）

> 独立 QA（qa-verify）。被测对象为 lead 提供的本地 release 快照：`scripts/qa/artifacts/adeona_v13_1_local/ADeona-v1.3.1-pages-update-local-release.apk`，**63,848,429 B**，SHA-256 `f6547e00d8e98cb70d529de6e6c9904a328844101d5e1701047621bf7554d45a`；验收期间已复制到 `scripts/qa/artifacts/adeona_v13_qa/v131_final/ADeona-v1.3.1-pages-update-local-release.apk` 并复核哈希一致。本日时间均为 2026-12-22（+08）。本轮仅追加 §21，§20 的历史结论未改动；未改生产代码、Gradle、Manifest、模型或线上资产。

### 21.1 验收对象与静态核对

- 构建配置（`app/build.gradle.kts:22-31`）：`versionCode = 7`、`versionName = "1.3.1"`；`UPDATE_BASE_URL` 默认值 `https://adeona-feedback.pages.dev/update/`；`FEEDBACK_ENDPOINT` 默认值 `https://adeona-feedback.pages.dev/v1/feedback`。与 §20 的 v1.3.0 相比，配置默认更新基址由 gcore jsDelivr 改为 Pages 无缓存代理，版本递增；模型三资产与业务 APK 包名/签名保持一致。
- 快照静态（`00_apk_identity.txt`、`00_aapt2_badging.txt`、`00_manifest_xmltree.txt`、`00_apksigner_certs.txt`、`00_apk_assets_sha256.txt`）：
  - package `com.adeona.app`，versionCode **7** / versionName **1.3.1**，minSdk 26 / targetSdk 34，application-label `ADeona`，launchable-activity `com.adeona.app.MainActivity`。
  - `apksigner verify --print-certs`：v2 签名验证通过；证书 DN `CN=ADeona, O=ADeona, C=CN`，SHA-256 **`24a492b3fba3e917a3768bf2f65b1ef9bc747a6457295cb02567345a25e9fa7f`**；manifest 无 `debuggable` 属性。
  - manifest `excludeFromRecents=true`、`GuardService android:foregroundServiceType=0x40000000`。
  - 从 APK 内 ZIP 直接解出三资产并算 SHA-256（`extracted_assets/`）：`ad_classifier.onnx` **`c5d6b2d36bf1ddde0b8eac2c4963530b91b4d892b129a4934cbb6243dc5044b8`**（2,160,544 B）、`vocab.json` **`193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`**（14,457 B）、`model_meta.json` **`41e7cf2465d6cdacf928048d46b75b1c8a716d94a64a9ede3159e21db28bf14b`**（709 B）。meta：name `AdeonaTinyCNN`、version **5.1.0**、threshold **0.75**、fp32、maxLength 160、vocabSize 1319、embeddingDim 128、CharTextCNN(kernels=2,3,4,5,channels=160)，modelSha256/sizeBytes 与 ONNX 一致。
  - dex 字符串扫描（`00_dex_url_strings.txt`）：`classes2.dex` 含 `https://adeona-feedback.pages.dev/update/` 与 `https://adeona-feedback.pages.dev/v1/feedback`；不含 `gcore.jsdelivr.net/.../update/` 更新串。
- 设备为既有 mrr2 API34 AVD `emulator-5554`（adb 37.0.1）。先卸载旧 v1.3.0，再全新安装本快照；`pm clear`、撤销 `POST_NOTIFICATIONS`、`cmd notification disallow_listener` 后启动。安装后拉回 `/data/app/.../base.apk`（`01_installed_base.apk`）哈希与快照完全一致：`f6547e00…7554d45a`，63,848,429 B。

### 21.2 Pages 更新源、检查更新与版本显示

- Pages 代理实测（`00_pages_config.json`、`00_pages_model.json`、`00_pages_client.json` 及 `.headers`；`13_pages_client_131.json` 与 `.headers`；`00_pages_query_probe.txt`）：
  - `GET https://adeona-feedback.pages.dev/update/config.json` → **200 / 77 B**，body `{"feedbackEndpoint":"https://adeona-feedback.pages.dev/v1/feedback"}`，`Cache-Control: no-store`。
  - 22:13:35 首次干净抓取 `client.json` → **200 / 325 B / 1.3.0（code 6）**（当时 CI 1.3.1 尚未发布完成）；22:23 再抓取 → **200 / 325 B / `versionCode 7`、`versionName 1.3.1`**、apkUrl `.../client-v1.3.1/ADeona-v1.3.1.apk`、sha256 **`eb7679e2fb3541ca15e12dc9a9d46400c0dd4ae615ff79004786a15da32fd804`**、sizeBytes 63,848,429、publishedAt `2026-12-22T14:16:04Z`；`Cache-Control: no-store`。
  - `model.json` → **200 / 823 B**，version **5.1.0**，三文件 URL 指向 `model-v5.1.0`，sha256/sizeBytes 与 APK 内三资产逐项一致。
  - 更新处理器源码（`server/feedback-worker/src/index.js:195-230`）：仅放行 `config.json`/`model.json`/`client.json`，从 GitHub raw（`?t=` 时间戳）取最新内容，jsDelivr 仅作回退，响应 `Cache-Control: no-store`。
  - 测试观察（非 app 缺陷）：22:13:11 首次带 `?qa_ts=` 的三个探测请求均返回 404；22:13:35 无 query 重试及 22:14:49 查询串复测均为 200。App 的请求不带 query，最终检查成功。
  - 对照（`14_cdn_contrast_gcore.json`、`14_cdn_contrast_fastly.json`）：22:26 抓取 gcore/fastly `@main/update/client.json` 仍为 **1.2.0 / code 4 / sha `46cf57f5…5e7a0bb62`**；而本 APK 的检查结果为 1.3.1，和 APK 内 Pages URL、Pages 响应一致，证明 v1.3.1 检查使用 Pages 源而非 jsDelivr 分支缓存。
- 全新安装首次自动检查（14:14，早于 CI 1.3.1 更新完成；`13_settings_update_initial.xml/png`）：客户端 `已是最新`、`当前 1.3.1 · 最新 1.3.0 · 60.9 MB`；离线模型 `已是最新`、`当前 5.1.0 · 最新 5.1.0`；`上次检查：14:14`。这是 Pages 上游尚未更新时的历史状态。
- Pages 就绪后手动点“检查更新”（`14_checking_220ms.png`、`14_settings_after_check.xml/png`、`14_logcat_check_update.txt`、`16_settings_assertions.txt`）：客户端 `已是最新`、**`当前 1.3.1 · 最新 1.3.1 · 60.9 MB`**；离线模型 `已是最新`、**`当前 5.1.0 · 最新 5.1.0`**；`上次检查：14:24`。UI XML 断言：含最新 1.3.1 与 5.1.0、无 `最新 1.2.0`、无 `最新 5.0.0`、无“失败/下载失败/HTTP 404”，全部 True；日志无 UpdateManager 错误/FATAL。
- 设置顶部（`13_settings_top.xml/png`）：当前阈值 `0.75`、说明“默认值 0.75”。设置底部 About（`15_settings_about.xml/png`）：版本 **1.3.1（Build 7）**、端侧模型 **AdeonaTinyCNN 5.1.0**。
- 源码/构建产物追踪链：`app/build.gradle.kts:28` 默认 Pages URL → APK `classes2.dex` 含同一 Pages URL（无 gcore 更新串）→ Pages 代理 200/no-store 返回 1.3.1/5.1.0 → App 设置页显示最新 1.3.1/5.1.0。logcat 无 URL 请求日志，未做抓包；以上为配置 + 字节码 + 行为响应一致性的证据链。

### 21.3 全新安装、监听/常驻与通知回归

- 全新安装/权限流程（`01_uninstall_old.txt`、`01_install_final.txt`、`01_prepare_fresh.txt`、`01_launch.txt`、`01_permission_dialog.xml/png`、`02_package_perms_after_allow.txt`）：卸载旧包后 `adb install -r` Success；清数据并撤销通知权限/监听；启动显示系统权限弹窗 `Allow ADeona to send you notifications?`（ALLOW / DON’T ALLOW）。点 ALLOW 后 `POST_NOTIFICATIONS: granted=true`。
- 常驻/监听（`02_guard_service_initial.txt`、`02_notification_initial.txt`、`03_allow_listener.txt`、`03_allow_timeline.json`、`03_home_connected.xml/png`、`03_logcat_allow.txt`）：授权前首页通知使用权“未授权”、常驻通知 `等待开启通知使用权 · 今日已拦截 0 条`；`cmd notification allow_listener` 后 **434 ms** 常驻文案变为 `通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 0 条`，首页显示“通知使用权 已连接”。`GuardService isForeground=true foregroundId=1001 types=40000000`，通知 id=1001 / channel `adeona_guard` / flags `0x6a` / importance 2 / category=service。
- 通知回归（`04_post_commands.txt`、`04_notifications_after_post.txt`、`04_after_post.xml/png`、`04_logcat_after_post.txt`）：以 `adb unroot` 的 shell uid 2000 发布 6 条新 tag 通知（`adb root` 下 `cmd notification post` 被系统拒绝，是测试方式限制）：
  - 正常：午休提醒 `中午一起吃饭吗？`、阿杰 `我去牛逼`、小敏 `你是独立使用dpsk做的吗`；
  - 广告/误拦样例：限时特惠 `全场满200减100，今日最后一天，点击领取优惠券`、恭喜中奖 `恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！`、王阿姨 `楼下新开的水果店开业酬宾，买一送一，一起去看看`。
  - 5 s 后活跃记录：`f51_lunch`、`f51_ge`、`f51_dpsk` 仍 active；`f51_promo`、`f51_coupon`、`f51_fruit` 均不在 active。常驻通知文案含“今日已拦截 3 条”。设备还保留早期测试的其它 shell 通知 tag（`cmd notification list` 可见），不属于本轮 6 条；本轮清数据后 DB 仅 3 条拦截 + 3 条未拦截，guard 计数为 3。
  - 首页：今日拦截 **3** / 今日扫描 **6**；累计拦截 3 条 · 累计扫描 6 条 · 已反馈 0 条；通知使用权 已连接；Shizuku 未安装。
- DB 快照（`adb root` 拉取 `05_adeona.db`/`-wal`/`-shm`，`inspect_db.py` → `05_db_after_post.json`）：`history` 3 行（id1 限时特惠 p=0.954076170921326；id2 恭喜中奖 p=0.971618235111237；id3 王阿姨 p=0.827267110347748；均 feedback=NONE、model_version=5.1.0）；`allowed_recent` 3 行（id1 午休提醒 p=0.0164799764752388；id2 阿杰 p=0.0218193028122187；id3 小敏 p=0.0595978423953056）；`daily_stats` 2026-12-22 scanned=6 / blocked=3。与 §20 的 v5.1.0 行为一致。

### 21.4 三类标记、一键反馈、KV 与 ack

- 记录页初态（`06_records_initial.xml/png`）：`已拦截 3 条 · 未拦截 3 条`；`训练记录文档 / 暂无待导出的记录`；导出并清空、一键反馈均 disabled；提示“先在「未拦截」标记漏拦，或在「已拦截」标记「准确 / 误拦」，才有可导出或反馈的内容。”。
- 单次三类标记（本轮聚焦回归；恢复/准确↔误拦替换/导出清空/DB feedback 清空的完整矩阵沿用 §20 证据）：
  1. `未拦截 3` → 对小敏 `标记为漏拦`（`07_passed_list.xml`、`07_mark_missed.xml/png`、`07_pending_1.jsonl`）：pending **212 B**、1 行 `{"source":"missed_ad","label":1,"notification_id":3,"model_version":"5.1.0",...}`；validator `ok=true`；UI `待导出 1 条 · 漏拦 1 / 误拦 0 / 准确 0`。
  2. `已拦截 3` → 对王阿姨点 `误拦`（`08_blocked_list.xml`、`08_mark_fp_fruit.xml/png`、`08_pending_2.jsonl`）：pending **464 B**、2 行（`missed_ad:1` + `feedback:0`，id3）；validator ok；UI `待导出 2 条 · 漏拦 1 / 误拦 1 / 准确 0`、状态“已记为误拦”。
  3. 滚动到恭喜中奖 → 点 `准确`（`09_scrolled_blocked.xml`、`09_mark_accurate_coupon.xml/png`、`09_pending_3.jsonl`）：pending **741 B**、3 行，`missed_ad:1=1`（id3 小敏）、`feedback:0=1`（id3 王阿姨）、`feedback:1=1`（id2 恭喜中奖）；validator `ok=true`、`by_source_label` 与 `source_ids` 完全符合（`07/08/09_pending_*_validation.json`）。UI 顶部 `待导出 3 条 · 漏拦 1 / 误拦 1 / 准确 1`（`10_records_top3.xml/png`），每条 `model_version=5.1.0`。
- 一键反馈弹窗（`10_feedback_dialog.xml/png`）：标题/正文 `将上传已标记为漏拦、误拦或准确的 3 条消息，用于帮助 ADeona 训练和更新模型。请确认这些标记都是你愿意分享的数据；未标记的消息不会上传，软件也绝不会自动上传任何数据。`；上传人（选填）/ placeholder `匿名`；`将以上传人「匿名」上传 3 条已标记消息`；按钮 `取消` / `同意并上传`。
- 点“同意并上传”后：pending 拉取 `10_pending_after_upload.jsonl` **0 B**，validator ok count 0；UI `10_after_upload_ui.xml/png` 显示 `暂无待导出的记录`、按钮 disabled、`已上传 3 条，原文档已清空`；弹窗关闭。说明：`adb exec-out screencap` 有延迟，`10_upload_after_2500ms.png`/`10_upload_after_4700ms.png` 实际在点击后约 2.6 s / 4.7 s 抓取，本轮不据此测量上传耗时或关闭毫秒数（§20 已测 350 ms→1050 ms 自动关闭）。
- 上传后 DB（`11_adeona.db*`、`11_db_after_upload.json`）：history 3 行 id1/2/3 feedback 全为 **NONE**；allowed_recent 3 行；daily_stats 仍 scanned=6/blocked=3；model 5.1.0；历史与统计保留。
- KV 核对（system Python + `feedback_kv_verify_v13.py`；`10_kv_before.json`、`11_kv_after.json`、`11_kv_after_stdout.txt`）：上传前 export 200 / **0 个信封**；上传后 export 200 / **1 个新信封** `inbox:20261222-142142-6d0d5b`。AES-GCM 解密成功：`uploader=匿名`、`clientVersion=1.3.1`、`modelVersion=5.1.0`、`line_count=3`、`by_source_label={feedback:0:1, feedback:1:1, missed_ad:1:1}`，与 `09_pending_3.jsonl` 三行匹配（`matched_notification_ids=[2,3,3]`，`matches_expected_rows=true`，`all_checks_pass=true`，脚本未打印密钥/明文）。
- 仅 ack 本次信封（`12_kv_after_ack.json`、`12_kv_after_ack_stdout.txt`、`12_kv_final.json`）：POST `/v1/ack` 仅传 `inbox:20261222-142142-6d0d5b`，baseline 中不存在该 key；返回 **200**、`{"ok":true,"deleted":1}`；随后 export 200 / 0 信封，`remaining_keys=[]`、`baseline_keys_preserved=true`、`ok=true`。未接触任何他人信封/基线键。

### 21.5 终态、日志与归档

- 终态（`15_package_final.txt`、`15_listeners_final.txt`、`15_active_notifications_final.txt`、`15_service_final.txt`、`15_notification_final.txt`、`15_home_final.xml/png`）：安装版本 versionCode 7 / versionName 1.3.1；`POST_NOTIFICATIONS: granted=true`；enabled listeners = `com.adeona.app/com.adeona.app.service.AdGuardListenerService`；`GuardService isForeground=true foregroundId=1001 types=40000000`，通知 id=1001 / channel `adeona_guard` / flags `0x6a` / importance 2；常驻通知 title `ADeona 常驻防护运行中`、text `通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 3 条`；首页 `保护中 / 今日拦截 3 / 今日扫描 6 / 累计拦截 3 条 · 累计扫描 6 条 · 已反馈 0 条 / 通知使用权 已连接`；pending 0 B。
- 日志扫描（`16_log_scan.txt`）：`03_logcat_allow.txt` 53 行、`04_logcat_after_post.txt` 208 行、`10_logcat_after_upload.txt` 697 行、`14_logcat_check_update.txt` 57 行，共 **1015 行**；正则 `FATAL EXCEPTION|ANR in |OrtException|ORT erro|模型加载失败|fail-open` **0 命中**。
- 证据归档：`scripts/qa/artifacts/adeona_v13_qa/v131_final/`（快照 APK、静态核对、Pages/CDN 抓取、权限/截图/XML/日志、DB、JSONL、KV 校验、`report.md`、`README.md`、`SHA256SUMS.txt`）；文件哈希以 `SHA256SUMS.txt` 为准。旧 §20 证据仍位于 `final51/`，未改动。

### 21.6 task-22 验收清单、结论与残余

- **PASS（27 项）**：1) APK 快照大小/SHA-256 与声明一致，安装后 base.apk 与快照字节一致；2) package/versionCode 7/versionName 1.3.1/minSdk 26/target 34/名称/入口；3) v2 签名校验通过、证书 `24a4…9fa7f`、无 debuggable；4) excludeFromRecents=true、GuardService FGS 0x40000000；5) APK 三资产 hash/size 与 meta 5.1.0/0.75/fp32 全一致；6) build.gradle 默认更新基址与 classes2.dex URL 均为 Pages，无 gcore 更新串；7) Pages 代理 config/model/client 200 且 no-store，model 5.1.0、CI 后 client 1.3.1（eb76…）；8) gcore/fastly 分支仍为 1.2.0 而 App 检查为 1.3.1（Pages 行为一致性证据）；9) 卸载旧包后全新安装、清数据/撤权/撤销监听成功并出现通知权限弹窗；10) 点 ALLOW 后 POST_NOTIFICATIONS granted=true；11) GuardService 前台 + 通知 1001/频道/flags/importance/初始文案；12) allow_listener 后 434 ms 常驻文案就绪且首页已连接；13) 本轮 6 条通知 3 正常保留/3 拦截且 guard 计数 3；14) 首页今日与累计计数 3/6 一致；15) DB 3 history + 3 allowed_recent + daily 6/3 + 模型 5.1.0；16) 小敏漏拦 212 B 1 行合法 + UI 计数；17) 王阿姨误拦 464 B 2 行合法 + UI 计数；18) 恭喜中奖准确 741 B 3 行三类齐全 + UI 3 条三类计数；19) 一键反馈弹窗三类文案、匿名默认、3 条汇总；20) 上传成功 pending 0 B/validator count 0/弹窗关闭/UI 暂无待导出+成功提示；21) 上传后 DB feedback 全 NONE 且历史/统计保留；22) KV 仅 1 个新信封，解密上传人/客户端/模型/三类行与预期全匹配；23) 仅 ack 本次 key 返回 deleted=1，最终 export 0 且基线保留；24) 设置阈值 0.75、About 版本 1.3.1(Build 7)/模型 5.1.0；25) 手动检查更新显示最新 1.3.1 与 5.1.0，无旧版本/失败提示；26) 终态权限/监听/FGS/常驻通知/首页计数完整；27) 4 份 logcat 共 1015 行 0 FATAL/ANR/Ort/模型加载失败/fail-open。
- **FAIL：0**（task-22 聚焦验收范围）。
- **WARN（2，非阻塞）**：① 更新清单传播时序：22:13 首次抓取及 14:14 App 自动检查时 Pages client 仍为 1.3.0/最新 1.3.0，CI 发布后 22:23/14:24 手动检查变为 1.3.1；与 lead 通报的 2–3 分钟上游缓存延迟一致，最终检查已通过；② 首页“已反馈 0 条”在成功上传后归零的文案/口径歧义沿用 §20.5，非本轮新增回归。
- **UNVERIFIED（3）**：① CI 分发产物 `ADeona-v1.3.1.apk`（SHA-256 `eb7679e2…d32fd804`）未安装/端到端验收，仅核对 Pages 清单的 URL/hash/size；本轮实际安装验收对象为本地 `f654…d45a`；② 更高版本触发的 App 内 APK 下载/安装更新全流程（当前已是最新，未触发）；③ Shizuku 增强授权路径（测试设备未安装 Shizuku）。
- **范围说明**：本轮聚焦 Pages 更新源与版本检查，恢复未标记/准确↔误拦原地替换/SAF 导出/DB 重置/常驻通知暂停恢复等完整矩阵使用 §20 证据，未重复执行；业务代码与模型哈希本次未变。QA-A01（最近任务直接入口）未重测，仍以 §17 记录为准。模型自动门禁 `v5.1_candidate_E` 的 `locked600` FAIL（见 §20.1）为已知前置事实，本轮未重跑模型评测，APK 通过不等于模型门禁通过。
- **任务结论**：ADeona v1.3.1 本地 release（`f6547e00…7554d45a`，versionCode 7，模型 5.1.0）聚焦验收通过：**27 PASS / 0 FAIL / 2 WARN / 3 UNVERIFIED**；设置页客户端更新检查显示已是最新 1.3.1、离线模型已是最新 5.1.0，旧版本提示消失；监听/常驻/通知与单次三类标记→反馈上传→仅 ack 本次信封路径正常。


## 22. ADeona v1.4.0 聚焦验收：模型 5.2.0 误拦修复与 Shizuku 权限自愈（task-25）

- 验收日期：2026-12-23 00:13–00:37（Asia/Shanghai）；设备时间见各条证据（模拟器时钟比宿主慢约 8 小时，未影响应用行为）。
- 验收对象：`dist/release/ADeona-v1.4.0.apk`（快照：`scripts/qa/artifacts/adeona_v14_qa/ADeona-v1.4.0.apk`）。
- 验收环境：emulator-5554，Android 14 / API 34（mrr2）；Shizuku v13.6.0.r1086（versionCode 1086，pid 29699/29923）；`adb` 可 root 取证；测试前设备上旧包为 ADeona v1.3.1 debug（versionCode 7）。
- 范围：只改动 `docs/QA_REPORT.md` 与 `scripts/qa/**`，未改生产代码；未卸载或重启 Shizuku；本轮不重跑模型硬门禁（locked600 沿用 §20.1）。
- **结论：23 PASS / 0 FAIL / 1 WARN / 2 UNVERIFIED。**

### 22.1 对象与环境

| 项目 | 观测结果 | 证据 |
|---|---|---|
| APK | 63,864,597 B；SHA-256 `a06c2955ab8bf32f5e0e76c52def68c2a213cf8b02c804d4717ce60ea966afa7`；与 lead 声明一致 | `00_apk_identity.txt` |
| 包身份 | `com.adeona.app`，versionCode 8，versionName 1.4.0，minSdk 26，targetSdk 34；launchable-activity `com.adeona.app.MainActivity`；manifest 无 debuggable；`excludeFromRecents=true`；GuardService `foregroundServiceType=0x40000000` | `00_aapt2_badging.txt`、`00_manifest_xmltree.txt` |
| 签名 | `apksigner verify --verbose --print-certs` 成功；v2=true（v1/v3/v3.1/v4=false）；证书 DN `CN=ADeona, O=ADeona, C=CN`，SHA-256 `24a492b3fba3e917a3768bf2f65b1ef9bc747a6457295cb02567345a25e9fa7f` | `00_apksigner_certs.txt` |
| 模型 5.2.0 资产 | `assets/ai/ad_classifier.onnx` 2,160,544 B，SHA-256 `2380b3b2c1861e2a205cb75c0aa6c3538fb110a67565d9c81d9f0025c52e2c4f`；`assets/ai/vocab.json` 14,457 B，SHA-256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`；`assets/ai/model_meta.json` 710 B，SHA-256 `746e5ee7741810efbe3a17e9939dd114d3bd697249b83fb4ccf79b4834df2925` | `00_apk_assets_sha256.txt`、`extracted_assets/` |
| 模型元数据 | `version=5.2.0`，`threshold=0.75`，`maxLength=160`，`quantization=fp32`，`embeddingDim=128`，`CharTextCNN kernels=2,3,4,5 channels=160`；`modelSha256` 与 ONNX 文件一致 | `extracted_assets/model_meta.json` |
| 源码对照 | `app/build.gradle.kts:26` 默认更新基址为 `https://adeona-feedback.pages.dev/update/`；`GuardService.kt:51` 监听健康检查周期 60s，`onStartCommand` 启动任务并返回 `START_STICKY`，首轮立即执行；`NotificationPermissionSelfHeal.kt:61-127` 经 Shizuku 执行 `pm grant`、`appops set`、`cmd notification allow_listener`、`dumpsys deviceidle whitelist`；日志标签 `NotifSelfHeal` / `GuardService` | `app/src/main/java/com/adeona/app/service/GuardService.kt`、`app/src/main/java/com/adeona/app/service/NotificationPermissionSelfHeal.kt` |

### 22.2 验收检查表（23 PASS / 0 FAIL / 1 WARN / 2 UNVERIFIED）

| 编号 | 检查项与实测结果 | 结果 |
|---|---|---|
| P1 | 验收 APK 与 lead 给定大小/SHA-256 一致（63,864,597 B，`a06c…6afa7`） | PASS |
| P2 | 静态身份：code 8 / 1.4.0 / minSdk 26 / targetSdk 34 / 无 debuggable / `excludeFromRecents=true` / FGS `0x40000000` | PASS |
| P3 | v2 签名校验通过，证书 `24a4…9fa7f`（与 v1.3.x 固定 release 证书一致） | PASS |
| P4 | 三项模型资产大小/哈希与 meta 5.2.0 / 阈值 0.75 一致，设备首页模型显示 5.2.0 | PASS |
| P5 | 卸载旧 ADeona 与安装新包前后 Shizuku 包、版本、权限守护进程均保留（未卸载 Shizuku） | PASS |
| P6 | release 全量安装成功；`dumpsys package` 显示 code 8 / versionName 1.4.0 / dataDir 为本应用 | PASS |
| P7 | 首次启动弹出系统通知权限对话框；点 ALLOW 后 `POST_NOTIFICATIONS: granted=true` | PASS |
| P8 | 初始 GuardService `isForeground=true foregroundId=1001 types=40000000`；常驻通知 id=1001 / channel `adeona_guard` / flags `0x6a` / importance 2 | PASS |
| P9 | 系统弹出 “Allow ADeona to access Shizuku?”，点 “Allow all the time” 后被接受 | PASS |
| P10 | Shizuku 权限 `API_V23: granted=true`；首页 Shizuku 状态为已就绪（同屏 UID 显示异常见 WARN） | PASS |
| P11 | 权限页一键修复：点击后成功 Snackbar，通知使用权、通知权限、电池白名单同步变为已授权/已加入，GuardService/通知存活；logcat 无失败 | PASS |
| P12 | 离线探针：原句「刘金宗—九想：卧槽牛逼」p(ad)=0.018280（v5.2.0，不拦截）；同句 v5.1.0 为 0.858567（会被拦），误拦已修复 | PASS |
| P13 | 离线探针：7 个该句变体 + dpsk 正常消息共 8 条均不拦截，最高分 0.040974 | PASS |
| P14 | 离线探针：3 条广告（限时特惠 0.971717、恭喜中奖 0.969739、得物 0.946409）均 ≥0.75 仍拦截 | PASS |
| P15 | 实机通知：5 条正常消息（原始句、3 个变体、dpsk 正常消息）均保留为活跃通知；DB `allowed_recent=5`，模型 5.2.0 | PASS |
| P16 | 实机通知：3 条广告（两条 100 元优惠券 + 得物）通知均被撤下；DB `history=3` 且 `action=BLOCKED`、`feedback=NONE`，模型 5.2.0 | PASS |
| P17 | DB 统计 `daily_stats scanned=8 blocked=3`；`allowed_recent` 5 行 / `history` 3 行；分数与离线探针一致；自愈处理后重拉 DB 计数仍一致 | PASS |
| P18 | UI 统计一致：首页今日拦截 3 / 今日扫描 8，累计拦截 3 条 / 累计扫描 8 条；记录页「已拦截 3 条 · 未拦截 5 条」，未拦截列表 5 张卡、已拦截列表 3 张卡，原始句卡片可见，模型标签均为 5.2.0 | PASS |
| P19 | 组合撤销（`pm revoke POST_NOTIFICATIONS` + `disallow_listener`）后自动恢复：轮询 t=2.75s 时权限/监听/通知/进程全部恢复；`NotifSelfHeal` 与 `GuardService` 日志齐全，常驻通知 1001 重现 | PASS |
| P20 | 仅撤销通知监听（第 1 次）：24.05s 后由 `NotifSelfHeal` 自动重新允许，PID 不变，POST 权限与通知 1001 保持 | PASS |
| P21 | 仅撤销通知监听（对齐 60s 周期后的近最坏样本）：57.05s 后自动恢复（60–70s 窗口内）；轮询 1.01s–56.98s 均未授权、57.67s 已恢复；PID 不变，FGS/通知存活 | PASS |
| P22 | 自愈后终态：POST/Shizuku 权限/监听/电池白名单/Shizuku 进程全部正常；FGS id 1001 与通知“通知监听已连接 · 广告拦截已就绪 · 今日已拦截 3 条”正常；5 条正常通知仍活跃；无 pending 待导出文件 | PASS |
| P23 | 7 份 logcat（共 1745 行）+ crash buffer（0 行）扫描 `FATAL EXCEPTION` / `ANR in` / `OrtException` / `模型加载失败` / `fail-open` 等均 0 命中；`pm revoke` 导致的进程杀死为系统权限撤销行为，非应用崩溃 | PASS |

### 22.3 模型 5.2.0 误拦修复明细

**离线对比**（`model_probe.py`，独立 Python + onnxruntime，使用 `scripts/qa/verify_v5.py` 的 `ContractTokenizer`；`model_probe_scores.json`）。

| 输入文本 | v5.2.0 p(ad) | v5.1.0 p(ad) | 阈值 0.75 下 v5.2 结果 |
|---|---:|---:|---|
| 刘金宗—九想：卧槽牛逼 | 0.018280 | 0.858567 | 放行（原误拦已修复） |
| 刘金宗—九想：卧槽牛逼！！！ | 0.022114 | 0.856167 | 放行 |
| 刘金宗—九想：我靠牛逼 | 0.014798 | 0.724800 | 放行 |
| 刘金宗—九想：这怎么弄 | 0.017403 | 0.565249 | 放行 |
| 刘金宗—九想 我靠牛逼 | 0.020570 | 0.839757 | 放行 |
| 刘金宗—九想 卧槽牛逼 | 0.019619 | 0.854814 | 放行 |
| 刘金宗—九想 周末一起吃饭吗 | 0.014924 | 0.354507 | 放行 |
| 九想：卧槽牛逼 | 0.040974 | 0.202975 | 放行 |
| 小敏 你是独立使用dpsk做的吗 | 0.028532 | 0.059598 | 放行 |
| 限时特惠 全场满200减100，点击领取100元优惠券，今日最后一天 | 0.971717 | 0.965533 | 拦截 |
| 恭喜中奖 恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！ | 0.969739 | 0.971618 | 拦截 |
| 你已被邀请 得物er恭喜你：罗技 Logitech补贴来了，罗技 Logitech 鼠标 G Pro KDA 英雄联盟女团定制版 有线机械键盘 键鼠套装现仅需378元起！ | 0.946409 | 0.899040 | 拦截 |

**实机通知**（`adb unroot` 回到 uid 2000 后发送；`cmd notification post -S bigtext`；共 8 条，工具有时把标题与正文合并存储，分类文本由标题 + 正文组成）。

| Tag | 标题 / 正文 | 模型 5.2.0 结果 | DB 概率 | 通知是否保留 |
|---|---|---|---:|---|
| f52_exact | 刘金宗—九想：卧槽牛逼 /（空正文） | 放行 | 0.018280 | 是 |
| f52_v1 | 刘金宗—九想 / 我靠牛逼 | 放行 | 0.020570 | 是 |
| f52_v2 | 刘金宗—九想 / 卧槽牛逼！！！ | 放行 | 0.023154 | 是 |
| f52_v3 | 刘金宗—九想 / 周末一起吃饭吗 | 放行 | 0.014924 | 是 |
| f52_normal | 小敏 / 你是独立使用dpsk做的吗 | 放行 | 0.028532 | 是 |
| f52_ad1 | 限时特惠 / 全场满200减100，点击领取100元优惠券，今日最后一天 | 拦截 | 0.971717 | 否（已撤下） |
| f52_ad2 | 恭喜中奖 / 恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！ | 拦截 | 0.969739 | 否（已撤下） |
| f52_dewu | 你已被邀请 / 得物er恭喜你：罗技 Logitech补贴来了…现仅需378元起！ | 拦截 | 0.946409 | 否（已撤下） |

- 实机日志与数据库：`06_logcat_after_posts.txt`、`06_db_after_posts.json`、`11_db_after_selfheal.json`；活跃 tag 快照 `06_active_f52.txt`、`11_dumpsys_notification.txt`。
- 5 条正常消息均为 Shell 通知并留在系统活跃通知记录中；3 条广告通知已从活跃记录移除。原始句在记录页未拦截列表可见，概率 2%、模型 5.2.0（`10_records_allowed*.png/xml`）。

### 22.4 Shizuku 定时自愈专项

| 场景 | 生效撤销时刻 | 恢复时刻（logcat） | 实测恢复时长 | 关键观测 |
|---|---:|---:|---:|---|
| 组合撤销：root `pm revoke POST_NOTIFICATIONS` + `disallow_listener` | pm revoke 触发进程杀死；命令提交 t≈0.25s | 16:28:38.193 `NotifSelfHeal` / .194 `GuardService` | 轮询最晚 2.75s 恢复 | 系统 16:28:36.860 杀旧进程（“permissions revoked”）；16:28:37.885 启动新进程；`NotifSelfHeal` 记录“POST_NOTIFICATIONS=已授予; 通知使用权=已授予”；监听、POST、FGS、通知 1001 全部恢复 |
| 仅撤销监听（第 1 次） | 16:29:14.192 | 16:29:38.242 允许监听；.250 `NotifSelfHeal` 自愈；.251 `GuardService` | 24.05s | PID 31232 不变；POST 权限保持；通知 1001 与 FGS 保持 |
| 仅撤销监听（对齐周期后的近最坏样本） | 16:31:41.308 | 16:32:38.361 允许监听；.369 `NotifSelfHeal` 自愈；.373 `GuardService` | 57.05s（≤70s 验收窗口） | 轮询 1.01s–56.98s 均为未授权，57.67s 恢复；PID 31232 不变；FGS/通知 1001 保持 |

- 组合撤销时 `pm revoke` 会由 Android 主动杀死应用进程（`ActivityManager: Killing ... permissions revoked`），属于系统行为；ADeona 进程被系统拉起后立即执行启动首轮自愈，故组合场景恢复得比 60s 周期快。为验证 60s 定时循环本身，另做了只撤销通知监听的两次测试，得到 24.05s 与 57.05s，覆盖从周期中段到接近周期上限的时延范围，均 ≤70s。
- `08_listener_only_timeline.txt` 的初版轮询在 0.36s 时采样过早，显示旧状态，不作为恢复时延证据；该次撤销/恢复的有效时间戳来自同一轮 `08_listener_only_logcat.txt`，并于 16:29:26 复核监听确实为空、进程仍存活。
- 证据：`07_selfheal_timeline.txt`、`07_selfheal_logcat.txt`、`07_selfheal_state_after.txt`；`08_listener_only_timeline.txt`、`08_listener_only_logcat.txt`；`09_listener_60s_timeline.txt`、`09_listener_60s_logcat.txt`；终态 `11_final_state.txt`、`11_notification_1001_block.txt`。

### 22.5 权限页与一键修复 UI

- 安装后首启：系统权限弹窗 “Allow ADeona to send you notifications?”；点 ALLOW 后 `POST_NOTIFICATIONS: granted=true`（`01_permission_dialog.png`、`02_permission_state_after_allow.txt`）。
- Shizuku 引导：系统弹窗 “Allow ADeona to access Shizuku?”；点 “Allow all the time” 后 `API_V23: granted=true`；返回应用首页显示「Shizuku 已就绪」，副文案显示“Shizuku 运行中（UID —），已获得授权，可用于一键修复。”；通知使用权此时仍未授权（`03_shizuku_dialog.png`、`04_shizuku_perm_after_grant.txt`、`04_home_shizuku_granted.png`）。
- 一键修复：点击「一键修复」后出现 Snackbar「一键修复完成：通知权限、通知总开关、通知使用权、敏感通知权限、电池白名单全部成功」（`05_repair_after.png/ui.xml`、`05_repair_state.txt`）；随后 `POST_NOTIFICATIONS=true`、通知监听列入允许列表、电池白名单包含 `user,com.adeona.app,10153`、GuardService 与通知 1001 均存活；`05_repair_logcat.txt` 无失败。
- 常驻通知初始为「ADeona 常驻防护运行中 / 等待开启通知使用权 · 今日已拦截 0 条」，修复后更新为「ADeona 常驻防护运行中 / 通知监听已连接 · 广告拦截已就绪 · 今日已拦截 3 条」（`11_notification_1001_block.txt`）。

### 22.6 WARN、UNVERIFIED 与遗留

**WARN（1，非阻塞）**

1. **首页 Shizuku 副文案显示 `UID —`**：Shizuku 实际在运行（v13.6.0.r1086，pids 29699/29923）、权限 `API_V23` 为 granted、一键修复/自愈均实际调用 Shizuku 成功，但权限页/首页副文案显示「Shizuku 运行中（UID —）」。怀疑界面从 `ShizukuManager` 获取 UID 时当前环境返回 -1/未知（待产品核实 API 返回值）；属展示层问题，不影响本轮任何功能结论。

**UNVERIFIED（2）**

1. **通知总开关 / `POST_NOTIFICATION` appop 分支**：本轮在 API34 AVD 上无法有效通过 `appops set ... POST_NOTIFICATION` 制造“总开关关闭”状态；仅验证了运行时 `POST_NOTIFICATIONS` 权限与通知监听被撤销后的自愈。自愈日志中的成功项为 `POST_NOTIFICATIONS=已授予; 通知使用权=已授予`，未触达通知总开关分支。
2. **Shizuku 未运行/未授权或一键修复失败路径**：本轮 Shizuku 全程运行且已授权，未触发一键修复失败 Snackbar 或降级提示；该失败路径未实测。

**遗留**

- 无功能性阻塞；仅保留上述 `UID —` 展示 WARN 与两个 UNVERIFIED 分支。
- 本轮未重跑模型硬门禁/完整准确率评测；`locked600` 等已知模型问题沿用 §20.1，不因本验收被消除。
- 设备上未发现 `files/missed_ads_pending.jsonl`（`11_final_state.txt` 的 app 文件列表），说明本轮通知/权限/自愈测试未产生待导出训练记录；符合未做标记的预期。

### 22.7 证据与复现入口

- 完整证据目录：`scripts/qa/artifacts/adeona_v14_qa/`（APK 快照、静态校验、提取模型资产、UI dump 与截图、DB、logcat、自愈时间线、模型探针脚本/分数）。
- 关键取证：
  - 身份/静态：`00_apk_identity.txt`、`00_apk_assets_sha256.txt`、`00_aapt2_badging.txt`、`00_apksigner_certs.txt`、`00_manifest_xmltree.txt`。
  - 安装/权限/修复：`01_*.txt`、`02_*.png/xml/txt`、`03_*.png/xml`、`04_*.png/xml/txt`、`05_repair_*`。
  - 模型/通知/数据库：`model_probe.py`、`model_probe_scores.json`、`06_post_commands.txt`、`06_active_f52.txt`、`06_db_after_posts.json`、`06_logcat_after_posts.txt`、`10_records_*`、`11_db_after_selfheal.json`、`11_adeona.db*`。
  - 自愈/终态/日志：`07_selfheal_*`、`08_listener_only_*`、`09_listener_60s_*`、`11_final_state.txt`、`11_log_scan.txt`、`11_crash_buffer.txt`、`11_final_logcat.txt`。
- 复现命令要点：
  - 安装：`adb -s emulator-5554 uninstall com.adeona.app`（仅卸载 ADeona，不碰 Shizuku）→ `adb -s emulator-5554 install -r ADeona-v1.4.0.apk`。
  - 通知发布须先 `adb unroot`（uid 2000）；root 身份调用 `cmd notification post` 会被 Android NotificationService 映射为不存在的 `root` 包名而失败，与 ADeona 行为无关。
  - 监听授权：`adb -s emulator-5554 shell cmd notification allow_listener com.adeona.app/com.adeona.app.service.AdGuardListenerService`。
  - 自愈观测：`adb -s emulator-5554 logcat -v time -d | Select-String 'NotifSelfHeal|GuardService'`（PowerShell 环境）；撤销命令为 root 下 `pm revoke com.adeona.app android.permission.POST_NOTIFICATIONS` 与 `cmd notification disallow_listener com.adeona.app/com.adeona.app.service.AdGuardListenerService`。
  - 模型探针（需有 onnxruntime/numpy 的 Python 环境）：`python scripts/qa/artifacts/adeona_v14_qa/model_probe.py --out scripts/qa/artifacts/adeona_v14_qa/model_probe_scores.json`。

## 23. ADeona v1.5.4：客户端升级后 Shizuku 权限自动重建（Lead 自测，2026-12-24 +08）

### 23.1 症状与根因

- 用户反馈“通知使用权又掉了”。设备 1.5.3 上 `enabled_notification_listeners` 为空；`dumpsys notification` 显示 enabled listener 0，`dumpsys package com.adeona.app` 的 runtime permissions 为 `POST_NOTIFICATIONS: granted=true`、`API_V23: granted=false`；logcat 每 60 秒输出 `NotifSelfHeal: 检测到权限缺失，但 Shizuku 未运行或未授权；跳过本轮`。
- 时间线：`12-23 12:46:22 Permission ownership changed` → `12:46:37 Force stopping com.adeona.app appid=10157 user=0: pkg removed`。OTA 卸载重装导致 UID 变化、Shizuku 自定义运行时权限 `moe.shizuku.manager.permission.API_V23` 被系统回收；旧 `NotificationPermissionSelfHeal.repairIfNeeded()` 在 `!status.running || !status.permission` 时直接返回，因此再也不会申请授权。

### 23.2 实现

- `ShizukuManager.requestPermissionIfNeeded(requestCode = 1001, force = false)`：`running && !permission` 时调用 `requestPermission` 拉起 Shizuku 授权弹窗；同进程节流 `15 * 60 * 1000L` 毫秒（`PERMISSION_REQUEUST_MIN_INTERVAL_MS`），首次启动/升级后立即触发。
- `NotificationPermissionSelfHeal.repairIfNeeded()` 在 `!status.permission` 且 Shizuku 已安装、运行中时调用上述方法并记录 `检测到 Shizuku 授权被回收，已自动发起授权请求；等待用户允许`；未安装/未运行分别返回。
- v1.5.4 同时把 `app/src/main/assets/ai` 内置模型换为 v5.4.0（onnx `7988356b…`、meta `32f4dee1…`、vocab `193b6479…`），`versionCode = 13` / `versionName = "1.5.4"`；提交 `7be8637`；`release-client.yml` run `51528681917` 发布 `client-v1.5.4`，APK 63,864,513 B、SHA-256 `315f40ee2496f83c8240a7b282faa4c8dabcdb70ecfd7aaff86270e0b9263156`。

### 23.3 验证

- Debug 首装（API 34 AVD）：未点一键修复，监听未授权；logcat `06:33:20.422 ShizukuManager: Shizuku 授权缺失，已自动发起授权请求 (force=false)`，Shizuku `RequestPermissionActivity` 由 uid 0 启动并显示；允许后 `06:33:47.800 dispatchPermissionConfirmationResult ... allowed=true, onetime=false`，`06:34:21.442 NotifSelfHeal: 权限自愈: 通知使用权=已授予; 电池白名单=已加入`；首页显示 Shizuku 已就绪、通知使用权已连接，`API_V23: granted=true`。
- 真实 OTA 1.5.3 release → 1.5.4：模拟器基线预授 API_V23/POST/监听，应用自动检查并下载 1.5.4，系统 PackageInstaller 更新后**无需打开应用**即弹出 “Allow ADeona to access Shizuku?”；logcat `06:52:43.010 Shizuku 授权缺失，已自动发起授权请求 (force=false)`、`ActivityTaskManager START ... RequestPermissionActivity ... result code=0`；允许后首页显示“Shizuku 运行中（UID —），已获得授权”“通知使用权已生效”，`06:53:43.200 权限自愈: 电池白名单=已加入`。
- 监听撤销回归：`adb shell cmd notification disallow_listener com.adeona.app/com.adeona.app.service.AdGuardListenerService` 后，在一个 60 秒心跳内由 `06:54:43.275 NotifSelfHeal: 权限自愈: 通知使用权=已授予` 自动恢复，首页再次显示“通知使用权已生效，ADeona 正在监听通知。”
- 证据：`scripts/qa/artifacts/adeona_v154_qa/`（`after_update2.xml`、`home_after_ota.xml`、`home_after_listener_fix.xml`、`log_after_listener_fix.txt` 等）；Gradle `:app:testDebugUnitTest :app:assembleDebug` 通过（`BUILD SUCCESSFUL in 39s`）；aapt 确认 versionCode 13 / 1.5.4；APK 内置 meta SHA-256 前缀 `32f4dee1…`。
- 限制：系统授权弹窗仍需一次用户确认；拒绝后 15 分钟内不重复弹窗；若系统禁止后台拉起授权界面，则下次打开应用/自愈启动时重试。

## 24. ADeona v1.5.5：通知权限掉线可观测化、通道降级与进程外看门狗（Lead 自测，2026-12-25 +08）

### 24.1 症状与定位

- 用户反馈 v1.5.4 上“通知使用权仍然会掉，常驻通知消失”。在 API 34 AVD 上重装 1.5.4 后复现检查：通知使用权、POST_NOTIFICATIONS、`API_V23` 均已授权且常驻通知 1001 存在；随后 `cmd notification disallow_listener` 撤销监听使用权（此时 Shizuku 未运行），1001 与前台服务仍在，但 60 秒心跳后监听仍为空，应用界面与通知栏没有任何提示——用户只能看到权限“又掉了”。根因是：`NotificationPermissionSelfHeal` 依赖 Shizuku 执行 `cmd notification allow_listener`，Shizuku 进程未运行/未授权时无法自愈，而旧代码也没有用户可见的恢复入口。
- 逐条重读保护路径还发现两个常态风险：① `GuardService.buildNotification()` 只向 `adeona_guard` 发通知，用户若在系统应用通知页面关闭该渠道，`notify` 不会显示（前台服务仍在，通知栏为空）；② `observeJob` 收集 dashboard 时若抛异常会让循环协程结束，之后不再有心跳重发；服务被系统杀掉/任务移除后没有 AlarmManager/JobScheduler 进程外拉起路径，只靠系统按粘性重启。
- 设备实测还确认：`POST_NOTIFICATIONS` 与通知渠道是独立开关；`cmd notification disallow_listener` 是撤销通知使用权的可靠入口；模拟器 adb 可 `adb root` 以直接停服务、发看门狗广播和恢复监听，用于验证恢复链路。

### 24.2 实现

- 新增 `app/src/main/java/com/adeona/app/service/GuardWatchdog.kt`、`GuardWatchdogReceiver.kt` 并在 `AndroidManifest.xml` 注册 exported=false 接收器：`GuardWatchdog.schedule(context)` 通过 `AlarmManager.setAndAllowWhileIdle(ELAPSED_REALTIME_WAKEUP, ...)` 预约一次 `com.adeona.app.action.GUARD_WATCHDOG`（15 分钟后，接收器触发后重新预约下一次）；接收器调用 `GuardService.start(context)` 并转发到 `GuardService` 通知重发/权限检查；`GuardService.onStartCommand`、`onTaskRemoved`、`BootReceiver.onReceive` 均会预约看门狗；用户关闭保护（`GuardService.stop()` 或 `onStartCommand` 检测到保护关闭）时 `GuardWatchdog.cancel`。
- `GuardService.kt`：`observeJob` 改为循环订阅，Flow 异常记录后延迟重订阅而非终止 Job；新增 `activeChannelId` 与 `CHANNEL_ID_FALLBACK = "adeona_guard_fallback"`，`ensureChannel()` 在每轮心跳/构建通知前检查主渠道是否被禁用（importance != IMPORTANCE_NONE），被禁用则切备用渠道；`buildNotification()` 使用 `activeChannelId`；`onTaskRemoved` 预约看门狗并尝试重新启动服务。
- `AdGuardListenerService.kt`：`onListenerDisconnected` 增加 `GuardWatchdog.schedule`、协程内尝试 `NotificationPermissionSelfHeal.repairIfNeeded`，然后 `GuardService.sync`；`onListenerConnected` 调用 `GuardService.clearPermissionAlert` 自动撤下权限提醒。
- 权限提醒：`GuardService` 新增 `adeona_permission_alert`（IMPORTANCE_HIGH，id 1002，`POST_NOTIFICATIONS`/通知总开关/监听使用权缺失时每 10 分钟提醒一次，文案区分“通知使用权已失效/通知总开关被关闭/应用通知被关闭”，点击打开 `MainActivity`）；权限恢复后自动取消 1002；监听使用权缺失场景下 1001 常驻通知仍保持显示，权限恢复后下一轮心跳重发 1001。若 POST_NOTIFICATIONS/通知总开关关闭，应用在此期间无法显示 1001/1002，需由 Shizuku 或用户在系统设置中恢复。
- 版本：`app/build.gradle.kts` 升至 `versionCode = 14`、`versionName = "1.5.5"`；内置模型保持 v5.4.0（onnx `7988356b…`、vocab `193b6479…`、meta `32f4dee1…`）。

### 24.3 验证

- `.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug --console=plain` 成功（`BUILD SUCCESSFUL in 57s`，44 tasks）；debug 安装到 API 34 AVD。
- 看门狗：`dumpsys alarm` 出现 `com.adeona.app.action.GUARD_WATCHDOG`（`ELAPSED_REALTIME_WAKEUP` 一次性闹钟，约 +15 分钟）；`am stopservice com.adeona.app/.service.GuardService` 后由 `am broadcast -n com.adeona.app/.service.GuardWatchdogReceiver -a com.adeona.app.action.GUARD_WATCHDOG`（root adb）重建服务，`isForeground=true foregroundId=1001`、1001 通知恢复；接收器收到该广播时已重新预约下一次唤醒（`logcat_v155_tests.txt`）。
- 渠道降级：在系统应用通知页关闭“常驻防护状态”后 72 秒内 1001 切换到 `adeona_guard_fallback`（importance=2），前台服务仍 `isForeground=true`；重新打开主渠道后回到 `adeona_guard`。
- 划掉恢复：从通知栏划掉 1001 后下一轮 60 秒心跳重发 1001（`00:39:29` 心跳），`isForeground=true`；服务与通知均未丢失。
- 权限提醒：Shizuku 未运行状态下执行 `cmd notification disallow_listener com.adeona.app/com.adeona.app.service.AdGuardListenerService`，下一轮心跳日志 `GuardService: 通知权限缺失，已发出恢复提醒: 通知使用权已失效`，dumpsys 出现 1002（channel `adeona_permission_alert`，importance 4）且 1001 仍在；执行 `allow_listener` 后系统重连 `AdGuardListenerService`，1002 自动消失，仅剩 1001。此时 `API_V23: granted=false`，Shizuku 未运行，故 v1.5.5 本轮未重测“Shizuku 已授权时自动恢复监听”（v1.5.4 已实测该路径）。
- 发布版 OTA（1.5.4 release → 1.5.5）：`release-client.yml` run `51698219406` 成功，Release `client-v1.5.5` 资产 63,864,541 B、sha256 `bc74449dea10d20b47337893c69944a98b875ad520ec67afaadd46fc7dbf8e7c`，Pages 清单 versionCode 14 / 1.5.5。API 34 AVD 全新安装 1.5.4（versionCode 13）基线并授予 POST_NOTIFICATIONS、通知监听、电池白名单后，通过应用设置页「检查更新」→「下载更新」→ 系统 PackageInstaller UPDATE 升级到 1.5.5（versionCode 14）；升级后 1001 仍在，`dumpsys alarm` 注册 `com.adeona.app.action.GUARD_WATCHDOG`（ELAPSED_WAKEUP，whenElapsed≈+9m–15m、window≈+11m），`GuardService isForeground=true foregroundId=1001`。在桌面后台状态用 root adb `am stopservice` 后再发看门狗广播，服务与 1001 恢复（监听启用时 uidState=BFGS，监听撤销时 uidState=RCVR；日志均为 `Background started FGS: Allowed` 且 `code:SYSTEM_ALLOW_LISTED`）；撤销监听 70 秒内出现 1002（channel `adeona_permission_alert`，importance=4）且 1001 仍在，`allow_listener` 后 1002 自动消失；从通知栏划掉 1001 后 68 秒内重发；logcat 无 FATAL。Release APK 经 `aapt2 dump badging` 验证 `versionCode='14' versionName='1.5.5'`，文件哈希与清单一致。
- 证据：`scripts/qa/artifacts/adeona_v155_qa/`（调试包：`notifications_final.txt`、`alarm_final.txt`、`service_final.txt`、`package_final.txt`、`logcat_v155_tests.txt`、`home_after_tests.xml`；发布版 OTA：`client_online_155.json`、`base_home.xml`、`base_settings_after.xml`、`install_prompt2.xml`、`installed.xml`、`home_after_ota.xml`、`release_alarm.txt`、`release_service.txt`、`release_notifications_final.txt`、`release_listener_revoked_notifications.txt`、`release_listener_revoked_log.txt`、`release_after_swipe_repost.txt`、`release_repost_log.txt`、`release_bg_watchdog_log.txt`、`release_bg_revoked_watchdog_log.txt`、`release_logcat.txt`、`ADeona-v1.5.5.apk`）；相关 UI dump 在 `scripts/qa/artifacts/adeona_v155_notif_settings.xml`、`adeona_v155_shade*.xml` 等。

### 24.4 限制

- Shizuku 进程未运行或被系统阻止后台拉起授权界面时，ADeona 不能静默恢复通知使用权；v1.5.5 会持续重发 1001 并每 10 分钟发 1002 提醒，用户点开应用后由首页“一键修复”重新授权。
- 本轮实测撤销的是监听使用权；`POST_NOTIFICATIONS` 或通知总开关关闭时系统会屏蔽 1001/1002，此路径沿用 v1.4.0 的 Shizuku 自愈逻辑，本轮未重新制造验证。
- 系统“强行停止”应用会清除 AlarmManager 并屏蔽广播接收器，任何应用内看门狗都无法绕过；用户从桌面重新打开后恢复。部分厂商省电/后台限制也可能推迟 inexact 闹钟。
- 看门狗链路通过 root adb 发送同一广播验证接收器→重启服务（系统日志记为 `SYSTEM_ALLOW_LISTED` / `Background started FGS: Allowed`）；未等待真实 15 分钟闹钟自然触发，也未覆盖所有 OEM 的后台限制。若未将 ADeona 加入电池白名单且监听已被撤销，部分厂商可能拒绝后台 FGS 启动；接收器仍会重新预约并在条件允许时重试。

## 25. ADeona v1.5.6：通知监听无 Shizuku 直修、连接态校验与离线告警（Lead 自测，2026-12-25 +08）

### 25.1 症状与定位

- 用户反馈升级 v1.5.5 后“通知使用权又掉了”。mrr2（API 34 AVD）冷启动后状态正常（监听已连接、1001 在前台）；代码核对与复现确认 v1.5.5 只有在 Shizuku 进程运行且授权时才能恢复监听，Shizuku 离线时只能每 60 秒心跳发 1002 提醒，无法真正恢复。
- 两种“掉线”状态机制不同：① `enabled_notification_listeners` 被清空/丢失：`Settings.Secure.putString` 写回本应用组件后系统监听重新生效；② `cmd notification disallow_listener`（模拟系统/用户显式禁用）：NMS 记住 user-set 禁用，安全设置会被清空；即使应用随后写回组件，`Allowed notification listeners` / `All notification listeners` 仍为 0，`NotificationListenerService` 不重连，只有 Shizuku 在线执行 `allow_listener` 或用户在系统设置重新开关才能解除。
- AndroidX core 1.13.1 的 `NotificationManagerCompat.getEnabledListenerPackages()` 只读取并缓存 `Settings.Secure.enabled_notification_listeners`，不反映 NMS 的实际启用状态；v1.5.5 的 `maintainPermissionAlert` 仅依据该值判定，因此“设置里有组件、实际被系统禁用”时会静默失效（仅剩 1001、无 1002、界面停在“等待连接”）。直修若只看写回成功也会误报恢复；现要求 `ListenerConnection.isConnected()` 连接回调为真才视为恢复。
- `adb shell pm grant com.adeona.app android.permission.MANAGE_NOTIFICATIONS` 与 `su 0 pm grant ...` 均报 SecurityException（is not a changeable permission type），无法用该权限解除 NMS user-set 禁用；`WRITE_SECURE_SETTINGS` 可直接写安全设置，但不清除 NMS 的显式禁用。

### 25.2 实现

- `app/src/main/AndroidManifest.xml` 新增 `WRITE_SECURE_SETTINGS`（应用无法自主申请，由 Shizuku 执行 `pm grant` 或 adb 一次性授予）。`ShizukuCommands.grantWriteSecureSettings()` 生成 `pm grant com.adeona.app android.permission.WRITE_SECURE_SETTINGS`；`ShizukuManager.grantWriteSecureSettings()` 执行并返回结果；`grantNotificationListener()` 在 `allow_listener` 后顺带 best-effort 授予该权限（不影响 allow 成功判定）。
- 新 `app/src/main/java/com/adeona/app/service/NotificationAccessWriter.kt`：`canWrite(context)` 检查权限；`ensureEnabled(context)` 在安全设置缺少本组件时写入 `com.adeona.app/com.adeona.app.service.AdGuardListenerService`，随后 `ListenerConnection.requestRebind(force=true)`，并以 100ms 间隔、最长 `RECONNECT_WAIT_MS = 2_500L` 轮询 `ListenerConnection.isConnected()`；未连接时返回失败“系统未重新连接监听服务（通知使用权可能被系统记住禁用）”，日志 `安全设置已存在=true，但系统未重新连接监听服务`。
- `app/src/main/java/com/adeona/app/service/ListenerConnection.kt` 新增 `isConnected()`（读取 dashboard 的真实监听连接状态）；`reconnectIfNeeded` 改用它。`NotificationPermissionSelfHeal.kt`：新增 `armDirectWriterIfPossible()`，在心跳中当 Shizuku running 且 permission、`canWrite==false` 时按 10 分钟节流执行 `pm grant`，成功日志“已提前授予常驻直修权限 WRITE_SECURE_SETTINGS”；`needsRepair` 与 `listenerOperational` 改为 `isEnabled && isConnected`；`repairIfNeeded` 先尝试 `canWrite` 直修（写安全设置→重绑→验证连接），失败记录 `直修=...` 后再回退 Shizuku（再次直修→`grantNotificationListener`）；Shizuku 未安装/未运行/未授权时返回带直修详情的失败结果。监听连接成功时由 `AdGuardListenerService.onListenerConnected` 调用 `GuardService.clearPermissionAlert` 撤下 1002。
- `GuardService.kt`：60 秒心跳在保护开启时依次执行 `armDirectWriterIfPossible → repairIfNeeded → ensureChannel → reconnectIfNeeded → repostNotification → maintainPermissionAlert`；`maintainPermissionAlert` 的缺失条件改为 `!isEnabled || !isConnected`（或通知权限缺失），保持 1001 并每 10 分钟发 1002（`adeona_permission_alert`，IMPORTANCE_HIGH），恢复后取消。`AdGuardListenerService.onListenerDisconnected` 增加 `GuardWatchdog.schedule` 并尝试立即自愈与 `GuardService.sync`。
- `app/src/main/java/com/adeona/app/ui/screens/DashboardScreen.kt`：通知使用权未连接时启用状态按钮显示“去系统设置”（否则“去授权”），点击打开系统通知使用权设置，不再只刷新状态。版本升 `versionCode = 15` / `versionName = "1.5.6"`，模型仍为 v5.4.0。

### 25.3 验证

- 构建：`.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug --console=plain` 通过（44 tasks，BUILD SUCCESSFUL）；提交 `feeae27 fix(notification): harden listener access recovery for v1.5.6`（10 files，+284/-27）。`release-client.yml` run `51793596210` 成功，Release `client-v1.5.6` 资产 `ADeona-v1.5.6.apk` 63,864,577 B、SHA-256 `ca2ab74bab66e02a7f0c74793d0b4ecaa04bba8084a96944c50f3f4fb450bc9b`；Pages `update/client.json` 返回 `versionCode=15` / `1.5.6`，清单提交 `c266ad0`。
- 调试包（API 34 AVD）：Shizuku 服务分别以 root 与 shell（uid 2000）启动；授权 Shizuku 后撤销 `WRITE_SECURE_SETTINGS`，60 秒内心跳自动执行 `pm grant`，日志 `已提前授予常驻直修权限 WRITE_SECURE_SETTINGS`，`WRITE_SECURE_SETTINGS: granted=true`。Shizuku 离线时 `settings put secure enabled_notification_listeners ''`，60 秒心跳写回组件并恢复 `All notification listeners (1)`，日志 `通知使用权缺失，已通过常驻直修权限恢复（无需 Shizuku 在线）`、`权限自愈: 通知使用权=已通过常驻直修恢复`；Shizuku 离线时 `disallow_listener`，60 秒心跳记录 `直修通知使用权失败: 系统未重新连接监听服务（通知使用权可能被系统记住禁用）` 与 `检测到权限缺失，但 Shizuku 未运行；等待其重新连接`，出现 1002（importance 4）+ 1001，手动 `allow_listener` 后 1002 自动消失；Shizuku 在线时 `disallow_listener`，心跳直修两次失败（日志 `安全设置已存在=true，但系统未重新连接监听服务`），随后 Shizuku `allow_listener` 成功并输出 `通知权限自愈: ...; 通知使用权=已授予`，恢复 `All=1`。
- 发布版 OTA（1.5.5 release → 1.5.6）：全新安装 `ADeona-v1.5.5.apk`（versionCode 14，与 `adeona_v155_qa/ADeona-v1.5.5.apk` 的 SHA-256 `bc74449d…` 一致），预授 POST_NOTIFICATIONS、监听、电池白名单。应用设置页检查到 1.5.6 并自动下载；模拟器网络较慢，下载由 `pending.apk.tmp` 持续增长直至完成，最终 `/data/data/com.adeona.app/files/updates/pending.apk` 63,864,577 B、SHA-256 `ca2ab74b…` 与清单一致，`pending_client.json` 写入，就绪通知 3001 出现；UI 显示“新版本 1.5.6 已下载，校验通过”。点「安装更新」→ 系统 “Install unknown apps” 页开启 `Allow from this source` → 再点「安装更新」→ PackageInstaller 弹窗 “Do you want to update this app?” → UPDATE → “App installed.”；`dumpsys package` 显示 `versionCode=15` / `versionName=1.5.6`、`lastUpdateTime=2026-12-25 15:05:23`。升级后 1001 仍存在且 `GuardService isForeground=true foregroundId=1001`（channel `adeona_guard`），`dumpsys alarm` 有 `GUARD_WATCHDOG`；POST_NOTIFICATIONS=true，监听已连接；Shizuku 不在线，API_V23/WRITE_SECURE_SETTINGS 初始为 false。
- 发布版 Shizuku 在线：从 Shizuku 应用对应 APK 启动 `libshizuku.so`（shell uid 2000，pid 6474），Shizuku 界面显示 “Shizuku is running”；ADeona 首页点「授予权限」后在 Shizuku 弹窗点「Allow all the time」。60 秒内心跳日志 `15:09:40.552 NotifSelfHeal: 已提前授予常驻直修权限 WRITE_SECURE_SETTINGS`（UTC 日志，本地 23:09:40），`dumpsys` 显示 `WRITE_SECURE_SETTINGS: granted=true`、`API_V23: granted=true`，首页显示“Shizuku 运行中（UID 2000），已获得授权”。在 Shizuku 在线时执行 `disallow_listener`（本地 23:11:14），下一轮心跳日志 `15:11:43.141 NotifAccessWriter: 安全设置已存在=true，但系统未重新连接监听服务`、`15:11:43.141 NotifSelfHeal: 直修通知使用权失败: 系统未重新连接监听服务（通知使用权可能被系统记住禁用）`、`15:11:45.723 NotifSelfHeal: 权限自愈: 直修=系统未重新连接监听服务（通知使用权可能被系统记住禁用）; 直修=系统未重新连接监听服务（通知使用权可能被系统记住禁用）; 通知使用权=已授予`；随后 `All notification listeners (1)`、Allowed 含 ADeona，UI 显示“通知使用权已生效”，1002 未留下。
- 发布版 Shizuku 离线：结束 shizuku_server（pid 6474）后执行 `cmd notification disallow_listener`（本地 23:12:50，`settings` 变空）；心跳日志 `15:13:48.496 NotifSelfHeal: 直修通知使用权失败: 系统未重新连接监听服务（通知使用权可能被系统记住禁用）`、`15:13:48.496 NotifSelfHeal: 检测到权限缺失，但 Shizuku 未运行；等待其重新连接`、`15:13:48.508 GuardService: 通知权限缺失，已发出恢复提醒: 通知使用权已失效`；dumpsys 同时出现 1002（channel `adeona_permission_alert`，importance 4）与 1001（channel `adeona_guard`，importance 2），UI 显示“等待连接”“Shizuku 服务未运行”。执行 `allow_listener` 后 10 秒内 `All=1`、Allowed 含 ADeona，仅剩 1001，1002 自动消失，UI 显示“通知使用权已生效”。
- 发布版离线直修：Shizuku 保持离线，执行 `settings put secure enabled_notification_listeners ''`；约 60 秒心跳日志 `15:14:48.526 NotifSelfHeal: 通知使用权缺失，已通过常驻直修权限恢复（无需 Shizuku 在线）`、`权限自愈: 通知使用权=已通过常驻直修恢复`、`GuardService: 通知权限自愈: 通知使用权=已通过常驻直修恢复`；安全设置恢复为 ADeona 组件、`All=1`、Allowed 含 ADeona、UI 显示“通知使用权已生效”，仅剩 1001。终态：`WRITE_SECURE_SETTINGS=true`、`POST_NOTIFICATIONS=true`、`API_V23=true`，Shizuku 进程不在线，1001 前台，`GUARD_WATCHDOG` 存在，logcat `FATAL EXCEPTION` 计数 0。
- 证据：`scripts/qa/artifacts/adeona_v156_qa/`（`client_online_156.json`、`ui_ota_ready.xml`、`ui_install_step1.xml`、`ui_install_unknown_granted.xml`、`ui_installer_dialog.xml`、`ui_after_install.xml`、`ui_release_after_ota.xml`、`release_after_ota_*.txt`、`release_log_before_tests.txt`、`release_shizuku_online_*`、`ui_release_shizuku_online_after_heal.xml`、`release_offline_disallow_*`、`ui_release_offline_disallow_alert.xml`、`release_after_manual_allow*`、`ui_release_after_manual_allow.xml`、`release_offline_direct_*`、`ui_release_final.xml`、`ADeona-v1.5.6.apk`；调试包证据见 `ui_after_shizuku_allow.xml`、`ui_disallow_alert.xml`、`ui_final_restore.xml`、`ui_restore_setting.xml` 及 `debug_*` 日志）。

### 25.4 限制

- 直修通道依赖 `WRITE_SECURE_SETTINGS`：Shizuku 已授权时由 60 秒心跳自动执行 `pm grant`；若 Shizuku 从未授权或一直未运行，该权限无法自行取得，此时监听缺失仍只能依赖 1002 提醒（或通过 adb 一次性授予），Shizuku 服务被杀后直修仍可用但前提是之前已预授予。
- NMS 显式禁用（`disallow_listener` 或用户在系统设置关闭监听）不会被写入安全设置解除：实测写回后 `All=0`、`Allowed` 为空。该状态在 Shizuku 在线时由 `allow_listener` 自动修复；离线时保持 1002（每 10 分钟重发）并由用户到系统设置重新开关或等待 Shizuku 恢复。`MANAGE_NOTIFICATIONS` 在 API 34 上不是可授予权限，不能作为替代路径。
- 监听丢失/设置被清空的发现依赖 GuardService 的 60 秒心跳（`onListenerDisconnected` 的立即自愈协程可能随系统销毁服务被取消），最大延迟约 60 秒 + 直修重连等待 `2.5s`；若通知权限被关闭，1001/1002 自身也会被系统隐藏，这部分沿用 v1.4.0/v1.5.5 的 Shizuku 恢复路径，本轮未重新制造验证。
- 验证环境为 API 34 AVD 上以 `libshizuku.so` 启动的 shell UID 2000 Shizuku（并手动点允许弹窗）；未覆盖物理设备/OEM 后台限制、Android 15 敏感通知 app-op。模拟器 OTA 下载耗时约一小时（网络慢），但最终 APK 由应用自身检查、下载、SHA-256 校验并写入 pending，系统 PackageInstaller 完成升级，下载与校验链路均通过。

## 26. ADeona v1.5.7：清理内存存活加固——默认保留最近任务、OEM 后台保活入口与电池优化直弹（Lead 自测，2026-12-26 +08）

### 26.1 症状与定位

- 用户反馈「我点击一次手机的清理内存，软件就被杀掉了」。检查 v1.5.6 实现：Manifest `android:excludeFromRecents="true"`，`MainActivity` 在 `onTopResumedActivityChanged(false)`/`onPause`/`onUserLeaveHint`/`onStop` 调 `finishAndRemoveTask()`，导致 ADeona 卡片默认从最近任务消失，用户无法在厂商多任务界面将其锁定加入清理白名单；首页没有厂商自启动/后台管理入口，设置页电池优化只打开系统电池优化列表；APK 也未申请 `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`，无法直接弹系统确认框。
- API 34 AVD 复现（1.5.6）：`KEYCODE_APP_SWITCH` 的 recents 无 ADeona 卡片（`scripts/qa/artifacts/model_web_20261226/ui_recents.xml`）；`kill -9` 后进程被系统 1.2s 内以 `Scheduling restart of crashed service ... GuardService ...` 拉起；`am force-stop` 后 NMS 重绑 `AdGuardListenerService` 也会拉起进程（背景启动 FGS：uidState BFGS/system allowlisted），`GuardWatchdog` 闹钟仍在。说明 AOSP 下应用侧已有粘性重启/监听重绑/看门狗，但国产 ROM 的「一键清理」会按最近任务/后台策略清进程，用户遇到的是厂商清理器路径；应用侧能做的是默认保留任务卡片供锁定，并提供对应后台设置入口。
- 另确认 `OemBackgroundSettings` 所需厂商页面/指引和电池白名单直弹入口此前不存在；首页/设置页无后台保活指引。

### 26.2 实现

- `AndroidManifest.xml`：MainActivity `android:excludeFromRecents="false"`；新增 `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`（`ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` 所需）。
- `MainActivity.kt`：`syncTaskRecentsPolicy(remove = shouldRemoveFromRecents())` 读 `AppGraph.repository.settings.value.removeFromRecentsOnLeave`；Android 13+ 调 `setRecentsScreenshotEnabled(false)`，对 `ActivityManager.appTasks` 每个任务 `setExcludeFromRecents(remove)`；`removeTaskFromRecentsIfAllowed()` 在 `shouldRemoveFromRecents()` 为 false 时直接返回，只有用户开启旧行为且不在分屏/`ExternalFlowGuard` 授权流程时才 `finishAndRemoveTask()`。
- `Models.kt`/`AppRepository.kt`/`AppViewModel.kt`：`AppSettings` 新增 `removeFromRecentsOnLeave: Boolean = false`，SharedPreferences key `remove_from_recents_on_leave`，load/sanitize/update 同步；`setRemoveFromRecentsOnLeave(remove)` 更新设置。ViewModel 新增 `openOemBackgroundSettings()`（调用 `OemBackgroundSettings.open`，失败提示手动路径）与 `requestIgnoreBatteryOptimization()`（已白名单时刷新并提示「已在电池优化白名单中」；否则 `Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:${packageName}")).addFlags(NEW_TASK)`，启动失败回退 `openBatteryOptimizationSettings()`；不依赖 Shizuku）。
- 新增 `app/src/main/java/com/adeona/app/core/system/OemBackgroundSettings.kt`：内置小米/红米、华为、荣耀、OPPO/一加/realme、vivo/iQOO、魅族、三星、传音的厂商组件/action 列表与后台保活步骤文案；`guide()`/`vendorLabel()` 按 `Build.MANUFACTURER`+`Build.BRAND` 匹配，未匹配显示通用指引；`open(context)` 依次尝试厂商显式组件、厂商 action、系统电池优化列表、应用详情并加 NEW_TASK，先 `resolveActivity` 再 `startActivity`，失败再盲试一次，返回是否成功。
- `DashboardScreen.kt`/`AppRoot.kt`/`SettingsScreen.kt`：首页 `ConditionsCard` 末尾新增全宽按钮「清理内存后被杀？打开后台保活设置」→ `openOemBackgroundSettings`；设置页 `GuardCard` 重写为标题「常驻状态与后台」/副标题「状态栏可见 · 保留最近任务卡片（可锁定防清理）」、Switch「离开后自动移出最近任务（旧行为）」、厂商指引文本、三个按钮「打开后台保活设置」「忽略电池优化」「打开通知设置」。`app/build.gradle.kts` 升 `versionCode = 16` / `versionName = "1.5.7"`，模型仍内置 v5.4.0。

### 26.3 验证

- 构建/单测：`.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug --console=plain` 成功（44 tasks；debug APK 70,372,778 B）；新增 `app/src/test/java/com/adeona/app/core/system/OemBackgroundSettingsTest.kt` 4 个测试（Xiaomi/Redmi 大小写、Honor/Huawei、OPPO/OnePlus/realme/vivo/iQOO、未知厂商回退）全部通过。提交 `21f4d54 fix(keepalive): keep recents card and add OEM background guidance`（11 files, +416/-33）。
- API 34 AVD（1.5.6/1.5.7 debug，versionCode 16）：首页滚动可见按钮（`scripts/qa/artifacts/model_web_20261226/ui_new_home_scrolled.xml`），点击后系统日志为 `com.android.settings/.Settings$HighPowerApplicationsActivity`；设置页 Guard 卡片与三个按钮、Switch、厂商指引可见（`ui_settings_guard.xml`、`ui_guard_toggle.xml`、`ui_guard_toggled_on.xml`）；点「忽略电池优化」出现系统 `RequestIgnoreBatteryOptimizations` 弹窗（`ui_battery_dialog.xml`），点 ALLOW 后 `dumpsys deviceidle whitelist` 含 `user,com.adeona.app,10164`，首页电池优化行显示「已白名单」。默认（旧行为关闭）按 HOME 后 `dumpsys activity recents` 保留 ADeona 任务；打开旧行为开关后单任务实例按 HOME，recents 不再含 ADeona。连续 `am start` 产生多个 MainActivity 实例的非常规路径下，旧行为可能未清掉全部任务实例（仅测试观察，不影响默认保留策略）。
- 发布：`release-client.yml` run `51884534435`（run_number 15，head `21f4d54`）成功，GitHub Release `client-v1.5.7`（Release id 497964861）资产 `ADeona-v1.5.7.apk` 63,864,893 B、SHA-256 `f580f9559d4e2fc26a6f15933bbded48c19e1e971b3c09f8303bfae18ccde53a`；`aapt2 dump badging` 为 versionCode 16 / 1.5.7，`apksigner verify --print-certs` 证书 SHA-256 `24a492b3…9fa7f` 与固定 release 证书一致。工作流提交 `update/client.json` 为 `3fafaaa chore(release): publish client manifest for v1.5.7 [skip ci]`；Pages `/update/client.json` 返回 versionCode 16 / 1.5.7、同一 sha/size、apkUrl `https://adeona-feedback.pages.dev/update/assets/client-v1.5.7/ADeona-v1.5.7.apk` 与三镜像。
- 发布版 OTA（1.5.6 release → 1.5.7，API 34 AVD，adb root）：全新安装 `ADeona-v1.5.6.apk`（versionCode 15）、预授 POST_NOTIFICATIONS/监听/电池白名单；应用自动检查到客户端 1.5.7 并下载完成，设置页显示「当前 1.5.6 · 最新 1.5.7 · 60.9 MB」「待安装」，离线模型已是 5.4.1；点「安装更新」→ 系统 “Install unknown apps” 页 `Allow from this source` 开（`ota157_install_step1.xml`/`ota157_install_unknown.xml`）→ 返回再点 → PackageInstaller 弹窗 “Do you want to update this app?”（`ota157_installer_dialog.xml`）→ UPDATE → “App installed.”（`ota157_installed.xml`）→ OPEN。升级后 `versionCode=16` / `versionName=1.5.7`、`lastUpdateTime=2026-12-26 02:45:59`；`GuardService isForeground=true foregroundId=1001`、通知 1001（`0|com.adeona.app|1001|null|10165`）、监听已连接；`dumpsys activity recents` 显示 `Recent #0: Task{… A=10165:com.adeona.app}` 保留卡片（`release_157_after_ota_package.txt`/`release_157_after_ota_service.txt`/`ui_release157.xml`）；首页滚动可见「清理内存后被杀？打开后台保活设置」（`ui_release157_home_scrolled.xml`）。
- 归档 APK 与证据：`scripts/qa/artifacts/model_web_20261226/ADeona-v1.5.7.apk`（`curl` 直连 Pages 下载，大小/哈希与 Release 一致）、上述 OTA/UI XML 与 `debug_157_package.txt` / `debug_157_services.txt`；发布工作流元数据来自 GitHub API/release 与 Pages `update/client.json`。

### 26.4 限制

- 这是应用侧存活加固，不能绕过厂商 ROM 的「一键清理」或强行停止：不同厂商对后台进程、自启动、关联启动、电池白名单、最近任务锁定分开管理；ADeona 现在默认保留任务卡片供用户锁定，并提供按厂商的页面/步骤入口，但页面组件名可能随 ROM 版本变化，失败时回退电池优化列表/应用详情。物理机上的小米/华为等具体一键清理效果未实测（本轮仅有 API 34 AOSP 模拟器）。
- 模拟器 AOSP 的 `kill -9`/`am force-stop` 仍会被系统以 start-requested/NMS 重绑拉起，不足以代表国产 ROM 清理器；v1.5.7 未改动 GuardService/看门狗逻辑。
- 保留最近任务会使用户在最近任务里看到 ADeona（这是让系统清理器能识别锁定状态的代价）；希望隐藏卡片可手动打开「离开后自动移出最近任务（旧行为）」，但此时一键清理杀进程/卡片消失风险回到旧行为。
- 发布版 OTA 走真实应用内检查、下载、SHA-256 校验与 PackageInstaller 更新；未在物理 OEM 设备上验证厂商页面跳转和「忽略电池优化」弹窗（AOSP 已实测）。

## 27. ADeona v1.5.8：隐藏多任务卡片开关改为「先上锁，再开启」文案（Lead 自测，2026-12-26 +08）

### 27.1 需求与定位

- 用户反馈（2026-12-26）：「我还是希望隐藏多任务卡片，在设置里提供这个开关，这样我可以上锁厚再隐藏」。v1.5.7 已把默认行为改为保留最近任务卡片，并提供 `remove_from_recents_on_leave` 开关，但设置页仍叫「离开后自动移出最近任务（旧行为）」，既像旧版兼容项，也没有说明“先锁定、再开启隐藏”的操作顺序；本次仅调整开关名称与说明文案，不改变 v1.5.7 已验证的隐藏逻辑。
- 推荐操作顺序：保持默认「保留最近任务卡片」→ 在系统多任务界面锁定 ADeona → 回到设置开启「隐藏多任务卡片（先上锁，再开启）」→ 离开应用即隐藏卡片，防护服务继续运行。之后若要重新锁定卡片，先关闭本开关，锁定后再开启。

### 27.2 实现

- `app/src/main/java/com/adeona/app/ui/screens/SettingsScreen.kt`（GuardCard）：开关标题改为「隐藏多任务卡片（先上锁，再开启）」；副标题默认（关闭）由「状态栏可见 · 保留最近任务卡片（可锁定防清理）」显示，开启后改为「状态栏可见 · 多任务卡片已隐藏」；关闭说明改为「先在多任务界面把 ADeona 锁定，再回来打开本开关；离开应用即隐藏卡片，防护继续运行。」；开启说明改为「已开启：离开应用后卡片会从最近任务隐藏，防护继续运行。下次要重新锁定时，先关闭本开关，锁好后再开启。」
- `app/build.gradle.kts`：`versionCode = 17`、`versionName = "1.5.8"`；其余代码、Manifest、模型资产未变。提交 `fcca552 fix(settings): clarify hide-recents-card switch for post-lock flow`（2 files, +6/-6）。

### 27.3 验证

- 构建/单测：`.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug --console=plain` → `BUILD SUCCESSFUL in 27s`（44 tasks，单测通过）。
- 调试包（API 34 AVD `emulator-5554`，卸载旧 release 后装 debug 1.5.8、预授 POST_NOTIFICATIONS/监听）：设置页滚动到 Guard 卡片，标题与关闭说明显示正常（`scripts/qa/artifacts/model_web_20261226/ui158_guard_switch.xml`）；点开关（bounds `[94,1463][986,1626]`）后状态为 checked=true，副标题变为「状态栏可见 · 多任务卡片已隐藏」，开启说明显示（`ui158_guard_switch_on.xml`）；按 HOME 后 `dumpsys activity recents` 的 Recent 列表只有 launcher/settings，不含 `com.adeona.app` 任务；`dumpsys activity services com.adeona.app` 仍显示 `AdGuardListenerService` 与 `GuardService isForeground=true foregroundId=1001 types=40000000`。其他 UI 证据：`ui158_settings.xml`、`ui158_guard.xml`、`ui158_guard2.xml`。
- 发布：`release-client.yml` run `51888520718`（run_number 16，head `fcca552`）成功，GitHub Release `client-v1.5.8`（Release id 497989346）资产 `ADeona-v1.5.8.apk` 63,864,893 B、SHA-256 `d3d64c24beb250b73217ec9898077ed4f93e13eced7fa4d9b105724403b0a42c`；Pages `/update/client.json` 返回 versionCode 17 / 1.5.8、同一 sha/size、apkUrl `https://adeona-feedback.pages.dev/update/assets/client-v1.5.8/ADeona-v1.5.8.apk` 与三镜像；工作流提交清单 `0a1ccff chore(release): publish client manifest for v1.5.8 [skip ci]`。在线清单存档 `scripts/qa/artifacts/model_web_20261226/client_online_158.json`。
- 发布 APK 核对：从 Pages 下载 `ADeona-v1.5.8.apk` 到 `scripts/qa/artifacts/model_web_20261226/`，大小 63,864,893 B、SHA-256 `d3d64c24…a42c` 与 Release/清单一致；`aapt2 dump badging` 显示 versionCode 17 / versionName 1.5.8，`apksigner verify --print-certs` 证书 SHA-256 `24a492b3…9fa7f` 与固定 release 证书一致。卸载 debug 后安装 release 1.5.8（API 34 AVD），设置页同文案显示正常（`ui_release158_guard2.xml`）；开启开关后按 HOME，`dumpsys activity recents` 无 ADeona 任务，`GuardService isForeground=true foregroundId=1001 types=40000000` 保持（`ui_release158_on.xml`）。

### 27.4 限制

- v1.5.8 只改文案，不改变 v1.5.7 的宿主策略：默认保留卡片才能让用户在厂商多任务界面锁定；开启开关后卡片会被隐藏，如果需要再次锁定，必须按说明先关闭开关再锁定；卡片隐藏不等于进程不会被系统清理，厂商 ROM 的一键清理/强行停止策略仍需自启动、电池/后台「无限制」与锁卡配合。
- 仅验证 AOSP API 34 AVD；厂商 ROM 的多任务锁卡交互、一键清理效果与不同厂商设置路径未逐机型实测。
