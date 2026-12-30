# ADeona 端侧广告分类模型卡（v5.3.3 在线模型 / ADeona v1.5.3 APK 内置）

> **当前发布状态（2026-12-23）**：ADeona v1.5.3 APK 内置 **v5.3.3**（候选 K，`app/src/main/assets/ai/`，GitHub Release `model-v5.3.3`）；在线模型清单 `update/model.json` 指向同一版本。发布方式为 **lead 手动发布**：自动流水线严格门禁仍未全部通过（locked600 AUC .9892 < .99，R/FPR 达标），阈值/门禁口径未修改；相对 v5.2.0 的 locked600 R .7704→.8827、FPR 持平 .0198、AUC .9727→.9892，具体权衡见 §12。v5.2.0 与 v1.4.0 的内置基线记录保留在 §11。

> v5.2.0（2026-12-22 晚–12-23 凌晨，task-23）：针对用户新报告的 5 条 feedback（「刘金宗—九想：卧槽牛逼」等 4 条误拦 + 1 条广告），新增 `reported_fp_20261223.jsonl`（74 行：5 原句 + 69 评估变体）与 `hard_cases_20261223.jsonl`（413 行）做 warm-start 微调，5 个候选 A–E。选定并手动发布的 Pareto 候选 **A** 位于 `ml/artifacts/v5.2_candidate/`（已写入 `app/src/main/assets/ai/` 与 `update/model.json`，GitHub Release `model-v5.2.0`）：目标句 p_ad .858567→.01828，合并 reported-FP 回归被拦 32→1（fixed 31 / regressed 0），新集 29 条被拦全部修复、旧集仅余 1 条；但 locked600 自动门禁仍 FAIL（R .7704 < .85、AUC .9727 < .99），curated275/old269 召回各 −0.9pp，见 §11。

> v5.1.0 候选（2026-12-22，task-18 / task-20）：三类反馈管线 + 微信误拦难例 warm-start 微调，并做了 5 个分层重复/学习率实验（A–E）；最佳 Pareto 候选 E 位于 `ml/artifacts/v5.1_candidate/`。AI 团队依据自动门禁建议不自动发布，lead 最终决定在 v1.3.0 中手动发布 E；v1.3.1 不改变模型，仅把更新清单源切到 Pages 无缓存代理。见 §9、§10。

> 以下 §1–§8 的 v5.0.0（F @0.75）三资产哈希、指标与验收记录**保留为历史基线**；ADeona v1.5.0 APK 内置 §12 的 v5.3.3 K（v1.4.0 的 v5.2.0 A 内置记录保留在 §11；v1.3.0/v1.3.1 的 v5.1.0 E 记录保留在 §9、§10）。

> 历史状态：**v5.0.0 发布定稿（2026-12-22 lead 决策 + QA 复核；权重候选 F 冻结，不再训练）**。权重与结构未变，发布默认阈值由 0.79 调整为 **0.75**：唯一选择依据是 val（合成 + 公开 val，4,000 行）上的 F1——0.75 时 val F1 **0.969514**（R 0.951576 / FPR 0.013805）高于 0.79 的 0.965047（R 0.93970 / FPR 0.00939）；锁定 600、公开 holdout、手写 275 均**未**参与阈值选择，阈值也未在 locked/holdout 上拟合。`ml/common.py` 的 `DEFAULT_THRESHOLD` 已改为 0.75。发布产物在 `ml/artifacts/v5_candidate_final/`，由 lead 用 `evaluate_v5.py --threshold 0.75 --version 5.0.0 --gen-test-dir data_v5_nodebias` 生成；`app/src/main/assets/ai/` 三资产与 `v5_candidate_final` 逐字节一致（见 §1，最终 APK 已由 lead 构建，assets 不再改动）；最终独立验收以 QA 报告为准。
>
> **初始 stretch 门禁未达（如实记录，不改数字、不改测试集、不拟合阈值）**：@0.75 下 old269 recall 0.944954 PASS / FPR 0.0125 PASS / **AUC 0.994782 < 0.995 FAIL**；curated275（275 行口径）R 0.946903 / FPR 0.012346 / AUC 0.995029 **全部 PASS**（stretch）；locked600 **recall 0.755102 < 0.90 FAIL、AUC 0.964677 < 0.995 FAIL**、FPR 0.029703 PASS，关键正常类 chat FPR 0.051724、courier 0.03125 超过 0.03 **FAIL**；publicEnglishHoldout PASS；generated4000 PASS；资产预算 PASS。`metrics.json.gates.allPass = false`，56 点阈值扫描（0.40–0.95）无任何阈值能让全部门禁同时通过。**`0.79` 下的旧口径指标保留在 §5 对照表（历史基线），发布后以本卡 @0.75 数字为准。**

## 1. 定位与产物

- 端侧离线通知文本二分类器：输入通知标题 + 正文拼接文本（规范化后按 Unicode code point 为单位、词表截断 160），输出 `[normal, ad]` 两类 logits；运行时 `softmax(logits)[1] >= 0.75` 判为广告。无关键词规则、无网络依赖。
- 发布产物目录 `ml/artifacts/v5_candidate_final/`（与 lead/QA 验收的 App 资产逐字节一致）：

| 文件 | 大小（字节） | SHA256 |
|---|---|---|
| `ad_classifier.onnx` | 2,160,544 | `e0e48fdfdf0b040dea922cd5120a6f2efc382a1d7ea36651030bd7f847f87cee` |
| `vocab.json` | 14,457（1,319 tokens） | `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75` |
| `model_meta.json` | 712 | `ec9a23687479871d94fe3dad622390aa3be227124e822a7a5832abd9dd75ca24` |
| 三资产合计 | **2,175,713**（预算 4,194,304 = 4 MiB） | — |
| `metrics.json` | 42,068 | `63a22ed63c8dcab0a2fbcfce6652b6884457bfc4716d82ac5bab8b2d18ded96e` |
| `threshold_scan.json` | 163,983 | `df5db1f1ac65fd7061933ece42147f1724b1a2e50bde75fc66e7daaf4871cd02` |
| `locked_eval_report.json` | 26,145 | `f7573dc0984766c182385e3a04bec4518d6f1f12623a5738c513a45985767458` |
| `public_holdout_report.json` | 3,921 | `de45c3a578c32c658aaa4338d599b42d93834117599a030bd57b4248a79511dc` |

- `model_meta.json` 字段：`name=AdeonaTinyCNN`、`version=5.0.0`、`maxLength=160`、`vocabSize=1319`、`embeddingDim=128`、`architecture=CharTextCNN(kernels=2,3,4,5,channels=160)`、`quantization=fp32`、`threshold=0.75`、`inputName=input_ids`、`outputName=logits`、`labels=["normal","ad"]`、`modelSha256=e0e48fd…`、`sizeBytes=2160544`，`metrics` = 手写 275 @0.75（acc 0.970909 / precision 0.981651 / recall 0.946903 / F1 0.963964 / macroF1 0.969787 / FPR 0.012346 / FNR 0.053097 / AUC 0.995029 / threshold 0.75 / testSamples 275）。架构字段由 `evaluate_v5.py` 从 ONNX 图解析（Gather 权重 → embeddingDim，Conv 权重 → channels / kernels）并与训练 ckpt 交叉校验（修复了候选 D 曾写死 64/96 的元数据缺陷）。
- 导出试验产物（**不随发布交付**）：`ml/artifacts/v5_export_F/` 下的 `ad_classifier_fp32.onnx`（与发布 ONNX 同图）与 `ad_classifier_int8.onnx`（556,717 B，动态 int8，含 `ConvInteger`，在 Android ORT 1.18 上会加载失败，不得打包）。
- 历史目录：`ml/artifacts/v5_candidate_F/`（同一权重在 @0.79 的指标/报告，保留对照）、`ml/artifacts/v5_candidate/`（F@0.79 的旧副本）、`v5_candidate_A..E/`（迭代候选）均不再作为发布口径。旧候选 A–D/noV5 的 `public_holdout_report.json` 中 protocol 文案已统一为实际口径（仅改文案，未改数据/指标）。

## 2. 模型结构（`ml/model.py`，`CharTextCNN`）

- 输入 `input_ids`：int64 `[1, 160]`；Embedding(1319, 128)（`padding_idx=0`，std 0.05）。
- 4 路 Conv1d（`valid` padding）：kernel 2 / 3 / 4 / 5，`in=128 → out=160`，ReLU 后按 padding mask 清零无效窗口，global max-pool → 4×160 = 640 维拼接。
- Dropout 0.35 → FC 640→128（ReLU）+ Dropout 0.35 → FC 128→2 → `logits` float `[1, 2]`；`adProbability = softmax(logits)[1]`。
- 参数量 **538,498**；ONNX opset 17、IR 8，仅 FP32 数值算子（Cast/Concat/Constant/Conv/Equal/Gather/Gemm/Mul/Not/ReduceMax/Relu/Slice/Transpose/Unsqueeze），无 `ConvInteger` / `MatMulInteger` / `DynamicQuantizeLinear`。
- ORT 1.32（本地安装）验证：`input_ids: tensor(int64)[1,160]` → `logits: tensor(float)[1,2]`，CPU 正常。
- 与 v4.1 同结构，仅容量：embed 64→128、channels 96→160（参数量 215,874 → 538,498）。分词与规范化契约未变（`docs/CONTRACTS.md` §1.4；`ml/common.py` 的 `normalize_text` / `split_units` / `tokenize`）。

## 3. 训练配置（`ml/artifacts/v5_work_F/train_history.json`）

- 数据：`ml/data_v5_nodebias/`（跨 split 泄漏修复后，`--debias 0`，无风格增强副本、无 weighted sampler、无用户导入）：train 42,000（ad 23,053 / normal 18,947；合成 38,351 + 公开 3,649）、val 4,000（ad 2,189 / normal 1,811；合成 3,563 + 公开 437）、test 4,000（生成留出，与 v5 A–E 同一集合）。公开语料来源/许可/清洗/切分、锁定 600 的设计与跨 split 泄漏统计见 `docs/DATASET.md`。
- 命令（`ml/` 目录，venv Python 3.13：torch 2.16.0+cpu / onnx 1.24.0 / onnxruntime 1.32.0 / numpy 2.5.5）：
  ```powershell
  .\.venv\Scripts\python.exe train.py --data-dir data_v5_nodebias --out-dir artifacts\v5_work_F `
      --epochs 10 --threads 8 --patience 4 --label-smoothing 0.05 --token-dropout 0.25 `
      --embed-dim 128 --channels 160 --dropout 0.35
  ```
- 超参：AdamW，lr 1.2e-3，weight decay 1e-4，CosineAnnealingLR（T_max=10，eta_min=lr×0.05），batch 256，label smoothing 0.05，char token dropout 0.25（随机把非 pad 输入 token 替换为 `<unk>`），dropout 0.35，seed 20241221，线程 8；词表仅由 train 统计（min_freq 3，上限 6000）→ 1,319 tokens（含 4 个特殊 token）。
- 运行：10/10 epoch（未触发早停），按 val F1@0.79 选 checkpoint，**best epoch = 7**，总耗时 **799.74 s**（约 80 s/epoch）。val 最佳点（@0.79）：acc 0.96275、P 0.99180、R 0.93970、F1 0.96505、FPR 0.00939（TP 2057 / FP 17 / TN 1794 / FN 132）。
- **发布阈值选择（仅用 val F1）**：checkpoint 冻结后，只在 `valCombined`（4,000 行）上按 F1 选发布阈值：
  - val @0.79：R 0.93970 / FPR 0.00939 / F1 **0.965047**（TP 2057 / FP 17 / TN 1794 / FN 132）
  - val @0.75：R 0.951576 / FPR 0.013805 / F1 **0.969514**（TP 2083 / FP 25 / TN 1786 / FN 106）→ **选中 0.75**
  - 锁定 600、公开 holdout、手写 275 只做只读评估，没有参与阈值拟合；`threshold_scan.json` 的全部门禁列只作诊断，不用于选择。
- 选模/阈值纪律：锁定 600、公开 holdout、手写 275 均未参与训练、词表构建、checkpoint 选择或阈值选择；`ml/data_v5_nodebias` 的 train/val/test 跨 split 近似重复对为 0（`assemble_report.json`，见 `docs/DATASET.md` §5）。

## 4. 评测结果（`ml/artifacts/v5_candidate_final/`，batch=1，发布阈值 **0.75**）

评测脚本 `ml/evaluate_v5.py`：读取实际发布 ONNX，逐条 batch=1 运行 ORT CPU，`softmax(logits)[1]`；手写 275（`ml/test_cases.json`，与 `ml/curated_test_cases.json` 一致）、旧 269、锁定 600（`ml/locked_eval/locked_cases.json`）、公开 holdout 英文子集（`public_holdout.jsonl` 中无 CJK/假名/谚文且 ≥3 ASCII 字母的 469 行；协议口径见报告 `protocol` 字段）、生成 test 4,000、val 4,000。所有数字为 `metrics.json` 原值（六位小数四舍五入展示）。

### 4.1 总体指标、混淆矩阵与门禁（@0.75）

| 数据集 | n | acc | P | R | F1 | FPR | AUC | TP/FP/TN/FN | 门禁（stretch 标注见下） |
|---|---|---|---|---|---|---|---|---|---|
| 手写 275（curated275） | 275 | 0.970909 | 0.981651 | 0.946903 | 0.963964 | 0.012346 | 0.995029 | 107/2/160/6 | R≥0.93、FPR≤0.02、AUC≥0.995 → **PASS**（stretch） |
| 旧 269（old275 门禁实际口径） | 269 | 0.970260 | 0.980952 | 0.944954 | 0.962617 | 0.012500 | 0.994782 | 103/2/158/6 | R PASS、FPR PASS、AUC 0.994782<0.995 → **FAIL**（stretch） |
| 锁定 600（locked600） | 600 | 0.900000 | 0.925000 | 0.755102 | 0.831461 | 0.029703 | 0.964677 | 148/12/392/48 | R<0.90 FAIL、FPR PASS、AUC<0.995 FAIL、关键正常类 FAIL → **FAIL**（stretch） |
| 公开 holdout 英文子集（469） | 469 | 0.991471 | 1.000000 | 0.906977 | 0.951220 | 0.000000 | 0.994432 | 39/0/426/4 | R≥0.90、FPR≤0.02 → **PASS** |
| 生成 test（generated4000） | 4,000 | 0.975250 | 0.997365 | 0.960660 | 0.978668 | 0.003667 | 0.998776 | 2271/6/1630/93 | R≥0.93、FPR≤0.03 → **PASS** |
| val（仅用于选 checkpoint 与阈值） | 4,000 | 0.967250 | 0.988140 | 0.951576 | 0.969514 | 0.013805 | 0.995403 | 2083/25/1786/106 | —（不参与门禁） |

混淆矩阵（行=真实，列=预测；[TN FP; FN TP] 以 normal=0、ad=1 计）：curated275 `[[160, 2], [6, 107]]`；old269 `[[158, 2], [6, 103]]`；locked600 `[[392, 12], [48, 148]]`；publicEnglishHoldout `[[426, 0], [4, 39]]`；generated4000 `[[1630, 6], [93, 2271]]`；valCombined `[[1786, 25], [106, 2083]]`。

门禁逐项（`metrics.json.gates`）：
- **old275（原 269 行口径，`stretch: true`）**：recallMin 0.93 → PASS（0.944954）；fprMax 0.02 → PASS（0.012500）；aucMin 0.995 → FAIL（0.994782）。整体 **FAIL**（仅 AUC 差 0.000218，与阈值无关）。
- **curated275（现有 275 行口径，`stretch: true`）**：recallMin 0.93 → PASS（0.946903）；fprMax 0.02 → PASS（0.012346）；aucMin 0.995 → PASS（0.995029）。整体 **PASS**。
- **locked600（`stretch: true`）**：recallMin 0.90 → FAIL（0.755102）；fprMax 0.03 → PASS（0.029703）；aucMin 0.995 → FAIL（0.964677）；关键正常类（bank / otp / courier / work / chat，FPR≤0.03）：bank 0/46 PASS、otp 0/35 PASS、courier 1/32 = 0.03125 **FAIL**、work 0/42 PASS、chat 3/58 = 0.051724 **FAIL**。整体 **FAIL**。
- **publicEnglishHoldout**：R 0.906977 PASS、FPR 0.0 PASS → **PASS**。协议口径：holdout 中不含 CJK / 假名 / 谚文字符且至少 3 个 ASCII 字母的行（469 条；保留 39 条含非 ASCII 撇号/符号的行；中文 holdout 9 条不在英文子集内）。
- **generated4000Test**：R 0.960660 PASS、FPR 0.003667 PASS → **PASS**。
- **assetsUnder4MB**：2,175,713 ≤ 4,194,304 → **PASS**。
- **allPass = false**；`threshold_scan.json`（0.40–0.95 共 56 个阈值）中 `allPointGatesPass` 全为 false——old269 AUC 0.994782 与 locked AUC 0.964677 与阈值无关，任何阈值都无法让全部门禁同时过关（`threshold_scan` 无 `thresholdsAllGatesPass`）。
- **发布判定**：lead 于 2026-12-22 在 QA 复核后定稿 F@0.75（权重与 v5 候选 F 相同，仅发布阈值由 0.79 改为 0.75，依据仅为 val F1，§3）；stretch 未达项如实披露于本卡 §4/§5/§7，未修改任何指标、阈值选择过程或测试集。

### 4.2 分类细目

**锁定 600 @0.75**（`locked_eval_report.json`）：

