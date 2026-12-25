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
