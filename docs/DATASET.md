# ADeona 数据集说明（v5.3.3 模型 / ADeona v1.5.3 APK 内置）

> **v5.3.3 模型（2026-12-23，候选 K）**：用 `ml/labeled_notifications/train.jsonl` 800 行、既有反馈/难例与 `ml/data/hard_cases_v53_20261223.jsonl` 519 行做 v5.2.0 warm-start 迭代（A–K，候选 K）。K 的 locked600 R/FPR/AUC 为 .8827/.0198/.9892，新留出200 R/FPR/AUC 为 .9500/.0100/.9973；locked600 AUC 差 0.0008 仍未过严格自动门禁。先通过 GitHub Release `model-v5.3.3` 与 `update/model.json` 发布在线模型；ADeona v1.5.0 将 K 三资产内置到 `app/src/main/assets/ai/`。详见 §11.12 与 `docs/MODEL_CARD.md` §12。

> v5.2.0 已手动发布（task-23，2026-12-22 晚–12-23 凌晨）：针对用户新反馈的「刘金宗—九想：卧槽牛逼」等 5 条误拦，新增 `reported_fp_20261223.jsonl`（74 行：5 条原句 + 69 条评估变体）与 `hard_cases_20261223.jsonl`（413 行），做了 5 个候选 A–E；最佳 Pareto 候选 **A** 位于 `ml/artifacts/v5.2_candidate/`，合并 reported-FP 被拦 32→1、该句 p_ad 0.8586→0.0183，但 locked600 自动门禁仍 FAIL（R .7704 / AUC .9727）、curated/old 召回各 −0.9pp。自动门禁仍拒绝发布，lead 在 ADeona v1.4.0 中手动发布 A，App 资产与 `update/model.json` 曾切换到 v5.2.0，门禁与阈值未修改。详见 §11.11。

> v5.1.0 发布（2026-12-22，ADeona v1.3.0 首发、v1.3.1 沿用，手动发布）：在三类反馈（漏拦 / 误拦 / 准确）管线上加入微信误拦难例与反馈 fixture 做 warm-start 微调，并做了 5 个分层重复/学习率实验（A–E）；lead 选定 Pareto 最佳候选 E 位于 `ml/artifacts/v5.1_candidate/`，已集成到 App 并发布 `model-v5.1.0`。locked600 自动门禁仍未通过（R .7857 / AUC .9711），阈值/门禁未修改，trade-off 与发布记录见 `docs/MODEL_CARD.md` §10 与本文 §11.10。

> 版本说明：v5.0 发布定稿 = 候选 **F** 的权重 + 默认阈值 **0.75**（2026-12-22 lead 在 QA 复核后定稿；权重冻结、不再训练）。发布产物在 `ml/artifacts/v5_candidate_final/`，三资产 SHA256 见 `docs/MODEL_CARD.md` §1，`app/src/main/assets/ai/` 三资产与其逐字节一致；最终 APK 已由 lead 构建，assets 不再改动。阈值 0.75 的唯一选择依据是 val（合成+公开 val，4,000 行）F1：0.969514@0.75 vs 0.965047@0.79；锁定 600、公开 holdout、手写 275 未参与阈值选择。`ml/common.py` 的 `DEFAULT_THRESHOLD = 0.75`。v5 的冻结评测集（手写 275、锁定 600、公开 holdout 478、生成 test 4,000）与 v4.1 基准对比见 `docs/MODEL_CARD.md`。**初始 stretch 门禁未全部达到（@0.75：curated275 R 0.946903 / FPR 0.012346 / AUC 0.995029 全部通过；old269 R 0.944954 / FPR 0.0125 通过但 AUC 0.994782<0.995；locked600 R 0.755102<0.90、AUC 0.964677<0.995、关键正常类 chat FPR 0.0517 / courier FPR 0.03125 超 0.03）如实记录，未改测试集、未改数字、未在 locked/holdout 上拟合阈值。** 旧默认 0.79 下的指标保留在 `docs/MODEL_CARD.md` §5 对照表。

## 0. 版本演进与 v5 改动

| 项 | v4.1（旧版 App 内置） | v5 发布定稿（F@0.75） |
|---|---|---|
| 训练数据 | 合成模板 42,000（117 族 / 1,094 模板）+ 手写 275 仅作测试 | 合成模板 38,351 + 公开语料 3,649 = **42,000 train**（165 族 / 1,094 模板；公开语料见 §1–2） |
| 验证数据 | 合成 4,000 | 合成 3,563 + 公开 437 = **4,000 val** |
| 测试数据 | 合成 4,000 留出 + 手写 275 | 合成 4,000 留出（同一集合，未改）+ 手写 275（未改）+ **锁定 600** + **公开 holdout 478** |
| 跨 split 近似去重 | 仅 exact + 对 curated 的 4-gram Jaccard | **所有 split 两两 exact + 4-gram Jaccard < 0.55**（QA-V5-01 修复） |
| 默认阈值 | 0.79 | **0.75**（唯一依据 val F1：0.969514 vs 0.965047；`DEFAULT_THRESHOLD` 已改） |
| 分词/归一化 | CONTRACTS §1.4（Python Unicode 语义） | 不变 |
| 新增工具 | — | 公开语料抓取/清洗 `fetch_public_corpora.py`、`prepare_public_corpus.py`；锁定集 `locked_eval/build_locked.py`；组装 `assemble_v5.py`；App 导出文档导入 `import_user_docs.py` |

v5 的目标是在不改变模型接口与分词契约的前提下，用公开语料 + 更多手写锁定用例 + 模板扩展，检验并提升模型在**非训练分布**文本上的泛化能力。评测结果见 `docs/MODEL_CARD.md`：F@0.75 在公开英文 holdout 与生成 test 上通过门禁（公开英文 R 0.9070 / FPR 0、生成 R 0.9607 / FPR 0.0037），手写 275 通过 stretch 门禁（R 0.9469 / FPR 0.0123 / AUC 0.9950），old269 仅 AUC 差 0.0002 未过，锁定 600 召回/AUC/关键正常类未达 stretch；lead 在 QA 复核后定稿 F@0.75 为发布版，**未修改锁定集、测试集标签或任何数字**，stretch 未达项如实披露。发布阈值 0.75 仅按 val F1 选择（§6）。

## 1. 公开语料（来源、许可、原始文件 SHA256）

原始文件原样保存在 `ml/public_corpora/raw/`，下载/校验脚本 `ml/fetch_public_corpora.py`（`--verify-only` 只校验 SHA256），元数据 `ml/public_corpora/SOURCES.json`。

| 来源 | 主页 | 许可 | 原始文件（sha256） | 原始行数 |
|---|---|---|---|---|
| UCI SMS Spam Collection（Almeida & Hidalgo, 2011；DOI 10.24432/C5CC84） | https://archive.ics.uci.edu/dataset/228/sms+spam+collection | CC BY 4.0（页面明文；https://creativecommons.org/licenses/by/4.0/） | `raw/uci_sms_spam_collection.zip` 203,415 B `1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3`；解压 `raw/uci_sms/SMSSpamCollection` 477,907 B `7d039a24a6083ed9ef0f806ebad56bbb976e3aeb8de05669173bfdc4996c239d` | 5,574（ham 4,827 / spam 747） |
| FredZhang7/all-scam-spam（Hugging Face；卡片元数据 license: apache-2.0） | https://huggingface.co/datasets/FredZhang7/all-scam-spam | Apache-2.0（https://www.apache.org/licenses/LICENSE-2.0） | `raw/fredzhang7_all_scam_spam/junkmail_dataset.csv` 67,208,926 B `cf1bcb8c8e5a0299c3aeb950505aedd3f842c46c45790e42b6b638828a2f2510`；`README.md` | 42,619（is_spam 0: 25,187 / 1: 17,432；绝大多数为英文邮件，中文列含少量中文短句） |

> 许可证证据：UCI 页面原文 “This dataset is licensed under a Creative Commons Attribution 4.0 International (CC BY 4.0) license.”；FredZhang7 的许可取自 Hugging Face 数据集卡片元数据（`license: apache-2.0`，经 hf-mirror API 读取）。**发布/分发模型或数据时请保留上表署名与许可链接**（UCI 要求 CC BY 4.0 署名）。

以下候选因**受限访问或无明确再分发许可**未采用（`ml/public_corpora/raw/spamshield_m_arjun/README.md` 仅为调研留档）：`paulkm/chinese_conversation_and_spam`（卡片 Apache-2.0 但 gated，下载返回 403）、`M-Arjun/SpamShield-Datasets`（CC-BY-4.0 但 gated，中文文件 403）、`hrwhisper/SpamMessage`（无 license）、`reatiny/chinese-spam-10000`、`Olivi-9/Chinese-Spam-Dataset`、`Moricoo/chinese_spam_test`（均无 license）；ModelScope `liyang66688866/Identify_spam_messages` 仅有 README、无数据。

## 2. 公开语料清洗与切分（`ml/prepare_public_corpus.py`）

流程：读原始文件 → 规则清洗 → 跨来源精确去重 → 以“近重复组”为单位按来源+标签分层 80/10/10 切分 → guard 过滤 → 写 `ml/public_corpora/processed/public_{train,val,holdout}.jsonl` + `manifest.json`。

**UCI（英文短信）**：跳过长度 <4 或 >160、含 CJK/假名/谚文、含邮箱、以 Subject/Re/Fwd 开头、拉丁字母占比 <50% 的行；`ham→0`、`spam→1`；spam 按关键词启发式细分 `kind`（`adult` / `prize_or_finance` / `product_or_service_promo` / `other_spam`），ham 记 `normal`。5,574 行 → 清洗后 4,886 行（丢弃：duplicate 392、too_short 12、too_long 254、has_email 6、not_english 24）。

**FredZhang7（筛中文短信式短句）**：只保留长度为 2–160、含 ≥2 个 CJK 字符且 CJK ≥ 0.5×拉丁字母、≥80% CJK 字符属于“常用汉字集”（由合成训练数据中出现频次 ≥5 的字符构成，共 1,218 字）、无邮箱/URL、无假名/谚文的行；label 0 若含促销词则丢弃；label 1 按 `scam_phishing` → `prize_or_lottery` → `finance_or_income` → `solicitation` → `product_or_service_promo` 优先级细分，不确定或“交易/通知口吻但无诱导”的行丢弃。42,619 行 → 清洗后 **89 行**（丢弃：not_chinese 8,523、too_long 33,862、kana_or_hangul 120、rare_char_gibberish 14、label0_with_promo_cue 7、ambiguous_transactional 3、uncertain_spam 1）。

**切分（近重复组为单位，防止同源模板泄漏）**：组键 UCI = 规范化后前 4 个词，FredZhang7 = 规范化后前 10 个非空字符；同组只进同一 split；按 (source,label) 分层；固定种子 20241221；近似重复度量与模型数据管线一致（NFKC+lower+去空白后字符 4-gram Jaccard，阈值 0.55）。清洗后合并 4,975 组，切分结果（kv 断言见 `manifest.json`）：

| split | UCI（ad / normal） | FredZhang7（ad / normal） | 合计（ad / normal） |
|---|---|---|---|
| train | 3,910（451 / 3,459） | 71（21 / 50） | 3,981（472 / 3,509） |
| val | 488（56 / 432） | 9（3 / 6） | 497（59 / 438） |
| holdout（锁定，不参与训练/选模/调阈值） | 469（43 / 426） | 9（3 / 6） | 478（46 / 432） |

**guard 过滤**：public train/val 相对 手写 275 + 锁定 600（exact + 4-gram Jaccard ≥0.55）过滤 → 丢弃 0；public holdout 相对 public train+val + 手写 + 锁定过滤 → 丢弃 19 条近似 train/val 的样本（`guard.drops.holdout_drop_similar_public_trainval = 19`）。处理后文件 SHA256（`manifest.json`）：

| 文件 | 行数 | sha256 |
|---|---|---|
| `public_train.jsonl` | 3,981 | `4d53bdeaeeb6a47809b857de63146cb7535cd436fbf19bdd9c723bd738d824ff` |
| `public_val.jsonl` | 497 | `3840691b4a253cf516b934f2e7c762ba5f8a38076fe2dc801fc6a9949c522c58` |
| `public_holdout.jsonl` | 478 | `52347135ca1d58deb0488a506d8c084509f5d413dccaeba6f912e1ff464d2f2e` |

**标签语义注意**：公开语料的 `spam` 被映射为 1（广告类），但其中包含 `scam_phishing` 等诈骗类短信（UCI spam 以金融/奖品类为主）；对“广告通知分类器”而言这是**高召回优先**的宽松映射。评估报告中 `publicHoldout` 按 `source` 与 `kind` 分层给出指标，避免把诈骗类和营销类混为一谈。

## 3. 手写锁定评测集（`ml/locked_eval/`，600 条）

独立手写的最终验收集，**不参与训练、不参与词表构建、不参与选模、不参与阈值拟合**；只做只读评测与报告。构建脚本 `ml/locked_eval/build_locked.py`（从 `part_*.tsv` 读取制表符 4 列：category / label / lang / text，检查规范化唯一、长度 ≤160，分配 id L0001–L0600）。产物：`locked_cases.json`（sha256 `1fe9996e67fb11446606ba3c32e7b9cbbdd3de725e6866dd9583014c63a731fc`，以 `locked_manifest.json` 为准）、`locked_manifest.json`。

- 合计 **600 条：广告 196 / 正常 404**；语言：zh 493、en 97、zh-Hant 6、ja 4。
- 广告覆盖：`locked_ad_sms` 23、`locked_ad_push` 32、`locked_ad_soft` 20（软广/隐式 CTA）、`locked_ad_member` 12（会员/权益）、`locked_ad_cart` 10、`locked_ad_price` 8、`locked_ad_finance` 8、`locked_ad_edu` 7、`locked_ad_jobs` 7、`locked_ad_live` 6、`locked_ad_food` 6、`locked_ad_health` 5、`locked_ad_tool` 5（工具订阅）、`locked_ad_travel` 5、`locked_ad_en` 37、`locked_ad_minority` 5（繁体 3、日文 2）。
- 正常覆盖：`locked_hardneg` 116（促销词出现在非促销语境：朋友聊优惠、工作投放预算、防骗提醒、会员问答等）、`locked_chat` 58、`locked_bank` 46、`locked_work` 42、`locked_schedule` 39、`locked_service` 36、`locked_otp` 35、`locked_courier` 32；英文 60 条（otp 7 / bank 10 / courier 6 / schedule 7 / work 8 / chat 9 / service 6 / hardneg 7），文言/繁体/日文 5 条。
- 与旧手写 275 的泄漏检查：规范化去重后 exact 0、4-gram Jaccard ≥0.55 碰撞 **0**（最大 0.4203）；`locked_manifest.json` 记录 `legacyTestCount`、`legacyMaxJaccard4`、`legacyCollisionsAtThreshold`、`protocol`。
- 手工复核：196 条广告逐条读过，均为营销/促销/权益/直播/招聘/课程等商业推广（含“免费体验”“直播间领券”“会员抢先看”“橱窗下单”等），2 条边界样本（`团建烤肉…`、`空气炸锅…`）保留并在 MODEL_CARD 局限中注明；未因模型表现修改任何标签。
- 与训练/验证的泄漏检查（由 `assemble_v5.py` 计算，见 §5）：密度 0 对，最大 4-gram Jaccard train 0.4545 / val 0.4141 / test 0.5208（均 <0.55）。

## 4. 生成式数据（v5 模板族）

代码：`ml/template_bank.py`（槽位/品牌/产品/地域词表与 `render`）、`ml/tpl_ads.py`（广告、hard_positive、英文广告）、`ml/tpl_normal.py`（OTP/银行/快递/日程/工作/聊天/服务/系统短信/hard_negative/英文正常）、`ml/template_families.py`（汇总 165 族）、`ml/generate_dataset.py`（按模板 60/20/20 拆分、过滤、采样）。

- v5 新增 48 族、约 180 条模板（总 **165 族 / 1,094 模板**；按模板拆分 train 672 / val 210 / test 210，**同一模板不会跨 split**）：广告侧新增 `sms_v5_*`、`push_v5_*`（订阅/续费、赢回、AI 工具、本地生活、节庆、口语化短句、旅行/教育/金融/餐饮/积分、软性 FOMO）、`hard_positive` 的 `hp_v5_*`（浏览/收藏/习惯）、英文广告 `ead_v5_*`（soft sell、winback、subscription）；正常侧新增英文短信/银行/快递/日程/聊天/工作/hardneg 族，以及 `work_v5_ads_report`（广告投放数据汇报）、`chat_v5_promo_talk`、`service_v5_refund`、`bank_v5_repay`、`schedule_v5_calendar`、`courier_v5_pickup`、`hn_v5_*`（教室/新闻/同事聊岗位/优惠券问答/零售工作/防骗提醒/会员问答）等。
- 模板渲染含槽位随机组合（品牌、产品、价格、折扣、时间、CTA、退订尾、URL、英文句式等），并有 4 类原有增强（ASCII/CJK 间空格、标点、轻量 emoji）与 normal_chat/hard_negative 的冒号→空格风格处理（约 75%）。
- 生成目标 42,000 train / 4,000 val / 4,000 test；过滤与手写 275 的 exact 与 4-gram Jaccard ≥0.55 碰撞、全局去重；每次 `generate_dataset.build(guard_texts=...)` 都会把 冻结 guard 文本（curated 275 + locked 600 + public holdout 478 = 1,353 条）作为禁入索引；v5 组装时模板实例还会再与兄弟 split 做一次互查（见 §5）。
- 生成统计（候选 F 的 `data_v5_nodebias/assemble_report.json` 内 `generatedWithGuards`）：train 42,000（ad 24,711 / normal 17,289，165 族，均长 39.13 字符）、val 4,000（ad 2,392 / normal 1,608）、test 4,000（ad 2,364 / normal 1,636）。过滤计数：rejectedDuplicate 74,156、rejectedCuratedSimilar 1,917、familiesShortBeforeRedistribution 11、colonToSpace 5,526、maxKeptCuratedSimilarity 0.5484。
- **风格增强（`--debias`）**：`ml/augment_style.py` 可对合成广告训练行生成“去表面标记”副本（去【品牌】/品牌前缀/退订尾/URL/末尾 CTA，保留促销线索），用于候选 E；**候选 F 不使用**（`--debias 0`，数据中 `synthetic_debiased` 行数为 0）。E 的实验显示增强副本会抬高正常类误报（locked FPR 0.0198→0.0347）并压低英文公开 holdout 召回（0.8605→0.7907），故最终候选 F 去掉。

## 5. 合并、跨 split 去泄漏与最终 split（`ml/assemble_v5.py`，QA-V5-01 修复）

**修复内容**：此前 `assemble_v5.py` 只对 train/val/test 做了 exact 去重与对 curated/holdout 的过滤，QA-V5-01 发现 train 与 val 有 16 对、train 与 test 有 147 对 4-gram Jaccard ≥0.55 的近似样本（如 test `did you remember to bring the charger?` 与 train `Amy: Did you remember to bring the charger?`，J=0.8788），导致 generated4000 偏乐观。修复后的 `assemble_v5.py`（候选 E/F 均用此版本）：