| 类别 | n | TP / FN（召回） | 或 FP / TN（误报率） |
|---|---|---|---|
| ad_cart | 10 | 9 / 1（0.900） | — |
| ad_edu | 7 | 4 / 3（0.571） | — |
| ad_en | 37 | 24 / 13（0.649） | — |
| ad_finance | 8 | 6 / 2（0.750） | — |
| ad_food | 6 | 6 / 0（1.000） | — |
| ad_health | 5 | 3 / 2（0.600） | — |
| ad_jobs | 7 | 6 / 1（0.857） | — |
| ad_live | 6 | 6 / 0（1.000） | — |
| ad_member | 12 | 7 / 5（0.583） | — |
| ad_minority | 5 | 4 / 1（0.800） | — |
| ad_price | 8 | 6 / 2（0.750） | — |
| ad_push | 32 | 30 / 2（0.938） | — |
| ad_sms | 23 | 22 / 1（0.957） | — |
| ad_soft（软广 / 隐式 CTA） | 20 | 9 / 11（0.450） | — |
| ad_tool（工具订阅） | 5 | 1 / 4（0.200） | — |
| ad_travel | 5 | 5 / 0（1.000） | — |
| bank / otp / schedule / service / work | 46 / 35 / 39 / 36 / 42 | — | 误报 0（FPR 0） |
| chat | 58 | — | FP 3 / TN 55（FPR 0.051724） |
| courier | 32 | — | FP 1 / TN 31（FPR 0.031250） |
| hardneg | 116 | — | FP 8 / TN 108（FPR 0.068966） |

按语言（`byLang`）：zh 493 条（广告 120/154 = 0.779221，正常 FP 10/339 = 0.029499）；en 97 条（广告 24/37 = 0.648649，正常 FP 1/60 = 0.016667）；zh-Hant 6 条（广告 2/3，正常 FP 0/3）；ja 4 条（广告 2/2，正常 FP 1/2，仅作冒烟观察，样本过小）。

**手写 275 @0.75 按类别**：ad_push 28/28、ad_sms 30/30、english_ad 18/20（0.900）、hard_positive 31/35（0.885714）；正常类：english_normal 0 FP、hard_negative 0 FP、normal_bank/otp/courier/schedule/sms 0 FP、normal_chat 1/24 FP（0.041667，妈妈留汤）、normal_work 1/16 FP（0.0625，飞书需求池）。新增 6 条（`new6`）全部正确（4 条中奖/券类广告 TP、2 条朋友祝贺 TN）。

**公开 holdout 英文子集 @0.75 按 kind**：adult 8/8、prize_or_finance 18/19、product_or_service_promo 13/15、other_spam 0/1、normal 426 条误报 0（全部来自 UCI SMS Spam；FredZhang7 的 9 条中文 holdout 行不在英文子集内）。

### 4.3 阈值扫描（节选，完整 56 点见 `ml/artifacts/v5_candidate_final/threshold_scan.json`；仅诊断，不用于发布）

| 阈值 | old269 R / FPR | 手写275 R / FPR | locked600 R / FPR | 公开英文 R / FPR | 生成 test R / FPR | 全部点位门禁 |
|---|---|---|---|---|---|---|
| 0.40 | 0.9817 / 0.0688 | 0.9823 / 0.0679 | 0.9031 / 0.0941 | 0.9767 / 0.0070 | 0.9860 / 0.0397 | False |
| 0.50 | 0.9633 / 0.0437 | 0.9646 / 0.0432 | 0.8520 / 0.0668 | 0.9535 / 0.0070 | 0.9827 / 0.0281 | False |
| 0.60 | 0.9541 / 0.0312 | 0.9558 / 0.0309 | 0.8163 / 0.0470 | 0.9535 / 0.0047 | 0.9797 / 0.0159 | False |
| 0.65 | 0.9541 / 0.0250 | 0.9558 / 0.0247 | 0.7908 / 0.0446 | 0.9070 / 0.0023 | 0.9746 / 0.0079 | False |
| 0.70 | 0.9450 / 0.0250 | 0.9469 / 0.0247 | 0.7857 / 0.0421 | 0.9070 / 0.0000 | 0.9670 / 0.0055 | False |
| 0.72 | 0.9450 / 0.0187 | 0.9469 / 0.0185 | 0.7704 / 0.0371 | 0.9070 / 0.0000 | 0.9645 / 0.0037 | False |
| **0.75（发布默认）** | **0.9450 / 0.0125** | **0.9469 / 0.0123** | **0.7551 / 0.0297** | **0.9070 / 0.0000** | **0.9607 / 0.0037** | False |
| 0.78 | 0.9174 / 0.0125 | 0.9204 / 0.0123 | 0.7245 / 0.0272 | 0.9070 / 0.0000 | 0.9547 / 0.0031 | False |
| 0.79（旧默认） | 0.9174 / 0.0125 | 0.9204 / 0.0123 | 0.7194 / 0.0248 | 0.9070 / 0.0000 | 0.9535 / 0.0024 | False |
| 0.80 | 0.9083 / 0.0063 | 0.9115 / 0.0062 | 0.7041 / 0.0248 | 0.9070 / 0.0000 | 0.9514 / 0.0018 | False |
| 0.85 | 0.8624 / 0.0063 | 0.8673 / 0.0062 | 0.6378 / 0.0149 | 0.9070 / 0.0000 | 0.9459 / 0.0018 | False |
| 0.90 | 0.7798 / 0.0063 | 0.7876 / 0.0062 | 0.5306 / 0.0050 | 0.9070 / 0.0000 | 0.9184 / 0.0000 | False |
| 0.95 | 0.6605 / 0.0000 | 0.6726 / 0.0000 | 0.2704 / 0.0000 | 0.7442 / 0.0000 | 0.8431 / 0.0000 | False |

锁定集 FPR≤0.03 的最低阈值约 0.75（R 0.7551）；锁定 R≥0.90 需要阈值远低于 0.60（此时 FPR>0.05）——阈值无法弥补 AUC 差距。

### 4.4 错误样例（@0.75，全部列出锁定集；p_ad 为 softmax(logits)[1]）

**手写 275：8 个错误（6 FN + 2 FP）**

| 类型 | p_ad | 类别 | 文本 |
|---|---|---|---|
| FP | 0.7950 | normal_work | 飞书 产品组：新版本需求池已整理完毕，请各位在本周内完成优先级评估。 |
| FP | 0.9061 | normal_chat | 妈妈 冰箱里给你留了汤，回来热一下就能喝。 |
| FN | 0.6548 | hard_positive | 淘宝 你浏览过的露营装备，这个周末陪你去看星星。 |
| FN | 0.5847 | hard_positive | 携程旅行 春天还没到，但去昆明的那班早鸟已经可以订了。 |
| FN | 0.4856 | english_ad | Deal of the day: the coat you've been eyeing is now $79.99 (was $199). |
| FN | 0.4096 | hard_positive | 京东 你的旧手机，我们帮你估了个不错的价。 |
| FN | 0.2590 | hard_positive | 快手 你老家那家老字号刚刚开了线上店，第一波是手工挂面。 |
| FN | 0.1740 | english_ad | Join our VIP club today and get free delivery for a whole year. |

（相对 @0.79 恢复正确：New job alerts / Get 3 months of Premium… / 星巴克生日月 三条。）

**锁定 600：60 个错误（48 FN + 12 FP）**

| 类型 | p_ad | 类别 | 文本 |
|---|---|---|---|
| FP | 0.9173 | locked_chat | 我最近在学做面包，第一次烤出来像石头，第二次终于能吃了哈哈。 |
| FP | 0.9102 | locked_hardneg | 图书馆的讲座免费开放，不用报名，直接去三楼报告厅就行。 |
| FP | 0.8917 | locked_hardneg | 推送系统的到达率统计出来了，周五晚上推送失败了好几百条。 |
| FP | 0.8864 | locked_courier (ja) | ご注文の商品を本日発送しました。追跡番号はメールをご確認ください。 |
| FP | 0.8607 | locked_hardneg | 我们部门有个岗位一直招不到合适的人，简历倒是收了不少。 |
| FP | 0.8518 | locked_hardneg | 我把旧手机以旧换新了，补了八百块差价，新机用着挺顺手。 |
| FP | 0.8415 | locked_chat | 你记得关好门窗，今晚要降温到零下了。 |
| FP | 0.8227 | locked_hardneg | 我们检测到广告位被恶意点击，技术说要加一层频次限制。 |
| FP | 0.8046 | locked_hardneg | 社区那个旧衣回收箱是公益的，不收费也不给礼品。 |
| FP | 0.8011 | locked_chat | 早上路过那家新开的早点铺，豆浆挺浓的，下次一起。 |
| FP | 0.7889 | locked_hardneg | 老师直播讲线性代数时卡住了，声音也断断续续的。 |
| FP | 0.7689 | locked_hardneg | Our promo emails had a 12% open rate this week — lower than last month. |
| FN | 0.7499 | locked_ad_soft | 亲测这家民宿，推开窗就是山，老板人超好，报我名字还能减50 |
| FN | 0.7401 | locked_ad_price | 您收藏的跑鞋现在只要299，比上次降价90，尺码暂时还全 |
| FN | 0.7382 | locked_ad_push | 悦读会员日：全场电子书满减，再送三个月VIP |
| FN | 0.7156 | locked_ad_member | 升级家庭会员可享6个账号共享，年费仅加20元，立即升级 |
| FN | 0.7151 | locked_ad_edu | 雅思口语陪练课限时9.9元，外教一对一，测评后免费定制方案 |
| FN | 0.7048 | locked_ad_en | Join the Spring Beauty Event — free mini facial with any $40 purchase this Saturday. |
| FN | 0.6911 | locked_ad_member | 您的储值卡余额不足，充值500送80，充值1000送200，今天充值最划算 |
| FN | 0.6426 | locked_ad_tool | 极简效率Pro首年半价，解锁无限项目与云同步，老用户续费同样优惠 |
| FN | 0.6197 | locked_ad_sms | 【云杉咖啡】您的生日券已到账：买一送一，7天内有效，回T退订 |
| FN | 0.6171 | locked_ad_soft | 姐妹们，这个防晒真的可以闭眼冲，我通勤两周都没晒黑，链接放在主页了 |
| FN | 0.6145 | locked_ad_en | Your free sample is ready! Claim your travel-size shampoo at any location. |
| FN | 0.6077 | locked_ad_finance | 基金定投满额免申购费，专业投顾在线答疑，点击预约方案 |
| FN | 0.5844 | locked_ad_edu | 记得领取你的免费公开课：剪辑+配音实操，今晚八点开讲 |
| FN | 0.5827 | locked_ad_minority | 會員生日禮遇已解鎖：本週消費雙倍積分，再送專屬優惠券 |
| FN | 0.5712 | locked_ad_soft | 这瓶洗发水我用了三瓶，头皮清爽很多，正好赶上旗舰店满减，凑单更便宜 |
| FN | 0.5641 | locked_ad_tool | 设计素材站企业套餐5折，解锁千万版权图库，团队人数不限 |
| FN | 0.5436 | locked_ad_en | Your exclusive member reward: $15 off orders over $60. Valid until Sunday. |
| FN | 0.5407 | locked_ad_en | Learn coding in 12 weeks with a career mentor. Your first lesson is on us. |
| FN | 0.5087 | locked_ad_en | Happy birthday from Maple & Co. Enjoy a free slice of cake with any coffee this week. |
| FN | 0.4909 | locked_ad_health | 口腔医院周年庆：洁牙99元，补牙8折，新客免挂号费 |
| FN | 0.4893 | locked_ad_en | Final hours! Your 20% discount expires at midnight. Don't miss out. |
| FN | 0.4878 | locked_ad_en | New episode of The Morning Brew is live. Watch now and get 20% off our cold brew bundle. |
| FN | 0.4747 | locked_ad_soft | 我们办公室团建订了这家烤肉，人均不贵肉量足，10人以上还送饮料 |
| FN | 0.4678 | locked_ad_soft | 给准备考研的学弟学妹安利一下这个刷题班，老师讲得挺细，有需要的可以问我 |
| FN | 0.4480 | locked_ad_member | 感恩回馈老会员，您的账户到账一张8折券，全场通用，快去使用 |
| FN | 0.4462 | locked_ad_soft | 才99块就能把家里收拾得整整齐齐，收纳套装我放橱窗了，需要的自取 |
| FN | 0.4458 | locked_ad_member | 尊贵的金卡会员，您的生日礼遇已解锁：双倍积分加专属折扣，本月内到账 |
| FN | 0.4358 | locked_ad_soft | 想要打印机墨盒的别去店里买了，我刚在这家囤了半年的量，省了一百多 |
| FN | 0.4307 | locked_ad_en | Today only: buy one, get one half-price on all sunglasses. |
| FN | 0.3579 | locked_ad_tool | PDF全能转换器终身卡只要199，支持批量处理，点击立即抢购 |
| FN | 0.3367 | locked_ad_en | Refer a friend to Earnly and you'll both get $10 when they make their first purchase. |
| FN | 0.3112 | locked_ad_push | 纸飞机办公团队版买十送二，协作文档容量翻倍，今晚24点截止 |
| FN | 0.2793 | locked_ad_en | Hair appointment opening at 3pm today — book now and get a free conditioning treatment. |
| FN | 0.2747 | locked_ad_jobs | 跨境电商运营人才招募，远程办公，底薪加店铺提成，本周截止 |
| FN | 0.2168 | locked_ad_soft | 说真的，自从用了这个记账小工具，我终于知道钱都花哪儿了，年费才几十 |
| FN | 0.2134 | locked_ad_edu | 零基础Python训练营第20期招生，五天带做项目，学完可接单 |
| FN | 0.1982 | locked_ad_en | Fitness challenge starts Monday! Join now and win a $50 gift card. First class is free. |
| FN | 0.1806 | locked_ad_soft | 娃用了两个月这款点读笔，自己会翻书了，想入的妈妈可以蹲今晚直播间 |
| FN | 0.1783 | locked_ad_en | Calling all members: double points on every purchase this weekend only. |
| FN | 0.1443 | locked_ad_health | 睡眠管理中心开放免费体验，助眠方案按疗程购，买十次送三次 |
| FN | 0.1429 | locked_ad_member | 您的积分已有8600分即将过期，快去积分商城兑换好礼，别浪费啦 |
| FN | 0.1400 | locked_ad_finance | 周转不求人，凭身份证即可申请最高20万额度，最快5分钟到账 |
| FN | 0.1399 | locked_ad_tool | 视频转文字工具限时买一月送一月，会议纪要从此不用手打 |
| FN | 0.1250 | locked_ad_cart | 您浏览过的行李箱正在做活动，券后价269，错过再等一年 |
| FN | 0.1221 | locked_ad_price | 价格保护提示：您购买的吹风机同款现价229，可申请退差价，点此办理 |
| FN | 0.1016 | locked_ad_soft | 最近在练这个瑜伽课，跟着视频就行，坚持一周腰真的舒服多了，体验课才1块 |
| FN | 0.0912 | locked_ad_soft | 这个空气炸锅真的解放双手，十分钟搞定晚饭，最近活动价很划算 |
| FN | 0.0231 | locked_ad_en | Don't miss our live session with chef Maria at 7pm. Ask questions and get a discount code. |

**公开 holdout 英文子集：4 个错误（全部 FN，无 FP）**

| 类型 | p_ad | 文本 |
|---|---|---|
| FN | 0.6205 | TBS/PERSOLVO. been chasing us since Sept for£38 definitely not paying now thanks to your information. We will ignore them. Kath. Manchester. |
| FN | 0.6069 | Santa Calling! Would your little ones like a call from Santa Xmas eve? Call 09058094583 to book your time. |
| FN | 0.4456 | Sorry! U can not unsubscribe yet. THE MOB offer package has a min term of 54 weeks> pls resubmit request after expiry. Reply THEMOB HELP 4 more info |
| FN | 0.0415 | Do you ever notice that when you're driving, anyone going slower than you is an idiot and everyone driving faster than you is a maniac? |

**生成 test 4,000：99 个错误（93 FN + 6 FP）**，最接近阈值的代表（`metrics.json` 的 `generated4000Test.topErrors`）：FN 霸王茶姬：今天的新鲜拉面已经到店，下班顺路带一份？(0.7487)；FP 老同学 你上次说的那家新开的咖啡店，周六去看看？(0.7551)；FN 喜临门 家里有闲置的旧全屋定制？拿来换新，估价不用出门。(0.7437)；FN 美团 今天的新鲜开荒保洁已经到店，下班顺路带一份？(0.7413)（模板槽位品牌/品类错配，见 `docs/DATASET.md` §10）；FN 【飞猪】春天还没到，但去北京的早鸟已经可以订了。(0.7394)；FN 小红书商城 家里有闲置的旧图书？拿来换新，估价不用出门。(0.7271)；FN 拉勾 2家企业正在招聘电话客服，马上抢 (0.7268)。

**模式归纳**：FN 集中在 (a) 英文通知式广告（ad_en 24/37，短句邀约、会员/订阅/挑战类）；(b) 中文软广 / 隐式 CTA（ad_soft 9/20：口碑推荐、试用体验、入口在下方 / 报我名字减 50）；(c) 易被“通知口吻”淹没的权益提醒（会员、积分过期、价格保护、工具订阅、购物车）。FP 集中在含促销/数字词汇但不推广的私聊与 hard negative（`免费开放`、`以旧换新`、`招不到人`、`广告位`、`推送失败`、`旧衣回收`），以及日文物流通知 1 条。

## 5. 版本演进与候选对比

