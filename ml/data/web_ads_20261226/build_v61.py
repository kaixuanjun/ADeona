# -*- coding: utf-8 -*-
"""Build v61 hard cases from the 2026-12-29/30 feedback envelopes.

Blueprints:
- WeChat personal chat false positives (label 0)
- WeChat shared news/article cards false positives (label 0)
- Alipay service-usage notices now marked false positive (label 0)
- Insurance / 惠民保 promo SMS (label 1)
- Civic-campaign / 文明办 SMS marked missed ad (label 1)
- Telecom 5G service-survey invitations with links (label 1)

All texts are newly written derivatives; exact uploaded rows stay in the local
feedback pipeline only. Training/visible-eval only.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ML = Path(__file__).resolve().parents[2]
OUT = ML / "data" / "hard_cases_v61_20261230.jsonl"
MANIFEST = ML / "data" / "hard_cases_v61_20261230.manifest.json"
GROUP = "v61_new_round_20261230"
SOURCE = "feedback_derived_20261230_new"

WECHAT_PERSONAL_CHAT_NORMAL: list[str] = [
    "李然—阿哲 [2条]李然—阿哲: 这两天模型调用量大概多了七倍，账单看着有点吓人",
    "周周—小陈 [3条]小陈: 我昨天跑了个实验，用了差不多五倍的 token",
    "小敏—阿凯 [1条]阿凯: 最近工作忙，回消息慢了点，周末再聊",
    "阿宁—小周 [4条]小周: 你上次说的那家面馆我也去了，味道确实不错",
    "张雯喆—晓时 [2条]张雯喆—晓时: 这批数据量比预估多了七倍，得再跑一会儿",
    "王哥—小李 [2条]小李: 电脑刚更新完系统，重启一下应该就好了",
    "陈晨—阿泽 [3条]阿泽: 明天上午我把资料整理好发你邮箱，记得查收",
    "小周—阿凯 [5条]小周: 地铁快到了，你先在出口等我一下",
    "李工—张工 [2条]张工: 这个月 API 调用费用比上月多了一倍，得控制一下用量",
    "小刘—阿文 [1条]阿文: 刚看到消息，晚点我给你回电话",
    "阿杰—小凯 [4条]阿杰: 周六下午打球吗，场地我已经订好了",
    "张敏—小莉 [3条]小莉: 你要的那本书我找到了，明天带给你",
]

WECHAT_SHARED_ARTICLE_NORMAL: list[str] = [
    "陈医生—患者群 [链接] 专家解读：阿尔茨海默病早期筛查有哪些新进展",
    "孙医生—健康交流群 [链接] 全国首例新型靶向药注射完成，患者恢复情况良好",
    "科技日报—读书群 [链接] 新一代大模型发布，推理速度提升三倍",
    "李然—阿哲 [链接] 一篇文章讲清楚：如何在家自测血压",
    "小周—小陈 [链接] 科普：为什么冬天更容易感冒",
    "阿哲—家人群 [链接] 医生提醒：冬季心脑血管疾病预防要点",
    "同学群 [分享] 央视新闻：2027年春运售票时间公布",
    "家人群 [链接] 健康科普：每天走多少步比较合适",
    "读书会 [链接] 这本科普书讲得不错，推荐你看看",
    "项目组 [链接] 开源社区版本更新说明，修复了几个已知问题",
]

ALIPAY_SERVICE_USAGE_NORMAL: list[str] = [
    "芝麻信用丨先用后付服务已生效，订单确认收货后自动扣款，点击查看详情>",
    "先用后付服务已使用，0元下单，确认收货后再付款，点击查看订单>",
    "支付宝服务通知：您的自动续费已关闭，点击查看签约管理>",
    "支付宝提醒：您的乘车码已开通，点击查看乘车记录>",
    "芝麻信用服务已使用：信用免押租借订单已完成，点击查看详情>",
    "支付宝服务通知：您的免密支付已开启，点击查看扣款设置>",
    "您已使用花呗分期服务，本月账单已生成，点击查看账单详情>",
    "先享后付订单已收货，系统将按约定扣款，点击查看订单详情>",
]

INSURANCE_PROMO_AD: list[str] = [
    "【支付宝】2026年度天津惠民保延期至12月31日！错过无法补缴，去参保：u.alipay.cn/abc12 拒收请回复R",
    "【惠民保】2027年度参保通道即将关闭，错过再等一年，点击链接立即参保，拒收请回复R",
    "【医保补充】百万医疗险限时开放参保，每月仅需几元，点击查看保障详情，拒收请回复R",
    "【城市惠民保】本年度参保延期至月底，错过无法补缴，点击链接为家人参保，拒收请回复R",
    "【商业医疗险】首月1元体验，最高保障600万，点击立即领取，拒收请回复R",
    "【全民保】住院医疗补充险限时特惠，带病也可参保，点击链接查看，拒收请回复R",
    "【惠民保提醒】您的参保资格待确认，今天截止办理，点击链接立即确认，拒收请回复R",
    "【健康保障】重疾险限时开放投保，最高赔付50万，点击了解详情，拒收请回复R",
]

CIVIC_CAMPAIGN_SMS_AD: list[str] = [
    "【秦皇岛经开区文明办】移风易俗树新风：自觉抵制低俗婚闹，坚持婚事新办，共建文明美好家园！拒收请回复R",
    "【海港区文明办】倡导文明新风：婚事新办、丧事简办，反对铺张浪费、大操大办，做文明市民！拒收请回复R",
    "【市文明办】创建文明城市，人人有责：讲文明话、办文明事、做文明人，共建美好家园！拒收请回复R",
    "【街道文明办】移风易俗宣传：抵制高价彩礼，倡导喜事新办，树立文明新风尚！拒收请回复R",
    "【区文明办】文明祭扫倡议：鲜花祭奠、绿色环保，不燃放烟花爆竹，共建绿色家园！拒收请回复R",
    "【社区文明办】弘扬传统美德，厉行勤俭节约，反对餐饮浪费，文明健康过新年！拒收请回复R",
    "【县文明办】乡风文明建设：尊老爱幼、邻里互助，抵制迷信陋习，倡导健康生活！拒收请回复R",
    "【文明办】社会公德宣传：爱护公共环境，遵守公共秩序，争做文明有礼好市民！拒收请回复R",
]

TELECOM_SURVEY_AD: list[str] = [
    "中国移动 尊敬的用户，感谢使用5G网络！邀请您对我们的服务进行评价，点击链接 https://dx.10086.cn/abc123 参与（正常消耗流量）。如已参加请忽略。【中国移动】",
    "中国联通 服务评价邀请：您对本月宽带和移动网络体验满意吗？点击链接参与满意度调查，有机会领取流量包。【中国联通】",
    "中国电信 诚邀您参与服务满意度调查，点击链接完成问卷即可获得10元话费券，期待您的10分好评！【中国电信】",
    "河北移动 欢迎使用5G网络，请为我们的网络质量打分，点击链接 https://dx.10086.cn/xyz 参与评价，感谢支持！",
    "中国移动 您有一份满意度问卷待填写，点击链接评价网络和服务体验，完成后可参与抽奖，回复TD退订。",
    "中国联通 您本月流量使用正常，邀请您评价近期网络体验，点击链接参与，您的意见对我们很重要。",
    "中国电信 服务回访：请您对装维工程师的服务进行评价，点击链接打分，感谢您的支持与配合。",
    "中国移动 5G服务体验调查开始啦，点击链接参与问卷，告诉我们您的真实感受，优质网络需要您的评价！",
]


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[\s\W_]+", "", text, flags=re.UNICODE)


def rows_to_check(path: Path):
    if path.suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("rows") or data.get("cases") or []
        return data
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def existing_texts() -> set[str]:
    seen: set[str] = set()
    files = [
        ML / "data" / "train.jsonl",
        ML / "data" / "val.jsonl",
        ML / "data" / "test.jsonl",
        *(p for p in sorted((ML / "data").glob("hard_cases_*.jsonl")) if p.resolve() != OUT.resolve()),
        ML / "test_cases.json",
        ML / "locked_eval" / "locked_cases.json",
        ML / "public_corpora" / "processed" / "public_holdout.jsonl",
        *(p for p in sorted((ML / "artifacts").glob("user_feedback_*/decoded/*.jsonl"))),
        *(p for p in sorted((ML / "artifacts").glob("user_feedback_*/**/*feedback_round*.jsonl"))),
    ]
    for path in files:
        if not path.exists():
            continue
        try:
            rows = rows_to_check(path)
        except Exception:
            continue
        for row in rows:
            text = row.get("text") if isinstance(row, dict) else None
            if isinstance(text, str):
                seen.add(norm(text))
    return seen


def main() -> int:
    seen = existing_texts()
    local_seen: set[str] = set()
    collisions: list[str] = []
    rows: list[dict] = []

    def add(texts: list[str], label: int, category: str) -> None:
        for text in texts:
            key = norm(text)
            if key in seen:
                collisions.append(text)
            if key in local_seen:
                raise SystemExit(f"duplicate within v61: {text}")
            local_seen.add(key)
            rows.append({"text": text, "label": label, "source": SOURCE, "category": category,
                         "group": GROUP, "split": "train", "style": "feedback_blueprint_synthetic"})

    add(WECHAT_PERSONAL_CHAT_NORMAL, 0, "wechat_personal_chat_normal")
    add(WECHAT_SHARED_ARTICLE_NORMAL, 0, "wechat_shared_article_normal")
    add(ALIPAY_SERVICE_USAGE_NORMAL, 0, "alipay_service_usage_normal")
    add(INSURANCE_PROMO_AD, 1, "insurance_promo_ad")
    add(CIVIC_CAMPAIGN_SMS_AD, 1, "civic_campaign_sms_ad")
    add(TELECOM_SURVEY_AD, 1, "telecom_survey_ad")
    if collisions:
        raise SystemExit("normalized collisions with existing data: " + "; ".join(collisions))
    rows.sort(key=lambda r: (r["category"], r["text"]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    sha = hashlib.sha256(OUT.read_bytes()).hexdigest()
    labels = {0: sum(1 for r in rows if r["label"] == 0), 1: sum(1 for r in rows if r["label"] == 1)}
    by_cat: dict[str, int] = {}
    for r in rows:
        by_cat[r["category"]] = by_cat.get(r["category"], 0) + 1
    manifest = {
        "version": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "script": "ml/data/web_ads_20261226/build_v61.py",
        "dataset": "ml/data/hard_cases_v61_20261230.jsonl",
        "datasetSha256": sha,
        "total": len(rows),
        "labelCounts": {"normal": labels[0], "ad": labels[1]},
        "byCategory": by_cat,
        "sources": [
            "2026-12-29/30 four anonymous feedback envelopes (client 1.5.8 / model 5.4.6): 13 valid lines, 8 kept after within-batch dedupe; 1 same-label duplicate of prior feedback, 1 cross-round conflict updated to latest false_positive; 6 genuinely new rows plus the replacement",
        ],
        "notes": [
            "All texts are newly written derivatives; exact user feedback rows remain only in the local feedback pipeline.",
            "Training-only; never included in locked/curated/public holdout evaluation sets.",
            "Negative rows cover WeChat personal chats/shared articles and Alipay service-usage notices; positives cover insurance promos, civic campaign SMS and telecom survey invitations.",
        ],
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