1. 合成数据由 `generate_dataset.build(guard_texts=curated275 + locked600 + public_holdout478)` 生成（165 族，目标 42,000 / 4,000 / 4,000）。
2. public train 过滤：相对 合成 val/test + curated + locked + holdout（exact + J ≥ 0.55）→ 保留 3,981/3,981。
3. public val 过滤：相对 合成 test + curated + locked + holdout → 保留 497/497。
4. 跨 split 互查（`Guard` 类：exact 键集合 + 4-gram 倒排索引；`filter_rows` 丢弃 exact 与 Jaccard ≥0.55）：
   - test 固定为合成 test 4,000（与之前 v5 A–E 的 generated test **完全同一集合**，便于对照）；
   - val 候选 = 合成 val + public val，先相对 test 过滤（丢弃 0；4497 行，最大 J 0.4254）；若不足 4,000 则从新种子重建补足（本次未触发），shuffle（seed+9001）后取 4,000（丢弃 497）；
   - train 候选 = 合成 train + public train，相对 **test + 过滤后的 val** 过滤：丢弃 exact 0、**sim 223**（最大 J 0.9158），剩 45,758；shuffle（seed+9002）后取 42,000（丢弃 3,758）。
5. （可选）`--debias p` 对合成广告训练行生成去风格副本，经同一 guard 过滤后才加入（候选 E 加 12,863 条；候选 F 不启用）。
6. （可选）`--extra-train user_data/imported.jsonl` 在 guard 过滤后追加（见 §8）。

**最终统计（候选 F 的 `data_v5_nodebias`，`--debias 0`，`assemble_report.json`）**：

| split | 总数 | ad / normal | 来源构成 |
|---|---|---|---|
| train | 42,000 | 23,053 / 18,947 | 合成 38,351 + 公开 3,649（UCI 3,584 + FredZhang7 65） |
| val | 4,000 | 2,189 / 1,811 | 合成 3,563 + 公开 437 |
| test（generated4000） | 4,000 | 2,364 / 1,636 | 合成 4,000（与 v5 A–E 同一 test 集） |

**跨 split 近似对（全部 0 对，exact 0 + ≥0.55 0）与最大 4-gram Jaccard**（`assemble_report.json.crossSplitLeakFree=true`）：

| 对 | exactPairs | similarPairs(≥0.55) | maxJaccard4 |
|---|---|---|---|
| train ↔ val | 0 | 0 | 0.5217 |
| train ↔ test | 0 | 0 | 0.5476 |
| val ↔ test | 0 | 0 | 0.4254 |
| train ↔ curated275 | 0 | 0 | 0.5484 |
| train ↔ locked600 | 0 | 0 | 0.4545 |
| train ↔ publicHoldout | 0 | 0 | 0.5474 |
| val ↔ curated275 / locked600 / publicHoldout | 0 / 0 / 0 | 0 / 0 / 0 | 0.5362 / 0.4141 / 0.4839 |
| test ↔ curated275 / locked600 / publicHoldout | 0 / 0 / 0 | 0 / 0 / 0 | 0.5333 / 0.5208 / 0.1481 |

（旧的 `ml/data/` 是 v4.1 的数据与拆分；v4.1 从未改动的 `ml/test_cases.json`（275 条）仍是 App 侧主评测集。v5 的过程性对照候选 A–E、F@0.79 的目录保留在 `ml/artifacts/v5_candidate_*` 与 `v5_candidate_F`，其报告已随脚本更新 protocol 文案；最终发布口径为 `ml/artifacts/v5_candidate_final/`（F 权重 + 阈值 0.75）。数据文件 `ml/data_v5_nodebias/` 即最终 F 使用的数据。）

## 6. 评测集与评测协议

| 集合 | 行数 | 用途 / 状态 |
|---|---|---|
| `ml/test_cases.json` | 275（269 + v4 追加 6） | 手写主评测集，**不参与训练**；与 v4.1 可直接对比 |
| `ml/locked_eval/locked_cases.json` | 600（ad 196 / normal 404） | 手写锁定验收集，**不参与训练/选模/调阈值** |
| `ml/public_corpora/processed/public_holdout.jsonl` | 478（英文子集 469） | 公开语料锁定 holdout，不参与训练/选模/调阈值；评估报告按 `source` / `kind` 分层 |
| generated test (`ml/data_v5*/test.jsonl`) | 4,000 | 与训练同族不同模板，且与训练/验证无 exact 或 ≥0.55 近似对 |
| val (`ml/data_v5*/val.jsonl`) | 4,000 | 仅用于早停/选模（按 val F1）与发布阈值选择（0.75，按 val F1）；不参与门禁评分 |

- 所有指标由 `ml/evaluate_v5.py` 用**实际发布 ONNX**（`ml/artifacts/v5_candidate_final/ad_classifier.onnx`，与 App assets 逐字节一致）逐条 batch=1、`softmax(logits)[1]` 计算；发布阈值 **0.75**（`DEFAULT_THRESHOLD` 已改为 0.75）是**只按 val F1 选择**的（val @0.75 F1 0.969514 vs @0.79 F1 0.965047）；**不在 locked / holdout / curated 上选阈值**；`threshold_scan.json` 只作诊断，不用于发布阈值。
- 候选 `model_meta.json` 的架构字段由 ONNX 图解析得出（Gather 权重 → embeddingDim；Conv 权重 → channels/kernels），并与 checkpoint 训练参数交叉校验（修复了候选 D 曾写出常量 64/96 的元数据 bug）。
- 报告的 `protocol` 文字：public holdout 的英文子集 = 不含 CJK/假名/谚文且至少 3 个 ASCII 字母的行（`has_cjk()==False and is_english()==True`），中文行单独统计。
- `metrics.json.gates` 同时包含 `old275`（按原始 269 行 curated 口径计算）、`curated275`（现有 275 行口径）与 `locked600`，三者均带 `stretch: true` 标签并如实给出逐项 PASS/FAIL；`allPass` 为 false（old269 AUC 0.994782<0.995、locked600 R 0.755102<0.90 / AUC 0.964677<0.995 / 关键正常类未过），`threshold_scan.json` 中无任何阈值能同时通过全部门禁。`metrics.json.protocol` 明文写出发布阈值 0.75、仅按 val F1 选择、stretch 标签含义、英文 holdout 口径与 batch=1 评定方式；`public_holdout_report.json.protocol` 与实际口径一致（无 CJK/假名/谚文且 ≥3 ASCII 字母；旧候选报告中的 “ASCII-only” 文案已统一，数据未改）。

## 7. 归一化与分词（与 `docs/CONTRACTS.md` §1.4 一致）

`ml/common.py`（训练/导出/验证共用），`TextTokenizer.kt` 与 QA 的 `verify_model.py` 按同一契约独立实现：

1. NFKC 归一化；2. 转小写；3. 空白折叠为单空格并去首尾；4. URL（`\b(?:https?://|www\.)\S+`，IGNORECASE）→ ` <url> `；5. 连续 4+ 位数字 → ` <num> `；6. 再折叠空白；7. 以空格分段，`<url>`/`<num>` 各算 1 个 token，其余按 Unicode 码点切分；8. 截断到 160 个 token，不足补 0；词表外 → 1（`<unk>`）。**Python 默认 Unicode 语义**（不加 `re.ASCII`）：`点击https://x` 中的 `\b` 不成立，不替换；`点击 https://x` 才替换为 `<url>`。特殊 token：`0=<pad> 1=<unk> 2=<url> 3=<num>`。

## 8. 如何用 App 导出的文档继续训练（`ml/import_user_docs.py`）

App 的「记录 / 未拦截」页可把漏拦通知导出为 JSONL（README 有样例），反馈导出（`FeedbackExporter.kt`）也是 JSONL。导入工具把它们统一成训练可用记录并做防泄漏隔离：

```powershell
# 1) 导入 + 校验 + 去重 + 冲突/泄漏隔离；可重复传多个 --missed / --feedback
cd ml
.\.venv\Scripts\python.exe import_user_docs.py `
    --missed  C:\path\to\missed_ad_export.jsonl `
    --feedback C:\path\to\feedback_export.jsonl
# 产物：ml/user_data/imported.jsonl、ml/user_data/quarantine.jsonl、ml/user_data/import_report.json
```

**输入 schema（逐行 JSON 对象）**
- 漏拦文档（`--missed`，schema 见 README）：`text`、`label`（必须为 1）、`source`（必须为 `"missed_ad"`）、`app`、`package`、`score`、`timestamp`、`model_version`、`notification_id`。字段缺失/类型不符 → 计入 skipped 并跳过该行，不崩溃。
- 反馈导出（`--feedback`）：`text`、`label`（0 或 1）、`source` 必须为 `"feedback"`；可选 `app`、`score`、`timestamp`（存在时做轻量类型检查）；无 `package`/`notification_id` 等漏拦字段要求。

**校验与清洗**：逐行解析（坏 JSON 计入 `malformedJson` 并跳过）；只接受 JSON object 且 `source ∈ {missed_ad, feedback}`；必填字段缺失或出现未知字段（`KNOWN_FIELDS` 之外）→ 跳过并记录原因；`text` 去首尾空白、丢弃空串；`label∈{0,1}` 且与 source 一致（missed 必须为 1）；`app`/`package`/`model_version`/`notification_id` 若存在须为字符串或数；`text` 按生产 tokenizer 归一化后以**码点**为单位截断到 ≤160 个 token 单元（超长时保存截断后的归一化文本，计数 `truncatedTo160Units`）。归一化键 = `compact()`（NFKC+lower+去空白，与 4-gram 泄漏扫描同一空间）。

**去重与冲突**：同一规范化键的多行合并为一条（`duplicateRowsMerged` 计数）；组内 `label` 不一致 → 整组丢弃并写入 `quarantine.jsonl`（`reason="label_conflict"`，计 `labelConflictGroupsDropped`）；一致则保留首条（缺失字段不写出）。`--missed` 导出里 `label=0`、空文本、非对象行都会计入 skipped。

**防泄漏**：加载现有 `ml/data_v5*/{train,val,test}.jsonl`、`ml/data/{train,val,test}.jsonl`、`ml/test_cases.json`、`ml/curated_test_cases.json`、`ml/locked_eval/locked_cases.json`、`ml/public_corpora/processed/{public_holdout,public_train,public_val}.jsonl`，对去重后的导入行做 exact 规范化键 + 4-gram Jaccard ≥0.55（`--sim-threshold` 可调，默认 0.55，与 `generate_dataset.SIM_THRESHOLD` 一致）扫描；与任何集合重叠的行（exact 或近似）一律**不进入训练**，写入 `quarantine.jsonl`（`reason="exact_overlap"` / `"similar_to_guard"`，带命中数据集与 Jaccard）并计入 `quarantined`；报告 `quarantine.byDataset` 按来源拆分。因为扫描覆盖所有现有 test/val/train/locked/curated/holdout，导入样本只保留真正“新”的文本。

**产物**：`ml/user_data/imported.jsonl`（字段：`text`、`label`、`source`、`feedback_class`（`missed_ad` / `false_positive` / `correct_ad`）、`category`（`user_missed_ad` / `user_feedback`）、`origin="user"`、`split="train"`、可选的 `app`/`package`/`score`/`timestamp`/`model_version`/`notification_id`）、`ml/user_data/quarantine.jsonl`、`ml/user_data/import_report.json`（`counts`：`totalLines`/`valid`/`malformedJson`/`skipped`/`truncatedTo160Units`/`uniqueNormalized`/`duplicateRowsMerged`/`labelConflictGroupsDropped`/`afterDedup`/`quarantined`/`imported`；`skippedByReason`、`skipExamples`、`dedup`、`quarantine`、`guardsScanned`、`imported.bySource/byLabel/byClass`、`outputs` 三个文件的路径/行数/SHA256、`nextCommand`）。三类反馈对应关系：漏拦 `source="missed_ad", label=1`；误拦 `source="feedback", label=0`；准确 `source="feedback", label=1`（`feedback_class` 三者依次为 `missed_ad` / `false_positive` / `correct_ad`）。

**自测**：`import_user_docs.py --self-test`（临时目录造假文档，不触碰正式数据）——21 项断言全部 PASS：坏 JSON/非对象/缺字段/空文本/非法 label/漏拦 label=0 均跳过；超长截断到 160 单元；重复合并；标签冲突整组丢弃；与 locked 重叠行被隔离；导入行非空、长度 ≤160、无 guard 重叠、来源正确、三类（missed_ad / false_positive / correct_ad）`feedback_class` 与 `report.imported.byClass` 正确、报告与隔离文件写出。

**把 imported.jsonl 混入下一轮训练（一条命令，保持 split 与 locked 测试不变）**：

```powershell
cd ml
.\.venv\Scripts\python.exe assemble_v5.py --out-dir data_v5_next --debias 0 `
    --extra-train user_data/imported.jsonl
# 重新训练（以候选 F 配置为例，输出到新目录，不覆盖旧候选）
.\.venv\Scripts\python.exe train.py --data-dir data_v5_next --out-dir artifacts\v5_work_next `
    --epochs 10 --threads 8 --patience 4 --label-smoothing 0.05 --token-dropout 0.25 `
    --embed-dim 128 --channels 160 --dropout 0.35
.\.venv\Scripts\python.exe export_onnx.py --checkpoint artifacts\v5_work_next\best_model.pt `
    --vocab artifacts\v5_work_next\vocab.json --out-dir artifacts\v5_export_next `
    --assets-dir artifacts\v5_candidate_next --asset-format fp32
.\.venv\Scripts\python.exe evaluate_v5.py --candidate-dir artifacts\v5_candidate_next `
    --work-dir artifacts\v5_work_next --threshold 0.75 --version 5.1.0 --gen-test-dir data_v5_next
```

`assemble_v5.py --extra-train` 的语义：imported 行在 guard 过滤后追加到训练集（不再重采样到 42,000；`train` 变成 42,000 + 保留的 imported 行，重复导入同一文件则 `droppedExact` 递增、不会重复加入）；每行仍需通过 exact + ≥0.55 Jaccard 对 冻结 guard（curated/locked/holdout）、val、test 以及当前训练集键的检查；报告 `extraTrain` 字段给出 `files`（路径/行数）、`added`、`droppedExact`、`droppedSimilar`、`examples`。`test`、`val`、`locked600`、`curated275`、`public holdout` 均不变。**不要在 `import_user_docs.py` 的 `--out-dir` 中输出到 `data_v5/` 等既有 split 目录**；建议用新的 `data_v5_next` 目录，训练/导出/评估都写到独立 `*_next` 目录，评估通过门禁后再由 lead 切换 App 资产。

## 9. 复现命令（v5，PowerShell 7，目录 `ml/`）

```powershell
$py = ".\.venv\Scripts\python.exe"

# 公开语料：下载/校验原始文件（已存在则校验 SHA256；--verify-only 只校验）
& $py fetch_public_corpora.py --verify-only
# 手写锁定集：从 part_*.tsv 重建 locked_cases.json / locked_manifest.json
& $py locked_eval\build_locked.py --strict
# 公开语料清洗、按近重复组切分、guard 过滤 → public_corpora/processed/*
& $py prepare_public_corpus.py
# 合成数据 + 公开数据合并、跨 split 去泄漏（可选 --debias / --extra-train）
& $py assemble_v5.py --out-dir data_v5_nodebias --debias 0
# 训练（候选 F 配置）
& $py train.py --data-dir data_v5_nodebias --out-dir artifacts\v5_work_F `
    --epochs 10 --threads 8 --patience 4 --label-smoothing 0.05 --token-dropout 0.25 `
    --embed-dim 128 --channels 160 --dropout 0.35
# 导出 FP32 ONNX（int8 仅留作实验产物；输出到新目录，不覆盖已冻结的发布产物，也不触碰 app assets）
& $py export_onnx.py --checkpoint artifacts\v5_work_F\best_model.pt --vocab artifacts\v5_work_F\vocab.json `
    --out-dir artifacts\v5_export_F2 --assets-dir artifacts\v5_candidate_F2 --asset-format fp32
# 发布评测口径（batch=1，发布阈值 0.75，生成 test 来自 data_v5_nodebias）→ metrics.json / threshold_scan.json / locked_eval_report.json / public_holdout_report.json / model_meta.json
& $py evaluate_v5.py --candidate-dir artifacts\v5_candidate_F2 --work-dir artifacts\v5_work_F `
    --threshold 0.75 --version 5.0.0 --gen-test-dir data_v5_nodebias
# 导入工具自测
& $py import_user_docs.py --self-test
```

（`ml/artifacts/v5_candidate_final/` 是 lead 用上述 `evaluate_v5.py --threshold 0.75 --version 5.0.0 --gen-test-dir data_v5_nodebias`（候选目录 `v5_candidate_F2`、`v5_work_F`）生成的发布目录，7 个文件的 SHA256 见 `docs/MODEL_CARD.md` §1；App 已切入该版，assets 不再改动，复现请写新目录。v4.1 的原始流程 `generate_dataset.py` / `train.py` / `export_onnx.py --asset-format fp32` / `evaluate.py` 仍可复现旧资产，命令见 `docs/MODEL_CARD.md` 的 v4.1 章节与 `ml/README.md`。）

## 10. 已知数据偏差与局限

- **公开中文数据极少**：可再分发且可用的公开中文短文本只有 FredZhang7 的 89 行，且多为短语；中文广告泛化仍主要靠合成模板 + 手写集，模型在锁定集上的软广召回低（见 MODEL_CARD）。
- **公开英文测试集很小且偏长**：holdout 478 行中英文 469 行（其中广告 43 行），UCI 平均长度约 130 字符，远长于合成句（约 39 字符）；1 个样本的召回波动约 2.3 个百分点，指标置信区间宽。
- **标签映射**：公开语料 spam→ad 把诈骗/钓鱼类也归为 1；筛掉的 8,523 行中文里绝大多数是英文/非中文；FredZhang7 含大量日文假名行（丢弃 120）。
- **合成风格偏差**：合成广告仍以“品牌 + 折扣 + CTA + 退订/URL”骨架为主；锁定集实测（候选 C 训练前）合成广告表面标记比例：`【品牌】` 39.1% vs 锁定 12.8%、退订尾 13.5% vs 8.2%、点击类 CTA 31.6% vs 7.7%。去风格增强（E）降低了表面标记比例但引入 FPR/英文召回副作用，最终候选 F 未采用——这是当前软广泛化不足的主要原因之一。
- **锁定集为手写，不等于真实设备流量**：600 条由作者按“自然通知口吻”手写并人工复核（196 广告），可能仍与真实 App 推送有分布差异；繁体/日文各 3–4 条，仅作冒烟观察。
- **模板族与手写测试的语义边界**：`hp_*`（hard_positive）营销语气较软（如“你收藏的……降价了”“今晚直播”），与正常内容更新类通知接近，属于模型最难区分的区域；相关标签人工确认过，不构成标注错误。

## 11. 用户反馈数据与定时重训流水线（task-11，v5.0.0 之后；task-18 扩展为三类反馈）