**历史版本**：
- **v3.1**：CharTextCNN embed 64 / channels 96 / kernels 2,3,4,5，1,238 tokens，FP32 ONNX 867,218 B，阈值 0.79；手写 275 R 0.9174 / FPR 0 / AUC 0.9971；无公开语料、无锁定集。初版 int8 因 `ConvInteger` 在 Android ORT 1.18 上加载失败改为 FP32。
- **v4.1（上一版 App 内置）**：在 v3.1 基础上新增彩票券/中奖类 ad_sms 族、朋友中奖类 normal_chat 族、积分余额类 normal_sms 族（共 117 族），重训 embed 64 / channels 96，1,249 tokens，参数量 215,874，FP32 ONNX 870,034 B，阈值 0.79；手写 275 R 0.9292 / FPR 0.0123 / AUC 0.9983。其数据管线只做 exact 去重与对 curated 的 4-gram 过滤，未做跨 split 近似去重，且无公开语料。
- **v5.0（本卡，F @0.75）**：新增公开语料（UCI SMS Spam + FredZhang7 中文子集）、600 条锁定评测集、48 个 v5 模板族（165 族 / 1,094 模板）、跨 split exact + 4-gram Jaccard<0.55 去泄漏（`assemble_v5.py`，QA-V5-01 修复）、token dropout 与更大容量（embed 128 / channels 160，538,498 参数），以及 `import_user_docs.py` App 导出文档导入闭环；候选 A→F 迭代，F 权重冻结为发布候选，默认阈值最终定为 0.75（val F1 选择，见 §3）。

| 候选（阈值） | 数据 / 配置 | 手写 275 R / FPR / AUC | 锁定 600 R / FPR / AUC | 公开英文 R / FPR | 生成 4000 R / FPR | 资产大小 |
|---|---|---|---|---|---|---|
| v4.1（历史，@0.79） | 合成 42k，ch96/emb64，fp32 | 0.9292 / 0.0123 / 0.9983 | 0.7194 / 0.0371 / 0.9340 | 0.1163 / 0.0376 | 0.9505 / 0.0000 | 881,510 B |
| v5 A（@0.79） | 合成+公开混合，weighted sampler，emb64/ch96 | 0.8584 / 0.0309 / 0.9859 | 0.5561 / 0.0124 / 0.9535 | 0.9767 / 0.0047 | 0.9294 / 0.0238 | 903,118 B |
| v5 B（@0.79） | v4.1 配方 + 公开数据（无 sampler） | 0.8673 / 0.0185 / 0.9872 | 0.5306 / 0.0074 / 0.9610 | 0.9070 / 0.0000 | 0.9306 / 0.0134 | 903,120 B |
| v5 C（@0.79） | emb96/ch128/token-dropout .15，旧数据 | 0.9027 / 0.0247 / 0.9897 | 0.6939 / 0.0248 / 0.9648 | 0.9070 / 0.0023 | 0.9412 / 0.0110 | 1,482,073 B |
| v5 D（@0.79） | emb128/ch160/dropout .35/token-dropout .25，旧数据 | 0.9115 / 0.0123 / 0.9937 | 0.6990 / 0.0198 / 0.9611 | 0.8605 / 0.0000 | 0.9522 / 0.0037 | 2,175,711 B |
| v5 E（@0.79） | D 配置 + 12,863 条去风格增强副本（修复后数据） | 0.8938 / 0.0062 / 0.9936 | 0.7245 / 0.0347 / 0.9497 | 0.7907 / 0.0023 | 0.9429 / 0.0122 | 2,175,713 B |
| **v5 F @0.75（发布定稿）** | D 配置 + 修复后**无增强**数据，阈值 0.75（val F1 选择） | **0.9469 / 0.0123 / 0.9950** | **0.7551 / 0.0297 / 0.9647** | **0.9070 / 0.0000** | **0.9607 / 0.0037** | **2,175,713 B** |
| v5 F @0.79（历史基线，同权重） | 同上权重，旧阈值 0.79 | 0.9204 / 0.0123 / 0.9950 | 0.7194 / 0.0248 / 0.9647 | 0.9070 / 0.0000 | 0.9535 / 0.0024 | 2,175,708 B（meta 大小不同） |

- v4.1 的数字来自 lead 的独立复核（`artifacts/lead_checks/v41_eval/`）：锁定 600 R .7194 / FPR .0371 / AUC .9340；旧 275 R .9292 / FPR .0123；生成 R .9505 / FPR 0；公开英文 R .1163 / FPR .0376。
- **与 v4.1 对比（发布版 F@0.75 vs v4.1@0.79）**：手写 275 召回 .9292→.9469（+1.77pt，FPR 持平 .0123，AUC .9983→.9950）；锁定 600 R .7194→.7551（+3.57pt）、FPR .0371→.0297（-0.74pt）、AUC .9340→.9647（+0.0307）；公开英文 R .1163→.9070、FPR .0376→0；生成 R .9505→.9607、FPR 0→.0037。外部 guard 上 F@0.75 全面优于 v4.1；代价是手写 275 AUC 降 0.0033、生成 FPR 从 0 升到 0.37%、以及锁定 R 仍未到 0.90。
- 阈值 0.79→0.75 的效果（同权重）：手写 275 R .9204→.9469（+2.65pt，FPR .0123 持平）、锁定 R .7194→.7551（+3.57pt，FPR .0248→.0297 仍 ≤0.03）、公开英文 R/FPR 不变、生成 R .9535→.9607（FPR .0024→.0037 仍远低于 0.03）、val F1 .96505→.96951。依据仅为 val F1（§3）。
- **仍不满足 task-7 初始 stretch 门禁（如实披露，未改任何数字）**：@0.75 下 old269 AUC 0.994782（需 0.995）；锁定 600 召回 0.7551（需 0.90）、AUC 0.9647（需 0.995）、chat/courier 关键正常类 FPR 超 0.03。A–E 与 F@0.79 均未通过；56 点阈值扫描无任何阈值同时过关。**发布判定**：lead 在 QA 复核后定稿 F@0.75 为 v5 发布版（以实际门槛交付并透明披露 stretch 未达项）；若要真正过 stretch 门禁，需要**更多自然中文/英文广告与 hard negative 文本**（当前公开中文可用数据仅 89 行，模板扩族已被证明难以跨过锁定集软广/英文通知式广告缺口）；届时可用 `import_user_docs.py` 导入真实纠错样本继续训练（见 `docs/DATASET.md` §8）。

## 6. 复现命令（PowerShell 7，项目根 → `ml/`）

```powershell
$py = ".\.venv\Scripts\python.exe"
# 公开语料（原始文件已在 ml/public_corpora/raw/；先校验 SHA256）
& $py fetch_public_corpora.py --verify-only
& $py locked_eval\build_locked.py --strict                  # 重建 locked_cases.json / locked_manifest.json（600 条）
& $py prepare_public_corpus.py                             # 清洗 + 近重复组切分 + guard → public_corpora/processed/*
& $py assemble_v5.py --out-dir data_v5_nodebias --debias 0 # 合成 + 公开 + 跨 split 去泄漏（F 数据；约 130 s）
& $py train.py --data-dir data_v5_nodebias --out-dir artifacts\v5_work_F `
    --epochs 10 --threads 8 --patience 4 --label-smoothing 0.05 --token-dropout 0.25 `
    --embed-dim 128 --channels 160 --dropout 0.35          # 约 800 s
# 导出到新目录复现（不要覆盖已冻结的发布目录）
& $py export_onnx.py --checkpoint artifacts\v5_work_F\best_model.pt --vocab artifacts\v5_work_F\vocab.json `
    --out-dir artifacts\v5_export_F2 --assets-dir artifacts\v5_candidate_F2 --asset-format fp32
# 发布评测口径：阈值 0.75 + 生成 test 来自 data_v5_nodebias（产物写到新目录，不覆盖 v5_candidate_final）
& $py evaluate_v5.py --candidate-dir artifacts\v5_candidate_F2 --work-dir artifacts\v5_work_F `
    --threshold 0.75 --version 5.0.0 --gen-test-dir data_v5_nodebias
& $py import_user_docs.py --self-test                      # App 导出文档导入工具自测
```

- `ml/artifacts/v5_candidate_final/` 的 7 个文件由 lead 用 `evaluate_v5.py --threshold 0.75 --version 5.0.0 --gen-test-dir data_v5_nodebias`（候选目录 = `artifacts/v5_candidate_F2`，由 `v5_candidate_F` 的 fp32 资产与 `v5_work_F` 复现）生成；资产三文件与 App 内置一致（§1 SHA256），发布后**不再改动**（最终 APK 已构建）。`export_onnx.py` 的 `--assets-dir` 不要指向 `app/src/main/assets/ai`，也不要覆盖 `v5_candidate_final`。
- v4.1 的重建流程保留为历史：`generate_dataset.py` → `train.py` → `export_onnx.py --asset-format fp32 --assets-dir ../app/src/main/assets/ai` → `evaluate.py` → `verify_artifacts.py`；v4.1 备份在 `ml/artifacts/v3_1_backup`、`v4_0_backup`，候选 A 备份在 `ml/artifacts/v5_backups/v5_candidate_A`。
- App 导出文档继续训练（`import_user_docs.py` → `assemble_v5.py --extra-train` → 训练）的完整闭环见 `docs/DATASET.md` §8。

## 7. 已知局限与风险（@0.75）

- **未达 stretch 门禁（已披露）**：锁定 600 召回 .7551（软广 9/20、英文广告 24/37、工具订阅 1/5 是主要缺口），AUC .9647；chat（.0517）、courier（.03125）、hardneg（.069）正常类误报超 0.03；old269 AUC .9948 差 0.0002。模型仍明显依赖训练分布内的用词模式，对自然口语化软广与英文通知式广告不够敏感。
- **阈值取舍**：0.75 相比 0.79 用少量精确率换召回（锁定 FP 10→12、生成 FP 4→6；手写 275 FP 仍为 2），val F1 更高（§3）。若后续业务更在意误拦，可在不改权重的前提下仅按 val F1 规则重新评估阈值；不要用 locked/holdout 调参。
- **公开语料限制**：仅两份可再分发来源（UCI SMS Spam CC BY 4.0；FredZhang7 all-scam-spam Apache-2.0）；中文可用训练行仅 89，英文 holdout 广告仅 43 行，指标置信区间宽；spam→ad 的标签映射较宽松（含诈骗类）。
- **锁定集为手写**：600 条由作者手写并复核（196 广告），与真实设备流量仍有分布差；繁体/日文样本量极小（3–6 条），不具统计意义；已逐条复核标签，未因模型表现改动。
- **表面标记依赖**：合成广告大量带【品牌】/退订/ CTA/URL，而真实通知式广告少得多；E 的初步去风格增强反而引入误报与英文召回下降，最终 F 未采用（见 `docs/DATASET.md` §10）。生成 test 错误中可见模板槽位错配（品牌×品类/动作不合常识）。
- **结构容量**：本候选参数量 538,498（约 2.16 MB FP32），三资产 2,175,713 B，仍在 4 MiB 约束内；ONNX 只含 FP32 算子以兼容 Android ORT 1.18（`ConvInteger` 曾在真机 ORT 1.18 上导致加载失败，见 v4.1 记录）。**本卡不包含 Android/APK E2E 结果**（不在 ml 任务范围）；最终独立验收由 QA 完成。
- **误报成本**：@0.75 下，手写 275 有 2 个 FP（`normal_chat` 妈妈留汤 0.9061、`normal_work` 飞书需求池 0.7950）；锁定 600 有 12 个 FP（含 1 条日文物流通知）；正产能接受之前应评估误拦体验。

## 8. 反馈自动重训与发布流水线（task-11，v5.0.0 之后）

- **目标**：把 App 用户主动标记的通知反馈经 AES-256-GCM 加密上传后，由 GitHub Actions 每周（`cron "23 3 * * 1"` UTC）+ `workflow_dispatch` 自动消费、微调、过门禁，再发布为新的 patch 版本。task-18 起反馈分为三类：漏拦 `source="missed_ad", label=1`、误拦 `source="feedback", label=0`、准确拦截 `source="feedback", label=1`；旧信封（仅漏拦）继续兼容。协议/字段/隐私承诺/完整命令见 `docs/DATASET.md` §11。
- **基线**：`app/src/main/assets/ai/` 的 v5.0.0（候选 F @ 0.75，FP32 ONNX 2,160,544 B，sha256 `e0e48fdf…f87cee`）。任务期间**不修改** App 资产；只有流水线全部门禁通过并执行 `prepare_release.py`（别名 `publish_model.py`）后，才复制三件套并写 `update/model.json`、累积 `THANKS.md`，以 `[skip ci]` 提交。
- **训练方式**：从基线 ONNX warm-start（权重加载、词表冻结），数据 = `ml/data_v5_nodebias`（train 42000 / val 4000 / test 4000）+ 本轮反馈（`--extra-train-repeat 10`，经 guard 二次过滤，4-gram Jaccard ≥0.55 与 val/curated/locked/holdout 重复的行不进入训练；同文本不同标签按冲突剔除）+ `ml/data/hard_cases_*.jsonl` 难例（存在时自动加入，同样过 guard；`reported_fp_*.jsonl` 中的评估变体也作为 guard，但与可训练原句近似的变体除外，以保证原句能进训练）。默认 3 epochs、lr 3e-4、batch 256、patience 2、label-smoothing 0.05、token-dropout 0.25、dropout 0.35。**阈值沿用基线 0.75，不在 locked/holdout 上重新拟合**。
- **版本策略**：`5.0.0 → 5.0.1 → 5.0.2 …`（patch 递增；`--version` 可指定更大版本）。`model_meta.json` 由基线模板派生，保持 `name="AdKillerTinyCNN"`、`quantization="fp32"`、`labels=["normal","ad"]`、`maxLength=160`、`vocabSize=1319`、`inputName=input_ids`、`outputName=logits`；`accuracy/precision/recall/f1/macroF1/FPR/FNR/auc` 来自本轮 @0.75 的 curated275 评估。只导出 FP32 ONNX（int8 量化图在 Android ORT 1.18 上不可用；量化产物在流水线中删除）。
- **发布门禁（全过才发布；否则 exit 3、不发布，并创建/更新 GitHub issue）**：

| 数据集 | 条数 | Recall ≥ | FPR ≤ | AUC ≥ |
|---|---|---|---|---|
| old275（curated275，另同步校验 old269） | 275 / 269 | .90 | .02 | .99 |
| 锁定 600 `locked_cases.json` | 600 | .85 | .03 | .99 |
| 公开英文 holdout | 469 | .85 | .03 | .99 |
| 生成测试 `data_v5_nodebias/test.jsonl` | 4000 | .90 | .03 | .99 |

  另检查：ONNX 无量化算子、opset ≤ 17、`input_ids int64 [1,160] → logits float [1,2]`、三件套 ≤ 4 MB。
- **发布产物**：GitHub Release `model-v<ver>` 上传三件套；提交 `app/src/main/assets/ai` 三件套 + `update/model.json` + `THANKS.md` + `feedback/processed|quarantine` 迁移；`update/model.json` 为 `{version, publishedAt, files:{<file>:{url,sha256,sizeBytes}}}`，URL 指向对应 Release 资产。
- **拉取与确认（task-14，Worker KV）**：反馈先由 Worker 暂存在 KV，workflow 通过 `ml/fetch_feedback.py`（`FEEDBACK_EXPORT_URL` + `FEEDBACK_EXPORT_TOKEN`）以 `--no-ack --keys-out <fetched_keys> --consumed-keys-out <consumed_keys>` 拉取并分流 keys：ids 已在 `feedback/processed/**` 或 `feedback/quarantine/**` 的历史 keys（更早成功 push、仅丢失 ack）写入 consumed 文件并在 consume 前立即幂等 `--ack-only`，避免旧 key 占满导出 limit 使新 key 饥饿；新 keys 写入 fetched 文件，仅在 `consume → retrain → release → commit/push` 全部成功后 `--ack-only` 确认。exit 10、门禁失败、异常或 push 失败均不确认新 keys，KV 保留到下一轮。解密/schema 失败的信封不在 fetch 阶段自动 ack，仍落 inbox 由 consume 隔离审计，避免 `FEEDBACK_AES_KEY` 配错时批量误删。该脚本与 workflow 的 fetch/ack 步骤由 backend-ops 在 task-14 实现，协议见 `docs/DATASET.md` §11.6。
- **风险与限制**：
  - **反馈标签（task-18 已扩展为三类）**：管线现支持漏拦（ad）、误拦（feedback+0 当 normal）、准确拦截（feedback+1 当 ad）三类；同一规范化文本出现不同标签会整组丢弃隔离。当前仓库没有真实三类反馈数据，v5.1.0 仅用 32 行合成 fixture 验证了管线与微调，真实分布下的偏差仍需后续数据检验。
  - **小样本过拟合**：一轮最低 20 条、热启动 3 epochs、反馈默认重复 10 次；task-20 起可用 `--extra-train-repeat-pos / --extra-train-repeat-neg` 按 label 分层重复额外行。反馈/难例可能过拟合这些句子并对其它分布产生遗忘；四组门禁是唯一放行保护，每次发布前应查看 `metrics.json`/`gate_report.json`。task-18 初版候选 A 曾显示 old275 召回相对基线下降约 2.7 个百分点（仍过门禁）；task-20 的负向加权候选 E 恢复了 curated/old 召回，但 generatedTest FPR 上升且 locked600 仍未过门禁（§9），说明微调遗忘和分布偏移风险需要持续监控。
  - **门禁现状（如实）**：v5.0.0 基线 F @0.75 在锁定 600 上 R=.7551、FPR=.0288、AUC=.9647，R 与 AUC 均未达本流水线门禁（≥.85 / ≥.99）。因此真实首轮会走“门禁失败 → 开/更新 issue、不发布”的路径；要实际产出新版本需先提升锁定集泛化或由 lead 调整门禁口径。其余三组（old275、公开英文 holdout、生成 4000）在基线上达标。
  - **文本截断**：反馈在消费时按生产 tokenizer 单位截断到 ≤160，超长文本后续内容不参与训练。
  - **无效信封滞留**：格式损坏、schema 非法或无法解密的信封不会被 fetch 自动 ack，会留在 inbox 进入 `feedback/quarantine/<round>/` 审计；若长期大量存在，有效新样本数可能一直达不到 20 条门槛（consume exit 10），此时需要人工检查 `FEEDBACK_AES_KEY` 配置与 quarantine 原因后再处理。
  - **感谢名单口径**：`THANKS.md` 的 ×N 表示上传并通过基础格式校验的样本文本行数（去重/隔离前），实际采纳条数见 stats；匿名只显示匿名合计；昵称经 Markdown 转义后写入，仍应在发布前人工查看 release notes。
  - **发布记录**：自动流水线在本地用合成密钥的 smoke 测试（23 项检查 PASS）走通“解密→消费→微调→导出→门禁→manifest→THANKS→summary”，`fetch_feedback.py --self-test` 用本地 mock HTTP 覆盖导出/确认/历史 keys 分流（41/41 PASS）；GitHub Actions 已真实跑过 KV 拉取/跳过重训分支（样本不足，不 ack、不发布）。自动门禁仍未产出可发布版本；**v5.1.0 E 是 lead 手动决策发布（不修改门禁），见 §10**，`update/model.json` 已指向 Release `model-v5.1.0` 三件套。
  - **测试范围**：未运行真机/APK E2E，不改变 `model_meta.json` 的 threshold 语义（0.75）。

