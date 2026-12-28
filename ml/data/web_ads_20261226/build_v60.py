# -*- coding: utf-8 -*-
"""Build v60 hard cases from the 2026-12-29 feedback envelopes.

Blueprints:
- WeChat group notices / crew call-ups and project chat (label 0)
- Alipay transaction/notification rows accidentally flagged (label 0)
- Meituan delivery-protection / order-status notices (label 0)
- China Mobile / Unicom / Telecom usage and bill queries (label 0)
- McDonald's price/combo promos (label 1)
- Alipay credit / pay-later service promos (label 1)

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
OUT = ML / "data" / "hard_cases_v60_20261229.jsonl"
MANIFEST = ML / "data" / "hard_cases_v60_20261229.manifest.json"
GROUP = "v60_new_round_20261229"
SOURCE = "feedback_derived_20261229_new"

WECHAT_NOTICE_NORMAL: list[str] = [
    "视讯工作室 [3条]王老师: @所有人 本周五下午两点拍新春祝福视频，能参加的同学在群里回复一下，谢谢",
    "校园视频组 [5条]小林: 明天下午三点在操场集合拍素材，请大家带上相机和反光板",
    "社团联谊群 [8条]周同学: 元旦晚会节目单已经发到群文件，各节目负责人确认一下出场顺序",
    "拍片小分队 [2条]李姐: 周六上午九点开始布景，男生负责搬灯架，女生负责道具清点",
    "研究生班级群 [4条]班长: 下周一上午交中期报告，文件命名格式是学号加姓名，别忘了签字",
    "实验室通知群 [6条]张师兄: 今天下午三点开会讨论实验安排，地点在学院楼302，请准时参加",
    "摄影协会 [7条]陈同学: 年终分享会改到周三晚上七点，地点换成活动中心二楼",
    "项目讨论组 [9条]赵老师: 开题报告下周三前发我邮箱，组里每个人都要准备五分钟汇报",
    "剪辑交流群 [3条]孙同学: 素材我上传到群共享了，有空的人先挑一下需要用的镜头",
    "视讯搬砖队 [4条]魏主席: 31号下午的拍摄安排不变，有事的同学提前说一声，没回复的默认到场",
    "学生会群 [2条]李同学: 明天中午十二点半在食堂门口集合，把活动海报贴到公告栏",
    "寝室通知群 [5条]宿管阿姨: 周日上午检查卫生，请大家提前整理桌面和阳台，不要把东西堆在过道",
]

ALIPAY_TXN_NORMAL: list[str] = [
    "交易提醒 您有一笔支出交易已完成，点击查看账单详情",
    "付款成功 您刚才向商户付款18.50元，点击查看本笔交易记录",
    "账单提醒 本月生活缴费已扣款，可在账单详情中查看明细",
    "交易提醒 您的零钱提现已到账，点击查看到账银行卡信息",
    "收款到账 您收到一笔转账，点击查看交易详情",
    "支付通知 您有一笔自动扣款已完成，金额15.00元，点击查看详情",
    "还款提醒 您的本月账单还款成功，点击查看还款记录",
    "转账通知 您已向好友完成转账，点击查看转账详情",
]

MEITUAN_PROTECTION_NORMAL: list[str] = [
    "您的准时宝和放心吃服务已生效，订单配送更有保障，点击查看服务详情>>",
    "您已成功投保准时宝，骑手超时将按规则赔付，点击查看订单保障",
    "放心吃服务已为您开启，本单食品安全有保障，点击了解保障范围>>",
    "您的订单已购买准时宝，预计送达时间以订单页面为准，点击查看详情",
    "美团外卖提醒：您的外卖订单已由骑手取餐，点击查看配送进度>>",
    "您的订单已送达，请及时取餐，如有问题可在订单页联系商家",
    "商家已接单，正在准备您的餐品，点击查看预计送达时间",
    "您的外卖正在配送中，骑手距离您还有500米，点击查看订单详情",
]

TELECOM_USAGE_NORMAL: list[str] = [
    "中国移动【流量查询】尊敬的客户，您好！您本月套餐流量已使用28.60GB，剩余11.40GB，详情请登录中国移动App查看。",
    "中国联通【流量查询】您本机本月通用流量已使用15.2GB，剩余6.8GB，查询详情请点击官方客户端。",
    "中国电信【话费查询】您本月已消费话费46.00元，账户余额89.50元，具体账单请登录电信营业厅查看。",
    "中国移动【套餐余量】截至今日，您套餐内语音剩余320分钟，流量剩余8.50GB，详情登录客户端查看。",
    "中国联通【流量提醒】您本月已使用18.4GB，剩余流量12.1GB，本提醒仅用于流量使用情况查询。",
    "中国电信【账单查询】您本月账单金额为59.00元，其中套餐费49元，点播费10元，详情请登录客户端。",
    "中国移动【余额提醒】截至当前，您的账户余额为126.80元，本月已产生话费32.50元，点击查看账单明细。",
    "中国电信【用量查询】您本月固话通话已使用86分钟，宽带流量已使用42GB，详情请登录客户端查看。",
]

MCD_PROMO_AD: list[str] = [
    "限时14.9元！麦辣鸡腿堡+薯条两件套今日上线，会员到店取餐更划算，点击领取优惠券>>",
    "跨年狂欢倒计时！板烧鸡腿堡搭配麦辣鸡翅、薯条和可乐，年末套餐限时特价等你来抢>>",
    "周末吃堡好价不停！29.9元安格斯牛肉堡两件套限时回归，浓香芝士搭配现煎牛肉饼，点击下单>>",
    "麦麦炸鸡组合回归！鸡翅、麦乐鸡、脆汁鸡自由搭配，四宫格39.8元起，金卡会员免配送费>>",
    "新年第一顿吃堡！双层安格斯加薯条可乐，限时套餐39.9元起，优惠仅限本周，点击立即抢购>>",
    "早餐限时特惠！猪柳蛋麦满分配咖啡只要12.9元，工作日早上十点半前供应，点击领取早餐券>>",
    "麦乐送下单立减配送费，香辣鸡腿堡套餐限时24.9元，夜宵时段也能送，点击查看附近门店>>",
    "人气小食第二份半价！麦辣鸡翅、脆汁鸡和麦乐鸡任选，周末和朋友一起拼单更划算>>",
    "麦金卡会员日福利：特价套餐加积分翻倍，安格斯系列和麦辣鸡翅套餐低至六折，点击开通>>",
    "新年聚惠套餐上线！双堡双饮加小食组合49.9元起，提前预订免排队，点击查看菜单>>",
]

ALIPAY_CREDIT_AD: list[str] = [
    "芝麻信用｜先用后付额度已更新 0元下单，确认收货后再付款，点击查看可用额度>",
    "花呗分期限时优惠 本月账单可分3期，手续费低至5折，点击领取分期券>",
    "支付宝先用后付服务升级 下单无需先付款，收货后再自动扣款，点击开启体验>",
    "芝麻信用福利提醒 信用分达标可享免押租借、先用后付等权益，点击查看专属特权>",
    "先享后付新客礼 首单可享立减8元，0元下单收货再付，名额有限，点击立即领取>",
    "花呗月月有余限时活动 本月消费满200元可领还款红包，点击查看是否符合领取条件>",
    "信用生活福利周 共享充电宝、视频会员可先享后付，免押金开通，点击领取权益>",
    "花呗提额提醒 根据近期信用记录评估，您的可用额度有机会提升，点击查看详情>",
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
                raise SystemExit(f"duplicate within v60: {text}")
            local_seen.add(key)
            rows.append({"text": text, "label": label, "source": SOURCE, "category": category,
                         "group": GROUP, "split": "train", "style": "feedback_blueprint_synthetic"})

    add(WECHAT_NOTICE_NORMAL, 0, "wechat_group_notice_normal")
    add(ALIPAY_TXN_NORMAL, 0, "alipay_transaction_notice_normal")
    add(MEITUAN_PROTECTION_NORMAL, 0, "meituan_order_protection_normal")
    add(TELECOM_USAGE_NORMAL, 0, "telecom_usage_info_normal")
    add(MCD_PROMO_AD, 1, "mcdonalds_price_promo_ad")
    add(ALIPAY_CREDIT_AD, 1, "alipay_credit_paylater_ad")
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
        "script": "ml/data/web_ads_20261226/build_v60.py",
        "dataset": "ml/data/hard_cases_v60_20261229.jsonl",
        "datasetSha256": sha,
        "total": len(rows),
        "labelCounts": {"normal": labels[0], "ad": labels[1]},
        "byCategory": by_cat,
        "sources": [
            "2026-12-29 three anonymous feedback envelopes: 21 valid lines, 16 kept within batch, 7 new unique after cross-round dedup (9 dup rows already in prior feedback); latest China Mobile flow-query row labeled false_positive supersedes two earlier correct_ad rows of the same template",
        ],
        "notes": [
            "All texts are newly written derivatives; exact user feedback rows remain only in the local feedback pipeline.",
            "Training-only; never included in locked/curated/public holdout evaluation sets.",
            "Negative rows cover WeChat group notices, Alipay transaction notices, Meituan delivery-protection notices and telecom usage queries; positives cover McDonald's price promos and Alipay credit/pay-later service promos.",
        ],
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