本节描述 v5.0.0 发布后新增的“用户一键反馈 → 加密上传 → GitHub Actions 定时重训 → 门禁 → 发布”闭环。**当前状态：代码/工作流已落盘并通过本地 smoke（合成加密反馈包）；GitHub Actions 已真实运行过 KV 拉取与“样本不足跳过重训”分支（不 ack、不发布）。自动门禁尚未产出可发布版本；App 内置模型 v5.2.0 A 为 lead 在 v1.4.0 手动发布（v5.1.0 E 在 v1.3.0 首发、v1.3.1 沿用，见 §11.10–§11.11 与 `docs/MODEL_CARD.md` §10–§11），自动门禁口径未改动。** task-18 起反馈行支持三类（漏拦 / 误拦 / 准确），并新增微信误拦难例回归集与 v5.1.0 候选。

### 11.1 数据来源与隐私承诺

- 反馈行来自 ADeona App 里用户**主动**标记的通知，分三类：
  - **漏拦**（`source="missed_ad", label=1`）：“未拦截列表”中标记为漏拦的通知；
  - **误拦**（`source="feedback", label=0`）：用户对被拦截通知标记“其实不是广告”；
  - **准确**（`source="feedback", label=1`）：用户确认被拦截通知确实是广告（反馈导出中的 `CORRECT`）。
  App **绝不自动上传**任何通知内容。
- 上传需要用户显式同意（客户端 payload 顶层 `consent:true`），内容经 Worker 用 AES-256-GCM 加密后才进入仓库 `feedback/inbox/`。
- 仓库只保存**密文信封**及消费后的迁移；训练用明文（`ml/data/feedback_round.jsonl`）只存在于 CI 运行期，已由 `ml/.gitignore` 排除，不提交；统计文件 `ml/artifacts/feedback_round_stats.json` 不含任何通知原文。被隔离的行同样只在运行期本地产物中保留。
- 上传者昵称由客户端记录（去掉控制字符/首尾空白，空白记为“匿名”，≤32 个 Unicode 码点），仅用于累计感谢名单 `THANKS.md`，**不进入训练行**；匿名只显示匿名合计条数，不区分个人。

### 11.2 加密信封与明文 Schema（与 backend-ops Worker 对齐）

路径 `feedback/inbox/<yyyy>/<id>.json`，`id = yyyyMMdd-HHmmss-xxxxxx`（UTC，6 位随机小写 hex）。文件为 UTF-8 JSON 信封：

```json
{"v":1,"id":"20261222-031500-a1b2c3","alg":"A256GCM","iv":"<base64 12B>","data":"<base64 ciphertext||16B tag>"}
```

- `FEEDBACK_AES_KEY`（GitHub Actions secret）：标准 base64（带 padding）解码后必须 32 字节；`iv` 为 12 随机字节；AAD 为 ASCII `adeona-feedback-v1`；Python `cryptography` 的 `AESGCM(key).decrypt(iv, data, aad)` 正好匹配 `data = ciphertext || tag`。信封键严格为 `{v,id,alg,iv,data}`，`v=1`、`alg="A256GCM"`。
- 解密后明文：`{schema:"adeona-feedback-v1", uploader, clientVersion, modelVersion, receivedAt(ISO-8601 UTC), lines:[{text, label:1, source:"missed_ad", app?, package?, score?, timestamp?, model_version?, notification_id?}]}`（旧版仅含漏拦行）；task-18 起每行还可为误拦 `{text, label:0, source:"feedback"}` 或准确 `{text, label:1, source:"feedback"}`，旧信封（仅 `missed_ad/label=1`）保持兼容。`lines` 至少 1 行、最多 2000 行；`text` 非空且 ≤4000 Unicode 码点；未知字段丢弃。`consent` 只在客户端→Worker 的请求里，不在信封明文中。

### 11.3 消费：`ml/consume_feedback.py`

```powershell
$env:FEEDBACK_AES_KEY = '<base64 32B>'
& $py consume_feedback.py --inbox-dir ..\feedback\inbox --processed-dir ..\feedback\processed `
    --quarantine-dir ..\feedback\quarantine --out-dir data --stats-out artifacts\feedback_round_stats.json --min-samples 20