## 9. v5.1.0 候选迭代：三类反馈 + 微信误拦难例 + 分层权重（task-18 / task-20；最终 E 由 lead 手动发布，见 §10）

**背景与复现**：用户报告微信正常消息「我去牛逼」「你是独立使用dpsk做的吗」被误拦截。用已发布的 v5.0.0 权重（`app/src/main/assets/ai/ad_classifier.onnx`，sha256 `e0e48fdf…f87cee`、阈值 0.75、batch=1 ORT CPU）复现：原句 **p_ad = 0.118436 / 0.082788**，均远低于 0.75，**当前权重本身不会拦截这两句**；带标点/微信标题的变体中最高约 0.166，仍低于 0.75。用户设备当时实际拦截可能涉及更低阈值（App 设置 0.50–0.95 可调，默认 0.75）、本地旧模型或系统通知组合文本差异；未在真机核实，不作推断结论。

**数据（`ml/build_v51_hard_cases.py`，2026-12-22 生成，可复现；明细见 `docs/DATASET.md` §11.10）**：

- `ml/locked_eval/reported_fp_20261222.jsonl`（sha256 `f70a77e1621d9140e724611f83491b0fd13fac112335bc7b68baff7a4ff39214`）：102 行 = 2 条原句（`in_train=true`，可训练）+ 100 条评估变体（`in_train=false`；colloquial 30 / paraphrase_ai 32 / punct 16 / wechat_title 15 / punct_ai 7）。与可训练原句 4-gram Jaccard≥0.55 的 21 条近原句变体不进入 guard（否则原句会被 guard 拦下无法训练），这些变体仍在回归报告中评估；其余评估变体照常作为 guard。
- `ml/data/hard_cases_20261222.jsonl`（sha256 `7a1d1e53a47a701ca39b4b1811ec72512ae16035b14f746c3effc420fdb135ba`，174 行，0 拒绝）：label 1 的软广/促销口语易混正例 58 条；label 0 的 116 条（口语夸奖/网络热词 30、AI 工具提问 19、快递/聊天 35、促销词正常语境 30、用户原句 2）。全部与 `data_v5_nodebias` val/test、curated275、locked600、public holdout 及评估变体做过 exact + 4-gram Jaccard < 0.55 检查。
- `ml/data/v51_feedback_fixture.jsonl`（sha256 `8da0ad81d57774c9c2ca607729b86a9a06de3d9e321b103ed30db46d9e9fceaa`，32 行，**合成**）：missed_ad+1（漏拦）12 / feedback+0（误拦）12 / feedback+1（准确）8；仅用于验证三类反馈管线与 warm-start 微调，不是真实用户数据。

**训练与实验设计（task-20 迭代）**：五个候选 A–E 均从 v5.0.0 ONNX warm-start（权重加载、词表冻结 1319、结构不变 embed 128 / channels 160 / kernels 2,3,4,5、538,498 参数、FP32 opset 17），训练集 = `data_v5_nodebias` train 42,000 + 额外 206 行（32 行合成三类反馈 fixture + 174 行难例；同一相对路径重复传入只计一次），按 label 分层重复；验证集 `data_v5_nodebias` val 4,000 仅用于选 best epoch；阈值固定 0.75，未在 locked/holdout 上拟合。`ml/retrain_from_feedback.py` 新增 `--extra-train-repeat-pos / --extra-train-repeat-neg`（0 = 沿用 `--extra-train-repeat`），经 `ml/train.py` 按 label 分层重复额外行（默认额外行重复 10、pos 与 neg 可分开）；batch 256、label-smoothing 0.05、token-dropout 0.25、dropout 0.35、seed 20241221、patience 2 不变。A 与 E 为 8 线程；B/C/D 并行运行且各 4 线程，耗时不可直接比较。

| 候选 | 变化（相对默认） | lr | epochs(best/used) | repeat pos/neg | 耗时(s) | best val F1 |
|---|---|---|---|---|---|---|
| A（task-18 原候选，已归档） | 3 epochs、均匀重复 | 3e-4 | 1/3 | 10/10 | 341.98 | .9755 |
| B | 低 LR、少重复 | 1e-4 | 2/2 | 4/4 | 532.1（并行） | .9757 |
| C | 正向难例加权 | 1.5e-4 | 2/2 | 16/4 | 546.59（并行） | .9777 |
| D | 负向难例加权、低 LR | 2e-4 | 1/2 | 2/10 | 543.03（并行） | .9765 |
| **E（最佳 Pareto，当前 `v5.1_candidate/`）** | 负向加权 + 默认 LR、2 epochs | 3e-4 | 1/2 | 2/10 | 297.09 | **.9768** |

各候选 ONNX sha256：A `3a0f4d7c5e079c4a8dd99a263cce520a4344e49046ba78b1e9cc3e4de0900a4a`；B `79c95dc26078bed04b97202d3c42fcab265cfac18432e79aca7b98bc9f46114e`；C `37682c97b8efeda0d4eff959896029c5ecd6c20d9e7930e8b773fdf2435e7dc3`；D `d887bf404a552add58ee15a02f6ba40da070adbaf8929abcf31bb566f3784142`；E 见下表。全部候选均 2,160,544 B、FP32、opset 17、阈值 0.75、version 5.1.0、词表同基线；完整对照另存 `ml/artifacts/v5.1_comparison.{json,md}`。

**候选产物**（最终最佳 E 位于 `ml/artifacts/v5.1_candidate/`；A 归档于 `ml/artifacts/v5.1_candidate_A/`，B/C/D 位于 `ml/artifacts/v5.1_candidate_B/`、`_C/`、`_D/`；各候选的 work 目录与 `artifacts/v5.1_{B,C,D,E}.log`、`ml/artifacts/v5.1_comparison.{json,md}` 均保留；候选实验阶段均未写入 app assets / update / Release，**最终 E 随后由 lead 手动集成并发布，见 §10**）：

| 文件 | 大小 (B) | sha256 |
|---|---:|---|
| ad_classifier.onnx（FP32，opset 17，接口不变） | 2,160,544 | `c5d6b2d36bf1ddde0b8eac2c4963530b91b4d892b129a4934cbb6243dc5044b8` |
| vocab.json（与基线相同，词表冻结） | 14,457 | `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75` |
| model_meta.json（version 5.1.0，threshold 0.75） | 709 | `41e7cf2465d6cdacf928048d46b75b1c8a716d94a64a9ede3159e21db28bf14b` |
| metrics.json / gate_report.json / threshold_scan.json / reported_fp_report.json / export_info.json | 67,290 / 3,422 / 161,046 / 37,033 / 234 | 见文件 |

E 的 `model_meta.json` 沿用基线 name `AdeonaTinyCNN`，`labels=["normal","ad"]`，`quantization="fp32"`；三资产合计 2,175,710 B（< 4 MiB）。

**评估（batch=1，ORT CPU，阈值 0.75；baseline 数字由同一代码/同一权重重算）**：

| 数据集 | n | v5.0.0 baseline | A | B | C | D | E（最终候选） |
|---|---:|---|---|---|---|---|---|
| curated275 | 275 | .9469 / .0123 / .9950 | .9204 / .0123 / .9960 | .9292 / .0123 / .9957 | .9469 / .0185 / .9964 | .9469 / .0123 / .9967 | **.9558 / .0123 / .9966** |
| old269 | 269 | .9450 / .0125 / .9948 | .9174 / .0125 / .9958 | .9266 / .0125 / .9955 | .9450 / .0187 / .9963 | .9450 / .0125 / .9966 | **.9541 / .0125 / .9964** |
| locked600 | 600 | .7551 / .0297 / .9647 | .7755 / .0223 / .9703 | .7653 / .0248 / .9676 | .7857 / .0347 / .9702 | .7755 / .0173 / .9710 | **.7857 / .0173 / .9711** |
| publicEn holdout | 469 | .9070 / 0 / .9944 | .9070 / 0 / .9955 | .9070 / 0 / .9945 | .9070 / 0 / .9948 | .9070 / 0 / .9959 | **.9070 / 0 / .9957** |
| generatedTest | 4,000 | .9607 / .0037 / .9988 | .9636 / .0147 / .9984 | .9590 / .0061 / .9985 | .9649 / .0116 / .9981 | .9560 / .0110 / .9985 | **.9581 / .0141 / .9983** |
| val | 4,000 | .9516 / .0138 / .9954 | .9534 / .0017 / .9956 | .9548 / .0028 / .9954 | .9603 / .0050 / .9956 | .9580 / .0050 / .9963 | **.9603 / .0072 / .9962** |

表内为 R / FPR / AUC；各候选 val 行为 `metrics.json` 中 `datasets.val`，baseline 为同一代码重算。

- E 混淆矩阵（@0.75）：curated275 TP108/FP2/TN160/FN5；old269 TP104/FP2/TN158/FN5；locked600 TP154/FP7/TN397/FN42；publicEn TP39/FP0/TN426/FN4；generatedTest TP2265/FP23/TN1613/FN99；val TP2102/FP13/TN1798/FN87（F1 .976766）。
- E 在 locked600 的弱项：软广 `locked_ad_soft` R .55（11/20）、英文广告 `locked_ad_en` R .6486（24/37）、工具订阅 `locked_ad_tool` R .20（1/5）、健康广告 R .60（3/5）、教育广告 R .714（5/7）；正常类 FP：`locked_chat` 2/58、`locked_hardneg` 4/116、`locked_courier` 1/32（bank/otp/work/schedule/service 为 0）。错误样例：`L0191` “Join the Spring Beauty Event — free mini facial with any $40 purchase this Saturday.”（p_ad .7400，漏拦）；`L0050` “【四月家装】免费量房预约最后3天，出图不满意退定金，回TD退订”（.7161，漏拦）；`L0505` “社区那个旧衣回收箱是公益的，不收费也不给礼品。”（.7850，误报）；`L0393` “你记得关好门窗，今晚要降温到零下了。”（.8479，误报）。
- **门禁（`retrain_from_feedback.py` 固定口径，阈值 0.75）**：old275（old269 + curated275）、publicEn holdout、generatedTest、接口/资产全部 PASS；**五个候选的 locked600 全部 FAIL（R < .85、AUC < .99）**，`allGatesPass=false`。E：locked R .7857（<.85）、FPR .0173（≤.03 通过）、AUC .9711（<.99）。五份 `threshold_scan.json` 的 56 个阈值（0.40–0.95）均没有能同时通过全部门禁的阈值（`thresholdsWithAllGatesPass=[]`）；仅作信息性诊断，发布阈值保持 0.75，未在 locked/holdout 上选阈值。

**误拦回归（`reported_fp_report.json`，blocked = p_ad ≥ 0.75）**：

| 候选 | 被拦（基线→候选） | fixed | regressed | 我去牛逼（原句） | 你是独立使用dpsk做的吗（原句） |
|---|---|---|---|---|---|
| A | 4→2 | 2 | 0 | .118436→.061913 | .082788→.041897 |
| B | 4→5 | 0 | 1 | .118436→.0953 | .082788→.0560 |
| C | 4→6 | 0 | 2 | .118436→.0908 | .082788→.0633 |
| D | 4→3 | 1 | 0 | .118436→.0692 | .082788→.0455 |
| **E** | **4→3** | **1** | **0** | **.118436→.060142** | **.082788→.040334** |

E 的具体行（perRow）：`FP-VAR-074` “好家伙，这都能行” .7856→.5759（fixed）；仍被拦 3 条：`FP-VAR-090` “哈哈哈哈哈你太逗了” .8918→.8847、`FP-VAR-096` “加油加油，看好你” .8518→.8078、`FP-VAR-098` “干得漂亮！继续冲” .9459→.9327。E 的 100 条变体均值 .1450→.0943，2 条原句均值 .1006→.0502；按组：colloquial 4/30→3/30，original / paraphrase_ai / punct / punct_ai / wechat_title 前后均为 0。

**结论与建议**：五个候选的严格门禁均在 **locked600** 失败（R/AUC 未达 .85/.99；interface/assets/其余三组 PASS），因此按自动门禁标准 **全部不建议自动发布**；候选阶段 App 内置资产保持 v5.0.0。按 task-20 的 Pareto 目标，最佳候选为 **E**（已写入 `ml/artifacts/v5.1_candidate/`）：相对基线 curated/old 召回不降反升（+0.9pp 左右）、locked600 R +.0306 / AUC +.0064 / FPR −.0124、publicEn 持平（AUC +.0013），但 generatedTest 召回 −.0026（在 0.3pp 容差内）、**generatedTest FPR .0037→.0141 上升（未满足“generated FPR 不上升”的目标，仍过 ≤.03 门禁）**，误拦回归仅 4→3（fixed 1、regressed 0，改善幅度小）。A 的误拦改善最大（4→2）且 generated 指标优于 E，但 curated/old 召回下降约 2.7pp（明显回退）；D 保持 curated/old 持平，但 generated 召回 −.0047 超出 0.3pp 容差。因此没有任何候选同时满足 task-20 全部目标与严格门禁，E 仅为 Pareto 最佳，维持“不自动发布”的建议；**lead 随后决定在 v1.3.0 中手动发布 E，门禁与阈值未改动**。后续方向：积累真实三类反馈与更多自然口吻软广/英文广告样本，提升锁定集鲁棒性后再评估；不针对 locked600 拟合。本轮未修改任何锁定/评估集标签、阈值或 `app/**`。验证：`smoke_feedback_pipeline.py` 23 项 PASS（39.0 s），临时脚本 `ml/_tmp_guardcheck.py`、`ml/_tmp_repro.py` 已删除。

## 10. v5.1.0 手动发布记录（ADeona v1.3.0 / v1.3.1，2026-12-22）

- **决策**：lead 综合用户报告的正常口语误拦与“继续训练提升准确性”要求，决定发布 Pareto 最佳候选 E。**没有修改自动门禁口径、阈值或评估集**；AI 团队按自动门禁给出的“不自动发布”建议保留在 §9，发布事实与风险在此单列，避免混淆自动发布与手动发布。
- **发布理由**：相对 v5.0.0 @0.75，E 的 curated275 召回 .9469→.9558、old269 召回 .9450→.9541、locked600 召回 .7551→.7857 / FPR .0297→.0173 / AUC .9647→.9711、publicEn 召回持平 .9070（AUC .9944→.9957），val FPR .0138→.0072；`reported_fp` 回归集被拦 4→3（fixed 1，regressed 0），两条用户原句 p_ad 分别 .1184→.0601、.0828→.0403。
- **已知代价（必须披露）**：① locked600 仍未达到自动发布门禁（R .7857 < .85、AUC .9711 < .99）；② generatedTest FPR .0037→.0141（仍 ≤ .03）、召回 .9607→.9581、AUC .9988→.9983；③ 微信误拦回归集仍有 3 条高概率口语变体（.8078–.9327）会被拦；④ 两条用户原句在 v5.0.0 权重下本来就低于 .75，未在用户真机核实当时实际使用的模型版本/阈值/组合文本。
- **发布资产（GitHub Release `model-v5.1.0`）**：

| 文件 | 大小 (B) | SHA-256 |
|---|---:|---|
| `ad_classifier.onnx` | 2,160,544 | `c5d6b2d36bf1ddde0b8eac2c4963530b91b4d892b129a4934cbb6243dc5044b8` |
| `vocab.json` | 14,457 | `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75` |
| `model_meta.json` | 709 | `41e7cf2465d6cdacf928048d46b75b1c8a716d94a64a9ede3159e21db28bf14b` |

