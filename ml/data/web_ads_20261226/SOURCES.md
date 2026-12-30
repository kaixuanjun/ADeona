# v5.5 hard cases — sources and method (2026-12-26)

## Trigger

Six user-feedback rows (4 encrypted envelopes) decrypted on 2026-12-26 with
`ml/fetch_feedback.py` + `ml/consume_feedback.py`:

- 3 correct ad labels (McDonald's coupon / annual-card promotions)
- 1 false positive: official wind warning from a weather app
  ("大风蓝色预警 秦皇岛市气象台…", model v5.4.0 scored 0.9249)
- 2 missed ads: weather-app moon-event campaign (0.3996) and QQ friend-feed
  engagement bait (0.2042)

Because the weekly retrain threshold is 20 valid feedback lines and only 6
were available, we expanded them with newly written blueprints.

## Public web references used

- `https://www.weather.com.cn/alarm/index.shtml` and
  `https://www.weather.com.cn/alarm/alarm_list.shtml` — official warning
  format reference (warning colour/type + issuing observatory + timestamp +
  forecast + advice). The page loads warning bodies dynamically; templates
  were written in the same official register.
- `https://maimai.cn/article/detail?efid=VOOUrpcznDitR7wh_1WCaw&fid=1679303296`
  ("关于Push运营，我总结了4个文案选题、写作技巧") — push-copy techniques
  (emotional resonance, concrete product need, conversational voice,
  scene-based framing). Saved copy: `scripts/qa/artifacts/model_web_20261226/maimai_push.html`.
- Earlier v5.4 public corpora (12321 warning articles, focus.scol.com.cn,
  sohu.com) were reused for style consistency.

Chinese search engines returned anti-bot pages or irrelevant results; direct
site fetches above were used instead.

## Label policy

- label 1: coupons/discounts, seasonal or annual-report engagement bait,
  "your friend posted/interacted" feed prompts, app-engagement promotions.
- label 0: official weather warnings/updates, ordinary forecasts,
  personal chat and transactional notices.

No real user-feedback text is copied into `ml/data/hard_cases_v55_20261226.jsonl`.
The real rows stay in the encrypted feedback pipeline and are supplied to
training via `--feedback`.

## Files

- Builder: `ml/data/web_ads_20261226/build_v55.py`
- Dataset: `ml/data/hard_cases_v55_20261226.jsonl` (97 rows: 54 pos / 43 neg)
- Manifest: `ml/data/hard_cases_v55_20261226.manifest.json`
- Baseline/candidate metrics: saved alongside training artifact under
  `ml/artifacts/` once evaluated.

All rows have `split=train` and are never part of locked evaluation sets.

## v5.6 supplement (2026-12-26, second feedback batch)

Source: the local, encrypted feedback batch uploaded 2026-12-26 (5 envelopes,
7 valid lines, 6 kept after duplicate merge; 3 false positives + 3 correct
ads). The 3 new false positives were:

- game system notice: 特勤处制造完成 物品已全部制造完成
- QQ chat: 玄源 可以啊，这还原度，这就做出来了
- QQ chat: 玄源 哈哈，先把思路理好，这些问题慢慢修复，慢工出细活

The exact rows stay only in the gitignored encrypted feedback pipeline and
are supplied to training via `--feedback`. `build_v56.py` writes 34 new
training-only derivatives (12 game-progress / task-completion notices and
22 sender-prefixed QQ-style casual chat messages); no positive rows are
fabricated, and the builder rejects normalized collisions with existing
datasets and both feedback batches.

- Builder: `ml/data/web_ads_20261226/build_v56.py`
- Dataset: `ml/data/hard_cases_v56_20261226.jsonl` (34 rows: 0 pos / 34 neg)
- Manifest: `ml/data/hard_cases_v56_20261226.manifest.json`
- Evaluation script: `ml/data/web_ads_20261226/eval_v56_onnx.py`

## v5.7 supplement (late 2026-12-26 feedback envelope)

A late envelope (`20261226-085611-eae9b5.json`, uploaded 08:56 UTC) brought 3
valid lines: one was already in the earlier batch and 2 were new QQ false
positives about API/plugin/Claude usage costs and model misunderstanding.
`build_v57.py` writes 12 newly written QQ developer-chat variants (label 0:
API cost, plugins, Claude prompt issues, local environment, deployment/log
debugging); the exact rows remain only in the local feedback pipeline.

- Builder: `ml/data/web_ads_20261226/build_v57.py`
- Dataset: `ml/data/hard_cases_v57_20261226.jsonl` (12 rows: 0 pos / 12 neg)
- Manifest: `ml/data/hard_cases_v57_20261226.manifest.json`

## v5.8 supplement (newest 2026-12-26 feedback envelope, 09:33 UTC)

The newest envelope (`20261226-093317-ade137.json`, uploaded 09:33 UTC) has 3
valid label-1 lines: McDonald's weekend combo/5-piece fried-chicken/Angus
promo notifications. `build_v58.py` writes 10 newly written McDonald's-style
promo variants (label 1) around the same combo/coupon themes; exact rows stay
only in the local feedback pipeline.

- Builder: `ml/data/web_ads_20261226/build_v58.py`
- Dataset: `ml/data/hard_cases_v58_20261226.jsonl` (10 rows: 10 pos / 0 neg)
- Manifest: `ml/data/hard_cases_v58_20261226.manifest.json`
- SHA256: `c30ea466683a820ee3651b419f363cefe3f5fd801ff56a55b0246b4380ce13c3`

## v5.9 supplement (2026-12-27 feedback envelopes)

Four anonymous envelopes uploaded on 2026-12-27 (client 1.5.8, model 5.4.4)
produced 13 unique rows after within-round dedupe: 9 false-positive WeChat
project-group technical chats, 1 missed_ad China Mobile AI-dou expiry reminder,
and 3 correct_ad rows (China Mobile flow query, Telegram search bot, Google
Play updates). `build_v59.py` writes 64 newly written derivatives: 30 negative
WeChat-style project chats, 18 positive telecom service/points reminders,
8 positive app-store update notices and 8 positive Telegram search promos.
Exact uploaded rows stay only in the local feedback pipeline.

- Builder: `ml/data/web_ads_20261226/build_v59.py`
- Dataset: `ml/data/hard_cases_v59_20261227.jsonl` (64 rows: 34 pos / 30 neg)
- Manifest: `ml/data/hard_cases_v59_20261227.manifest.json`
- SHA256: `9cd4aa307455adad163676084a71bc8874e08581509e5d98a994d095717107f9`

## v6.0 supplement (2026-12-29 feedback envelopes)

Three anonymous envelopes uploaded on 2026-12-27/28 (client 1.5.8, model 5.4.5)
produced 16 rows after within-round dedupe: 9 were repeated WeChat project-group
chats already trained, and 7 were new. `build_v60.py` writes 54 newly written
derivatives around those 7 topics: 36 negative rows (WeChat group notices,
Alipay transaction notices, Meituan order-protection notices, telecom usage
queries) and 18 positive rows (McDonald's price promos, Alipay credit /
pay-later promotions). Exact uploaded rows stay only in the local feedback
pipeline; the builder rejects normalized collisions with existing datasets.

- Builder: `ml/data/web_ads_20261226/build_v60.py`
- Dataset: `ml/data/hard_cases_v60_20261229.jsonl` (54 rows: 18 pos / 36 neg)
- Manifest: `ml/data/hard_cases_v60_20261229.manifest.json`
- SHA256: `187ba4abe6a1495a585575e0921c3ef0c44e11e1ea6a68d5c7ea260309a6e22e`

## v6.1 supplement (2026-12-29/30 feedback envelopes)

Four anonymous envelopes (client 1.5.8, model 5.4.6) contained 13 valid lines
and 8 kept after within-batch dedupe. One was an exact
same-label duplicate of prior feedback (`交易提醒 ...`), one exact row
(`芝麻信用丨先用后付服务已使用 ...`) conflicted with the prior label and is
updated to the latest `false_positive` label, and the remainder are new rows
(insurance/惠民保 promo, civic-campaign SMS, telecom 5G survey, WeChat shared
article, WeChat personal chat). `build_v61.py` writes 54 newly written
derivatives: 30 negative rows (WeChat personal chats and shared articles,
Alipay service-usage notices) and 24 positive rows (insurance promos, civic
campaign SMS, telecom survey invitations). Exact rows stay in the local
feedback pipeline only.

- Builder: `ml/data/web_ads_20261226/build_v61.py`
- Dataset: `ml/data/hard_cases_v61_20261230.jsonl` (54 rows: 24 pos / 30 neg)
- Manifest: `ml/data/hard_cases_v61_20261230.manifest.json`
- SHA256: `a22fc1a69fa954312dc564706501a1bad4dc21d294ce07237cc249933f43a4e7`
