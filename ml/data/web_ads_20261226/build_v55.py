# -*- coding: utf-8 -*-
"""Build v5.5 training rows from real user feedback blueprints (2026-12-26).

The six real feedback rows are intentionally not duplicated here; they are kept
in the encrypted feedback pipeline (`--feedback`).  This file adds *new* rows
inspired by those blueprints and by public push-copy / weather-warning sources.

Policy:
  label 1 = promotional / engagement-bait notification (ads, coupons, "your
            friend posted", annual-report bait)
  label 0 = official weather warnings, weather information, personal chat and
            transactional notifications

All texts below are newly written derivatives, not copied from private user
messages.  They are training-only and never enter locked evaluation sets.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ML = Path(__file__).resolve().parents[2]
ROOT = ML.parent
OUT = ML / "data" / "hard_cases_v55_20261226.jsonl"
MANIFEST = ML / "data" / "hard_cases_v55_20261226.manifest.json"
GROUP = "v55_web_alert_20261226"
SOURCE = "web_derived_20261226"

POSITIVE: list[tuple[str, str]] = [
    # --- astronomical / seasonal engagement bait (from weather-app feedback) ---
    ("年度最大满月今晚登场 抬头就能看见，快喊上家人一起赏月 >", "astro_engagement"),
    ("年度最小满月限时营业中 去捕捉这枚宇宙级“小月亮” >", "astro_engagement"),
    ("今晚超级月亮最佳观测时间公布 点击查看你家门口的观月坐标 >", "astro_engagement"),
    ("双子座流星雨今晚极大 别错过今年最后一场浪漫 >", "astro_engagement"),
    ("2026年第一场流星雨来了 收藏这份观测指南 >", "astro_engagement"),
    ("年度最大满月拍摄攻略已送达 带上这份好运去打卡 >", "astro_engagement"),
    ("今晚的月亮又大又圆 点击生成你的专属赏月海报 >", "astro_engagement"),
    ("年度天文奇观限时上演 点击预约提醒，别错过这波浪漫 >", "astro_engagement"),
    ("月全食今晚现身 点击领取你的观测时间表 >", "astro_engagement"),
    ("年度最大满月限时营业中 点击解锁你的观月福签 >", "astro_engagement"),
    ("新年第一轮满月已上线 快来领取你的开年好运 >", "astro_engagement"),
    ("超亮流星划过夜空 点击查看你的2026许愿清单 >", "astro_engagement"),

    # --- social-feed engagement (from QQ feedback) ---
    ("空友爱看动态 你的好友【Lily】互动过", "social_feed_ad"),
    ("你的好友刚刚发布了新动态，快来看看吧", "social_feed_ad"),
    ("好友互动过你的动态，点击查看谁来过", "social_feed_ad"),
    ("你的好友更新了状态，去看看TA的新鲜事", "social_feed_ad"),
    ("你的好友刚刚逛了你的空间，回访一下？", "social_feed_ad"),
    ("小王等3位好友发布了新动态，点击查看", "social_feed_ad"),
    ("有好友收藏了你的朋友圈，点击查看详情", "social_feed_ad"),
    ("你的好友刚刚赞了你的动态，快去看看", "social_feed_ad"),
    ("你关注的人发布了新作品，点击立即查看", "social_feed_ad"),
    ("好久不见，你的好友上线了，去打个招呼吧", "social_feed_ad"),
    ("你的好友刚刚完成了今日打卡，点击查看TA的进度", "social_feed_ad"),
    ("朋友们的周末动态已更新，点击回顾精彩瞬间", "social_feed_ad"),

    # --- food / coupon ads (from McDonald's feedback) ---
    ("0元领麦辣鸡翅 会员专享，今天下单立减5元>>", "food_coupon_ad"),
    ("限时福利 麦当劳早餐两件套9.9元起，点击领取>>", "food_coupon_ad"),
    ("第二份半价！麦旋风新品限时上市，点击下单>>", "food_coupon_ad"),
    ("会员日专享 满30减8元，优惠券今日生效>>", "food_coupon_ad"),
    ("新品外卖已上线 首单立减10元 点击尝鲜>>", "food_coupon_ad"),
    ("冬日热饮第二杯半价 现在下单就送小食>>", "food_coupon_ad"),
    ("【星巴克】圣诞限定饮品上市，买一送一限时开启>>", "food_coupon_ad"),
    ("瑞幸咖啡新用户首杯9.9元，点击领取优惠券>>", "food_coupon_ad"),
    ("肯德基疯狂星期四 8件套49.9元，点击抢购>>", "food_coupon_ad"),
    ("蜜雪冰城满10减3元优惠券即将过期，点击使用>>", "food_coupon_ad"),
    ("霸王茶姬新品买一送一，今日限定>>", "food_coupon_ad"),
    ("喜茶会员日专享第二杯半价，点击点单>>", "food_coupon_ad"),
    ("麦当劳圣诞“食”光全明星8件套49.9元起，点击开通麦金卡>>", "food_coupon_ad"),
    ("华莱士全鸡汉堡买一送一，限时福利点击领取>>", "food_coupon_ad"),

    # --- e-commerce / seasonal campaigns ---
    ("【淘宝】年终好价节 跨店满300减50，爆款5折起，点击抢购>>", "ecommerce_seasonal_ad"),
    ("【京东】圣诞礼遇季 满199减30，点击查看你的专属优惠>>", "ecommerce_seasonal_ad"),
    ("【拼多多】跨年百亿补贴 限时领券再减20，点击领取>>", "ecommerce_seasonal_ad"),
    ("【美团】外卖神券节 天天领18元券包，点击立即领取>>", "ecommerce_seasonal_ad"),
    ("【携程】年末旅行灵感已送达 机票低至2折，点击查看>>", "ecommerce_seasonal_ad"),
    ("【飞猪】双旦出游季 酒店预订立减100元，点击领券>>", "ecommerce_seasonal_ad"),
    ("叮～你的2026年度听歌报告已生成，点击查看你的年度关键词 >", "ecommerce_seasonal_ad"),
    ("年度账单出炉 点击查看你这一年花得最值的一笔 >", "ecommerce_seasonal_ad"),
    ("圣诞限定皮肤已上线 登录即可领取，错过等一年 >", "ecommerce_seasonal_ad"),
    ("你的2026新年签已送达 点击抽取好运 >", "ecommerce_seasonal_ad"),
    ("跨年倒计时3天 点击领取你的跨年红包 >", "ecommerce_seasonal_ad"),
    ("新年第一份礼物待查收 点击开启限时福利 >", "ecommerce_seasonal_ad"),
    ("年终回忆杀！看看你今年的高频关键词，点击立即查看 >", "ecommerce_seasonal_ad"),
    ("【网易云音乐】年度听歌报告上线，分享你的年度歌单赢会员 >>", "ecommerce_seasonal_ad"),
    ("【支付宝】新年集五福开始啦，点击领取你的专属福卡 >>", "ecommerce_seasonal_ad"),
    ("【抖音】跨年直播红包雨来袭，点击进入直播间领取 >>", "ecommerce_seasonal_ad"),
]

NEGATIVE: list[tuple[str, str]] = [
    # --- official weather warnings (must NOT be labelled as ads) ---
    ("【大风黄色预警】天津市气象台2026年12月25日06时发布大风黄色预警信号：预计今天白天到夜间，本市大部分地区有西北风5-6级，阵风7-8级，请有关单位和人员做好防范准备。", "official_weather_warning"),
    ("寒潮蓝色预警 河北省气象台2026年12月23日11时发布寒潮蓝色预警信号：受冷空气影响，预计未来48小时全省大部分地区最低气温将下降8～10℃，请及时添衣保暖。", "official_weather_warning"),
    ("暴雪橙色预警信号：截至25日08时，黑龙江部分地区降雪量已达10毫米以上，预计降雪仍将持续，请注意出行安全。", "official_weather_warning"),
    ("暴雨红色预警 杭州市气象台2026年6月20日14时发布暴雨红色预警信号：预计今天下午到夜里主城区有大到暴雨，请注意防范城市内涝。", "official_weather_warning"),
    ("雷电黄色预警 南昌市气象台2026年7月10日16时发布雷电黄色预警信号：预计未来6小时内部分地区有雷电活动，局地伴有短时强降水，请注意防范。", "official_weather_warning"),
    ("高温红色预警 重庆市气象台2026年8月1日10时发布高温红色预警信号：预计今天白天大部分地区最高气温将升至40℃以上，请注意防暑降温。", "official_weather_warning"),
    ("大雾黄色预警 江苏省气象台2026年12月20日05时发布大雾黄色预警信号：预计未来6小时部分地区能见度不足500米，请注意交通安全。", "official_weather_warning"),
    ("道路结冰黄色预警 吉林省气象台2026年12月18日16时发布道路结冰黄色预警信号：预计今天夜间到明天白天将出现道路结冰，请注意行车安全。", "official_weather_warning"),
    ("台风橙色预警 海南省气象台2026年9月24日09时发布台风橙色预警信号：预计未来12小时沿海地区将出现10-12级大风，请做好防台风准备。", "official_weather_warning"),
    ("沙尘暴黄色预警 宁夏气象台2026年3月15日08时发布沙尘暴黄色预警信号：预计今天白天有扬沙或浮尘天气，请注意防范。", "official_weather_warning"),
    ("森林火险红色预警 四川省气象台2026年2月20日17时发布森林火险红色预警信号：预计未来三天林区火险等级极高，请严禁一切野外用火。", "official_weather_warning"),
    ("冰雹橙色预警 陕西省气象台2026年6月12日15时发布冰雹橙色预警信号：预计未来6小时部分地区将出现冰雹，请注意防范。", "official_weather_warning"),
    ("秦皇岛市气象台2026年12月25日20时解除大风蓝色预警信号。", "official_weather_warning"),
    ("【预警解除】天津市气象台于2026年12月25日20时解除大风黄色预警信号。", "official_weather_warning"),
    ("大风蓝色预警生效中，预计今天下午逐渐减弱，请收好阳台物品。", "official_weather_warning"),
    ("【气象台】受冷空气影响，预计今天白天最低气温-3℃，请注意防寒保暖。", "official_weather_warning"),
    ("【防汛办】今日有强降雨，请市民减少外出，远离河道和低洼地带。", "official_weather_warning"),
    ("【地质灾害气象风险预警】预计未来24小时山区发生崩塌、滑坡的风险较高，请避免前往山区。", "official_weather_warning"),
    ("霜冻蓝色预警 山东省气象台2026年11月5日16时发布霜冻蓝色预警信号：预计明天早晨部分地区地面最低温度将降至0℃以下，请注意防范。", "official_weather_warning"),
    ("干旱橙色预警 河南省气象台2026年8月7日10时发布干旱橙色预警信号：预计未来一周部分地区气象干旱将持续，请注意节约用水。", "official_weather_warning"),
    ("寒潮橙色预警 内蒙古自治区气象台2026年12月24日09时发布寒潮橙色预警信号：预计未来24小时全区大部地区最低气温将下降12℃以上，请注意防寒保暖。", "official_weather_warning"),
    ("【预警中心】台风黄色预警：受台风影响，今天夜间到明天本市有暴雨到大暴雨，请注意防范。", "official_weather_warning"),

    # --- ordinary weather information ---
    ("明起降温8℃！全国多地迎今冬最强冷空气", "weather_info"),
    ("今日冬至 北方吃饺子南方吃汤圆", "weather_info"),
    ("北京今日晴转多云，最高气温5℃，最低气温-4℃，空气质量良。", "weather_info"),
    ("明日天气预报：多云转晴，气温-2℃至7℃，北风3级。", "weather_info"),
    ("本周天气展望：周中有一股弱冷空气，气温小幅下降。", "weather_info"),
    ("秦皇岛今天白天到夜间晴，西北风4级，气温-6℃到2℃。", "weather_info"),
    ("今日紫外线指数中等，外出建议涂抹防晒霜。", "weather_info"),
    ("明天日出时间07时21分，日落时间16时48分。", "weather_info"),
    ("2026年春运气象服务专报：未来三天全国大部地区天气晴好。", "weather_info"),

    # --- personal chat and transactional notices ---
    ("小徐：明天有空吗？下午一起去图书馆。", "normal_message"),
    ("你收到一条新的好友消息，点击查看。", "normal_message"),
    ("【社区】明天上午9点免费体检，空腹前往社区卫生服务中心。", "normal_message"),
    ("【银行】您尾号1234的储蓄卡12月25日消费48.50元，余额1200.00元。", "normal_message"),
    ("【中国移动】您本月流量已使用80%，剩余5GB。", "normal_message"),
    ("【12306】您预订的G1234次列车已出票，请于发车前到站乘车。", "normal_message"),
    ("【医院】您预约的胃镜检查时间为12月29日8:00，请提前到内镜中心签到。", "normal_message"),
    ("【学校】明天上午8点期末考试，请携带学生证到301教室。", "normal_message"),
    ("【快递】您的快递已到秦皇岛市海港区驿站，取件码1234。", "normal_message"),
    ("张老师：明天带孩子来接种疫苗，记得带预防接种证。", "normal_message"),
    ("【物业】本周六8:00-11:00停水检修，请提前储备用水。", "normal_message"),
    ("【公司财务】本月工资已发放，请查收。", "normal_message"),
]


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[\s\W_]+", "", text, flags=re.UNICODE)


def existing_texts() -> tuple[set[str], list[tuple[str, str]]]:
    seen: set[str] = set()
    origin: list[tuple[str, str]] = []
    files = [
        ML / "data" / "train.jsonl",
        ML / "data" / "val.jsonl",
        ML / "data" / "test.jsonl",
        *(p for p in sorted((ML / "data").glob("hard_cases_*.jsonl")) if p.resolve() != OUT.resolve()),
        ML / "test_cases.json",
        ML / "locked_eval" / "locked_cases.json",
        ML / "public_corpora" / "processed" / "public_holdout.jsonl",
        ML / "artifacts" / "user_feedback_20261226" / "decoded" / "feedback_round.jsonl",
    ]
    for path in files:
        if not path.exists():
            continue
        if path.suffix == ".json":
            rows = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(rows, dict):
                rows = rows.get("rows") or rows.get("cases") or []
        else:
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        for row in rows:
            text = row.get("text") if isinstance(row, dict) else None
            if not isinstance(text, str):
                continue
            seen.add(norm(text))
            origin.append((path.name, text))
    return seen, origin


def main() -> int:
    all_rows = [(text, 1, cat) for text, cat in POSITIVE] + [(text, 0, cat) for text, cat in NEGATIVE]
    seen, _ = existing_texts()
    local_seen: set[str] = set()
    collisions = []
    rows = []
    for text, label, cat in all_rows:
        key = norm(text)
        if key in seen:
            collisions.append(text)
        if key in local_seen:
            raise SystemExit(f"duplicate within v55: {text}")
        local_seen.add(key)
        rows.append({
            "text": text,
            "label": label,
            "source": SOURCE,
            "category": cat,
            "group": GROUP,
            "split": "train",
            "style": "web_blueprint_synthetic",
        })
    if collisions:
        print("exact-normalized collisions with existing data (review):", file=sys.stderr)
        for text in collisions:
            print("  ", text, file=sys.stderr)
    rows.sort(key=lambda r: (r["label"], r["category"], r["text"]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    sha = hashlib.sha256(OUT.read_bytes()).hexdigest()
    manifest = {
        "version": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "script": "ml/data/web_ads_20261226/build_v55.py",
        "dataset": "ml/data/hard_cases_v55_20261226.jsonl",
        "datasetSha256": sha,
        "total": len(rows),
        "positive": sum(r["label"] == 1 for r in rows),
        "negative": sum(r["label"] == 0 for r in rows),
        "byCategory": {cat: sum(r["category"] == cat for r in rows) for cat in sorted({r["category"] for r in rows})},
        "sources": [
            "real user feedback blueprints (6 rows, not copied verbatim; held in encrypted feedback pipeline)",
            "https://www.weather.com.cn/alarm/index.shtml (official warning format reference)",
            "https://www.weather.com.cn/alarm/alarm_list.shtml (official warning list reference)",
            "https://maimai.cn/article/detail?efid=VOOUrpcznDitR7wh_1WCaw&fid=1679303296 (push-copy techniques: emotional resonance, product-need, conversational, scene-based)",
        ],
        "notes": [
            "All texts are newly written derivatives (web_blueprint_synthetic); no private feedback text is duplicated.",
            "Training-only; never included in locked/curated/public holdout evaluation sets.",
        ],
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