& $py consume_feedback.py --self-test
```

流程：读取 inbox 所有 `.json` → 校验信封（严格键集/alg/base64/AESGCM/明文 schema/uploader/lines）→ 每行校验文本/标签/来源：`missed_ad` 必须 `label=1`，`feedback` 必须 `label∈{0,1}`（`feedback`+0 为误拦、`feedback`+1 为准确拦截）；非法/未知行不进入本轮训练并计入统计（`invalidLineReasons`）→ 归一化去重：同规范化文本合并，**同文本不同 label 视为标签冲突，整组丢弃并写入隔离文件**（`label_conflict`）→ 与 `data_v5*/data*` 的 train/val/test、`test_cases.json` / `curated_test_cases.json`（275）、`locked_eval/locked_cases.json`（600）、`public_corpora/processed/public_{train,val,holdout}.jsonl` 以及**历史轮次 `feedback/processed/**` 信封（运行时解密）**做精确 + 4-gram Jaccard ≥ 0.55 的泄漏扫描；命中即隔离。消费时文本按生产 tokenizer 单位截断到 ≤160。训练行保留 `source`/`label`/`feedback_class` 与可选元数据，**不含 uploader**。

| 退出码 | 含义 | 副作用 |
|---|---|---|
| 0 | 本轮可用新样本 ≥ `--min-samples`（默认 20） | 写 `ml/data/feedback_round.jsonl`、`ml/data/feedback_round_quarantine.jsonl`、`ml/artifacts/feedback_round_stats.json`；有效信封移到 `feedback/processed/<round>/<yyyy>/<id>.json`，解不开/schema 违法的信封移到 `feedback/quarantine/<round>/...`（保留原相对路径） |
| 10 | 可用新样本不足或 inbox 为空 | 写 stats（`eligible:false`），**不移动** inbox 文件、**不写**训练文件；CI 优雅结束，等下一轮累积 |
| 2 | 缺少/非法 `FEEDBACK_AES_KEY` 等配置错误 | 不出候选、不移动 |

`feedback_round_stats.json` 含 round、`eligible`、`exitCode`、总行数、按原因计数（跳过/重复/标签冲突/隔离及对应数据集）、按反馈类别（`byClass.valid` / `byClass.kept`：`missed_ad` / `false_positive` / `correct_ad`）、`keptByLabel`（`ad` / `normal`，标签冲突是跨 label 组的，冲突组不进入 kept）以及 `uploaders`（上传者、`uploadedLines`、`keptLines`）与 `anonymous` 汇总，不含通知原文。

### 11.4 重训与门禁：`ml/retrain_from_feedback.py`

```powershell
& $py retrain_from_feedback.py --baseline-dir ..\app\src\main\assets\ai `
    --feedback data\feedback_round.jsonl --data-dir data_v5_nodebias `
    --out-dir artifacts\release_candidate --work-dir artifacts\release_work --epochs 3 --threads 4
```

- 基线：读取 `--baseline-dir`（默认 App 资产 v5.0.0，阈值 0.75）的 ONNX 权重与词表，**从基线 ONNX warm-start 加载权重并冻结词表**（保持 1319 token、`embeddingDim 128 / channels 160 / kernels 2,3,4,5`），在 `data_v5_nodebias` 全量训练数据上并入本轮反馈微调（`--extra-train-repeat 10`；反馈行与 `ml/data/hard_cases_*.jsonl` 难例文件会自动作为额外训练行，重复路径按解析后路径去重；所有额外行仍经 `train.py` 的内置 guard 再次筛除与 val/test/curated/locked/holdout/reported-FP 评估变体重复或相似的行，同文本不同标签按冲突剔除）。默认 epochs 3、lr 3e-4、patience 2、batch 256、label-smoothing 0.05、token-dropout 0.25、dropout 0.35。
- 版本：默认把基线版本 patch +1（5.0.0 → 5.0.1；可用 `--version` 指定且须大于基线）。
- 导出：仅 FP32 ONNX（int8 量化产物删除），opset 17，接口 `input_ids int64 [1,160] → logits float [1,2]`。
- 门禁（**任一不达标 → exit 3，不发布**；`--allow-gate-failure` 仅供 smoke）：

| 数据集 | 条数 | Recall ≥ | FPR ≤ | AUC ≥ |
|---|---|---|---|---|
| old275（curated275 `test_cases.json`；old269 子集同步校验） | 275 / 269 | .90 | .02 | .99 |
| 锁定集 `locked_cases.json` | 600 | .85 | .03 | .99 |
| 公开英文 holdout（`public_holdout.jsonl` 中无 CJK/假名/谚文且 ≥3 ASCII 字母） | 469 | .85 | .03 | .99 |
| 生成测试 `data_v5_nodebias/test.jsonl` | 4000 | .90 | .03 | .99 |

  另检查量化算子为空、opset ≤ 17、输入输出类型/形状、三件套 ≤ 4 MB。阈值固定沿用基线 0.75，**不**在锁定/holdout 上重新选阈值。
- 产物：`ml/artifacts/release_candidate/{ad_classifier.onnx, vocab.json, model_meta.json, metrics.json, gate_report.json}`；task-18 起同一流程另写 `threshold_scan.json`（0.40–0.95 步长 0.01，全部 56 点的各数据集指标与门禁布尔，**仅信息性、不用于选阈值**）与 `reported_fp_report.json`（`ml/locked_eval/reported_fp_*.jsonl` 回归集：每条 `baselineProb`/`candidateProb`/`baselineBlocked`/`candidateBlocked`/`fixed`/`regressed`，以及 originals/variants/byGroup 汇总）。工作目录 `ml/artifacts/release_work/`（`best_model.pt`、`train_history.json`、`export_info.json`）。`model_meta.json` 沿用基线结构（`name` 沿用基线值、`quantization:"fp32"`、`threshold` 沿用基线 0.75，更新 version/modelSha256/sizeBytes/metrics）。
- 已知门禁现状：v5.0.0 基线 F @0.75 在锁定集为 R .7551 / FPR .0288 / AUC .9647，**R 与 AUC 未达标**。因此目前真实触发流水线会落入“门禁失败”分支（开/更新 issue、不发布），符合保护设计；要真正发布新模型，需要先提升锁定集泛化（补反馈数据/改模型）或由 lead 调整门禁口径。**v5.1.0 最终 E（task-20，合成反馈 fixture + 难例）在锁定集为 R .7857 / FPR .0173 / AUC .9711，R 与 AUC 仍未达自动门禁，因此自动流水线不会发布它；lead 在 v1.3.0 中手动发布 E（v1.3.1 沿用），门禁与阈值未改动**（见 §11.10 与 `docs/MODEL_CARD.md` §10）。

### 11.5 发布：`ml/prepare_release.py`（别名 `ml/publish_model.py`）

全部门禁通过后才执行：

```powershell
& $py publish_model.py --candidate-dir artifacts\release_candidate --assets-dir ..\app\src\main\assets\ai `
    --update ..\update\model.json --thanks ..\THANKS.md --stats artifacts\feedback_round_stats.json `
    --repo kaixuanjun/ADeona --tag model-v5.0.1
& $py prepare_release.py --verify-only --candidate-dir artifacts\release_candidate `
    --assets-dir ..\app\src\main\assets\ai --update ..\update\model.json
```

- 复制三件套到 `--assets-dir`（默认 `app/src/main/assets/ai/`；仅在线模型更新时也可指定 staging 目录）；写 `update/model.json`：`{version, publishedAt, files:{ad_classifier.onnx|vocab.json|model_meta.json:{url:"https://adeona-feedback.pages.dev/update/assets/model-v<ver>/<file>", mirrors:["https://gh-proxy.com/https://github.com/kaixuanjun/ADeona/releases/download/model-v<ver>/<file>", "https://ghproxy.net/https://github.com/kaixuanjun/ADeona/releases/download/model-v<ver>/<file>", "https://github.com/kaixuanjun/ADeona/releases/download/model-v<ver>/<file>"], sha256, sizeBytes}}}`（2026-12-26 起与线上 v5.4.x 清单一致，主源走 Pages 白名单代理，镜像按 gh-proxy → ghproxy → GitHub 回退）；幂等追加 `THANKS.md`（`感谢本轮数据贡献者：<昵称> ×N、匿名 ×M`，每个上传者列出，同版本区块已存在则不重复追加）；生成 `release_notes.md`（指标、变更、感谢；反馈计数/类别与训练轮次从 `metrics.json` 读取）。
- `update/model.json` 初版（bootstrap）：`version 5.0.0`，指向 Release `model-v5.0.0` 上的当前三件套（sha256/size 与 MODEL_CARD §1 一致）。该 URL 生效的前提是仓库确实创建并上传了 `model-v5.0.0` Release 的三件套；若仓库尚未建该 Release，需要先创建。

### 11.6 Worker KV 拉取与确认（task-14，`ml/fetch_feedback.py`）

反馈 Worker（`server/feedback-worker`，backend-ops 维护）把新信封暂存在 KV；仓库只负责拉取、审计与训练。拉取/确认协议如下：

- 端点与鉴权：`FEEDBACK_EXPORT_URL`（GitHub Actions secret；可为 base `https://host` 或完整 `https://host/v1/export`，脚本自动补 `/v1/export`，确认用同源 `/v1/ack`；不读 `update/config.json`）与 `FEEDBACK_EXPORT_TOKEN`（Actions secret，请求头 `Authorization: Bearer <token>`）。
- `GET /v1/export`：无 cursor，仅 `limit`（默认 100，最大 500）；响应 `{items:[{key, envelope}]}`，`envelope` 为 JSON 对象，`key` 恒为 `inbox:<yyyyMMdd-HHmmss-xxxxxx>`；脚本据此把信封写入 `feedback/inbox/<yyyy>/<id>.json`（`yyyy` 取 id 前 4 位）。与仓库现有 inbox 文件内容相同则跳过重写；该 id 已存在于 `feedback/processed/**` 或 `feedback/quarantine/**`（更早已成功 push、仅 ack 丢失）则不再写回 inbox，而是写入单独的 `--consumed-keys-out` 文件，由 workflow 在 fetch 后立即确认。
- `POST /v1/ack`：请求体严格 `{"keys":[...]}`（仅接受 `inbox:<id>`）；成功返回 200 `{ok:true,deleted:N}`，重复/已不存在的 key 幂等；非法 key 400 `invalid_ack_key`，非数组 400 `invalid_ack_body`。
- `ml/fetch_feedback.py` 模式：
  - 默认（不带 `--no-ack`）：拉取写入 inbox 后立即 ack 本轮 keys；
  - `--no-ack --keys-out FILE`：只拉取，把仍需本轮成功才能确认的 keys 以**纯 JSON 数组**写入 `FILE`（例如 `["inbox:20261222-110000-ab12cd"]`，无外层对象），供成功路径稍后确认；不带 `--consumed-keys-out` 时兼容旧行为，历史 keys 也并入 `FILE`；
  - `--no-ack --keys-out FILE --consumed-keys-out FILE2`：`FILE` 只写新/staged keys；`FILE2` 写 ids 已存在于 `processed/**` 或 `quarantine/**` 的历史 keys，可在 consume 前安全确认（内容已有更早成功 push）；两个文件均为纯 JSON 数组；
  - `--ack-only --keys-file FILE`：读取 keys 文件调用 `/v1/ack`（幂等，可重复调用）。
- `ml/fetch_feedback.py --self-test` 使用本地 127.0.0.1 mock HTTP 服务覆盖鉴权、limit、no-ack、processed 历史 keys 分流与提前 ack、legacy 合并输出、幂等 ack、别名 URL、冲突不覆盖不 ack、错 token/缺 URL（41 项检查全 PASS），不会访问真实 KV。
- **workflow 的 ack 时机（防丢数据，防饥饿）**：`fetch --no-ack --keys-out fetched_keys.json --consumed-keys-out fetched_consumed_keys.json` → `ack-only --keys-file fetched_consumed_keys.json`（仅历史已消费 keys，立即确认）→ `consume_feedback.py` → `retrain_from_feedback.py` → release + commit/push 成功 → `ack-only --keys-file fetched_keys.json`（仅本轮新 keys）。出现以下任一情况均**不确认本轮新 keys**，KV 保留到下一轮：consume exit 10（<20 条新样本，inbox 原样保留）、retrain 门禁失败（exit 3）、consume/retrain 异常、git push 失败。历史 keys 已在更早成功轮次落盘为 processed/quarantine，提前确认只清理丢失 ack 的重复项，避免其占满导出 limit 使新 key 饥饿。push 的 ack 步骤依赖前序步骤成功（GitHub Actions 默认 `success()`），不会在失败或取消的运行中执行；若 push 成功但 ack 失败，下轮会重拉同批 keys，其中已落盘的命中历史而经 `fetched_consumed_keys.json` 立即幂等确认，不会重复提交训练文件。
- **解密失败/schema 非法信封不在 fetch 阶段自动 ack**：避免 `FEEDBACK_AES_KEY` 配置错误（但 key 形式合法）时批量误删有效反馈；这类信封仍写入 inbox，由 `consume_feedback.py` 校验并移入 `feedback/quarantine/<round>/` 留审计。长期存在大量无效项会导致持续 exit 10，属已披露的已知风险（见 §11.9 与 `docs/MODEL_CARD.md` §8）。

### 11.7 GitHub Actions：`.github/workflows/retrain-model.yml`

- 触发：`schedule: cron "23 3 * * 1"`（每周一 UTC 03:23 低峰）+ `workflow_dispatch`（输入 `min_samples` 默认 20、`epochs` 默认 3、`threads` 默认 4）。
- 权限：`contents: write`、`issues: write`；concurrency 串行 `retrain-model`。
- 需要仓库 secrets：`FEEDBACK_AES_KEY`（base64 32 字节，解密反馈）、`FEEDBACK_EXPORT_URL`（KV 导出地址，base 或完整 `/v1/export`，见 §11.6）、`FEEDBACK_EXPORT_TOKEN`（export/ack 的 Bearer token）；`GITHUB_TOKEN` 由 Actions 提供。
- 步骤：checkout（`fetch-depth: 0`）→ Python 3.11 → 安装 CPU torch（`--index-url https://download.pytorch.org/whl/cpu`）+ `ml/requirements-ci.txt`（onnx、onnxruntime、numpy、protobuf、cryptography）→ fetch（`fetch_feedback.py --no-ack --keys-out <keys> --consumed-keys-out <consumed-keys>`；无新项时为空数组继续）→ ack-only 历史 keys（`fetch_feedback.py --ack-only --keys-file <consumed-keys>`，ids 已在 processed/quarantine，先清理丢失的 ack）→ consume（exit 10 → 不确认新 keys、写 step summary 并优雅结束；其他非 0 失败）→ retrain（exit 3 = 门禁失败不计 workflow 失败，后续走 issue 分支、不 ack）→ 渲染 summary/issue 正文（`ml/ci_summary.py`）→ 门禁失败：`gh issue list/comment/create` 创建或更新标题含“自动重训门禁未通过”的 issue 并 `exit 1` → 通过：`prepare_release.py` + `--verify-only` → `gh release create model-v<ver>`（已存在则 `gh release upload --clobber`，`--notes-file`）→ `git add -A feedback app/src/main/assets/ai update/model.json THANKS.md`、commit `[skip ci]`、`git pull --rebase` + push（3 次重试）→ 成功 push 后 `fetch_feedback.py --ack-only --keys-file <keys>` 确认本轮新 keys → 上传运行报告 artifact（stats/logs/metrics/gate_report/release_notes/train_history）。
- 明文反馈文件与 logs 不提交；artifact 中的 `ml/artifacts/feedback_round_stats.json` 不含原文。

### 11.8 本地 smoke（不污染正式资产）

```powershell
& $py smoke_feedback_pipeline.py
```

在临时目录构造 App 导出 JSONL + 合成密钥加密信封（含漏拦、误拦、准确三类行），依次走 import_user_docs → consume（含三类计数、历史轮次去重、坏信封隔离、隔离行不进训练）→ 子集数据 1 epoch warm-start 重训 → 导出 → 门禁评估（子集 + `--allow-gate-failure`）→ prepare_release 到临时目录（manifest/THANKS/release_notes/verify）→ ci_summary；并校验 `app/src/main/assets/ai` 三件套哈希前后不变。**2026-12-22 本地实跑 23 项检查全部 PASS（37.0 s）**。

### 11.9 当前完成度

| 项 | 状态 |
|---|---|
| `consume_feedback.py`（解密/校验/三类去重/隔离/exit 10/审计迁移） | 已实现；`--self-test` 24 项 PASS（含三类与标签冲突） |
| `train.py` 扩展（`--vocab` / `--init-from-onnx` / `--extra-train-repeat` / 分层 `--extra-train-repeat-pos/--extra-train-repeat-neg` / 冲突剔除） | 已实现，向后兼容 |
| `retrain_from_feedback.py`（三类统计、warm-start、版本递增、FP32、门禁、meta/metrics、threshold_scan、reported_fp_report；task-23 起默认合并全部 `reported_fp_*.jsonl`） | 已实现；smoke 全流程通过 |
| `prepare_release.py` / `publish_model.py` / `ci_summary.py` | 已实现 |
| `.github/workflows/retrain-model.yml` | 已合入 fetch/ack 步骤并通过本地 YAML/bash 语法检查；2026-12-22 已在 GitHub Actions 真实运行 KV 拉取/样本不足跳过重训分支（未 ack、未发布） |
| `fetch_feedback.py`（Worker KV export / ack） | 已实现；`--self-test` 41/41 PASS；接口与 §11.6 对齐（含历史 keys 分流提前 ack） |
| `update/model.json` 初版 / `THANKS.md` | 已生成 |
| 真实加密反馈 → 发布新模型 | **已发生**：2026-12-25/26 用户反馈 4 信封 6 行 + 97 行公开蓝本难例 → 候选 B 通过全部自动门禁并发布为 v5.4.1（`model-v5.4.1`），见 §11.14 |
| v5.1.0（task-18 / task-20：三类反馈 + 微信误拦难例 + 分层重复实验 A–E） | 选定 Pareto 最佳 E，**lead 手动发布随 v1.3.0**；locked600 自动门禁仍未过，见 §11.10 与 MODEL_CARD §10 |
| `build_v52_hard_cases.py`（task-23：新误拦回归集 + 通用聊天格式难例 + 结构化软广正例） | 已实现；`--self-test` PASS；生成 `reported_fp_20261223.jsonl` 74 行 / `hard_cases_20261223.jsonl` 413 行 / manifest |
| v5.2.0（task-23：修复「刘金宗—九想：卧槽牛逼」误拦，候选 A–E） | 最佳 Pareto 候选 A 位于 `ml/artifacts/v5.2_candidate/`；locked600 自动门禁仍 **FAIL**（R .7704 / AUC .9727）→ 自动门禁不发布；lead 在 v1.4.0 手动发布 A 并切到 App 资产/`update/model.json`/`model-v5.2.0`，见 §11.11 与 MODEL_CARD §11 |

### 11.10 v5.1.0 候选迭代（task-18 / task-20；E 已由 lead 在 v1.3.0 手动发布，v1.3.1 沿用）

**背景与复现**：用户报告微信正常消息「我去牛逼」「你是独立使用dpsk做的吗」被误拦截。用当前 App 资产 v5.0.0（FP32 ONNX，`Scorer` batch=1，阈值 0.75）复现：原句 **p_ad = 0.118436 / 0.082788**，都远低于 0.75，当前权重本身不会拦截；标点/标题变体中最高约 0.166（如「微信 你是独立使用dpsk做的吗」），也低于 0.75。用户设备上实际发生拦截的可能因素（更低阈值 0.50–0.60、本地旧模型、系统通知组合标题+正文后的文本差异等）未在真机核实，这里只如实记录，不编造原因。

**数据（均可由 `ml/build_v51_hard_cases.py` 复现；manifest 见 `ml/data/hard_cases_20261222_manifest.json`）**：

| 文件 | 行数 | 说明 | sha256 |
|---|---:|---|---|
| `ml/locked_eval/reported_fp_20261222.jsonl` | 102 | 2 条原句（`in_train=true`，可训练）+ 100 条评估变体（`in_train=false`）：colloquial 30 / paraphrase_ai 32 / punct 16 / wechat_title 15 / punct_ai 7；规范化去重 4 条；与“可训练原句”Jaccard≥0.55 的近原句评估变体（`guardExcludedNearOriginal` 21 条）不进入 guard，保证原句能进训练，其余评估变体照常做 guard | `f70a77e1621d9140e724611f83491b0fd13fac112335bc7b68baff7a4ff39214` |
| `ml/data/hard_cases_20261222.jsonl` | 174 | 58 条软广/促销口语易混正例（`hard_positive_soft_ad`，label 1）+ 116 条口语/工具/快递聊天/促销词正常语境难例（label 0：hard_negative_chat_courier 35、colloquial_praise 30、promo_vocab_normal 30、tool_ai_question 19、reported_original 2）；经 guard（data_v5_nodebias val/test、curated275、locked600、public_holdout、评估变体）exact+4-gram Jaccard≥0.55 筛选，174 全保留、0 拒绝 | `7a1d1e53a47a701ca39b4b1811ec72512ae16035b14f746c3effc420fdb135ba` |
| `ml/data/v51_feedback_fixture.jsonl` | 32 | **合成**的三类反馈 fixture：missed_ad+1 12 / feedback+0（误拦）12 / feedback+1（准确）8；仅用于验证三类反馈管线与 warm-start 微调，**不是真实用户反馈** | `8da0ad81d57774c9c2ca607729b86a9a06de3d9e321b103ed30db46d9e9fceaa` |

**task-20 迭代设计**：五个候选 A–E 均从 v5.0.0 ONNX warm-start、词表冻结 1319、结构不变（embed 128 / channels 160 / kernels 2,3,4,5，538,498 参数，FP32 opset 17），训练集 = `data_v5_nodebias` train 42,000 + 额外 206 行（32 反馈 fixture + 174 难例，按 label 分层重复），val 4,000 用于选 best epoch，阈值固定 0.75（不按 locked/holdout 选阈值）。`train.py`/`retrain_from_feedback.py` 新增 `--extra-train-repeat-pos / --extra-train-repeat-neg`（0 = 沿用 `--extra-train-repeat`），按 label 分层重复额外行。

| 候选 | 变化（相对默认） | lr | epochs(best/used) | repeat pos/neg | 耗时(s) | best val F1 | ONNX sha256 |
|---|---|---|---|---|---|---|---|
| A（task-18 原候选，已归档 `ml/artifacts/v5.1_candidate_A/`） | 3 epochs、均匀重复 | 3e-4 | 1/3 | 10/10 | 341.98 | .9755 | `3a0f4d7c5e079c4a8dd99a263cce520a4344e49046ba78b1e9cc3e4de0900a4a` |
| B（`ml/artifacts/v5.1_candidate_B/`） | 低 LR、少重复 | 1e-4 | 2/2 | 4/4 | 532.1（与 C/D 并行、4 线程，不可直接比较） | .9757 | `79c95dc26078bed04b97202d3c42fcab265cfac18432e79aca7b98bc9f46114e` |
| C（`ml/artifacts/v5.1_candidate_C/`） | 正向难例加权 | 1.5e-4 | 2/2 | 16/4 | 546.59（与 B/D 并行、4 线程） | .9777 | `37682c97b8efeda0d4eff959896029c5ecd6c20d9e7930e8b773fdf2435e7dc3` |
| D（`ml/artifacts/v5.1_candidate_D/`） | 负向难例加权、低 LR | 2e-4 | 1/2 | 2/10 | 543.03（与 B/C 并行、4 线程） | .9765 | `d887bf404a552add58ee15a02f6ba40da070adbaf8929abcf31bb566f3784142` |
| **E（最佳 Pareto，最终 `ml/artifacts/v5.1_candidate/`）** | 负向加权 + 默认 LR、2 epochs | 3e-4 | 1/2 | 2/10 | 297.09（8 线程） | **.9768** | `c5d6b2d36bf1ddde0b8eac2c4963530b91b4d892b129a4934cbb6243dc5044b8` |

E 的复现命令（其余候选仅改 `--lr/--epochs/--extra-train-repeat-pos/--extra-train-repeat-neg/--out-dir/--work-dir`，B/C/D 用 `--threads 4`）：

```powershell
cd ml
.\.venv\Scripts\python.exe retrain_from_feedback.py --baseline-dir ..\app\src\main\assets\ai `
    --feedback data\v51_feedback_fixture.jsonl --extra-train data\hard_cases_20261222.jsonl `
    --data-dir data_v5_nodebias --out-dir artifacts\v5.1_candidate --work-dir artifacts\v5.1_work_E `
    --version 5.1.0 --epochs 2 --lr 3e-4 --extra-train-repeat 2 `
    --extra-train-repeat-pos 2 --extra-train-repeat-neg 10 --threads 8 --seed 20241221
```

- 该命令不加 `--allow-gate-failure`，门禁失败时脚本以退出码 3 结束，但候选文件仍已写出。候选 E 目录：`ml/artifacts/v5.1_candidate/`（`ad_classifier.onnx` 2,160,544 B、`vocab.json` 14,457 B sha256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、`model_meta.json` 709 B sha256 `41e7cf2465d6cdacf928048d46b75b1c8a716d94a64a9ede3159e21db28bf14b`、`metrics.json`、`threshold_scan.json`、`reported_fp_report.json`、`gate_report.json`、`export_info.json`；三资产 2,175,710 B）；**未写入 `app/src/main/assets/ai`、`update/` 或 Release**。A–E 对照另存 `ml/artifacts/v5.1_comparison.json` / `.md`。

**评估（batch=1，ORT CPU，阈值 0.75，与基线 v5.0.0 同一口径；baseline 由同一代码/同一权重重算）**：

| 数据集 | n | v5.0.0 baseline | A | B | C | D | E（最终候选） |
|---|---:|---|---|---|---|---|---|
| curated275 | 275 | .9469 / .0123 / .9950 | .9204 / .0123 / .9960 | .9292 / .0123 / .9957 | .9469 / .0185 / .9964 | .9469 / .0123 / .9967 | **.9558 / .0123 / .9966** |
| old269 | 269 | .9450 / .0125 / .9948 | .9174 / .0125 / .9958 | .9266 / .0125 / .9955 | .9450 / .0187 / .9963 | .9450 / .0125 / .9966 | **.9541 / .0125 / .9964** |
| locked600 | 600 | .7551 / .0297 / .9647 | .7755 / .0223 / .9703 | .7653 / .0248 / .9676 | .7857 / .0347 / .9702 | .7755 / .0173 / .9710 | **.7857 / .0173 / .9711** |
| publicEn holdout | 469 | .9070 / 0 / .9944 | .9070 / 0 / .9955 | .9070 / 0 / .9945 | .9070 / 0 / .9948 | .9070 / 0 / .9959 | **.9070 / 0 / .9957** |
| generatedTest | 4,000 | .9607 / .0037 / .9988 | .9636 / .0147 / .9984 | .9590 / .0061 / .9985 | .9649 / .0116 / .9981 | .9560 / .0110 / .9985 | **.9581 / .0141 / .9983** |
| val | 4,000 | .9516 / .0138 / .9954 | .9534 / .0017 / .9956 | .9548 / .0028 / .9954 | .9603 / .0050 / .9956 | .9580 / .0050 / .9963 | **.9603 / .0072 / .9962** |

表内为 R / FPR / AUC。E 混淆矩阵：curated275 TP108/FP2/TN160/FN5；old269 TP104/FP2/TN158/FN5；locked600 TP154/FP7/TN397/FN42；publicEn TP39/FP0/TN426/FN4；generatedTest TP2265/FP23/TN1613/FN99；val TP2102/FP13/TN1798/FN87。

- **门禁**：old275、publicEn、generatedTest、接口/资产 PASS；**五个候选的 locked600 全部 FAIL**（E：R .7857 <.85、AUC .9711 <.99；FPR .0173 ≤.03 通过）→ `allGatesPass=false`、退出码 3、**不发布**。五份 `threshold_scan.json` 的 56 个阈值（0.40–0.95）均无 `thresholdsWithAllGatesPass`；发布阈值仍为 0.75，未在 locked/holdout 上重新选阈值。
- E 的 locked600 弱项（byCategory）：`locked_ad_soft` R .55（11/20）、`locked_ad_en` .6486（24/37）、`locked_ad_tool` .20（1/5）、`locked_ad_health` .60（3/5）、`locked_ad_edu` .714（5/7）；正常类 FP：`locked_chat` 2/58、`locked_hardneg` 4/116、`locked_courier` 1/32，bank/otp/work/schedule/service 为 0。错误样例：`L0191` “Join the Spring Beauty Event — free mini facial with any $40 purchase this Saturday.”（.7400，漏拦）、`L0050` “【四月家装】免费量房预约最后3天，出图不满意退定金，回TD退订”（.7161，漏拦）、`L0505` “社区那个旧衣回收箱是公益的，不收费也不给礼品。”（.7850，误报）、`L0393` “你记得关好门窗，今晚要降温到零下了。”（.8479，误报）。

**误拦截修复前后（`reported_fp_report.json`，blocked = p_ad ≥ 0.75）**：

| 候选 | 被拦（基线→候选） | fixed | regressed | 我去牛逼（原句） | 你是独立使用dpsk做的吗（原句） |
|---|---|---|---|---|---|
| A | 4→2 | 2 | 0 | .118436→.061913 | .082788→.041897 |
| B | 4→5 | 0 | 1 | .118436→.0953 | .082788→.0560 |
| C | 4→6 | 0 | 2 | .118436→.0908 | .082788→.0633 |
| D | 4→3 | 1 | 0 | .118436→.0692 | .082788→.0455 |
| **E** | **4→3** | **1** | **0** | **.118436→.060142** | **.082788→.040334** |

E 的 100 条变体均值 .1450→.0943，2 条原句均值 .1006→.0502；colloquial 组 4/30→3/30，其余组前后均为 0。E 具体行：`FP-VAR-074` “好家伙，这都能行” .7856→.5759（fixed）；仍被拦：`FP-VAR-090` “哈哈哈哈哈你太逗了” .8918→.8847、`FP-VAR-096` “加油加油，看好你” .8518→.8078、`FP-VAR-098` “干得漂亮！继续冲” .9459→.9327。

**结论与建议**：五个候选的严格门禁均在 locked600 失败，按自动门禁标准**不建议自动发布**，候选阶段 App 内置资产保持 v5.0.0；**lead 随后在 v1.3.0 手动发布 Pareto 最佳 E（门禁/阈值未改动，风险见 `docs/MODEL_CARD.md` §10）**。按 task-20 Pareto 目标最佳为 **E**：curated/old 召回不降反升（约 +0.9pp）、locked600 R +.0306 / AUC +.0064 / FPR −.0124、publicEn 持平（AUC +.0013）；但 generatedTest 召回 −.0026（在 0.3pp 容差内）、generatedTest FPR .0037→.0141 上升（未满足“generated FPR 不上升”的目标，仍过 ≤.03 门禁），误拦回归仅 4→3（fixed 1、regressed 0）。A 误拦改善最大（4→2）且 generated 指标优于 E，但 curated/old 召回下降约 2.7pp；D 保持 curated/old 持平但 generated 召回 −.0047 超出容差。因此没有候选同时满足全部目标与严格门禁，E 仅为 Pareto 最佳。后续方向：积累真实三类反馈与更多自然口吻软广/英文广告样本，提升锁定集鲁棒性后再评估；不针对 locked600 拟合。候选训练阶段未修改任何锁定/评估集标签、阈值，也未改写 `app/**`、`server/**`、GitHub workflow 或 Release；随后的 v1.3.0 手动发布仅把 E 三资产与 `update/model.json` 集成并发布 `model-v5.1.0`；v1.3.1（code 7）不改变模型与训练数据，仅把 App 更新清单源切换到 Pages 无缓存代理。`smoke_feedback_pipeline.py` 23 项 PASS（39.0 s），临时脚本 `ml/_tmp_guardcheck.py`、`ml/_tmp_repro.py` 已删除。

### 11.11 v5.2.0 候选：新误拦「刘金宗—九想：卧槽牛逼」修复（task-23，已随 ADeona v1.4.0 内置发布）

**背景与复现**：2026-12-22 晚用户在会话中贴出 5 条 feedback JSON（一条得物广告 label=1，其余 4 条均为误拦：天气晚报、3 条微信「刘金宗—九想」）。用当前 App 资产 v5.1.0（= §11.10 的 E，FP32，threshold 0.75，batch=1）复算：`刘金宗—九想：卧槽牛逼` p_ad **.858567**（≥.75 被拦），与 lead 复现一致；`刘金宗—九想 我靠牛逼` .839757、`刘金宗—九想 [2条]刘金宗—九想: 小巧思` .826956、天气晚报原文 .862141 均被拦，`刘金宗—九想 是你独立使用dpsk制作的吗` .703865 已不被拦。单独看 `卧槽牛逼` .093254、`张三—李四：卧槽牛逼` .474904、`张三：卧槽牛逼` .064074、`张三 - 李四` .050603 都不被拦；组合成「昵称—备注：正文」且正文为短夸赞时才被拦。原因是这类带 em dash「—」的中文聊天 header 在训练数据中极稀疏（`data_v5_nodebias/train` 42,000 行含 `—` 的仅 819 行，中文且短句的为 0），4-gram 与全部 guard 的相似度≈0，词表无 `宗/卧/槽/逼`（→UNK）；修法只能是补充「昵称—备注：口语聊天」难例（含 em dash、全角/半角冒号、空格变体）和对应的软广正例，不引入关键词规则、不改阈值。

**新增数据（`ml/build_v52_hard_cases.py` 可复现；manifest `ml/data/hard_cases_20261223_manifest.json`）**：

| 文件 | 行数 | 说明 | sha256 |
|---|---:|---|---|
| `ml/locked_eval/reported_fp_20261223.jsonl` | 74 | 5 条 `in_train=true` 原句（目标句、3 条微信反馈、天气反馈；label=0）+ 69 条 `in_train=false` 评估变体（`v52_punct` 15、`v52_separator` 7、`v52_wechat_title` 11、`v52_name` 16、`v52_general` 20；规范化去重 8 条） | `a5d78dd8cacdd8f7b019e341312965c21b7a8f8d38a97b35135ca47e9a478001` |
| `ml/data/hard_cases_20261223.jsonl` | 413 | label 1：17（得物广告反馈 1 + 结构化软广正例 16）；label 0：396（4 条用户反馈 + 目标原句 + 6 条必含微信 header 句 + 209 colon + 70 space + 35 single + 31 wechat_prefix + 26 multi + 14 group） | `36a59f5b61c8c02db0edc722025cd59e0c7ffb094ae6a4559569977dad3cff15` |

- 生成候选 420 条被清洗拒绝 13 条（`duplicateWithinSet` 1、`guardExact` 1、`guardSimilar` 11，`guardRowsScanned` 9,422）后保留 407 条；再并入 5 条用户反馈与目标原句共 413 行。自造昵称对（如 张三—李四、刘金宗—九二、王小明—李雷）不在任何评估集/训练集；`张三—李四` 等与评估集撞车的组合已排除。
- 防泄漏：`reported_fp_guard_texts()` 现读取全部 `reported_fp_*.jsonl`，以所有 `in_train=true` 原句为基准，只有与任一原句 4-gram Jaccard < 0.55 的变体才进入训练 guard；`train.py` 的 extra-train guard 覆盖 val/test/curated275/locked600/public holdout/`test_cases.json` + 全部 reported-FP 非近原句变体；`retrain_from_feedback.py` 默认合并全部 `reported_fp_*.jsonl` 为一个回归集（旧 102 + 新 74 = 176 行）。原句可训练、变体只评估；训练日志显示 619 条 extra-train（32 fixture + 413 + 174）× 分层重复全部接收，`droppedGuardExact/droppedGuardSimilar/droppedTrainDuplicate/droppedTrainLabelConflict` 均为 0。

**候选（5 个，全部 warm-start 自 v5.1.0 三资产，版本 5.2.0，阈值保持 0.75，冻结词表 1319、embed128/channels160/kernels 2,3,4,5、538,498 参数，data_v5_nodebias train 42,000，seed 20241221）**：

| 候选 | 配置 | lr | epochs（best/used） | repeat pos/neg | 耗时(s) | ONNX sha256 |
|---|---|---:|---|---|---:|---|
| **A（最佳 Pareto → `ml/artifacts/v5.2_candidate/`，同时保留 `v5.2_candidate_A/`）** | 负向加权默认 LR | 3e-4 | 2/2（best 2） | 2/10 | 400.39（与 B 并行，4 线程） | `2380b3b2c1861e2a205cb75c0aa6c3538fb110a67565d9c81d9f0025c52e2c4f` |
| B `v5.2_candidate_B/` | 低 LR + 负向加权 | 1.5e-4 | 2/2（best 2） | 2/10 | 400.14（与 A 并行，4 线程） | `982e2bdb3b87ad66e7bfada97b6229f3afd1870202d0adb16a71502598e37a03` |
| C `v5.2_candidate_C/` | 正向偏置 | 3e-4 | 2/2（best 2） | 8/4 | 218.43（8 线程） | `3aa76e2d96325824e630967431e6a333e6b2bf8d1c85aafbfbff02028f370bae` |
| D `v5.2_candidate_D/` | 降低难例重复 | 2e-4 | 2/2（best 1） | 2/4 | 273.66（与 E 并行，4 线程） | `90820a0b9c0951fcd5fb4589965bf95d3d31639e3fade6a2c1afb827822b00e5` |
| E `v5.2_candidate_E/` | 仅 1 epoch | 3e-4 | 1/1（best 1） | 2/10 | 163.63（与 D 并行，4 线程） | `e52b14f16810a9e35d8777f65aac40ef4f5c4ae55e27323a66536af5c43a98fd` |

A 的复现命令（在 `ml/` 下）：
```
.venv\Scripts\python.exe retrain_from_feedback.py --baseline-dir ..\app\src\main\assets\ai ^
  --feedback data\v51_feedback_fixture.jsonl --extra-train data\hard_cases_20261223.jsonl ^
  --data-dir data_v5_nodebias --out-dir artifacts\v5.2_candidate --work-dir artifacts\v5.2_work_A ^
  --version 5.2.0 --epochs 2 --lr 3e-4 --extra-train-repeat 2 --extra-train-repeat-pos 2 --extra-train-repeat-neg 10 --threads 4 --seed 20241221
```
（`hard_cases_20261222.jsonl` 由脚本按 `ml/data/hard_cases_*.jsonl` 自动附加；A 训练 2 个 epoch 的 val F1 分别为 .9765 / .9795，loss 分别为 .1325 / .1293，最终 best epoch 2。）

**评估对比（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：

| 数据集 | n | v5.1.0（已发布 E） | A | B | C | D | E |
|---|---:|---|---|---|---|---|---|
| curated275 | 275 | .9558 / .0123 / .9966 | .9469 / .0123 / .9969 | .9469 / .0123 / .9966 | .9292 / .0123 / .9969 | .9292 / .0123 / .9966 | .9292 / .0062 / .9971 |
| old269 | 269 | .9541 / .0125 / .9964 | .9450 / .0125 / .9968 | .9450 / .0125 / .9964 | .9266 / .0125 / .9968 | .9266 / .0125 / .9964 | .9266 / .0063 / .9970 |
| locked600 | 600 | .7857 / .0173 / .9711 | .7704 / .0198 / .9727 | .7653 / .0173 / .9724 | .7806 / .0248 / .9679 | .7653 / .0223 / .9727 | .7398 / .0124 / .9730 |
| publicEn holdout | 469 | .9070 / 0 / .9957 | .9070 / 0 / .9955 | .9070 / 0 / .9955 | .9070 / 0 / .9950 | .9070 / 0 / .9955 | .9070 / 0 / .9949 |
| generatedTest | 4,000 | .9581 / .0141 / .9983 | .9653 / .0134 / .9986 | .9628 / .0141 / .9984 | .9657 / .0153 / .9981 | .9628 / .0116 / .9981 | .9598 / .0116 / .9986 |
| val | 4,000 | .9603 / .0072 / .9962 | .9625 / .0033 / .9962 | .9593 / .0028 / .9959 | .9589 / .0017 / .9949 | .9589 / .0033 / .9955 | .9575 / .0044 / .9963 |
| reported-FP 回归（合并 176 行被拦数） | 176 | 32 | **1** | 1 | 1 | 1 | 1 |

A 的混淆矩阵：curated275 TP107/FP2/TN160/FN6；old269 TP103/FP2/TN158/FN6；locked600 TP151/FP8/TN396/FN45；publicEn TP39/FP0/TN426/FN4；generatedTest TP2282/FP22/TN1614/FN82；val TP2107/FP6/TN1805/FN82。

- **门禁**：五个候选的 old275、publicEn、generatedTest、接口（input_ids int64 [1,160] → logits float [1,2]、opset 17、无量化算子）、资产（≤4 MiB；A 三资产 2,175,711 B）均 PASS；**五个候选的 locked600 全部 FAIL**（A：R .7704 < .85、AUC .9727 < .99；FPR .0198 ≤ .03 通过）→ `allGatesPass=false`、retrain 退出码 3、按自动门禁不发布。A 的 `threshold_scan.json` 56 个阈值（0.40–0.95）无 `thresholdsWithAllGatesPass`；发布阈值保持 0.75，未用 locked600/holdout 选阈值。
- A 的 locked600 弱项（byCategory）：`locked_ad_tool` R .20（1/5）、`locked_ad_edu` .5714（4/7）、`locked_ad_member` .5833（7/12）、`locked_ad_health` .60（3/5）、`locked_ad_soft` .60（12/20）、`locked_ad_en` .6216（23/37）、`locked_ad_finance` .75（6/8）；FP 集中在 `locked_hardneg` 5/116、`locked_chat` 2/58、`locked_courier` 1/32。

**误拦截修复前后（`reported_fp_report.json`，blocked = p_ad ≥ 0.75；176 行 = 旧 102 + 新 74，全部 label=0）**：

- 基线 v5.1.0：32/176 被拦（FPR .181818：新集 29、旧集 3）；**A–E 均 1/176（FPR .005682；fixed 31、regressed 0）**：新集 29→0，旧集 3→1。A 唯一剩余被拦为 `FP-VAR-098` “干得漂亮！继续冲” .932719→.841525；旧集 fixed：`FP-VAR-090` “哈哈哈哈哈你太逗了”、`FP-VAR-096` “加油加油，看好你”。
- A 的 7 条 `in_train=true` 原句（基线 v5.1.0 → A）：`我去牛逼` .060142→.041312；`你是独立使用dpsk做的吗` .040334→.021145；`刘金宗—九想：卧槽牛逼` **.858567→.01828**；`刘金宗—九想 是你独立使用dpsk制作的吗` .703865→.025138；`刘金宗—九想 我靠牛逼` .839757→.02057；`刘金宗—九想 [2条]刘金宗—九想: 小巧思` .826956→.02862；天气晚报原文 .862141→.072302。
- 新集 74 行候选概率最高为天气原文 .072302，全部远低于 .75；新集分组被拦（基线→A）：`v52_general` 5→0（n20）、`v52_name` 3→0（n16）、`v52_original` 1→0（n1）、`v52_punct` 12→0（n15）、`v52_separator` 2→0（n7）、`v52_user_feedback` 2→0（n4）、`v52_weather` 1→0（n1）、`v52_wechat_title` 3→0（n11）；旧集 `colloquial` 3→1（n30），其余组 0→0。旧 102 行候选均值 .0934→.0580。

**A 的权衡（相对 v5.1.0）**：新句与微信误拦族全部修好、合并误拦回归 32→1 且无回归；generatedTest R +0.72pp、FPR −0.07pp、AUC +0.03pp，val R +0.22pp、FPR −0.39pp，publicEn 持平（AUC −0.02pp）；代价是 curated275/old269 召回各 −0.9pp（TP 各少 1）、locked600 R −1.53pp、locked600 FPR +0.25pp（AUC +0.16pp）。D/E 没有改善相对 v5.1.0 的回退（D curated/old −2.7pp；E curated/old −2.7pp、locked R −4.6pp）。**结论与手动发布**：全部候选未过 locked600 自动门禁，自动门禁保持 FAIL 并拒绝发布；lead 决定采用 Pareto 最佳 **A**，在 ADeona v1.4.0（versionCode 8）中手动发布 v5.2.0，App 内置资产与 `update/model.json` 已切换，GitHub Release `model-v5.2.0` 已创建；门禁/阈值未改，并披露 locked600 与 curated/old 召回回退。三资产位于 `ml/artifacts/v5.2_candidate/`（`ad_classifier.onnx` 2,160,544 B sha `2380b3b2…2c4f`、`vocab.json` 14,457 B sha `193b6479…b75`、`model_meta.json` 710 B sha `746e5ee7…2925`），并需在发布说明中披露 locked600 与 curated/old 召回回退；同样在 v5.2.0 阈值/门禁未改。候选元数据：name AdeonaTinyCNN、version 5.2.0、threshold 0.75、quantization fp32、maxLength 160、vocabSize 1319、inputName input_ids、outputName logits、labels [normal, ad]、architecture `CharTextCNN(kernels=2,3,4,5,channels=160)`。

### 11.12 公开中文短信 1000 条标注集（补充训练数据，用于 v5.3.3 在线模型更新）

- 位置：`ml/labeled_notifications/`；由 `build_labeled_notifications.py` 从固定 commit `cf1352b79498505fcbe05384a208e34866d095c0` 的 `shaonianruntu/Spam-Message-Classification`（`mudou_spam.train` 4,169,264B / `mudou_spam.test` 520,014B）下载、清洗、过滤生成。上游仓库未声明 license，本地训练/研究使用，再分发前需确认授权；本仓库未提交该上游文本数据集，仅本地保留。
- 输出：`dataset.jsonl` 1000 行（normal 500 / ad 500），`train.jsonl` 800 行（400/400），`val.jsonl` 200 行（100/100），`dataset.csv`、`manifest.json`、`README.md`、`validation_report.json`；dataset sha256 `0c1d5f73fbf008a0e26f6f19d95a8f84228c9250bdc63fcec2f8740c255813be`。
- 筛选：8–160 字符、CJK≥4；normal 要求通知线索词并排除 URL/广告/新闻/幽默征婚情感/退订回复词；ad 要求至少一个强营销词且强/弱营销词并集≥2，排除欺诈、赌博、色情、套现和新闻词；数字归一化模板最多 3 条，normal 设类别上限（bank≤170、telecom≤115、otp≤110、travel≤65、service≤55、courier≤23、general_normal≤30、health≤5）；按 seed 20261223 分层划分。最终模板家族 904 个，与项目 train/val/test/curated/locked/holdout/reported-FP guard 集 exact/Jaccard≥0.55 重合 0 条（`validate_dataset.py` 全部检查 PASS）。
- **局限**：源数据是真实中文短信，不是 Android 推送通知抓取；规则筛选为启发式，部分样本偏旧（含 2014 年前后短信）且来源标签未经本项目逐条人工复核。适合作为正常/广告中文文案的补充监督数据，接入方式为 `ml/train.py --extra-train ml/labeled_notifications/dataset.jsonl --extra-train-repeat 2`。
- 本次新增数据、校验与一次 1 epoch 集成冒烟训练：`ml/train.py --extra-train ml/labeled_notifications/dataset.jsonl` 接收 1000/1000（normal 500/ad 500），四类丢弃计数均为 0；42,000 合成训练集加 1,000 条后 repeat 为 44,000 行，1 epoch 69.0s，val F1=0.9285、Recall=0.8958、FPR=0.0409。产物见 gitignored 的 `ml/artifacts/labeled_notifications_smoke/` 与 `ml/labeled_notifications/integration_report.json`。
- **v5.3 迭代与 v5.3.3 模型更新（2026-12-23，task-26，A–K）**：以 v5.2.0 权重 warm-start、冻结词表，仅用 `train.jsonl`（800 行）作 `--extra-train`，`val.jsonl`（200 行）完全不参与训练/选模；确认与新 val 及既有 train/val/test/hard_cases/feedback 集 exact 与 4-gram Jaccard≥0.55 重合均为 0。为补英文广告、软广、含营销词的正常文本，另建 519 行合成难例 `ml/data/hard_cases_v53_20261223.jsonl`（normal 200 / ad 319，sha256 `0e3d9e3df442657c48de8e822e390bb0aee4bf11ab768693adc1e19564ae78d9`），F–K 训练使用；`hard519` 不是独立盲集。K 由 H→I→J→K 连续热启动（版本 5.3.3），在 holdout200（base v5.2.0 R .65/FPR .03/AUC .9572）上 R .95/FPR .01/AUC .9973；**locked600 R .7704→.8827、FPR .0198→.0198、AUC .9727→.9892**（TP173/FP8/TN396/FN23，R/FPR 达标，AUC 差 0.0008 仍自动门禁 FAIL），curated275 R .9558、generatedTest R .9679/FPR .0104、val R .9685/FPR .0088，reported-FP 176 行 0 误拦。K 候选位于 `ml/artifacts/v5.3_candidate_K/`（ONNX sha `ae95cceb…23e3`），全表与说明见 `ml/artifacts/v5.3_comparison.{json,md}` 与本仓库 `docs/MODEL_CARD.md` §12。K 随后由 lead 手动发布为 v5.3.3 在线模型（GitHub Release `model-v5.3.3`、`update/model.json`），`app/src/main/assets/ai/` 与客户端 v1.4.0 APK 保持内置 v5.2.0 不变。

**产物与校验**：`ml/artifacts/v5.2_candidate/` 含 `ad_classifier.onnx`、`vocab.json`、`model_meta.json`、`metrics.json`、`gate_report.json`、`threshold_scan.json`、`reported_fp_report.json`、`export_info.json`（A 拷贝自 `v5.2_candidate_A/`）；A–E 五目录及 `v5.2_comparison.{json,md}` 保留；`consume_feedback.py --self-test` PASS（24 项）、`import_user_docs.py --self-test` PASS（21 项）、`build_v52_hard_cases.py --self-test` PASS、`smoke_feedback_pipeline.py` 23 项 PASS（32.3 s）。训练时长/指标由各候选 `metrics.json` 记录，`threshold_scan.json` 仅作诊断不参与选阈值；未修改 App 资产、`update/`、workflow 或 Release。

### 11.13 公开广告/骚扰通知文案语料与 v5.4 难例集（2026-12-24，用于 v5.4.0 在线模型更新）

- **来源与抓取**：用户 2026-12-24 要求从公开的垃圾通知吐槽、反诈预警与公开报道中提取广告文案继续训练。抓取目录 `ml/data/web_ads_20261224/`，主要来源：
  - 12321 举报中心预警列表 `https://www.12321.cn/warn/`（第 1–2 页，共 30 篇，aid 12125–12162；重点 12158 车辆召回、12161 冒充微博客服、12134 伪冒国税退税、12162 职工取暖补贴、12156 地震补贴、12132 贷款催收、12125 新春红包等）；正文与 OCR 摘录在 `12321_excerpts.txt`、`ocr_all.txt`；`SOURCES.md` 记录各来源。
  - 公开投诉报道 `https://focus.scol.com.cn/zgsz/202407/82566043.html`（4 条完整网贷催收短信 + 村居委上门威吓句）与 `https://www.sohu.com/a/855398944_122107533`（中奖、快速贷款、商铺低价转让）。
  - 12321 月度报告 PDF 6 份（原文字已乱码，仅留档，未用作训练原文）。
- **数据集**：`ml/data/hard_cases_v54_20261224.jsonl`（85 行：55 条正例 / 30 条困难负例）与 `ml/data/hard_cases_v54_20261224.manifest.json`。sha256 `43d7dddfc242d9eb0768e3e8b00ba514a436476240c8b7e80727c12d1135fbb9`，25,488 B。正例风格全部 `public_derived`，类别覆盖贷款催收(10)、车辆召回诈骗(5)、退税(4)、假客服(4)、假补贴(3)、新春红包(5)、贷款广告(5)、中奖/商铺(5)、地震灾后(4)、抢票/考试/养老等(10)；负例 30 条使用退款/税/补贴/积分/召回等同词域但无诈骗行动号召。所有文本已去除真实手机号/卡号/身份信息，姓名用占位符；**仅训练与可见评测，不充当盲测集，不进入 locked600/curated275/public holdout**。
- **构建脚本与来源清理**：`ml/data/web_ads_20261224/build_v54.py`（提取、去重、utf-8 写出）；辅助脚本 `parse_12321.py`、`parse2.py`、`parse3.py`、`ocr_all.py`、`build_v54.py`。原始抓取图片/HTML/PDF 只留在本地未跟踪目录，仓库提交派生数据、OCR 摘录、来源清单与脚本。`train.py` 的 extra-train 防泄漏检查会拒绝与 val/test/curated275/locked600/public holdout 重合的行；本次新增 85 行在训练中被接收且丢弃计数为 0。
- **训练与选型**：基座 v5.3.3 warm-start、词表冻结、阈值 0.75。候选 A：2 epochs、lr 6e-5、extra-train-repeat 4、seed 20261230（version 5.4.0）；B：从 A 续训 3 epochs、lr 5e-5、repeat 6、seed 20261231（5.4.1）；C：从 B 续训 2 epochs、lr 3e-5、seed 20261232（5.4.2）。最终选 **AB7 = 0.30×A + 0.70×B** 的权重融合并导出 ONNX；候选目录 `ml/artifacts/v5.4_candidate_{A,B,C,AB7}/`，权重扫描与脚本 `ml/artifacts/soup_v54_eval.py`、`v5.4_soup_eval*.json`，训练日志 `ml/artifacts/v5.4_train_{A,B,C}.log`。
- **指标（@0.75，batch=1，ORT CPU；R / FPR / AUC）**：v54 基线 v5.3.3 为 .2909/.0333/.8958；A .5636/0/.9685；B .8000/0/.9964；C .8545/0/1.0；AB7 .7636/0/.9915（TP42/FP0/TN30/FN13）。AB7 在既有门禁集：curated275 .9558/.0185/.9969；old269 .9541/.0187/.9968；locked600 .9286/.0198/.9896（TP182/FP8/TN396/FN14）；publicHoldoutEnglish .9070/0/.9981；generatedTest .9702/.0290/.9984；val .9775/0/.9992；reported-FP 176 行 0 误拦。**locked600 仅 AUC .989606 差 0.000394 未过 .99 门禁，其余门禁全部通过**；未改阈值/门禁，手动发布为 v5.4.0（GitHub Release `model-v5.4.0`，id 495673451；三资产 hashes 见 `docs/MODEL_CARD.md` §13）。AB7 三资产 ONNX 2,160,544 B、vocab 14,457 B、meta 710 B，合计 2,175,711 B。
- **复现**（在 `ml/` 下）：先运行 `python -X utf8 data\web_ads_20261224\build_v54.py`；训练可用 `retrain_from_feedback.py --baseline-dir artifacts\v5.4_candidate_A --feedback data\v51_feedback_fixture.jsonl --extra-train data\hard_cases_v54_20261224.jsonl --out-dir artifacts\v5.4_candidate_B --work-dir artifacts\v5.4_work_B --version 5.4.1 --epochs 3 --lr 5e-5 --extra-train-repeat 6 --seed 20261231 --allow-gate-failure`（注意从 `ml/` 运行并确认 feedback 路径存在；A/C 同理换基座与参数）。导出与门禁：`ml/data/web_ads_20261224/eval_v54_onnx.py`、`score_reported_fp.py`、`ml/artifacts/finalize_v54_candidate.py`。
### 11.14 首批真实用户反馈与 v5.4.1 在线模型更新（2026-12-25/26；仅模型更新）

- **用户反馈**：通过 `ml/fetch_feedback.py --no-ack` 从 KV 导出接口拉取 4 个匿名信封（客户端 ADeona 1.5.1/1.5.3/1.5.4/1.5.5），`ml/consume_feedback.py` 解密校验得到 6 条有效行（0 隔离、0 重复）：5 条广告（label=1）+ 1 条正常（label=0），按反馈类别为 `correct_ad` 3 条、`false_positive` 1 条、`missed_ad` 2 条。误拦样本为「大风蓝色预警」气象官方文本；漏拦两条分别为天象/节日类营销文案与 QQ 好友动态互动召回文案。明文只保存在本地被 gitignore 的 `ml/artifacts/user_feedback_20261226/`（`decoded/feedback_round.jsonl`），不提交；v5.4.1 发布并核验 Pages 三资产后已 ack（requested=4, deleted=4），随后再次拉取 KV 导出确认 item_count=0。
- **基线表现（v5.4.0，@0.75）**：6 条反馈 R .6 / FPR 1.0 / AUC .6（仅 3 条正确，误拦官方气象预警，漏拦 2 条广告）；在新增难例集 v55 上 R .9074 / FPR .5581 / AUC .8441（TP49/FP24/TN19/FN5）。两条漏拦与已有好友动态正例模式一致，误拦源于训练集中气象预警官方文本几乎零覆盖。
- **补充蓝本难例**：`ml/data/hard_cases_v55_20261226.jsonl`，97 行（54 正例 / 43 难负例），sha256 `f0d0c205a2f8d8d9d0e5fb64096566f3d4f15b3ebe5711990d1d6e69e0c63749`，25,872 B；类别 astro_engagement 12、ecommerce_seasonal_ad 16、food_coupon_ad 14、normal_message 12、official_weather_warning 22、social_feed_ad 12、weather_info 9；`source=web_derived_20261226`、`group=v55_web_alert_20261226`、`style=web_blueprint_synthetic`。基于 6 条反馈的结构与词域，用 weather.com.cn 官方气象预警页面格式、Push 文案写作文章与既有公开语料派生；源码与来源见 `ml/data/web_ads_20261226/build_v55.py`、`SOURCES.md`、`eval_v55_onnx.py` 与 `ml/data/hard_cases_v55_20261226.manifest.json`。该集为合成蓝本、只作训练与可见评测，不作为独立盲集，也不进入 locked600/curated275/public holdout。中文搜索引擎（Bing/360/百度/搜狗）对精确文案均无可用结果或反爬，来源以官方页与已抓取文章为主。
- **训练与选型**：基线为 App 资产中的 v5.4.0 三件套（ONNX sha256 `7988356b4b544e99cadedc31284472a00af712325645a53de3ade015e35f883a`），warm-start、词表冻结 1,319 token；在 `data_v5_nodebias` 的 42,000 行训练集上并入 6 行反馈 + 97 行 v55 + 既有 hard cases（extra-train 合计 1,278 行，反馈与难例正/负分层重复 10/14 倍）；guard 剔除与评估集重复/近似的 exact 13 行、similar 3 行；最终 train 54,780、val 4,000。固定阈值 0.75、lr 3e-4、batch 256、dropout .35、label smoothing .05、token dropout .25、patience 2、epochs 3、seed 20241221、6 线程；网络结构 CharTextCNN（538,498 参数）。候选 A（重复 10/10）真实 gates 也全过（generatedTest R .9772/FPR .0257/AUC .995978），但 B（正/负重复 10/14）整体 FPR 更低；C（seed 20261226）仅 locked600 FAIL（FPR .0322）。权重 soup alpha=0.93 虽能过 gates，但 v55 R .9074/FPR .3953、feedback 仅 3/6，会稀释新知识，弃用。辅助评估脚本早期曾把 generatedTest 指向 `ml/data/test.jsonl`（2347 正/1653 负）导致误判 A 失败；最终统一以 `--data-dir ml/data_v5_nodebias` 的 `test.jsonl`（2364 正/1636 负，sha256 `1e01f775…`）为准，真实门禁结果以各候选 `metrics.json`/`gate_report.json` 为权威。
- **候选 B 指标（@0.75，R / FPR / AUC）**：curated275 .9469/.0062/.9962（TP107/FP1/TN161/FN6）；old269 .9450/.0063/.9960；locked600 .9490/.0173/.9942（TP186/FP7/TN397/FN10）；publicHoldoutEnglish .9070/.0000/.9986（TP39/FP0/TN426/FN4）；generatedTest .9712/.0159/.9960（TP2296/FP26/TN1610/FN68）；val .9717/.0293/.9961；reported-FP 176 行 0 误拦；v54 85/85、v55 97/97、真实反馈 6/6 全部正确（反馈逐条 p_ad：.9798/.9897/.0231/.9873/.9812/.9872，对应的 3 条广告与 1 条误拦、2 条漏拦均已修复）。**全部自动门禁 PASS**（old275/curated275 R≥.90、FPR≤.02、AUC≥.99；locked600 R≥.85、FPR≤.03、AUC≥.99；publicHoldoutEnglish R≥.85、FPR≤.03、AUC≥.99；generatedTest R≥.90、FPR≤.03、AUC≥.99；接口与资产预算通过）；未修改门禁或阈值。B 训练 best epoch 2/3、1435.77 s；`ml/artifacts/v5.4.1_candidate_B/` 保留 metrics/gate_report/threshold_scan/reported_fp_report。
- **产物与发布**：三资产为 `ad_classifier.onnx` 2,160,544 B sha256 `4d1873b55e405292906beeda7d9f31b59b019ea0a0b4805cc3c43415c4be01aa`、`vocab.json` 14,457 B sha256 `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、`model_meta.json` 710 B sha256 `76b165a53a39d01bbdedde4e69ff69ad98e3a5de5b5596f9a30f6c6e9813d49f`（合计 2,175,711 B）。`ml/prepare_release.py` 已改为生成 Pages 主源 + gh-proxy/ghproxy.net/GitHub 三镜像的 `update/model.json`（与 v5.4.0 线上格式一致），发布到 staging `ml/artifacts/v5.4.1_release_assets/`、`update/model.json`（version 5.4.1,publishedAt `2026-12-25T18:04:02Z`）、`THANKS.md`（匿名 ×6，采纳 6 条）及 `ml/artifacts/v5.4.1_release_notes.md`；GitHub Release `model-v5.4.1`（id 497599103）已发布；Pages `/update/model.json` 核验返回 version 5.4.1，三资产经 Pages 下载 sha256 均匹配（model_meta 710 B、vocab 14,457 B、ONNX 2,160,544 B）。本次仅在线模型更新：`app/src/main/assets/ai/` 仍内置 v5.4.0，现有 ADeona v1.5.6 客户端经模型更新引擎获取 v5.4.1，无需升级 APK。
- **自动重训链路修复与现状**：`ml/retrain_from_feedback.py` 在调用 train/export 子进程前将 `--baseline-dir/--feedback/--data-dir/--out-dir/--work-dir` 以及 `--extra-train`/`--reported-fp` 路径 `resolve()` 为绝对路径，修复此前 Workflow 传相对路径而子进程 `cwd=ml/` 导致输出嵌套、找不到 vocab 的失败；`prepare_release.py` 的 manifest 与 release_notes 反馈摘要也已与当前 Pages 主源及 metrics 字段对齐。现行 `.github/workflows/retrain-model.yml` 仍为每周一 UTC 03:23 调度，`min_samples` 默认 20；本次 6 条反馈不足 20，按设计会被 consume 跳过（exit 10，不 ack、不训练）。因此本次 v5.4.1 是本地以 `min_samples=1` 消费、训练、门禁通过并人工发布；之后自动流程可用 `workflow_dispatch` 指定 `min_samples=6`（或更低）在已提交的新数据上触发。5 个历史失败 run 的原因：12-22 的 Retrain/Release Client 失败（旧 numpy 2.5.5 与 Python 3.11 不兼容、setup-android `tools` 包缺失、manifest push rebase 有 unstaged changes）均已由后续提交修复，之后的 runs 成功；12-23 的 Deploy Feedback Worker（51262605264）与 12-25 18:20Z 的 51828310545（由 release tag `model-v5.4.1` push 触发）均是仓库缺 `CLOUDFLARE_API_TOKEN`/`CLOUDFLARE_ACCOUNT_ID`，站点仍在线。`.github/workflows/deploy-feedback-worker.yml` 已限制 push 到 `main` 分支且不再把自身文件列入 paths（GitHub 对 tag push 不评估 paths），后续 release tag 不再触发该部署；`main` 改动 `server/feedback-worker/**` 仍会运行并在缺 secrets 时失败，需补齐 secrets 或改用本地手动部署。
- **局限**：v55 与反馈均为训练内样本，100% 是训练集拟合而非独立盲测；真实反馈只有 4 个信封/6 行，来源单一，气象预警负例 22 条也有限，对更多地区/级别/行业的官方预警与更多 App 通知样式仍可能误判；阈值保持 0.75；APK 内置仍为 v5.4.0，在线热更新生效取决于客户端联网拉取 `update/model.json`。复现：`ml\.venv\Scripts\python.exe ml\data\web_ads_20261226\build_v55.py`；`ml\retrain_from_feedback.py --baseline-dir <repo>/app/src/main/assets/ai --feedback <abs feedback_round.jsonl> --data-dir <repo>/ml/data_v5_nodebias --out-dir <repo>/ml/artifacts/v5.4.1_candidate_B --work-dir <repo>/ml/artifacts/v5.4.1_work_B --version 5.4.1 --threads 6 --extra-train-repeat 10 --extra-train-repeat-neg 14`；发布用 `ml/prepare_release.py --candidate-dir ... --assets-dir ml\artifacts\v5.4.1_release_assets --tag model-v5.4.1 --stats ml\artifacts\user_feedback_20261226\stats.json --notes-out ml\artifacts\v5.4.1_release_notes.md` 后 `--verify-only`。

### 11.15 第二批真实用户反馈、v56 难例与 v5.4.2 在线模型更新（2026-12-26；仅模型更新）

- **拉取与解密**：用户 2026-12-26 再次上传反馈。`ml/fetch_feedback.py --no-ack` 从 Pages/KV 导出 5 个匿名信封（`ml/artifacts/user_feedback_20261226_b/inbox/2026/`：`20261226-031437-365bfd.json` 2 行、`20261226-031703-e63497.json` 1 行、`20261226-055402-a55272.json` 1 行、`20261226-083912-7feac4.json` 1 行、`20261226-084312-db4193.json` 2 行；客户端 1.5.7 / 模型 5.4.1，2026-12-26T03:14–08:43Z）；`consume_feedback.py --dry-run --min-samples 1 --round-id local-20261226-b` 显示 validLines=7、dupMerged=1、kept=6、0 隔离；valid 分类 false_positive 4 / correct_ad 3 / missed_ad 0，kept 分类 false_positive 3 / correct_ad 3（3 广告 / 3 正常；全部匿名）。解密行保存在 gitignored `ml/artifacts/user_feedback_20261226_b/decoded/feedback_round.jsonl`（sha256 `fec08f8adb1aa32f629a99db45d4cb1d2bd5a88017fd1d27552e266992184660`），统计 `stats.json`。用户口中的“误报”里包含 3 条 label 0 误拦（1 条游戏制造完成系统通知、2 条 QQ 日常聊天）和 3 条仍为正确广告的行；训练按原标签使用。
- **合并训练反馈**：上一批 6 条（`ml/artifacts/user_feedback_20261226/decoded/feedback_round.jsonl`，5 广告/1 正常）与本批 6 条去重合并为 11 条（7 广告/4 正常；`ml/artifacts/user_feedback_20261226_b/decoded/feedback_round_combined.jsonl`，sha256 `3b4e3d1b469380a97037ba831932d891bcc65e874da6ebffc882451ddd57184e`），通过 `retrain_from_feedback.py --feedback` 只入训练，不进入任何评估/门禁集。
- **补充蓝本难例**：`ml/data/hard_cases_v56_20261226.jsonl`，34 行全部 label 0（12 条游戏进度/任务完成/制造完成系统通知 + 22 条 QQ 风格日常聊天），sha256 `7dbe8715319fa05413250b72089e40a5a61031c293ca35d9b1069d7332ee0f2c`，manifest `hard_cases_v56_20261226.manifest.json`；`source=feedback_derived_20261226`、`group=v56_qq_game_fp_20261226`、`style=feedback_blueprint_synthetic`。脚本 `ml/data/web_ads_20261226/build_v56.py` 基于真实误报类别扩写、不复制用户原文，并做归一化碰撞检查；`SOURCES.md` 记录来源。该集只用于训练与可见评测，不作为独立盲集，不进入 locked600/curated275/public holdout。
- **基线表现（v5.4.1 候选 B，@0.75，`eval_v56_onnx.py`）**：新反馈 6 条中 3 条误报全部被拦（p_ad .8369/.7960/.8481），R 1.0/FPR 1.0；v56 34 条中 4 条误拦（FPR .1176，TP0/FP4/TN30/FN0）；旧反馈 6/6、v55 97/97、v54 85/85 全对。基线报告 `ml/artifacts/v5.4.1_candidate_B/v56_eval_report.json`。
- **训练与门禁**：基线为 v5.4.1 候选 B（ONNX 2,160,544 B sha256 `4d1873b55e405292906beeda7d9f31b59b019ea0a0b4805cc3c43415c4be01aa`），ONNX/warm-start、词表冻结 1,319、阈值 0.75；在 `data_v5_nodebias` 42,000 行训练集上并入 11 行合并反馈 + 全部 hard cases（含 v56 34 行）：extra-train 接收 1,317 行、guard exact 13 / similar 3、train 58,454 / val 4,000；正 ×10、负 ×14；3 epochs、batch 256、lr 3e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程、warm-start 13 tensors、538,498 参数、best epoch 2、696.12 s。门禁全部 PASS：curated275 .9558/.0062/.9955、old269 .9541/.0063/.9954、locked600 .9541/.0248/.9948、publicHoldoutEnglish .9302/0/.9984、generatedTest .9738/.0171/.9950（R/FPR/AUC）与接口/资产（2,175,710 B）通过；阈值与门禁未改。复核 `v56_eval_report.json`：新反馈 6/6（3 误报 p_ad .0302/.0349/.0279；3 广告 .9661/.9943/.9963）、合并反馈 11/11、v56 34/34、v55 97/97、v54 85/85 全对；reported-FP 176 行 0 误拦。训练日志 `scripts/qa/artifacts/model_web_20261226/train_v5.4.2_A.log`。
- **产物与发布**：候选 `ml/artifacts/v5.4.2_candidate_A/`（ONNX sha256 `d27986b740a6b71c9f6bbea6f97d44cfcaf8bb5da05b86f9774349ca1a219b5b`、vocab 14,457 B `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、meta 709 B `1d5482c35cfbfd7f757d1252c2541654934c0511abedf75c1926336af1b0b776`）；`prepare_release.py` 复制到 staging `ml/artifacts/v5.4.2_release_assets/`，写入 `update/model.json`（version 5.4.2，publishedAt `2026-12-26T09:10:31Z`，Pages 主源 + 三镜像）、`THANKS.md`（匿名 ×7，采纳 6 条；本批上传匿名 7 行，训练合并去重后 11 行）、`ml/artifacts/v5.4.2_release_notes.md`；`--verify-only` OK；GitHub Release `model-v5.4.2` 已创建（三资产上传、digest 与候选一致）；本次仅在线模型更新，`app/src/main/assets/ai/` 与 APK 内置保持 v5.4.0。`update/model.json` 推送后由 Pages `/update/model.json` 与三资产 sha 核验；本批 5 个信封的 key 在发布核验后通过 `fetch_feedback.py --ack-only --keys-file fetched_keys.json` ack。
- **复现**：`python -X utf8 ml/data/web_ads_20261226/build_v56.py`；再运行 `ml/retrain_from_feedback.py --baseline-dir <repo>/ml/artifacts/v5.4.1_candidate_B --feedback <repo>/ml/artifacts/user_feedback_20261226_b/decoded/feedback_round_combined.jsonl --out-dir <repo>/ml/artifacts/v5.4.2_candidate_A --work-dir <repo>/ml/artifacts/v5.4.2_work_A --version 5.4.2 --extra-train-repeat-neg 14 --threads 6`；评估用 `ml/data/web_ads_20261226/eval_v56_onnx.py <candidate> 0.75`。

### 11.16 迟到反馈、v57 QQ 闲聊难例与 v5.4.3 在线模型更新（2026-12-26；仅模型更新）

- **拉取与解密**：v5.4.2 发布并 ack 5 个 key 后再次 fetch，发现迟到匿名信封 `20261226-085611-eae9b5.json`（`ml/artifacts/user_feedback_20261226_b/verify_inbox/2026/20261226-085611-eae9b5.json`，08:56 UTC，客户端 1.5.7 / 模型 5.4.1，3 条有效行、0 隔离）。`consume_feedback.py` 非 dry-run 消费到 `.../late_decoded/feedback_round.jsonl`（valid/kept 3，`late_stats.json`：3 条 false_positive、匿名）；解密行 sha256 `1a6203992b8ac2303f8b52c7fbe4767e732222be8dda6ab0ccea6684c8903f6c`。3 条为 QQ 开发者闲聊，其中「玄源 哈哈，先把思路理好，这些问题慢慢修复，慢工出细活」与此前反馈重复，跨批去重后新增 2 条。v5.4.2 对迟到批次评分：重复句 `p_ad` .0279 正确，API 句 .8271 仍误报，Claude 句 .6070 正确。
- **合并训练反馈**：前批 11 条（`feedback_round_combined.jsonl`，sha256 `3b4e3d1b469380a97037ba831932d891bcc65e874da6ebffc882451ddd57184e`）与迟到 3 条合并去重为 **13 条**（7 广告/6 正常；确认广告 5 / 误拦正常 6 / 漏拦广告 2），写到 `ml/artifacts/user_feedback_20261226_b/decoded/feedback_round_combined13.jsonl`（训练命令实际读取 `feedback_round_combined14.jsonl`，内容相同，sha256 `26b5814dc1556c7697d9e9aa6b3cfaca8cc4a8cb2e01602a42930cb0d97da9a2`）；只进入训练，不进任何门禁/评估集。迟到信封 key 保存在 `.../verify_keys.json`，待发布核验后 ack。
- **补充蓝本难例**：`ml/data/hard_cases_v57_20261226.jsonl`，12 行全部 label 0（`qq_chat_normal`：API/插件/Claude/费用/部署调试的 QQ 开发者闲聊），sha256 `08c97f701ce980830df55907d5bf75c887a614a506d0dc1411775ae436158933`，manifest `hard_cases_v57_20261226.manifest.json`；`source=feedback_derived_20261226_late`、`group=v57_qq_dev_chat_20261226`、`style=feedback_blueprint_synthetic`；脚本 `ml/data/web_ads_20261226/build_v57.py`，来源与蓝本说明见同目录 `SOURCES.md`。构建时做归一化碰撞检查；只用于训练与可见评测，不作为独立盲集，不进入 locked600/curated275/public holdout。
- **训练与门禁**：基线为 v5.4.2 候选 A（ONNX 2,160,544 B sha256 `d27986b740a6b71c9f6bbea6f97d44cfcaf8bb5da05b86f9774349ca1a219b5b`），warm-start、词表冻结 1,319、阈值 0.75；在 `data_v5_nodebias` 42,000 行训练集并入 13 条反馈 + 全部 hard cases（含 v55 97、v56 34、v57 12）：extra-train 接收 1,331 行、guard exact 13 / similar 3；正样本 ×10、负样本 ×14；3 epochs、batch 256、lr 3e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程、warm-start 13 tensors、538,498 参数；best epoch 2、611.83 s。全部 gate PASS：curated275 .9558/.0062/.9972、old269 .9541/.0063/.9970、locked600 .9184/.0124/.9943、publicHoldoutEnglish .9070/0/.9969、generatedTest .9552/.0128/.9958（R/FPR/AUC）；接口与资产合计 2,175,710 B（≤4 MiB）通过；阈值与门禁未修改。训练日志 `scripts/qa/artifacts/model_web_20261226/train_v5.4.3_A.log`，复核报告 `ml/artifacts/v5.4.3_candidate_A/v56_eval_report.json`：反馈 13/13（迟到 API 句 .012263）、v54 85/85、v55 97/97、v56 34/34、v57 12/12 全对；reported-FP 176 行 0 误拦。
- **产物与发布**：候选 `ml/artifacts/v5.4.3_candidate_A/`（ONNX sha256 `a6bcd6fa11ac49dc69d63d79109d13caf2b43fa6bf4010331f1ff2cf6a2c22f4`、vocab 14,457 B `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、meta 709 B `c3ea74f9d938f024f0b094a0f2fcb72f4d8fcfaeff8254a67f247ae474f7165f`）；`prepare_release.py` 复制到 staging `ml/artifacts/v5.4.3_release_assets/`，写入 `update/model.json`（version 5.4.3，publishedAt `2026-12-26T09:40:36Z`，Pages 主源 + gh-proxy/ghproxy.net/GitHub 三镜像）、`THANKS.md`（匿名 ×3，采纳 2 条）与 `ml/artifacts/v5.4.3_release_notes.md`；`--verify-only` OK。GitHub Release `model-v5.4.3` 已创建并上传三资产（上传资产 digest 与候选一致）。本次仅在线模型热更新，`app/src/main/assets/ai/` 与 ADeona v1.5.8 APK 内置仍为 v5.4.0；迟到信封 key 在发布与 Pages 核验后 ack。
- **复现**：`python -X utf8 ml/data/web_ads_20261226/build_v57.py`（产物为 v57 12 行）；合并反馈用 `feedback_round_combined14.jsonl`（13 行）；训练命令：`ml/retrain_from_feedback.py --baseline-dir <repo>/ml/artifacts/v5.4.2_candidate_A --feedback <repo>/ml/artifacts/user_feedback_20261226_b/decoded/feedback_round_combined14.jsonl --out-dir <repo>/ml/artifacts/v5.4.3_candidate_A --work-dir <repo>/ml/artifacts/v5.4.3_work_A --version 5.4.3 --extra-train-repeat-neg 14 --threads 6`；评估用 `ml/data/web_ads_20261226/eval_v56_onnx.py <candidate> 0.75`（已包含 v57 与迟到反馈）。

### 11.17 新信封麦当劳漏拦反馈、v58 促销难例与 v5.4.4 在线模型更新（2026-12-26；仅模型更新）

- **再拉取与解密**：v5.4.3 发布并 ack 1 个 key 后再次 fetch，发现新匿名信封 `20261226-093317-ade137.json`（`ml/artifacts/user_feedback_20261226_b/postack_inbox/2026/`，09:33 UTC，客户端 1.5.7 / 模型 5.4.1，3 条有效行、0 隔离）。`consume_feedback.py` 非 dry-run 消费到 `.../new2_decoded/feedback_round.jsonl`（valid/kept 3，`new2_stats.json`：3 条均为 label 1 / source feedback、匿名），信封移到 `new2_processed/`。用 v5.4.3 ONNX 评分：`39.9元起！炸鸡5拼吃过瘾！ 麦麦炸鸡5拼，5款美味一次集齐！+3元换蘸酱，周末一盒「拼」齐，麦金卡免配到家！` p_ad .659866（漏拦），另两条 `2026周末收官💛炸鸡四宫格…` .992498、`🔥年末解锁29.9元安格斯套餐…` .994685；用户虽称“误报”，数据标签均为 1，训练按原标签使用。
- **合并训练反馈**：前 13 条（`feedback_round_combined14.jsonl`，sha256 `26b5814dc1556c7697d9e9aa6b3cfaca8cc4a8cb2e01602a42930cb0d97da9a2`）与本批 3 条合并去重为 **16 条**（10 广告 / 6 正常；确认广告 8 / 误拦正常 6 / 漏拦广告 2），写入 `ml/artifacts/user_feedback_20261226_b/decoded/feedback_round_combined16.jsonl`（sha256 `5932f7a3516405739ba470c7a39d2e08ccd3d7d94219c9dac08f5d517f3d4d09`，8,476 B）；只进入训练，不进任何门禁/评估集。新信封 key 保存于 `.../postack_keys.json`，待发布核验后 ack。
- **补充难例**：`ml/data/hard_cases_v58_20261226.jsonl`，10 行全部 label 1（麦当劳组合/优惠促销：炸鸡拼盒、四宫格、安格斯套餐、薯条/麦乐鸡/麦辣鸡翅组合等派生句）；sha256 `c30ea466683a820ee3651b419f363cefe3f5fd801ff56a55b0246b4380ce13c3`，manifest `hard_cases_v58_20261226.manifest.json`；`source=feedback_derived_20261226_new2`、`category=food_combo_ad`、`group=v58_mcd_combos_20261226`、`style=feedback_blueprint_synthetic`；脚本 `ml/data/web_ads_20261226/build_v58.py`，来源与蓝本说明见 `SOURCES.md`。构建时做归一化碰撞检查；只用于训练与可见评测，不作为独立盲集，不进入 locked600/curated275/public holdout。
- **训练与门禁**：基线为 v5.4.3 候选 A（ONNX sha256 `a6bcd6fa11ac49dc69d63d79109d13caf2b43fa6bf4010331f1ff2cf6a2c22f4`），warm-start、词表冻结 1,319、阈值 0.75；在 `data_v5_nodebias` 42,000 行训练集并入 16 条反馈 + 全部 hard cases（含 v55 97、v56 34、v57 12、v58 10）：extra-train 接收 1,344 行、guard exact 13 / similar 3；正样本 ×10、负样本 ×14；3 epochs、batch 256、lr 3e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程、warm-start 13 tensors、538,498 参数；best epoch 1、总耗时 593.38 s。全部 gate PASS：curated275 .9469/.0062/.9969、old269 .9450/.0063/.9968、locked600 .9184/.0124/.9950、publicHoldoutEnglish .8837/0/.9965、generatedTest .9488/.0116/.9962（R/FPR/AUC）；接口与资产合计 2,175,711 B（≤4 MiB）通过；阈值与门禁未修改。训练日志 `scripts/qa/artifacts/model_web_20261226/train_v5.4.4_A.log`；复核报告 `ml/artifacts/v5.4.4_candidate_A/v56_eval_report.json`：新信封 3/3（.950202/.985967/.990215）、合并反馈 16/16、v54 85/85、v55 97/97、v56 34/34（FPR 0）、v57 12/12（FPR 0）、v58 10/10（FPR 0）全对；reported-FP 176 行 0 误拦，extraTrainRows 1,344，R .996101/FPR 0.0/AUC .999993。
- **产物与发布**：候选 `ml/artifacts/v5.4.4_candidate_A/`（ONNX 2,160,544 B sha256 `172faf817050398803be201a21140d6058d1a5d6a011e8a184487ea8e08efc18`、vocab 14,457 B `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、meta 710 B `b2487e721915796096f7cf290bf05dd527418e225ab766c1e1158e6c971d484a`）；`prepare_release.py` 复制到 staging `ml/artifacts/v5.4.4_release_assets/`，写入 `update/model.json`（version 5.4.4，publishedAt `2026-12-26T10:11:36Z`，Pages 主源 + gh-proxy/ghproxy.net/GitHub 三镜像）、`THANKS.md`（匿名 ×3，采纳 3 条）与 `ml/artifacts/v5.4.4_release_notes.md`；`--verify-only` OK。GitHub Release `model-v5.4.4` 已创建（id 498280575，publishedAt `2026-12-26T10:15:10Z`）并上传三资产（id 945769436/945769740/945769817，digest 与候选一致）。仅在线模型热更新，`app/src/main/assets/ai/` 与 ADeona v1.5.8 APK 内置仍为 v5.4.0；新信封 key 在 Pages 核验后 ack。
- **复现**：`python -X utf8 ml/data/web_ads_20261226/build_v58.py`（10 行）；训练命令：`ml/retrain_from_feedback.py --baseline-dir <repo>/ml/artifacts/v5.4.3_candidate_A --feedback <repo>/ml/artifacts/user_feedback_20261226_b/decoded/feedback_round_combined16.jsonl --out-dir <repo>/ml/artifacts/v5.4.4_candidate_A --work-dir <repo>/ml/artifacts/v5.4.4_work_A --version 5.4.4 --extra-train-repeat-neg 14 --threads 6`；评估用 `ml/data/web_ads_20261226/eval_v56_onnx.py <candidate> 0.75`（已包含 v57/v58、new2 与合并反馈）。

### 11.18 2026-12-27 新反馈、v59 微信群/电信/更新难例与 v5.4.5 在线模型更新（仅模型更新）

- **拉取与解密**：`ml/fetch_feedback.py --inbox-dir ml/artifacts/user_feedback_20261227/inbox --no-ack` 拉取 4 个匿名信封，全部 client 1.5.8 / model 5.4.4：`20261227-023237-7821b1.json`（3 行）、`20261227-041808-fef74b.json`（1 行）、`20261227-082702-caabb2.json`（1 行）、`20261227-115648-63ee1e.json`（11 行），共 16 条有效行、批内去重 3、0 隔离、保留 13（9 条微信「27年“大学生创新训练计划”项目组」群聊误报 label 0 + 1 条中国移动 AI豆到期提醒漏拦 label 1 + 3 条正确广告：中国移动流量查询、Turrit Telegram 搜索、Google Play 13 项更新）。`stats.json`：envelopesTotal=4/ok=4/invalid=0、linesValid=16、dupMerged=3、kept=13；byClass kept missed_ad1/false_positive9/correct_ad3；keptByLabel ad4/normal9；匿名 13；decoded `feedback_round.jsonl` sha256 `561b1ca46fa2e94a445258356987734235f1f7fb8efe4aa10a28fd3d3422bcae`（1,601 B）。key 保存于 `ml/artifacts/user_feedback_20261227/fetched_keys.json`，Pages 核验后已 ack（见下文）。此前 2026-12-26 重复信封 `20261226-115247-0e9c0e` 已确认无新增并已 ack。
- **基线（v5.4.4，@0.75）**：新 13 条 R .75 / FPR 1.0 / AUC .75（TP3 FP9 TN0 FN1；9 条微信群聊 p_ad .7528–.8265 均越过阈值，AI豆提醒 p_ad .2216 漏拦；3 条正确广告 p_ad .954775/.932937/.892358 判对）；累计反馈 29 条 R .9286 / FPR .6 / AUC .957143；v59 64 条 R .4706 / FPR .1333 / AUC .603922。
- **合并反馈**：既有 combined16（16 条）+ 本轮 13 条 + 重复 c 批，NFKC 归一化去重后 **29 条**（labels 14 广告 / 15 正常；classes 确认广告 11 / 误拦正常 15 / 漏拦广告 3；byRound local-20261227=13、local-20261226=6、local-20261226-b=5、local-20261226-d=3、local-20261226-c=2），文件 `ml/artifacts/user_feedback_20261227/decoded/feedback_round_all.jsonl`（sha256 `763dd9607f3dd5574f23eebd365ad542b55521cee38431854fb7881638acb134`，15,417 B）。反馈只进入训练，不进任何门禁/评估集。
- **补充难例**：`ml/data/hard_cases_v59_20261227.jsonl` 64 行（34 正 / 30 负）；类别：`wechat_project_chat_normal` 30（label 0，微信群项目组技术聊天/链接/VPN/墨盒逆向/代码调试）、`telecom_service_ad` 18（label 1，移动/联通/电信积分到期、AI豆、流量/账单/套餐提醒）、`app_update_notice_ad` 8（label 1，Google Play/App Store/应用市场更新摘要）、`telegram_search_ad` 8（label 1，Telegram 搜索/群组索引推广）；`source=feedback_derived_20261227_new`、`group=v59_new_round_20261227`、`style=feedback_blueprint_synthetic`；sha256 `9cd4aa307455adad163676084a71bc8874e08581509e5d98a994d095717107f9`，manifest `hard_cases_v59_20261227.manifest.json`；脚本 `ml/data/web_ads_20261226/build_v59.py`，来源见 `SOURCES.md`。构建脚本检查与 train/val/test/hard_cases/feedback 的归一化碰撞（首条 Telegram 文案因与用户原文碰撞而改写）；新句不含用户原文；只用于训练与可见评测，不作为独立盲集，不进入 locked600/curated275/public holdout。
- **训练与门禁**：基线 v5.4.4 候选 A（ONNX sha256 `172faf817050398803be201a21140d6058d1a5d6a011e8a184487ea8e08efc18`），warm-start、词表冻结 1,319、阈值 0.75；在 `data_v5_nodebias` 训练集并入 29 条反馈 + 全部 hard cases（v55 97、v56 34、v57 12、v58 10、v59 64 及历史）：extra-train 接收 1,421 行、guard exact 13 / similar 3；正样本 ×10、负样本 ×14；3 epochs、batch 256、lr 3e-4、weight decay 1e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程、warm-start 13 tensors、538,498 参数；train=59,706、val=4,000；best epoch 3、总耗时 404.89 s。全部 gate PASS：curated275 .9381/.0062/.9974、old269 .9358/.0063/.9973、locked600 .9235/.0099/.9954、publicHoldoutEnglish .9070/0/.9969、generatedTest .9552/.0116/.9965（R/FPR/AUC）；val .9667/.0171/.9951；reported-FP 176 行 0 误拦；extraTrainRows 1,408 R .996344/FPR 0/AUC .999994；接口与资产合计 2,175,711 B（≤4 MiB）通过；阈值与门禁未修改。训练日志 `scripts/qa/artifacts/model_web_20261226/train_v5.4.5_A.log`；复核报告 `ml/artifacts/v5.4.5_candidate_A/v56_eval_report.json`：新 13 条 13/13（9 条误报 p_ad .0082–.0185，AI豆 .992876，3 条正确广告均正确）、累计 29 条 29/29、v59 64/64（FPR 0）、v58 10/10、v57 12/12、v56 34/34、v55 97/97、v54 85/85 全对。`eval_v56_onnx.py` 已加入 `feedback_repeat`（20261226 c 批）、`feedback_new3`（20261227 d 批）、`feedback_combined16`、`feedback_all29`、`v59` 与 details。
- **产物与发布**：候选 `ml/artifacts/v5.4.5_candidate_A/`（ONNX 2,160,544 B sha256 `d45c9159509117940d8a1b76848b0f0bc25945929133bce17ae117009d3a8e96`、vocab 14,457 B `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、meta 710 B `147f007a17b714c4d0cdc7c569deaed6e2aa55394ebd6a946b3939b6efe224e5`）；`prepare_release.py` 复制到 staging `ml/artifacts/v5.4.5_release_assets/`，写入 `update/model.json`（version 5.4.5，publishedAt `2026-12-27T12:11:46Z`，Pages 主源 + gh-proxy/ghproxy.net/GitHub 三镜像）、`THANKS.md`（匿名 ×16，采纳 13 条）与 `ml/artifacts/v5.4.5_release_notes.md`（含本版修复说明）；`--verify-only` OK。GitHub Release `model-v5.4.5`（id 499513919，published `2026-12-27T12:12:37Z`）已创建并上传三资产（id 952070289/952070557/952070640，digest 与候选一致）；`main` 提交 `f9a41ad`。仅在线模型热更新，`app/src/main/assets/ai/` 与 ADeona v1.5.8 APK 内置仍为 v5.4.0。Pages `/update/model.json` 已核验为 v5.4.5，三资产经 Pages 下载的大小与 sha256 均与清单一致（证据 `scripts/qa/artifacts/model_web_20261226/pages_545/`）；本轮 4 个信封 key 已 ack（requested=4, deleted=4），随后拉取复核 `item_count=0`（日志 `feedback_ack_20261227.txt`、`feedback_fetch_after_ack_20261227.txt`）。
- **复现**：`python -X utf8 ml/data/web_ads_20261226/build_v59.py`（64 行）；训练命令：`ml/retrain_from_feedback.py --baseline-dir <repo>/ml/artifacts/v5.4.4_candidate_A --feedback <repo>/ml/artifacts/user_feedback_20261227/decoded/feedback_round_all.jsonl --out-dir <repo>/ml/artifacts/v5.4.5_candidate_A --work-dir <repo>/ml/artifacts/v5.4.5_work_A --version 5.4.5 --extra-train-repeat-neg 14 --threads 6`；评估用 `ml/data/web_ads_20261226/eval_v56_onnx.py <candidate> 0.75`（已包含 v59、new3、all29）。

### 11.19 2026-12-27/28 新反馈、v60 支付/客服难例与 v5.4.6 在线模型更新（仅模型更新）

- **拉取与解密**：`ml/fetch_feedback.py --no-ack --inbox-dir ml/artifacts/user_feedback_20261229/inbox --keys-out ml/artifacts/user_feedback_20261229/fetched_keys.json` 拉取 3 个匿名信封（client 1.5.8 / model 5.4.5）：`20261227-154659-2b4afa.json`（9 行，received 2026-12-27T15:46:59Z）、`20261228-113522-9eea93.json`（5 行，received 11:35:22Z）、`20261228-135207-a17c63.json`（7 行，received 13:52:07Z）。`consume_feedback.py --dry-run`：envelopes=3/ok=3/invalid=0、`linesValid=21`、`dupMerged=5`、`quarantined=0`、`kept=16`（3 广告 / 13 正常；byClass kept false_positive13/correct_ad3，valid false_positive16/correct_ad5）；`ml/artifacts/user_feedback_20261229/decoded/feedback_round.jsonl` 16 行、sha256 `a2ecfe704e827d4d5aacc6e52d3331887dddb672452ef8547348c760dc2bc995`（8,444 B）。之后真实 consume 已把 3 个信封移动到 `.../processed/local-20261229/2026/`；key 保存于 `fetched_keys.json`，Pages 核验后已 ack（`requested=3 deleted=3`），复查 fetch 输出 `item_count=0`。日志 `scripts/qa/artifacts/model_web_20261226/consume_feedback_20261229*.txt`。
- **16 条反馈内容与去重**：1–9 为此前已训练的微信「27年“大学生创新训练计划”项目组」技术聊天（批内/跨批重复，旧 29 中已有）；新增 7 条：2 条麦当劳促销 + 1 条支付宝「芝麻信用丨先用后付」推广（label 1），中国移动【流量查询】详情（12/28、已用 172GB）、支付宝「交易提醒」、美团「准时宝和放心吃已生效」、微信「视讯搬砖队」群通知（label 0）。4 条新增误报在 v5.4.5 下的 p_ad 分别为 .989424/.864120/.921636/.816476；3 条新增广告 .945131/.961906/.891320 判对。
- **标签冲突与合并反馈**：新「中国移动【流量查询】」标为 label 0，与旧反馈中 2 条同模板 label 1（1 条来自 local-20261226-b、1 条来自 local-20261227，4-gram 相似度约 0.812）冲突；按最新标注优先，保留新 label 0 并从训练合并中移除 2 条旧 label 1（旧 `user_feedback_20261227/decoded/feedback_round_all.jsonl` 不改）。合并结果 `ml/artifacts/user_feedback_20261229/decoded/feedback_round_combined34.jsonl`：旧 29 + 新增 7 − 冲突旧 2 = **34 行**（15 广告 / 19 正常；byClass correct_ad12/false_positive19/missed_ad3；byRound local-20261226=6、b=4、c=2、d=3、local-20261227=12、local-20261229=7），17,676 B，sha256 `6825e34f541a831b30749b0f5bf2d83f41c6714554e2873414d5e0b1fcb1d07b`；统计 `ml/artifacts/user_feedback_20261229/combined_stats.json`；日志 `scripts/qa/artifacts/model_web_20261226/merge_feedback_20261229.txt`。反馈仅进入训练，不进任何门禁/评估集。
- **基线（v5.4.5，@0.75）**：新 16 条 R 1.0 / FPR .3077 / AUC .897436（TP3 FP4 TN9 FN0）；新增 7 条 R 1.0 / FPR 1.0 / AUC .666667；原有 6/6 与 v54–v59 全对。v60 54 条 R .8889 / FPR .1111 / AUC .986111（TP16 FP4 TN32 FN2）。既有门禁与 v5.4.5 发布指标一致。
- **补充难例**：`ml/data/hard_cases_v60_20261229.jsonl` 54 行（36 正常 / 18 广告）；类别：`wechat_group_notice_normal` 12、`alipay_transaction_notice_normal` 8、`meituan_order_protection_normal` 8、`telecom_usage_info_normal` 8、`mcdonalds_price_promo_ad` 10、`alipay_credit_paylater_ad` 8；`source=feedback_derived_20261229_new`、`group=v60_new_round_20261229`、`style=feedback_blueprint_synthetic`；sha256 `187ba4abe6a1495a585575e0921c3ef0c44e11e1ea6a68d5c7ea260309a6e22e`，manifest `hard_cases_v60_20261229.manifest.json`；脚本 `ml/data/web_ads_20261226/build_v60.py`，来源说明见同目录 `SOURCES.md`。构建检查与既有数据集/反馈的归一化碰撞，无碰撞；全部新写衍生句，不含用户原文；只用于训练/可见评估，不进入 locked600/curated275/public holdout。
- **训练与门禁**：基线 v5.4.5 候选 A（ONNX sha256 `d45c9159509117940d8a1b76848b0f0bc25945929133bce17ae117009d3a8e96`），warm-start、词表冻结 1,319、阈值 0.75；在 `data_v5_nodebias` 训练集并入 34 条合并反馈 + 全部 hard cases（v55 97、v56 34、v57 12、v58 10、v59 64、v60 54 及历史）：extra-train 接收 **1,480 行**、guard exact 13 / similar 3；正样本 ×10、负样本 ×14；3 epochs、batch 256、lr 3e-4、weight decay 1e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程、warm-start 13 tensors、538,498 参数；train=60,456、val=4,000；best epoch 3、总耗时 455.67 s。全部 gate PASS：curated275 .9469/.0062/.9983（TP107/FP1/TN161/FN6）、old269 .9450/.0063/.9982（TP103/FP1/TN159/FN6）、locked600 .9082/.0074/.9955（TP178/FP3/TN401/FN18）、publicHoldoutEnglish .8837/0/.9965（TP38/FP0/TN426/FN5）、generatedTest .9522/.0110/.9976（TP2251/FP18/TN1618/FN113）；val .9529/.0144/.9961（TP2086/FP26/TN1785/FN103）；reported-FP 176 行 0 误拦；extraTrainRows 1,462 R .9947/FPR 0/AUC 1.0；接口/资产 2,175,711 B（≤4 MiB）通过；阈值与门禁未修改。训练日志 `scripts/qa/artifacts/model_web_20261226/train_v5.4.6_A.log`；复核报告 `ml/artifacts/v5.4.6_candidate_A/v56_eval_report.json`：新 16 条 16/16、合并 34 条 34/34、v60 54/54（R 1.0 / FPR 0）、v59 64/64、v58 10/10、v57 12/12、v56 34/34、v55 97/97、v54 85/85 全对；旧 `feedback_all29` 27/29、`feedback_combined16` 15/16、`feedback_new3` 12/13、`feedback_new` 5/6（2 条被最新标注推翻的旧 label 1 流量查询现按正常放行，p_ad .0412/.0392，属预期语义修正）。`eval_v56_onnx.py` 已新增 `v60`、`feedback_new4`、`feedback_combined34` 集合并保留 `feedback_all29` 等旧视图。
- **产物与发布**：候选 `ml/artifacts/v5.4.6_candidate_A/`（ONNX 2,160,544 B sha256 `a159e2b0da593c5cf6f308b2e4c3d4b57bdbae27dccb137977bdf342705a800f`、vocab 14,457 B `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、meta 710 B `5fdd70f7dd44a02563ca88238a6f265924fe64b93aff3d782d37e0f285c99153`）；`prepare_release.py` 复制到 staging `ml/artifacts/v5.4.6_release_assets/`，写入 `update/model.json`（version 5.4.6，publishedAt `2026-12-28T16:46:18Z`，Pages 主源 + 三镜像）、`THANKS.md`（匿名 ×21，采纳 16 条）与 `ml/artifacts/v5.4.6_release_notes.md`（含本版修复说明）；`--verify-only`（显式 `--candidate-dir/--assets-dir/--update`）OK。GitHub Release `model-v5.4.6` 已创建（id 501172719，published `2026-12-28T16:47:51Z`；资产 id 959668576/959668782/959668927，digest 与候选一致）。仅在线模型热更新，`app/src/main/assets/ai/` 与 ADeona v1.5.8 APK 内置仍为 v5.4.0。发布后核验 Pages `/update/model.json` 返回 version 5.4.6，三资产直链下载大小与 SHA-256 全部一致（`scripts/qa/artifacts/model_web_20261226/pages_546/`）；本轮反馈 ack `requested=3 deleted=3`，复核 fetch `item_count=0`。
- **复现**：`ml/.venv/Scripts/python.exe -X utf8 ml/retrain_from_feedback.py --baseline-dir <repo>/ml/artifacts/v5.4.5_candidate_A --feedback <repo>/ml/artifacts/user_feedback_20261229/decoded/feedback_round_combined34.jsonl --out-dir <repo>/ml/artifacts/v5.4.6_candidate_A --work-dir <repo>/ml/artifacts/v5.4.6_work_A --version 5.4.6 --extra-train-repeat 10 --extra-train-repeat-neg 14 --threads 6`；评估用 `ml/data/web_ads_20261226/eval_v56_onnx.py <candidate> 0.75`。

### 11.20 2026-12-29/30 新反馈、v61 支付/保险/文明办难例与 v5.4.7 在线模型更新（仅模型更新）

- **拉取与解密**：2026-12-30 首次 fetch 得到 2 个信封（`20261229-102155-a43412.json`、`20261230-000352-a031f0.json`）；23:07 再次 fetch 补齐为 4 个（新增 `20261230-125639-e80827.json`、`20261230-150642-482bf5.json`），最终以 `ml/artifacts/user_feedback_20261230b/inbox` 的 4 信封完整批处理，全部 anonymous / client 1.5.8 / model 5.4.6（received 2026-12-29T10:21:55Z、2026-12-30T00:03:52Z、2026-12-30T12:56:39Z、2026-12-30T15:06:42Z）。`consume_feedback.py`：envelopes=4/ok=4/invalid=0、`linesValid=13`、`dupMerged=5`、`quarantined=0`、`kept=8`；byClass valid missed_ad1/false_positive6/correct_ad6，kept missed_ad1/false_positive4/correct_ad3；keptByLabel ad4/normal4；`feedback_round.jsonl` 8 行、4,162 B、sha256 `236e5f3f674f749c762e0e52958a50fc58e8670667e10370b0ad969e9ba383ad`。真实 consume 已把 4 信封移入 `.../processed/local-20261230b/2026/`；key 保存于 `fetched_keys.json`，Pages 核验后已 ack（`requested=4 deleted=4`），复查 fetch 输出 `item_count=0`。日志 `scripts/qa/artifacts/model_web_20261226/consume_feedback_20261230b*.txt`。
- **8 条反馈内容**：① 天津惠民保延期推广 `label 1 correct_ad`（p_ad .907745）；② 秦皇岛经开区文明办移风易俗短信 `label 1 missed_ad`（p_ad .127742）；③ 中国移动 5G 服务评价链接 `label 1 correct_ad`（.873179）；④ 支付宝「交易提醒 你有一笔交易，点此查看详情」`label 0 false_positive`（.031657；old combined34 已有同标签行）；⑤ 微信分享「阿尔茨海默病新药开出全国首方…」`label 0 false_positive`（.933002）；⑥ 微信「张雯喆—晓时…大概有七倍api的量」`label 0 false_positive`（.761604）；⑦ Google Play「有 14 项更新…」`label 1 correct_ad`（.982835）；⑧ 芝麻信用「先用后付服务已使用 0元下单，确认收货后再扣款，查看详情>」`label 0 false_positive`（.984547；old combined34 中同文本为 `label 1 correct_ad`）。
- **去重与标签冲突合并**：④ 与旧库同标签重复，跳过；⑧ 与旧库冲突，按最新标注以 label 0 替换旧 label 1 行；其余 6 条新样本 + 替换行共 7 条并入。合并文件 `ml/artifacts/user_feedback_20261230b/decoded/feedback_round_combined40.jsonl`（20,964 B，sha256 `7c3dbbd1a3a28e0d12c6229df8452e2a630a18f4518c4d52417884fff388fe00`）共 **40 行**（18 广告 / 22 正常；byClass correct_ad14/false_positive22/missed_ad4；byRound local-20261226=6、b=4、c=2、d=3、local-20261227=12、local-20261229=6、local-20261230b=7）；统计 `ml/artifacts/user_feedback_20261230b/combined_stats_40.json`，日志 `merge_feedback_20261230b.txt`。反馈仅进入训练，不进任何门禁/评估集。
- **基线（v5.4.6，@0.75）**：新 8 条 R .75 / FPR .75 / AUC .50（TP3 FP3 TN1 FN1；误拦 #5/#6/#8，漏拦 #2）；combined40 R .9444 / FPR .1364 / AUC .962121；v61 54 条 R .7083 / FPR .2000 / AUC .884722（TP17 FP6 TN24 FN7）。既有门禁与 v5.4.6 发布指标一致。
- **补充难例**：`ml/data/hard_cases_v61_20261230.jsonl` 54 行（24 广告 / 30 正常）；类别：`wechat_personal_chat_normal` 12、`wechat_shared_article_normal` 10、`alipay_service_usage_normal` 8（label 0）；`insurance_promo_ad` 8、`civic_campaign_sms_ad` 8、`telecom_survey_ad` 8（label 1）；`source=feedback_derived_20261230_new`、`group=v61_new_round_20261230`、`style=feedback_blueprint_synthetic`；sha256 `a22fc1a69fa954312dc564706501a1bad4dc21d294ce07237cc249933f43a4e7`，manifest `hard_cases_v61_20261230.manifest.json`；脚本 `ml/data/web_ads_20261226/build_v61.py`，来源见 `SOURCES.md`；无归一化碰撞，全部新写衍生句不含用户原文；只用于训练/可见评估，不进入 locked600/curated275/public holdout。
- **训练与门禁**：基线 v5.4.6 候选 A（ONNX sha256 `a159e2b0da593c5cf6f308b2e4c3d4b57bdbae27dccb137977bdf342705a800f`），warm-start、词表冻结 1,319、阈值 0.75；在 `data_v5_nodebias` 训练集并入 40 条合并反馈 + 全部 hard cases（v55 97、v56 34、v57 12、v58 10、v59 64、v60 54、v61 54 及历史）：extra-train 接收 **1,540 行**、guard exact 13 / similar 3；正样本 ×10、负样本 ×14；3 epochs、batch 256、lr 3e-4、weight decay 1e-4、dropout .35、label smoothing .05、token dropout .25、patience 2、seed 20241221、6 线程、warm-start 13 tensors、538,498 参数；train=61,188、val=4,000；best epoch 2、总耗时 438.31 s。全部 gate PASS：curated275 .9469/.0062/.9985（TP107/FP1/TN161/FN6）、old269 .9450/.0063/.9985（TP103/FP1/TN159/FN6）、locked600 .9337/.0074/.9959（TP183/FP3/TN401/FN13）、publicHoldoutEnglish .9302/0/.9980（TP40/FP0/TN426/FN3）、generatedTest .9611/.0110/.9978（TP2272/FP18/TN1618/FN92）；val .9621/.0133/.9960（TP2106/FP24/TN1787/FN83）；reported-FP 176 行 0 误拦；extraTrainRows 1,516 R .9966/FPR 0/AUC 1.0；接口/资产 2,175,711 B（≤4 MiB）通过；阈值与门禁未修改。训练日志 `scripts/qa/artifacts/model_web_20261226/train_v5.4.7_A.log`；复核报告 `ml/artifacts/v5.4.7_candidate_A/v56_eval_report.json`：新 8 条 8/8、合并 40 条 40/40、v61 54/54、v60 54/54、v59 64/64、v58 10/10、v57 12/12、v56 34/34、v55 97/97、v54 85/85 全对；旧视图 `feedback_new4` 15/16、`feedback_combined34` R .9333（旧芝麻信用 label1 行现为正常、其旧标注已被最新反馈推翻）、`feedback_new3` 12/13、`feedback_new` 5/6、`feedback_all29` 27/29（历史流量查询/芝麻信用旧标注修正）。`eval_v56_onnx.py` 已新增 `v61`、`feedback_new5`、`feedback_combined40` 集合并保留全部旧视图。
- **产物与发布**：候选 `ml/artifacts/v5.4.7_candidate_A/`（ONNX 2,160,544 B sha256 `c6d16dbf2f40d91491377bef2a7b49f50b837b200225fcff6582c66bce1fb6e1`、vocab 14,457 B `193b6479dea2525f9b0e740effc8ef49bb634237c04c2213149064bd9bc89b75`、meta 710 B `b406237482103ef0fbca189e096e809e9d871794c8bddbd2396e022667a3ae01`）；`prepare_release.py` 复制到 staging `ml/artifacts/v5.4.7_release_assets/`，写入 `update/model.json`（version 5.4.7，publishedAt `2026-12-30T15:19:41Z`，Pages 主源 + 三镜像）、`THANKS.md`（匿名 ×13，采纳 8 条）与 `ml/artifacts/v5.4.7_release_notes.md`（含本版修复说明）；`--verify-only`（显式参数）OK。GitHub Release `model-v5.4.7` 已创建（id 504119470，published `2026-12-30T15:21:45Z`；资产 id 972426387/972426910/972427015，digest 与候选一致）。仅在线模型热更新，`app/src/main/assets/ai/` 与 ADeona v1.5.8 APK 内置仍为 v5.4.0。发布后核验 Pages `/update/model.json` 返回 version 5.4.7，三资产直链下载大小与 SHA-256 全部一致（`scripts/qa/artifacts/model_web_20261226/pages_547/`）；本轮 ack `requested=4 deleted=4`，复核 fetch `item_count=0`。
- **复现**：`ml/.venv/Scripts/python.exe -X utf8 ml/retrain_from_feedback.py --baseline-dir <repo>/ml/artifacts/v5.4.6_candidate_A --feedback <repo>/ml/artifacts/user_feedback_20261230b/decoded/feedback_round_combined40.jsonl --out-dir <repo>/ml/artifacts/v5.4.7_candidate_A --work-dir <repo>/ml/artifacts/v5.4.7_work_A --version 5.4.7 --extra-train-repeat 10 --extra-train-repeat-neg 14 --threads 6`；评估用 `ml/data/web_ads_20261226/eval_v56_onnx.py <candidate> 0.75`。