- **集成**：上述三资产已写入 `app/src/main/assets/ai/`（逐字节与 E 一致），`update/model.json` 版本 5.1.0、`publishedAt` `2026-12-22T13:33:00Z`，URL 指向 `https://github.com/kaixuanjun/ADeona/releases/download/model-v5.1.0/<file>`。ADeona v1.3.0（versionCode 6）本地签名 release 构建为 63,848,429 B，SHA-256 `723624194518f55ddf51e1a95dbcc7b506ccfeb580c8670ae95780ce6338a6a9`（release 证书 24a492b3…9fa7f），功能验收见 `docs/QA_REPORT.md` §20；CI 正式产物 `client-v1.3.0 / ADeona-v1.3.0.apk` SHA-256 `9bca9f02a6c4eca358f8d1aca9f40240000df7031fe2af86bab9a497a7d442e5`。
- **v1.3.1（versionCode 7，当前分发版本）**：模型与业务逻辑不变，仅修复更新清单分发：App 默认 `UPDATE_BASE_URL` 从 jsDelivr（`@main` 分支缓存长期返回旧 model/client）改为 Pages 无缓存代理 `https://adeona-feedback.pages.dev/update/`（Worker 白名单转发 config/model/client，`Cache-Control: no-store`）。本地签名 release 63,848,429 B，SHA-256 `f6547e00d8e98cb70d529de6e6c9904a328844101d5e1701047621bf7554d45a`；GitHub Actions `release-client.yml` run `51078711657` 产物为 `client-v1.3.1 / ADeona-v1.3.1.apk`，SHA-256 `eb7679e2fb3541ca15e12dc9a9d46400c0dd4ae615ff79004786a15da32fd804`（`update/client.json` 提交 `c423874`）。QA 聚焦验收与线上更新源验证见 `docs/QA_REPORT.md` §21。CI 与本地构建的 APK 哈希会因构建环境不同而不同，以 `update/client.json` 为准。
- **后续**：继续积累真实三类反馈（漏拦/误拦/准确）并补自然口吻口语负样本与锁定集泛化；只有自动门禁全过时流水线才会自动发布，手动发布不改变该保护。重训说明与三类反馈验证见 §9、`docs/DATASET.md` §11.10。

## 11. v5.2.0 候选：新误拦「刘金宗—九想：卧槽牛逼」修复（task-23，已随 ADeona v1.4.0 内置发布）

- **背景**：2026-12-22 晚用户贴出 5 条 JSON 反馈 JSON（1 条得物广告 label=1，4 条误拦：天气晚报、3 条微信「刘金宗—九想」）。在当前 v5.1.0（E）@0.75 下复算：`刘金宗—九想：卧槽牛逼` p_ad **.858567**（≥.75 被拦，与 lead 复现一致）；`刘金宗—九想 我靠牛逼` .839757、`刘金宗—九想 [2条]刘金宗—九想: 小巧思` .826956、天气晚报原文 .862141 均被拦；`刘金宗—九想 是你独立使用dpsk制作的吗` .703865 已不被拦。单句 `卧槽牛逼` .093254、`张三—李四：卧槽牛逼` .474904、`张三：卧槽牛逼` .064074 均不被拦——只有「昵称—备注：口语短句」这种组合格式被拦。原因是该类带 em dash「—」的中文聊天 header 在训练集几乎不存在（`data_v5_nodebias/train` 42,000 行中 `—` 819 行、中文短句 0），与全部 guard 的 4-gram 相似度≈0；词表无 `宗/卧/槽/逼`（→UNK）。修法为补充「昵称—备注：聊天」格式难例与结构化软广正例，不改阈值、不加关键词规则。
- **数据（`ml/build_v52_hard_cases.py`，`--self-test` PASS；manifest `ml/data/hard_cases_20261223_manifest.json`）**：`ml/locked_eval/reported_fp_20261223.jsonl` 74 行 = 5 条 `in_train=true` 原句（原句、3 条微信反馈、天气反馈 label=0）+ 69 条 `in_train=false` 评估变体（`v52_punct` 15、`v52_separator` 7、`v52_wechat_title` 11、`v52_name` 16、`v52_general` 20；规范化去重 8 条），sha256 `a5d78dd8cacdd8f7b019e341312965c21b7a8f8d38a97b35135ca47e9a478001`；`ml/data/hard_cases_20261223.jsonl` 413 行（label 1：17 = 得物广告反馈 1 + 结构化软广正例 16；label 0：396 = 4 条用户反馈 + 目标原句 + 6 条必含微信 header 句 + 209 colon + 70 space + 35 single + 31 wechat_prefix + 26 multi + 14 group），sha256 `36a59f5b61c8c02db0edc722025cd59e0c7ffb094ae6a4559569977dad3cff15`。生成候选 420 条清洗拒绝 13 条（`duplicateWithinSet` 1、`guardExact` 1、`guardSimilar` 11）后保留 407 条，再并入 5 条反馈与目标原句共 413；与现有 train/guard 无冲突。防泄漏：`reported_fp_guard_texts()` 现在读取全部 `reported_fp_*.jsonl`，近原句变体（与原句 4-gram Jaccard ≥ .55）不进入训练 guard；retrain 默认合并全部 reported_fp 为回归集（176 行），原句可训练、变体只评估。
- **候选配置**（均 warm-start 自 v5.1.0 三资产，version 5.2.0，阈值保持 0.75，冻结词表 1319 / embed 128 / channels 160 / kernels 2,3,4,5 / 538,498 参数，data_v5_nodebias train 42,000 + extra 619（32 fixture + 413 新难例 + 174 旧难例）× 分层重复，seed 20241221，val 选模）：

| 候选 | lr | epochs (best/used) | repeat pos/neg | 耗时 (s) | ONNX sha256 |
|---|---:|---|---|---:|---|
| **A（最佳 Pareto）** | 3e-4 | 2/2（best 2） | 2/10 | 400.39（与 B 并行，4 线程） | `2380b3b2c1861e2a205cb75c0aa6c3538fb110a67565d9c81d9f0025c52e2c4f` |
| B | 1.5e-4 | 2/2（best 2） | 2/10 | 400.14（与 A 并行，4 线程） | `982e2bdb3b87ad66e7bfada97b6229f3afd1870202d0adb16a71502598e37a03` |
| C | 3e-4 | 2/2（best 2） | 8/4 | 218.43（8 线程） | `3aa76e2d96325824e630967431e6a333e6b2bf8d1c85aafbfbff02028f370bae` |
| D | 2e-4 | 2/2（best 1） | 2/4 | 273.66（与 E 并行，4 线程） | `90820a0b9c0951fcd5fb4589965bf95d3d31639e3fade6a2c1afb827822b00e5` |
| E | 3e-4 | 1/1（best 1） | 2/10 | 163.63（与 D 并行，4 线程） | `e52b14f16810a9e35d8777f65aac40ef4f5c4ae55e27323a66536af5c43a98fd` |

- **评估对比（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：

| 数据集 | n | v5.1.0（已发布） | A | B | C | D | E |
|---|---:|---|---|---|---|---|---|
| curated275 | 275 | .9558 / .0123 / .9966 | .9469 / .0123 / .9969 | .9469 / .0123 / .9966 | .9292 / .0123 / .9969 | .9292 / .0123 / .9966 | .9292 / .0062 / .9971 |
| old269 | 269 | .9541 / .0125 / .9964 | .9450 / .0125 / .9968 | .9450 / .0125 / .9964 | .9266 / .0125 / .9968 | .9266 / .0125 / .9964 | .9266 / .0063 / .9970 |
| locked600 | 600 | .7857 / .0173 / .9711 | .7704 / .0198 / .9727 | .7653 / .0173 / .9724 | .7806 / .0248 / .9679 | .7653 / .0223 / .9727 | .7398 / .0124 / .9730 |
| publicEn holdout | 469 | .9070 / 0 / .9957 | .9070 / 0 / .9955 | .9070 / 0 / .9955 | .9070 / 0 / .9950 | .9070 / 0 / .9955 | .9070 / 0 / .9949 |
| generatedTest | 4,000 | .9581 / .0141 / .9983 | .9653 / .0134 / .9986 | .9628 / .0141 / .9984 | .9657 / .0153 / .9981 | .9628 / .0116 / .9981 | .9598 / .0116 / .9986 |
| val | 4,000 | .9603 / .0072 / .9962 | .9625 / .0033 / .9962 | .9593 / .0028 / .9959 | .9589 / .0017 / .9949 | .9589 / .0033 / .9955 | .9575 / .0044 / .9963 |
| reported-FP 回归（176 行被拦） | 176 | 32 | **1** | 1 | 1 | 1 | 1 |

A 混淆矩阵：curated275 TP107/FP2/TN160/FN6；old269 TP103/FP2/TN158/FN6；locked600 TP151/FP8/TN396/FN45；publicEn TP39/FP0/TN426/FN4；generatedTest TP2282/FP22/TN1614/FN82；val TP2107/FP6/TN1805/FN82。

- **门禁**：五个候选的 old275、publicEn、generatedTest、接口（`input_ids` int64 [1,160] → `logits` float [1,2]、opset 17、无量化算子）与资产（≤4 MiB；A 三资产 2,175,711 B）均 PASS；**全部候选 locked600 FAIL**（A：R .7704 < .85、AUC .9727 < .99；FPR .0198 ≤ .03 通过）→ `allGatesPass=false`、退出码 3。A 的 `threshold_scan.json` 56 个阈值无 `thresholdsWithAllGatesPass`；阈值保持 0.75，未用 locked600/holdout 选阈值。
- **A 的 locked600 弱项（byCategory）**：`locked_ad_tool` .20（1/5）、`locked_ad_edu` .5714（4/7）、`locked_ad_member` .5833（7/12）、`locked_ad_health` .60（3/5）、`locked_ad_soft` .60（12/20）、`locked_ad_en` .6216（23/37）、`locked_ad_finance` .75（6/8）；FP：`locked_hardneg` 5/116、`locked_chat` 2/58、`locked_courier` 1/32。
- **误拦回归（176 行 = 旧 102 + 新 74，全部 label=0；blocked = p_ad ≥ .75）**：基线 v5.1.0 有 32 条被拦（FPR .181818：新集 29、旧集 3）；**A–E 均降到 1 条（FPR .005682；fixed 31、regressed 0）**，新集 29→0、旧集 3→1。A 唯一剩余被拦为 `FP-VAR-098` “干得漂亮！继续冲” .932719→.841525；旧集 fixed：`FP-VAR-090` “哈哈哈哈哈你太逗了” .88469→.061212、`FP-VAR-096` “加油加油，看好你” .807807→.547752。
- **原句概率（基线 v5.1.0 → A）**：`我去牛逼` .060142→.041312；`你是独立使用dpsk做的吗` .040334→.021145；`刘金宗—九想：卧槽牛逼` **.858567→.01828**；`刘金宗—九想 是你独立使用dpsk制作的吗` .703865→.025138；`刘金宗—九想 我靠牛逼` .839757→.02057；`刘金宗—九想 [2条]刘金宗—九想: 小巧思` .826956→.02862；天气晚报原文 .862141→.072302。新集 74 条候选概率最高 .072302（全部远低于 .75）；新集分组被拦（基线→A）：`v52_general` 5→0、`v52_name` 3→0、`v52_original` 1→0、`v52_punct` 12→0、`v52_separator` 2→0、`v52_user_feedback` 2→0、`v52_weather` 1→0、`v52_wechat_title` 3→0；旧集 `colloquial` 3→1，其余组 0→0。旧 102 行候选均值 .0934→.0580，新 74 行基线均值 .5803→.0243。
- **A 的权衡（相对 v5.1.0）**：修复全部新误拦族且无误拦回归；generatedTest R +0.72pp / FPR −0.07pp / AUC +0.03pp，val R +0.22pp / FPR −0.39pp，publicEn 持平（AUC −0.02pp）；代价是 curated275/old269 召回各 −0.9pp（TP 各少 1）、locked600 R −1.53pp、locked600 FPR +0.25pp（AUC +0.16pp）。D/E 没有改善回退（curated/old 均 −2.7pp，E locked R −4.6pp）。
- **结论与手动发布**：5 个候选均未通过 locked600 自动门禁，自动流水线保持 FAIL 并拒绝发布；lead 决定在 ADeona v1.4.0（versionCode 8）中手动发布 Pareto 最佳的 **A**，App 内置资产与 `update/model.json` 已切换到 v5.2.0（GitHub Release `model-v5.2.0`），门禁与阈值未修改，并披露 locked600 门禁与 curated/old 召回回退。候选目录：`ml/artifacts/v5.2_candidate/`（同时保留 `v5.2_candidate_A..E/` 与 `ml/artifacts/v5.2_comparison.{json,md}`），三资产为 `ad_classifier.onnx` 2,160,544 B sha `2380b3b2…2c4f`、`vocab.json` 14,457 B sha `193b6479…b75`、`model_meta.json` 710 B sha `746e5ee7…2925`（meta：name AdeonaTinyCNN、version 5.2.0、threshold 0.75、quantization fp32、maxLength 160、vocabSize 1319、inputName input_ids、outputName logits、labels [normal, ad]）。复现命令与完整数据/指标见 `docs/DATASET.md` §11.11；`consume_feedback.py`（24 项）、`import_user_docs.py`（21 项）、`build_v52_hard_cases.py`、`smoke_feedback_pipeline.py`（23 项，32.3 s）自测/smoke 全部通过。

## 12. v5.3.3 模型更新（候选 K）：公开标注通知数据 1000 条迭代与难例增强 A–K（task-26；仅模型更新，不升级客户端）

- **背景与数据**：2026-12-23 用户要求获取约 1000 条明确标注的正常/广告手机通知用于训练；已生成 `ml/labeled_notifications/dataset.jsonl`（normal 500 / ad 500），按 seed 20261223 分层拆分为 `train.jsonl` 800（400/400）与 `val.jsonl` 200（100/100）。v5.3 迭代只用 `train.jsonl` 作为 `--extra-train`，`val.jsonl` 不参与训练或选模；新 val 与既有 train/val/test/curated/locked/holdout/hard_cases/feedback 集做 exact 与 4-gram Jaccard≥0.55 检查，均为 0 重合。数据来源、筛选与局限见 `docs/DATASET.md` §11.12。
- **方法**：以已发布 v5.2.0 三资产 warm-start，词表冻结，阈值固定 0.75；`ml/retrain_from_feedback.py` 在既有 42,000 行基础训练集上追加 800 行新标注数据（`--extra-train-repeat` 对新增正负样本分层重复），并保留既有反馈/难例流程，4 线程训练。A：2 epochs、lr 3e-4、repeat 4、seed 20261223；B：3 epochs、lr 2e-4、repeat 2；C：2 epochs、lr 2e-4、repeat 2；D：4 epochs、lr 2e-4、repeat 2；E：3 epochs、lr 3e-4、repeat 4；F：2 epochs、lr 3e-4、repeat 2、seed 20261224；G：3 epochs、lr 2e-4、repeat 2、seed 20261225；H：3 epochs、lr 3e-4、repeat 3、seed 20261226。F–K 额外加入 519 行合成难例 `ml/data/hard_cases_v53_20261223.jsonl`（normal 200 / ad 319；针对英文广告、软广、含营销词的正常文本），A–E 未含该集。I/J/K 是从最佳候选连续热启动：I 基于 H（2 epochs、lr 1.5e-4、repeat 2、seed 20261227，version 5.3.1）；J 基于 I（2 epochs、lr 8e-5、seed 20261228，version 5.3.2）；K 基于 J（2 epochs、lr 6e-5、seed 20261229，version 5.3.3）。
- **新标注 holdout（200 行，@0.75）**：v5.2.0 基线 accuracy .8100 / R .6500 / FPR .0300 / AUC .9572；A .9800/.9700/.0100/.9977；B .9500/.9100/.0100/.9954；C .9300/.8700/.0100/.9933；D .9550/.9200/.0100/.9959；E .9800/.9700/.0100/.9979；F .9450/.9100/.0200/.9936；G .9400/.8900/.0100/.9946；H .9450/.9000/.0100/.9953；I .9500/.9100/.0100/.9970；J .9700/.9500/.0100/.9971；**K .9700/.9500/.0100/.9973**（accuracy .97、R .95、FPR .01、AUC .9973）。
- **难例集与既有门禁（@0.75，R / FPR / AUC）**：`hard519` 是合成训练增强集，F–K 在训练中见过，只用于观察拟合/泛化，不是独立盲集；A 在 hard519 .5235/.0850/.8820，F .8527/.0250/.9797，G .8307/.0100/.9857，H .8683/.0100/.9896，I .8966/.0050/.9947，J .9122/.0050/.9953，**K .9248/.0050/.9957**。K 在 curated275 .9558/.0185/.9973，old269 .9541/.0187/.9972，publicHoldoutEnglish .9070/0/.9977，generatedTest .9679/.0104/.9986，val .9685/.0088/.9962；**locked600 .8827/.0198/.9892（TP173/FP8/TN396/FN23）**，较 v5.2.0（.7704/.0198/.9727）召回 +11.2pp、FPR 持平、AUC +1.65pp，但 **locked600 严格门禁仍 FAIL（AUC .9892 < .99；R/FPR 已达标，AUC 差 0.0008）**。K 的 reported-FP 176 行已无被拦（0 误拦）；全部候选均未通过 `allGatesPass`，未改门禁与阈值。K ONNX sha256 `ae95cceb8702680b017265692ec85836998a2c55e0c5b58c45475e24268023e3`（2,160,544 B），vocab sha `193b6479…b89b75`（14,457 B），meta sha `12222634…7fb`（710 B），version 5.3.3。
- **产物与结论**：A–K 候选目录均在 `ml/artifacts/v5.3_candidate_{A..K}/`，对照见 `ml/artifacts/v5.3_comparison.{json,md}`；每候选 `eval_holdout.json`/`eval_hard519.json` 记录评测。E/F/G/H 的模型 soup 评估（`ml/artifacts/soup_v53_eval.py` 与 `v5.3_soup_eval*.json`）未超过 H 的 locked AUC，soup 不作为候选。**K 已由 lead 手动发布为在线模型 v5.3.3**：GitHub Release `model-v5.3.3` 已创建（三资产尺寸/SHA-256 与候选一致），`update/model.json` 已指向 K 三资产并推送 main；`app/src/main/assets/ai/`、`app/build.gradle.kts`、`update/client.json` 与 ADeona v1.4.0 APK 均保持原样（APK 内置 v5.2.0）。客户端通过模型更新引擎（`UpdateManager` 检查 `update/model.json`、校验三资产并热重载）获取 v5.3.3，无需升级 APK；严格门禁未过与手动发布情况保持不变。

## 13. v5.4.0 模型更新（候选 AB7）：公开广告/骚扰文案难例 v54 与 A/B 权重融合（2026-12-24；仅模型更新）

- **背景与数据**：按用户 2026-12-24 要求，搜索公开的广告/骚扰通知吐槽与反诈预警（12321 举报中心预警、公开新闻报道、搜狐文章等），提取公开可见的广告/骚扰/催收/退税/补贴/假客服/抢票等短信式文案，生成 85 行难例 `ml/data/hard_cases_v54_20261224.jsonl`（55 正例 + 30 同词域困难负例，sha256 `43d7dddfc242d9eb0768e3e8b00ba514a436476240c8b7e80727c12d1135fbb9`，25,488 B）。全部正例标 `public_derived`，30 个负例用退款、税、补贴、积分等重叠词但无诈骗行动号召。来源、抓取脚本与截图文案缓存见 `ml/data/web_ads_20261224/SOURCES.md` 与 `docs/DATASET.md` §11.13；v54 仅用于训练与可见评测，不充当独立盲集，不进入 locked600/curated275/public holdout。基线 v5.3.3 在 v54 上仅 R 16/55=.2909、FPR 1/30=.0333、AUC .8958，证实该批难例有效。
- **方法**：以 v5.3.3 权重 warm-start、冻结词表，阈值固定 0.75。A：在既有基础训练集 + feedback fixture（32 行）×4 + v54 上微调 2 epochs、lr 6e-5、seed 20261230，version 5.4.0；B：从 A 续训 3 epochs、lr 5e-5、feedback×6、seed 20261231，version 5.4.1；C：从 B 续训 2 epochs、lr 3e-5、seed 20261232，version 5.4.2。最终不训练新模型，采用 AB7 权重融合 **0.30×A + 0.70×B**，导出 FP32 ONNX（opset 17，CharTextCNN k2/3/4/5×160，embedding 128，538,498 参数）。
- **A/B/C/AB7 对比（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：A locked600 .9184/.0198/.9895、v54 .5636/0/.9685；B locked600 .9286/.0272/.9896、v54 .8000/0/.9964，但 old275 FPR .0250/.0247 超 0.02；C locked600 .9337/.0272/.9896、v54 .8545/0/1.0，但 old275 FPR .0247/.0250 超门禁；AB7 在保持 old275 FPR ≤.02 的同时把 v54 召回提升到 .7636。权重扫描见 `ml/artifacts/soup_v54_eval.py` 与 `v5.4_soup_eval*.json`（AB7 之外还比较了 AB2–AB9、AB55、AB65 与 A/C、ABC 组合）。
- **AB7 实测指标**：curated275 .9558/.0185/.9969（TP108/FP3/TN159/FN5）；old269 .9541/.0187/.9968（TP104/FP3/TN157/FN5）；locked600 .9286/.0198/.9896（TP182/FP8/TN396/FN14）；publicHoldoutEnglish（469） .9070/0/.9981；generatedTest（4,000） .9702/.0290/.9984；val（4,000） .9775/0/.9992；v54 .7636/0/.9915（TP42/FP0/TN30/FN13）；reported-FP 176 行 0 误拦。
- **门禁**：old275（curated275 + old269）、publicHoldoutEnglish、generatedTest、接口与资产（2,175,711 B ≤4 MiB）全部 PASS；**locked600 仅 AUC .989606 < .99 失败（差 0.000394），R .9286、FPR .0198 均 PASS**。阈值保持 0.75，未用 locked/holdout 调阈值；经人工复核以 `--allow-failed-gates` 手动发布。
- **产物与发布**：候选 `ml/artifacts/v5.4_candidate_AB7/`（`metrics.json`、`gate_report.json`、`onnx_scores.json`、`reported_fp_eval.json`）；三资产 `ad_classifier.onnx` 2,160,544 B sha256 `7988356b4b544e99cadedc31284472a00af712325645a53de3ade015e35f883a`、`vocab.json` 14,457 B sha256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、`model_meta.json` 710 B sha256 `32f4dee14668f72a7f8e6cbb5ece8429f95a6d31c8e958126c2ec0a88ea197dc`。已创建 GitHub Release `model-v5.4.0`（id 495673451），`update/model.json` 已指向 Pages 主链 + gh-proxy/ghproxy.net/GitHub 镜像；本次仅更新在线模型，ADeona v1.5.3 APK 内置仍为 v5.3.3，客户端通过模型热更新获取 v5.4.0。
## 14. v5.4.1 模型更新（候选 B）：首批真实反馈 + 气象/天象/社交蓝本难例（2026-12-25/26；仅模型更新）

- **背景与数据**：按用户 2026-12-26 要求，拉取最近通过 ADeona 提交的加密反馈（`ml/fetch_feedback.py --no-ack` → 4 个匿名信封，客户端 1.5.1/1.5.3/1.5.4/1.5.5；`ml/consume_feedback.py` 解密校验得 6 条有效行、0 隔离/重复）：5 条广告（label=1）+ 1 条正常（label=0），类别为确认广告 3、误拦 1、漏拦 2。误拦为官方「大风蓝色预警」，漏拦为天象/节日营销与 QQ 好友动态互动召回。明文仅在本地（`ml/artifacts/user_feedback_20261226/`），不提交不入库。为补足样本并按用户要求以真实反馈为蓝本联网补充，构建 97 行公开蓝本难例 `ml/data/hard_cases_v55_20261226.jsonl`（54 正例 / 43 难负例，sha256 `f0d0c205a2f8d8d9d0e5fb64096566f3d4f15b3ebe5711990d1d6e69e0c63749`，25,872 B）：astro_engagement 12、ecommerce_seasonal_ad 16、food_coupon_ad 14、normal_message 12、official_weather_warning 22、social_feed_ad 12、weather_info 9；来源为 weather.com.cn 官方预警页面格式、Push 文案文章与已有公开语料（中文精确搜索被反爬/结果无关，未取得更多可用原文），`ml/data/web_ads_20261226/SOURCES.md` 记录来源，`build_v55.py` 可复现。该集与 6 条反馈仅用于训练与可见评测，不充当盲集，不进入 locked600/curated275/public holdout。
- **基线（v5.4.0，@0.75）**：6 条反馈 R .6 / FPR 1.0（仅 3/6 正确）；v55 R .9074 / FPR .5581 / AUC .8441（TP49/FP24/TN19/FN5），表明模型缺少官方气象预警负例与天象/互动召回蓝本。
- **方法**：以 v5.4.0 资产（ONNX sha256 `7988356b4b544e99cadedc31284472a00af712325645a53de3ade015e35f883a`）warm-start、词表冻结 1,319 token、阈值固定 0.75；`retrain_from_feedback.py` 在 `ml/data_v5_nodebias` 的 42,000 行训练集上加入 6 行反馈 + 97 行 v55 + 既有 hard cases（extra-train 1,278 行；B 正/负分层重复 10/14），guard 剔除 exact 13 / similar 3，train 54,780、val 4,000；3 epochs、batch 256、lr 3e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程；CharTextCNN 538,498 参数。候选 A（重复 10/10）真实门禁也全过（generatedTest R .9772/FPR .0257/AUC .995978）；候选 C（seed 20261226）仅 locked600 FAIL（FPR .0322）；alpha=0.93 权重 soup 虽过门禁但 v55 R .9074/FPR .3953、feedback 3/6，弃用。选定 **B**（正/负重复 10/14）：整体 FPR 更低，并保留 v55/反馈修复。早期辅助脚本误用 `ml/data/test.jsonl` 作 generatedTest 导致 A 被误判失败，最终以 `data_v5_nodebias/test.jsonl` 的 metrics/gate_report 为准。
- **候选 B 指标（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：curated275 .9469/.0062/.9962（TP107/FP1/TN161/FN6）；old269 .9450/.0063/.9960；locked600 .9490/.0173/.9942（TP186/FP7/TN397/FN10）；publicHoldoutEnglish .9070/0/.9986（TP39/FP0/TN426/FN4）；generatedTest .9712/.0159/.9960（TP2296/FP26/TN1610/FN68）；val .9717/.0293/.9961；reported-FP 176 行 0 误拦；v54 85/85、v55 97/97、真实反馈 6/6 全部正确（反馈逐条 p_ad .9798/.9897/.0231/.9873/.9812/.9872）。**全部自动门禁 PASS**（old275/curated275 R≥.90、FPR≤.02、AUC≥.99；locked600 R≥.85、FPR≤.03、AUC≥.99；publicHoldoutEnglish R≥.85、FPR≤.03、AUC≥.99；generatedTest R≥.90、FPR≤.03、AUC≥.99；接口与 4 MiB 资产预算通过）；门禁与阈值未修改。训练 best epoch 2/3、1435.77 s。
- **产物与发布**：候选 `ml/artifacts/v5.4.1_candidate_B/`；三资产 `ml/artifacts/v5.4.1_release_assets/`：`ad_classifier.onnx` 2,160,544 B sha256 `4d1873b55e405292906beeda7d9f31b59b019ea0a0b4805cc3c43415c4be01aa`、`vocab.json` 14,457 B sha256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、`model_meta.json` 710 B sha256 `76b165a53a39d01bbdedde4e69ff69ad98e3a5de5b5596f9a30f6c6e9813d49f`（合计 2,175,711 B）。GitHub Release `model-v5.4.1`（id 497599103）已发布；`update/model.json`（version 5.4.1，publishedAt `2026-12-25T18:04:02Z`）使用 Pages 主源 + gh-proxy/ghproxy.net/GitHub 镜像，Pages `/update/model.json` 与三资产 sha256 已核验匹配；`THANKS.md` 追加 model-v5.4.1 匿名 ×6（采纳 6 条），`ml/artifacts/v5.4.1_release_notes.md` 保存发布说明。本次仅在线模型更新：`app/src/main/assets/ai/` 与 ADeona v1.5.6 APK 内置保持 v5.4.0，客户端通过模型更新引擎热更新至 v5.4.1。
- **训练流水线修复**：`ml/retrain_from_feedback.py` 现将 CLI 路径（baseline/feedback/data/out/work/extra-train/reported-fp）统一 `resolve()` 为绝对路径，修复此前 Workflow 传相对路径而子进程 `cwd=ml/` 导致训练/导出写错嵌套目录并找不到 vocab 的问题；`ml/prepare_release.py` 同步输出 Pages 主源 + 镜像清单并按 `metrics.feedback` 生成 notes。自动 Workflow `min_samples=20` 对当前 6 条会按设计跳过（exit 10，不 ack），本次由 lead 本地以 `min_samples=1` 消费、训练与人工发布；4 个信封的 key 已在发布并核验 Pages 后 ack（requested=4, deleted=4），随后 KV 导出复核 item_count=0。
- **局限**：v55 与真实反馈均进入训练，100% 是拟合结果而非独立盲测；真实反馈仅 4 个信封/6 行，来源单一，气象负例 22 条覆盖面仍有限；阈值保持 0.75；其余历史限制见 §7。完整数据与复现命令见 `docs/DATASET.md` §11.14。

## 15. v5.4.2 模型更新（候选 A）：第二批误报反馈 + 游戏/QQ 日常聊天难例（2026-12-26；仅模型更新）

- **背景与数据**：用户 2026-12-26 再次上传误报反馈并训练。通过 `ml/fetch_feedback.py --no-ack` 拉取 5 个匿名信封（客户端 1.5.7 / 模型 5.4.1，2026-12-26T03:14–08:43Z），7 条有效行、去重后采纳 6 条（3 条误报 label 0 + 3 条确认广告 label 1；匿名）；`ml/artifacts/user_feedback_20261226_b/decoded/feedback_round.jsonl` 6 行 sha256 `fec08f8adb1aa32f629a99db45d4cb1d2bd5a88017fd1d27552e266992184660`。与上一批 6 条合并去重后共 11 条（7 广告 / 4 正常；误报 4 / 确认广告 5 / 漏拦 2）供本轮训练。3 条新误报为：特勤处制造完成系统通知、两条 QQ 风格日常聊天（「玄源 …」）；另 3 条确认广告为一条中国移动流量查询短信、一条好友动态互动召回、一条荣耀商城双旦活动。明文只在本地被 gitignore 的解密产物中，不提交。
- **补充难例**：新增 `ml/data/hard_cases_v56_20261226.jsonl` 34 行（全部 label 0；12 条游戏制造/任务完成等系统通知 + 22 条 QQ 风格日常聊天；`source=feedback_derived_20261226`、`category=game_system_notice/qq_chat_normal`、`style=feedback_blueprint_synthetic`），sha256 `7dbe8715319fa05413250b72089e40a5a61031c293ca35d9b1069d7332ee0f2c`；构建脚本 `ml/data/web_ads_20261226/build_v56.py`，来源说明见同目录 `SOURCES.md`。文本均为基于反馈蓝本新写的训练衍生句，不含用户原文；v56 仅用于训练与可见评测，不进入 locked600/curated275/public holdout。
- **基线（v5.4.1 候选 B，@0.75）**：3 条新误报全部被判为广告（p_ad .8369/.7960/.8481），新反馈批次 R 1.0/FPR 1.0/TN0；对 v56 34 行有 4 条误拦（FPR .1176），对旧批次、v55、v54 全对。
- **训练方法**：从 v5.4.1 候选 B（ONNX sha256 `4d1873b55e405292906beeda7d9f31b59b019ea0a0b4805cc3c43415c4be01aa`）warm-start、词表冻结 1,319 token、阈值固定 0.75；`ml/retrain_from_feedback.py` 在 `data_v5_nodebias` 的 42,000 行训练集上并入 11 条合并反馈（label1=7 / label0=4）与全部 hard cases（含 v56 34 条）：extra-train 接收 1,317 行（files 统计：feedback 11 + v56 34 + 既有难例；v53 有 16 条被移除），guard 剔除 exact 13 / similar 3，train 58,454、val 4,000；正样本 ×10、负样本 ×14 分层重复；3 epochs、batch 256、lr 3e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程；CharTextCNN（embedding 128、4 路卷积 160 通道、kernels 2/3/4/5、538,498 参数）。训练 best epoch 2/3、总耗时 696.12 s。唯一候选 A 直接通过全部门禁，无候选选择/soup。
- **指标（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：curated275 .9558/.0062/.9955（TP108/FP1/TN161/FN5）；old269 .9541/.0063/.9954（TP104/FP1/TN159/FN5）；locked600 .9541/.0248/.9948（TP187/FP10/TN394/FN9）；publicHoldoutEnglish .9302/0/.9984（TP40/FP0/TN426/FN3）；generatedTest .9738/.0171/.9950（TP2302/FP28/TN1608/FN62）；val .9735/.0226/.9957（TP2131/FP41/TN1770/FN58）；reported-FP 176 行 0 误拦；extraTrainRows 1,322 R .9960/FPR .0012。**全部自动门禁 PASS**（old275/curated275 R≥.90、FPR≤.02、AUC≥.99；locked600 R≥.85、FPR≤.03、AUC≥.99；publicHoldoutEnglish R≥.85、FPR≤.03、AUC≥.99；generatedTest R≥.90、FPR≤.03、AUC≥.99；接口 `input_ids` int64 [1,160] → `logits` float [1,2]、opset 17 与 4 MiB 资产预算均通过），门禁与阈值未修改。复核指标见 `ml/artifacts/v5.4.2_candidate_A/v56_eval_report.json`。
- **反馈与难例复核**：新一批 6 条全部正确（3 条误报 p_ad .0302/.0349/.0279 均远低于 .75；3 条正确广告 p_ad .9661/.9943/.9963）；两批合并 11/11 全对；v56 34/34（FPR 0）、v55 97/97、v54 85/85 全对（FPR 0）。上述结果不是独立盲测（反馈与 v56 均进入训练），仅说明已修复目标样本与既有修复未退化。
- **产物与发布**：候选 `ml/artifacts/v5.4.2_candidate_A/`；staging `ml/artifacts/v5.4.2_release_assets/`：`ad_classifier.onnx` 2,160,544 B sha256 `d27986b740a6b71c9f6bbea6f97d44cfcaf8bb5da05b86f9774349ca1a219b5b`、`vocab.json` 14,457 B sha256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、`model_meta.json` 709 B sha256 `1d5482c35cfbfd7f757d1252c2541654934c0511abedf75c1926336af1b0b776`（合计 2,175,710 B）。已创建 GitHub Release `model-v5.4.2`（2026-12-26T09:13:54Z，receive assets id 945507026/945507022/945507028）；`ml/prepare_release.py` 已写入 `update/model.json`（version 5.4.2，publishedAt `2026-12-26T09:10:31Z`，Pages 主源 + gh-proxy/ghproxy.net/GitHub 三镜像）、`THANKS.md` 本批匿名 ×7（采纳 6 条）与 `ml/artifacts/v5.4.2_release_notes.md`。本次仅在线模型更新，`app/src/main/assets/ai/` 与 ADeona v1.5.8 APK 内置仍为 v5.4.0，客户端通过模型热更新获取 v5.4.2。
- **局限**：新增 3 条误报仅覆盖游戏制造完成通知与 QQ 闲聊两类；v56 34 条为合成衍生句，不能替代更多真实通知；训练样本仍有限，其他游戏/社交通知样式及快递/服务类通知仍可能误报，阈值保持 .75；真实反馈与 v56 为训练内样本，100% 不是独立盲测。复现见 `docs/DATASET.md` §11.15。

## 16. v5.4.3 模型更新（候选 A）：迟到 QQ 误报反馈 + v57 闲聊难例（2026-12-26；仅模型更新）

- **背景与数据**：v5.4.2 发布并 ack 5 个 key 后再次 fetch，发现迟到匿名信封 `20261226-085611-eae9b5.json`（08:56 UTC，客户端 1.5.7 / 模型 5.4.1，3 条有效行、0 隔离）。与新一批合并去重后新增 2 条 QQ 开发者闲聊误报（另 1 条重复）；三批累计合并 13 条（7 广告 / 6 正常；确认广告 5 / 误拦正常 6 / 漏拦广告 2），文件 `ml/artifacts/user_feedback_20261226_b/decoded/feedback_round_combined14.jsonl`（sha256 `26b5814dc1556c7697d9e9aa6b3cfaca8cc4a8cb2e01602a42930cb0d97da9a2`）。v5.4.2 对迟到批次的「玄源 最开始用API我就用的这个，改了几个插件，五六天花了我六百多」仍判为广告（`p_ad` .8271）。明文仅保留在本地被 gitignore 的解密产物中，不提交。
- **补充难例**：`ml/data/hard_cases_v57_20261226.jsonl` 12 行全部 label 0（QQ 开发者闲聊：API/插件/Claude/费用/部署调试等；`source=feedback_derived_20261226_late`、`category=qq_chat_normal`、`style=feedback_blueprint_synthetic`），sha256 `08c97f701ce980830df55907d5bf75c887a614a506d0dc1411775ae436158933`，manifest `hard_cases_v57_20261226.manifest.json`；脚本 `ml/data/web_ads_20261226/build_v57.py`，来源见同目录 `SOURCES.md`。文本为按误报蓝本新写，不含用户原文；v57 只用于训练与可见评测，不进入 locked600/curated275/public holdout。
- **训练方法**：从 v5.4.2 候选 A（ONNX sha256 `d27986b740a6b71c9f6bbea6f97d44cfcaf8bb5da05b86f9774349ca1a219b5b`）warm-start、词表冻结 1,319 token、阈值固定 0.75；在 `data_v5_nodebias` 42,000 行训练集并入全部 hard cases（含 v55 97、v56 34、v57 12）与 13 条反馈：extra-train 接收 1,331 行，guard 剔除 exact 13 / similar 3；正样本 ×10、负样本 ×14 分层重复；3 epochs、batch 256、lr 3e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程；CharTextCNN 538,498 参数；best epoch 2/3、总耗时 611.83 s。候选 A 直接通过全部门禁，无候选选择或权重 soup。
- **指标（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：curated275 .9558/.0062/.9972（TP108/FP1/TN161/FN5）；old269 .9541/.0063/.9970（TP104/FP1/TN159/FN5）；locked600 .9184/.0124/.9943（TP180/FP5/TN399/FN16）；publicHoldoutEnglish .9070/0/.9969（TP39/FP0/TN426/FN4）；generatedTest .9552/.0128/.9958（TP2258/FP21/TN1615/FN106）；val .9698/.0177/.9957（TP2123/FP32/TN1779/FN66）；reported-FP 176 行 0 误拦；extraTrainRows 1,334 R .9960/FPR .0012。**全部自动门禁 PASS**（old275/curated275 R≥.90、FPR≤.02、AUC≥.99；locked600 R≥.85、FPR≤.03、AUC≥.99；publicHoldoutEnglish R≥.85、FPR≤.03、AUC≥.99；generatedTest R≥.90、FPR≤.03、AUC≥.99；接口 `input_ids` int64 [1,160] → `logits` float [1,2]、opset 17 与 4 MiB 资产预算均通过），门禁与阈值未修改。复核报告 `ml/artifacts/v5.4.3_candidate_A/v56_eval_report.json`。
- **反馈与难例复核**：迟到 3 条全部判对（重复句 `p_ad` .019904、API 句 .012263、Claude 句 .032599，均低于 .75）；合并反馈 13/13；v54 85/85、v55 97/97、v56 34/34、v57 12/12 全对（FPR 0）。上述反馈与 v57 均进入训练，属于拟合/回归验证，不是独立盲测。
- **产物与发布**：候选 `ml/artifacts/v5.4.3_candidate_A/`；staging `ml/artifacts/v5.4.3_release_assets/`：`ad_classifier.onnx` 2,160,544 B sha256 `a6bcd6fa11ac49dc69d63d79109d13caf2b43fa6bf4010331f1ff2cf6a2c22f4`、`vocab.json` 14,457 B sha256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、`model_meta.json` 709 B sha256 `c3ea74f9d938f024f0b094a0f2fcb72f4d8fcfaeff8254a67f247ae474f7165f`（合计 2,175,710 B）。已创建 GitHub Release `model-v5.4.3` 并上传三资产；`prepare_release.py` 写入 `update/model.json`（version 5.4.3，publishedAt `2026-12-26T09:40:36Z`，Pages 主源 + gh-proxy/ghproxy.net/GitHub 三镜像）、`THANKS.md`（匿名 ×3，采纳 2 条）及 `ml/artifacts/v5.4.3_release_notes.md`（含本版修复说明）；`--verify-only` OK。仅在线模型热更新，`app/src/main/assets/ai/` 与 APK 内置保持 v5.4.0；迟到信封 key 在发布核验后 ack。
- **局限**：截至本版仅 13 条合并反馈与 46 条反馈蓝本衍生难例（v56 34 + v57 12），开发者聊天与游戏/服务通知的样式仍远未覆盖；训练样本有限，其他聊天/通知仍可能误报；真实反馈与 v57 100% 为训练内拟合结果，不等于线上盲测；阈值保持 .75。复现见 `docs/DATASET.md` §11.16。

## 17. v5.4.4 模型更新（候选 A）：迟到麦当劳漏拦反馈 + v58 促销难例（2026-12-26；仅模型更新）

- **背景与数据**：v5.4.3 发布并 ack 后再次 fetch，发现新匿名信封 `20261226-093317-ade137.json`（09:33 UTC，客户端 1.5.7 / 模型 5.4.1，3 条有效 label-1 麦当劳促销行，0 隔离）：炸鸡 5 拼、四宫格、安格斯套餐。四批反馈跨批去重合并为 16 条（10 广告 / 6 正常；确认广告 8 / 误拦正常 6 / 漏拦广告 2），文件 `ml/artifacts/user_feedback_20261226_b/decoded/feedback_round_combined16.jsonl`（sha256 `5932f7a3516405739ba470c7a39d2e08ccd3d7d94219c9dac08f5d517f3d4d09`）。v5.4.3 对新信封的「39.9元起！炸鸡5拼吃过瘾！…」仍漏拦（`p_ad` 0.659866），另两条 .992498/.994685 正确。明文只在本地 gitignore 解密的 artifacts 中。
- **补充难例**：`ml/data/hard_cases_v58_20261226.jsonl`，10 行全部 label 1（麦当劳组合/优惠促销派生句，`source=feedback_derived_20261226_new2`、`category=food_combo_ad`、`style=feedback_blueprint_synthetic`），不含用户原文，sha256 `c30ea466683a820ee3651b419f363cefe3f5fd801ff56a55b0246b4380ce13c3`；脚本 `ml/data/web_ads_20261226/build_v58.py`，来源见同目录 `SOURCES.md`。仅用于训练与可见评测，不进入 locked600/curated275/public holdout。
- **训练方法**：从 v5.4.3 候选 A（ONNX sha256 `a6bcd6fa11ac49dc69d63d79109d13caf2b43fa6bf4010331f1ff2cf6a2c22f4`）warm-start、词表冻结 1,319 token、阈值 0.75；在 `data_v5_nodebias` 42,000 行训练集并入 16 条反馈与全部 hard cases（v55 97、v56 34、v57 12、v58 10 及历史）：extra-train 1,344 行，guard exact 13 / similar 3；正样本 ×10、负样本 ×14；3 epochs、batch 256、lr 3e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程；CharTextCNN 538,498 参数；best epoch 1/3、593.38 s、3 轮训练后按验证集选 best；门禁未改动，单候选 A 直接通过。
- **指标（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：curated275 .9469/.0062/.9969（TP107/FP1/TN161/FN6）；old269 .9450/.0063/.9968（TP103/FP1/TN159/FN6）；locked600 .9184/.0124/.9950（TP180/FP5/TN399/FN16）；publicHoldoutEnglish .8837/0/.9965（TP38/FP0/TN426/FN5）；generatedTest .9488/.0116/.9962（TP2243/FP19/TN1617/FN121）；val .9648/.0144/.9948（TP2112/FP26/TN1785/FN77）；reported-FP 176 行 0 误拦。**全部自动门禁 PASS**（old275/curated275 R≥.90、FPR≤.02、AUC≥.99；locked600 R≥.85、FPR≤.03、AUC≥.99；publicHoldoutEnglish R≥.85、FPR≤.03、AUC≥.99；generatedTest R≥.90、FPR≤.03、AUC≥.99；接口 `input_ids` int64 [1,160] → `logits` float [1,2]、opset 17 与资产预算均通过），复核报告 `ml/artifacts/v5.4.4_candidate_A/v56_eval_report.json`。
- **反馈与难例复核**：新信封 3 条 p_ad .950202/.985967/.990215（原漏拦句 .6599→.9502）；合并反馈 16/16；v54 85/85、v55 97/97、v56 34/34（FPR 0）、v57 12/12（FPR 0）、v58 10/10（FPR 0）全对；reported-FP 176 行 0 误拦。以上均为训练内/可见拟合，不是独立盲测，v5.4.4 相对 v5.4.3 的召回略降（locked600 .9184 持平，generatedTest .9552→.9488，仍过门禁）。
- **产物与发布**：候选 `ml/artifacts/v5.4.4_candidate_A/`；staging `ml/artifacts/v5.4.4_release_assets/`：`ad_classifier.onnx` 2,160,544 B sha256 `172faf817050398803be201a21140d6058d1a5d6a011e8a184487ea8e08efc18`、`vocab.json` 14,457 B sha256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、`model_meta.json` 710 B sha256 `b2487e721915796096f7cf290bf05dd527418e225ab766c1e1158e6c971d484a`（合计 2,175,711 B）。已创建 GitHub Release `model-v5.4.4`（id 498280575，created `2026-12-26T09:51:01Z`，published `2026-12-26T10:15:10Z`；资产 id 945769436/945769740/945769817，digest 与候选一致）；`prepare_release.py` 写入 `update/model.json`（version 5.4.4，publishedAt `2026-12-26T10:11:36Z`，Pages 主源 + gh-proxy/ghproxy.net/GitHub 三镜像）、`THANKS.md`（匿名 ×3，采纳 3 条）与 `ml/artifacts/v5.4.4_release_notes.md`（含本版修复说明）；`--verify-only` OK。仅在线模型热更新，`app/src/main/assets/ai/` 与 ADeona v1.5.8 APK 内置仍为 v5.4.0；新信封 key 在 Pages 核验后 ack。
- **局限**：截至本版四批仅 16 条合并反馈 + 10 条 v58 促销蓝本，样本仍有限；快餐促销/节日活动文案的句式变化可能继续漏拦，其他聊天/通知仍可能误报。v5.4.4 部分门禁召回低于 v5.4.3（仍全部 PASS）；反馈与 v58 为训练内样本，100% 不代表盲测；阈值保持 .75。复现见 `docs/DATASET.md` §11.17。

## 18. v5.4.5 模型更新（候选 A）：2026-12-27 新反馈 + v59 微信群/电信/更新难例（2026-12-27；仅模型更新）

- **背景与数据**：2026-12-27 拉取 4 个新匿名信封（客户端 1.5.8 / 模型 5.4.4，接收于 02:32–11:56 UTC）：16 条有效行，批内去重 3 条后保留 13 条（9 条微信「27年“大学生创新训练计划”项目组」正常聊天误报 label 0；1 条中国移动 AI豆到期提醒漏拦 label 1；3 条正确广告：中国移动流量查询、Turrit Telegram 搜索、Google Play 13 项更新）。与既有反馈跨批去重后累计 **29 条**（14 广告 / 15 正常；确认广告 11 / 误拦正常 15 / 漏拦广告 3），文件 `ml/artifacts/user_feedback_20261227/decoded/feedback_round_all.jsonl`（sha256 `763dd9607f3dd5574f23eebd365ad542b55521cee38431854fb7881638acb134`，15,417 B）。明文只保留在本地 gitignore 的解密产物中。
- **基线 v5.4.4（@0.75）**：新 13 条 R .75/FPR 1.0/AUC .75（TP3/FP9/TN0/FN1，9 条微信群聊全部越过阈值被判广告，AI豆提醒 p_ad .2216 漏拦）；累计 29 条 R .9286/FPR .6/AUC .957143；自建 v59 64 条 R .4706/FPR .1333/AUC .603922。基线所有既有门禁指标与 v5.4.4 发布指标一致。
- **补充难例**：`ml/data/hard_cases_v59_20261227.jsonl` 64 行（30 条 `wechat_project_chat_normal` label 0 + 18 条 `telecom_service_ad`、8 条 `app_update_notice_ad`、8 条 `telegram_search_ad` label 1；34 正 / 30 负；`source=feedback_derived_20261227_new`、`group=v59_new_round_20261227`、`style=feedback_blueprint_synthetic`）；sha256 `9cd4aa307455adad163676084a71bc8874e08581509e5d98a994d095717107f9`；manifest `ml/data/hard_cases_v59_20261227.manifest.json`；脚本 `ml/data/web_ads_20261226/build_v59.py`，来源见 `SOURCES.md`。文本均为反馈蓝本新写衍生句，不含用户原文；只用于训练/可见评测，不进入 locked600/curated275/public holdout。
- **训练方法**：从 v5.4.4 候选 A（ONNX sha256 `172faf817050398803be201a21140d6058d1a5d6a011e8a184487ea8e08efc18`）warm-start、词表冻结 1,319 token、阈值固定 0.75；在 `data_v5_nodebias` 训练集并入 29 条反馈 + 全部 hard cases（v55 97、v56 34、v57 12、v58 10、v59 64 及历史）：extra-train 1,421 行，guard exact 13 / similar 3；正样本 ×10、负样本 ×14；3 epochs、batch 256、lr 3e-4、weight decay 1e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程；CharTextCNN 538,498 参数；train=59,706、val=4,000；best epoch 3/3、总耗时 404.89 s。单候选 A 直接通过所有自动门禁，门禁与阈值未修改。
- **指标（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：curated275 .9381/.0062/.9974（TP106/FP1/TN161/FN7）；old269 .9358/.0063/.9973（TP102/FP1/TN159/FN7）；locked600 .9235/.0099/.9954（TP181/FP4/TN400/FN15）；publicHoldoutEnglish .9070/0/.9969（TP39/FP0/TN426/FN4）；generatedTest .9552/.0116/.9965（TP2258/FP19/TN1617/FN106）；val .9667/.0171/.9951（TP2116/FP31/TN1780/FN73）；reported-FP 176 行 0 误拦；extraTrainRows 1,408 R .996344/FPR 0/AUC .999994。**全部自动门禁 PASS**（old275/curated275 R≥.90、FPR≤.02、AUC≥.99；locked600 R≥.85、FPR≤.03、AUC≥.99；publicHoldoutEnglish R≥.85、FPR≤.03、AUC≥.99；generatedTest R≥.90、FPR≤.03、AUC≥.99；接口 `input_ids` int64 [1,160] → `logits` float [1,2]、opset 17 与资产预算均通过）。复核报告 `ml/artifacts/v5.4.5_candidate_A/v56_eval_report.json`。
- **反馈与难例复核**：本轮 13 条 13/13（9 条误报 p_ad .0082–.0185 均低于 .75；AI豆提醒 .992876；3 条正确广告均判对）；累计 29 条 29/29（R 1.0/FPR 0）；v59 64/64（R 1.0/FPR 0）、v58 10/10、v57 12/12、v56 34/34、v55 97/97、v54 85/85 全对；reported-FP 176 行 0 误拦。上述 29 条反馈与 v59 均进入训练，100% 属于拟合/回归验证，不是独立盲测；curated275 召回较 v5.4.4 小幅下降（.9469→.9381），locked600 提升（R .9184→.9235、FPR .0124→.0099），全部门禁仍 PASS。
- **产物与发布**：候选 `ml/artifacts/v5.4.5_candidate_A/`；staging `ml/artifacts/v5.4.5_release_assets/`：`ad_classifier.onnx` 2,160,544 B sha256 `d45c9159509117940d8a1b76848b0f0bc25945929133bce17ae117009d3a8e96`、`vocab.json` 14,457 B sha256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、`model_meta.json` 710 B sha256 `147f007a17b714c4d0cdc7c569deaed6e2aa55394ebd6a946b3939b6efe224e5`（合计 2,175,711 B）。GitHub Release `model-v5.4.5`（id 499513919，published `2026-12-27T12:12:37Z`；资产 id 952070289/952070557/952070640，digest 与候选一致）；`prepare_release.py` 写入 `update/model.json`（version 5.4.5，publishedAt `2026-12-27T12:11:46Z`，Pages 主源 + gh-proxy/ghproxy.net/GitHub 三镜像）、`THANKS.md`（匿名 ×16，采纳 13 条）与 `ml/artifacts/v5.4.5_release_notes.md`（含本版修复说明）；`--verify-only` OK。仅在线模型热更新，`app/src/main/assets/ai/` 与 ADeona v1.5.8 APK 内置仍为 v5.4.0。`main` 提交 `f9a41ad`；Pages `/update/model.json` 已核验为 v5.4.5，三资产下载大小与 sha256 均与清单一致；本轮 4 个信封 key 已 ack（requested=4, deleted=4），随后拉取复核 `item_count=0`。
- **局限**：v59 的微信群聊/电信提醒/应用更新/Telegram 难例是基于本轮 13 条反馈新写的训练衍生句，覆盖仍有限；微信群聊、电信服务提醒与 App 更新通知的措辞变化可能继续误拦/漏拦；用户标注的 AI豆提醒与 Google Play 更新等标签存在场景争议，本轮按原始标签训练。curated275 召回下降 0.88pp；阈值保持 .75。复现见 `docs/DATASET.md` §11.18。

## 19. v5.4.6 模型更新（候选 A）：2026-12-27/28 反馈 + v60 支付/客服难例（2026-12-29；仅模型更新）

- **背景与数据**：用户 2026-12-29 要求用新版本客户端提交的数据训练。拉取 3 个匿名信封（客户端 1.5.8 / 模型 5.4.5；接收于 2026-12-27T15:46:59Z、2026-12-28T11:35:22Z、2026-12-28T13:52:07Z）：21 条有效行，批内去重 5 条后保留 16 条（3 广告 / 13 正常；误拦正常 13 / 确认广告 3，0 隔离）。其中 1–9 为已训练过的微信「27年“大学生创新训练计划”项目组」技术聊天（批内/跨批重复）；真正新增 7 条：2 条麦当劳促销（¥14.9 麦辣两件套、跨年倒计时板烧/麦辣套餐）与 1 条支付宝「芝麻信用丨先用后付」推广（label 1），以及中国移动【流量查询】详情、支付宝「交易提醒」、美团「准时宝和放心吃已生效」、微信「视讯搬砖队」群通知 4 条误报（label 0）。16 条解密于 `ml/artifacts/user_feedback_20261229/decoded/feedback_round.jsonl`（sha256 `a2ecfe704e827d4d5aacc6e52d3331887dddb672452ef8547348c760dc2bc995`，8,444 B）。
- **标签冲突处理**：新反馈中「中国移动【流量查询】」详情模板标为正常（label 0），与旧反馈中 2 条同模板 label 1（分别来自 local-20261226-b 与 local-20261227，4-gram 相似度约 0.812）冲突。按最新标注优先：保留新 label 0，从训练合并中移除 2 条旧 label 1；旧 `user_feedback_20261227/decoded/feedback_round_all.jsonl` 原文件不改。合并结果 `ml/artifacts/user_feedback_20261229/decoded/feedback_round_combined34.jsonl`（17,676 B，sha256 `6825e34f541a831b30749b0f5bf2d83f41c6714554e2873414d5e0b1fcb1d07b`）：**34 条**（15 广告 / 19 正常；确认广告 12 / 误拦正常 19 / 漏拦广告 3）；byRound local-20261226=6、b=4、c=2、d=3、local-20261227=12、local-20261229=7。明文只保留在本地 gitignore 的解密产物中。
- **补充难例**：`ml/data/hard_cases_v60_20261229.jsonl` 54 行（36 正常 / 18 广告），类别：`wechat_group_notice_normal` 12、`alipay_transaction_notice_normal` 8、`meituan_order_protection_normal` 8、`telecom_usage_info_normal` 8、`mcdonalds_price_promo_ad` 10、`alipay_credit_paylater_ad` 8；`source=feedback_derived_20261229_new`、`group=v60_new_round_20261229`、`style=feedback_blueprint_synthetic`；sha256 `187ba4abe6a1495a585575e0921c3ef0c44e11e1ea6a68d5c7ea260309a6e22e`，manifest `hard_cases_v60_20261229.manifest.json`；脚本 `ml/data/web_ads_20261226/build_v60.py`，来源见 `SOURCES.md`。全部为新写衍生句不含用户原文；只用于训练/可见评估，不进入 locked600/curated275/public holdout。
- **基线 v5.4.5（@0.75）**：新 16 条 R 1.0 / FPR .3077 / AUC .897436（TP3 FP4 TN9 FN0）；4 条误报分数 p_ad .989424/.864120/.921636/.816476；3 条广告 .945131/.961906/.891320 均判对。新增 7 条 R 1.0 / FPR 1.0 / AUC .666667；v60 54 条 R .8889 / FPR .1111 / AUC .986111（TP16 FP4 TN32 FN2）；既有门禁与 v5.4.5 发布一致。
- **训练方法**：从 v5.4.5 候选 A（ONNX sha256 `d45c9159509117940d8a1b76848b0f0bc25945929133bce17ae117009d3a8e96`）warm-start、词表冻结 1,319 token、阈值固定 0.75；在 `data_v5_nodebias` 42,000 行训练集并入 34 条合并反馈 + 全部 hard cases（含 v60 54、v59 64、v58 10、v57 12、v56 34、v55 97 及历史）：extra-train 接收 **1,480 行**（34 反馈 + hard cases；guard 剔除 exact 13 / similar 3），train=60,456、val=4,000；正样本 ×10、负样本 ×14；3 epochs、batch 256、lr 3e-4、weight decay 1e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程；CharTextCNN 538,498 参数；best epoch 3/3，总耗时 455.67 s。单候选 A 直接通过全部自动门禁，门禁与阈值未修改。
- **指标（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：curated275 .9469/.0062/.9983（TP107/FP1/TN161/FN6）；old269 .9450/.0063/.9982（TP103/FP1/TN159/FN6）；locked600 .9082/.0074/.9955（TP178/FP3/TN401/FN18）；publicHoldoutEnglish .8837/0/.9965（TP38/FP0/TN426/FN5）；generatedTest .9522/.0110/.9976（TP2251/FP18/TN1618/FN113）；val .9529/.0144/.9961（TP2086/FP26/TN1785/FN103）；reported-FP 176 行 0 误拦；extraTrainRows 1,462 R .9947/FPR 0/AUC 1.0。**全部自动门禁 PASS**（old275/curated275 R≥.90、FPR≤.02、AUC≥.99；locked600 R≥.85、FPR≤.03、AUC≥.99；publicHoldoutEnglish R≥.85、FPR≤.03、AUC≥.99；generatedTest R≥.90、FPR≤.03、AUC≥.99；接口 `input_ids` int64 [1,160] → `logits` float [1,2]、opset 17 与 4 MiB 资产预算均通过）。复核报告 `ml/artifacts/v5.4.6_candidate_A/v56_eval_report.json`。
- **反馈与难例复核**：新 16 条 16/16（R 1.0 / FPR 0）、合并 34 条 34/34、v60 54/54（FPR 0）、v59 64/64、v58 10/10、v57 12/12、v56 34/34（FPR 0）、v55 97/97、v54 85/85 全对；reported-FP 176 行 0 误拦。由于按最新标注修正了「中国移动流量查询」模板，旧的 `feedback_all29` 视图为 27/29（2 条旧 label 1 现按正常放行，p_ad .0412/.0392）、`feedback_combined16` 15/16、`feedback_new3` 12/13、`feedback_new` 5/6，属于预期的语义修正。上述反馈、v60 与既有难例均进入训练，100% 为拟合/回归验证，不是独立盲测。curated275 R 较 v5.4.5 提升 0.88pp（.9381→.9469），locked600 R 下降 1.53pp、FPR 改善（.0099→.0074），全部门禁仍 PASS。
- **产物与发布**：候选 `ml/artifacts/v5.4.6_candidate_A/`；staging `ml/artifacts/v5.4.6_release_assets/`：`ad_classifier.onnx` 2,160,544 B sha256 `a159e2b0da593c5cf6f308b2e4c3d4b57bdbae27dccb137977bdf342705a800f`、`vocab.json` 14,457 B sha256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、`model_meta.json` 710 B sha256 `5fdd70f7dd44a02563ca88238a6f265924fe64b93aff3d782d37e0f285c99153`（合计 2,175,711 B）。GitHub Release `model-v5.4.6`（id 501172719，published `2026-12-28T16:47:51Z`；资产 id 959668576/959668782/959668927，digest 与候选一致）；`prepare_release.py` 写入 `update/model.json`（version 5.4.6，publishedAt `2026-12-28T16:46:18Z`，Pages 主源 + gh-proxy/ghproxy.net/GitHub 三镜像）、`THANKS.md`（匿名 ×21，采纳 16 条）与 `ml/artifacts/v5.4.6_release_notes.md`（含本版修复说明）；`--verify-only` OK。仅在线模型热更新，`app/src/main/assets/ai/` 与 ADeona v1.5.8 APK 内置仍为 v5.4.0。发布后核验 Pages `/update/model.json` 返回 version 5.4.6，三资产经 Pages 直链下载的大小与 SHA-256 全部一致（存档 `scripts/qa/artifacts/model_web_20261226/pages_546/`）；本轮 3 个反馈 key 已 ack（`requested=3 deleted=3`），复查 fetch 输出 `item_count=0`。
- **局限**：本轮 34 条合并反馈包含按最新标注修正的冲突标签，旧 2 条流量查询 label 1 不再沿用；7 条新增反馈中 4 条为误报，主要覆盖支付/外卖/群通知样式，v60 54 条为合成衍生句，覆盖仍有限；电信流量查询与营销提醒的边界、支付宝/美团服务通知、群通知与促销文案的措辞变化仍可能误拦/漏拦；locked600 召回较 v5.4.5 下降 1.53pp（仍过门禁）；反馈与 v60 均为训练内样本，100% 不代表盲测；阈值保持 .75。复现见 `docs/DATASET.md` §11.19。

## 20. v5.4.7 模型更新（候选 A）：2026-12-29/30 新反馈 + v61 支付/保险/文明办难例（2026-12-30；仅模型更新）

- **背景与数据**：用户 2026-12-30 要求用新数据训练。拉取 4 个匿名信封（客户端 1.5.8 / 模型 5.4.6；接收于 2026-12-29T10:21:55Z、2026-12-30T00:03:52Z、2026-12-30T12:56:39Z、2026-12-30T15:06:42Z）：13 条有效行，批内去重 5 条后保留 8 条（3 条正确广告 + 1 条漏拦广告 + 4 条误报正常；keptByLabel ad4 / normal4；0 隔离）。8 条包括：天津惠民保延期推广、文明办移风易俗短信、中国移动 5G 服务评价链接、Google Play 14 项更新（以上 label 1，前 3 条中文明办为 `missed_ad`、其余 `correct_ad`），以及支付宝交易提醒、微信分享阿尔茨海默病新闻链接、微信 `七倍 api 的量` 聊天、芝麻信用先用后付服务通知（label 0，`false_positive`）。解密文件 `ml/artifacts/user_feedback_20261230b/decoded/feedback_round.jsonl`（sha256 `236e5f3f674f749c762e0e52958a50fc58e8670667e10370b0ad969e9ba383ad`，4,162 B）。
- **去重与标签冲突**：`交易提醒 你有一笔交易，点此查看详情` 为旧合并数据的同标签重复，跳过；`芝麻信用丨先用后付服务已使用 0元下单，确认收货后再扣款，查看详情>` 旧库为 label 1 correct_ad、本轮同文本为 label 0 false_positive，按最新标注优先以新行替换旧行；其余 6 条新样本与替换行共 7 条并入，合并结果 `ml/artifacts/user_feedback_20261230b/decoded/feedback_round_combined40.jsonl`（20,964 B，sha256 `7c3dbbd1a3a28e0d12c6229df8452e2a630a18f4518c4d52417884fff388fe00`）：**40 条**（18 广告 / 22 正常；确认广告 14 / 误拦正常 22 / 漏拦广告 4；byRound local-20261226=6、b=4、c=2、d=3、local-20261227=12、local-20261229=6、local-20261230b=7）。明文只在本地 gitignore 的解密产物中。
- **基线 v5.4.6（@0.75）**：新 8 条 R .75 / FPR .75 / AUC .50（TP3/FP3/TN1/FN1）；逐条：文明办移风易俗 .127742 漏拦，微信分享新闻 .933002、微信聊天 .761604、先用后付服务 .984547 误拦；其余 4 条（天津惠民保 .907745、移动 5G 评价 .873179、交易提醒 .031657、Google Play 14 项 .982835）判对。v61 54 条 R .7083 / FPR .2000 / AUC .884722（TP17/FP6/TN24/FN7）；combined40 R .9444 / FPR .1364 / AUC .962121。
- **补充难例**：`ml/data/hard_cases_v61_20261230.jsonl` 54 行（30 正常 / 24 广告）：`wechat_personal_chat_normal` 12、`wechat_shared_article_normal` 10、`alipay_service_usage_normal` 8（以上 label 0）；`insurance_promo_ad` 8、`civic_campaign_sms_ad` 8、`telecom_survey_ad` 8（以上 label 1）；`source=feedback_derived_20261230_new`、`group=v61_new_round_20261230`、`style=feedback_blueprint_synthetic`；sha256 `a22fc1a69fa954312dc564706501a1bad4dc21d294ce07237cc249933f43a4e7`，manifest `hard_cases_v61_20261230.manifest.json`；脚本 `ml/data/web_ads_20261226/build_v61.py`，来源见 `SOURCES.md`。全部为新写衍生句，不含用户原文；只用于训练/可见评估，不进入 locked600/curated275/public holdout。
- **训练方法**：从 v5.4.6 候选 A（ONNX sha256 `a159e2b0da593c5cf6f308b2e4c3d4b57bdbae27dccb137977bdf342705a800f`）warm-start、词表冻结 1,319 token、阈值固定 0.75；在 `data_v5_nodebias` 训练集并入 40 条合并反馈 + 全部 hard cases（v55 97、v56 34、v57 12、v58 10、v59 64、v60 54、v61 54 及历史）：extra-train 接收 **1,540 行**，guard exact 13 / similar 3；train=61,188、val=4,000；正样本 ×10、负样本 ×14；3 epochs、batch 256、lr 3e-4、weight decay 1e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程；CharTextCNN 538,498 参数；best epoch 2/3，总耗时 438.31 s。单候选 A 直接通过全部自动门禁，门禁与阈值未修改。
- **指标（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：curated275 .9469/.0062/.9985（TP107/FP1/TN161/FN6）；old269 .9450/.0063/.9985（TP103/FP1/TN159/FN6）；locked600 .9337/.0074/.9959（TP183/FP3/TN401/FN13）；publicHoldoutEnglish .9302/0/.9980（TP40/FP0/TN426/FN3）；generatedTest .9611/.0110/.9978（TP2272/FP18/TN1618/FN92）；val .9621/.0133/.9960（TP2106/FP24/TN1787/FN83）；reported-FP 176 行 0 误拦；extraTrainRows 1,516 R .9966/FPR 0/AUC 1.0（TP587/FP0/TN927/FN2）。**全部自动门禁 PASS**（old275/curated275 R≥.90、FPR≤.02、AUC≥.99；locked600 R≥.85、FPR≤.03、AUC≥.99；publicHoldoutEnglish R≥.85、FPR≤.03、AUC≥.99；generatedTest R≥.90、FPR≤.03、AUC≥.99；接口 `input_ids` int64 [1,160] → `logits` float [1,2]、opset 17 与 4 MiB 资产预算均通过）。复核报告 `ml/artifacts/v5.4.7_candidate_A/v56_eval_report.json`。
- **反馈与难例复核**：新 8 条 8/8、合并 40 条 40/40、v61 54/54、v60 54/54、v59 64/64、v58 10/10、v57 12/12、v56 34/34、v55 97/97、v54 85/85 全对；reported-FP 176 行 0 误拦。旧视图含已被最新标注推翻的旧标签：`feedback_new4` 15/16、`feedback_combined34` R .9333（旧芝麻信用 label 1 现按正常放行 p_ad .0252），`feedback_new3` 12/13、`feedback_new` 5/6、`feedback_all29` 27/29 为前几轮 2 条流量查询语义修正的延续；以上反馈与 v61 均进入训练，100% 属于拟合/回归验证，不是独立盲测。
- **产物与发布**：候选 `ml/artifacts/v5.4.7_candidate_A/`；staging `ml/artifacts/v5.4.7_release_assets/`：`ad_classifier.onnx` 2,160,544 B sha256 `c6d16dbf2f40d91491377bef2a7b49f50b837b200225fcff6582c66bce1fb6e1`、`vocab.json` 14,457 B sha256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、`model_meta.json` 710 B sha256 `b406237482103ef0fbca189e096e809e9d871794c8bddbd2396e022667a3ae01`（合计 2,175,711 B）。GitHub Release `model-v5.4.7`（id 504119470，published `2026-12-30T15:21:45Z`；资产 id 972426387/972426910/972427015，digest 与候选一致）；`prepare_release.py` 写入 `update/model.json`（version 5.4.7，publishedAt `2026-12-30T15:19:41Z`，Pages 主源 + gh-proxy/ghproxy.net/GitHub 三镜像）、`THANKS.md`（匿名 ×13，采纳 8 条）与 `ml/artifacts/v5.4.7_release_notes.md`（含本版修复说明）；`--verify-only` OK。仅在线模型热更新，`app/src/main/assets/ai/` 与 ADeona v1.5.8 APK 内置仍为 v5.4.0。发布后核验 Pages `/update/model.json` 返回 version 5.4.7，三资产经 Pages 直链下载的大小与 SHA-256 全部一致（存档 `scripts/qa/artifacts/model_web_20261226/pages_547/`）；本轮 4 个反馈 key 已 ack（`requested=4 deleted=4`），复查 fetch 输出 `item_count=0`。
- **局限**：本轮 40 条合并反馈中有 1 条按最新标注从 label 1 改为 label 0，旧视图的 1 条失败属于预期；新 8 条仅覆盖微信分享/私聊、支付宝服务通知、保险推广、文明办宣传与电信服务评价，v61 54 条为合成衍生句，泛化仍有限；文明办移风易俗等公共宣传短信与商业广告的边界具有主观性，保险/开通/评价邀请等措辞变化可能继续误判；反馈与 v61 均进入训练，100% 不代表盲测；阈值保持 .75。复现见 `docs/DATASET.md` §11.20。
