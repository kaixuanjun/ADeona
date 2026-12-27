# -*- coding: utf-8 -*-
"""Build v5.9 hard cases from the 2026-12-27 feedback envelopes.

Blueprints:
- WeChat project-group technical chat false positives (label 0)
- China Mobile / telecom points-expiry, credit and usage reminders (label 1)
- Google Play / app-store update-notification rows marked as ad (label 1)
- Telegram search-index promo notifications (label 1)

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
OUT = ML / "data" / "hard_cases_v59_20261227.jsonl"
MANIFEST = ML / "data" / "hard_cases_v59_20261227.manifest.json"
GROUP = "v59_new_round_20261227"
SOURCE = "feedback_derived_20261227_new"

WECHAT_FP: list[str] = [
    "2027年“大学生创新训练计划”项目组 [3条]小林: 你看看那个开源仓库，里面把图像转成墨盒点火指令的流程写得挺详细",
    "2027年“大学生创新训练计划”项目组 [5条]阿哲: 这个需要挂VPN才能打开，你那边能访问吗[旺柴]",
    "2027年“大学生创新训练计划”项目组 [8条]同学A: 网页里有演示视频，链接发群里了",
    "2027年“大学生创新训练计划”项目组 [2条]小林: https://github.com/example/inkjet-controller",
    "2027年“大学生创新训练计划”项目组 [4条]阿哲: hp803墨盒逆向工程那篇文章你看了没",
    "2027年“大学生创新训练计划”项目组 [7条]同学B: https://spritesmods.com/?art=magicbrush&page=3",
    "2027年“大学生创新训练计划”项目组 [9条]阿哲: [表情]",
    "2027年“大学生创新训练计划”项目组 [12条]小林: 墨盒我买了，到货之后拿给你",
    "2027年“大学生创新训练计划”项目组 [6条]同学A: 不不不，先看803那份资料，点火和运动插补得放一起调试",
    "2027年“大学生创新训练计划”项目组 [1条]小林: https://github.com/example/binderjet-public",
    "2027年“大学生创新训练计划”项目组 [10条]阿哲: 固件烧录之后步进电机不转，是不是引脚定义弄错了",
    "2027年“大学生创新训练计划”项目组 [13条]同学B: 串口日志发我一下，我看看报错停在哪个初始化阶段",
    "2027年“大学生创新训练计划”项目组 [2条]小林: 今天下午三点实验室开会，记得把仿真结果带上",
    "2027年“大学生创新训练计划”项目组 [4条]同学A: 那个模型权重我重新训练了一版，晚点传到网盘",
    "2027年“大学生创新训练计划”项目组 [6条]阿哲: ESP32的驱动装好了吗，我这边一直识别不到设备",
    "2027年“大学生创新训练计划”项目组 [8条]小林: 论文初稿我改了两页，参考文献格式还要统一一下",
    "2027年“大学生创新训练计划”项目组 [5条]同学B: 树莓派连不上WiFi，可能是路由器信道的问题",
    "2027年“大学生创新训练计划”项目组 [3条]阿哲: 这个GitHub项目有CAD图纸吗，想照着打一个支架",
    "2027年“大学生创新训练计划”项目组 [11条]同学A: 焊台温度别调太高，板子上的排针容易烫坏",
    "2027年“大学生创新训练计划”项目组 [2条]小林: 老师让把进度汇报PPT发到群文件里，周三前交",
    "2027年“大学生创新训练计划”项目组 [7条]同学B: 那个仿真参数我试了三组，第二组的结果比较接近",
    "2027年“大学生创新训练计划”项目组 [1条]阿哲: 有人带数据线吗，我的落在宿舍了",
    "2027年“大学生创新训练计划”项目组 [4条]小林: 代码我推到dev分支了，合并前帮忙看一眼diff",
    "2027年“大学生创新训练计划”项目组 [9条]同学A: 这个报错是因为依赖版本冲突，降一版onnxruntime就行",
    "2027年“大学生创新训练计划”项目组 [6条]同学B: 打印机喷头又堵了，先用清洗液泡一晚上",
    "2027年“大学生创新训练计划”项目组 [3条]阿哲: 群里发的那个VPN教程我还没看完，晚上回去试",
    "2027年“大学生创新训练计划”项目组 [5条]小林: 这周的数据集标注完了吗，我这边还差二十条",
    "2027年“大学生创新训练计划”项目组 [8条]同学A: 你先别急，等我把运动插补那个模块跑通再合进来",
    "2027年“大学生创新训练计划”项目组 [2条]同学B: 明天的答辩教室换到A302了，注意别走错",
    "2027年“大学生创新训练计划”项目组 [10条]阿哲: 视频里那个开源方案用的是旧版固件，地址我发你了[旺柴]",
]

TELECOM_AD: list[str] = [
    "中国移动（AI豆到期提醒）尊敬的客户，您好！您的账户中12AI豆将于2027年02月28日到期，到期后自动失效清零。如需取消提醒，可发送指令QX03至10086888。【中国移动】",
    "中国联通（积分到期提醒）尊敬的客户，您的365积分将于本月底到期，可登录客户端兑换话费或流量，回复TD不再接收。【中国联通】",
    "中国电信（话费账单提醒）您本月消费58.00元，账户余额126.50元，详情请登录客户端查询，回复QX退订。【中国电信】",
    "中国移动（流量提醒）您本月套餐内通用流量已使用18.6GB，剩余3.4GB，超出后按0.29元/MB计费，回复QX退订。【中国移动】",
    "中国移动（积分兑换）您的1280积分即将过期，点击兑换10元话费或视频会员，数量有限，先到先得，回复TD退订。",
    "中国联通（权益领取）您有一份视频会员月卡待领取，月底前办理享首月19.9元优惠，回复TD退订。",
    "中国电信（流量包推荐）月末流量不够用？10GB流量加油包限时9.9元，立即办理即可生效，回复TD退订。",
    "中国移动（话费充值优惠）充值100元送20元，周五限时福利，登录客户端参与，回复QX退订。",
    "中国移动（AI豆到账）您的AI豆已到账，本月可兑换流量券和话费券，登录客户端查看，回复QX退订。",
    "中国联通（宽带续费）您的宽带将于下月到期，续费一年享七折优惠，回复TD退订。",
    "中国电信（账单分期）您本月账单已出，办理分期可享免息优惠，回复QX退订。",
    "中国移动（套餐升级）您的套餐本月可免费升级，赠送20GB定向流量，回复QX退订。",
    "中国移动（积分商城）积分商城上新，影视会员月卡仅需500积分，限时兑换，回复TD退订。",
    "中国联通（AI豆提醒）您有8AI豆将于月底到期，到期后自动清零，登录客户端可兑换权益，回复QX退订。",
    "中国移动【流量查询】您的流量使用情况已更新，本月通用流量已用32GB，点击查看详情，回复QX退订。",
    "中国移动【套餐使用】您本月套餐使用情况已更新，流量剩余12GB，详情请登录客户端查看，回复QX退订。",
    "中国移动（流量查询）您的流量使用情况已更新，点击查看图形化明细，回复QX退订。",
    "中国移动（话费查询）您本月账单已出，点击查看明细并领取优惠券，回复QX退订。",
]

APP_UPDATE_AD: list[str] = [
    "Google Play 商店 有 13 项更新 Google Chrome 浏览器、微软Edge浏览器、GitHub、X（前身为Twitter）和另外 9 个应用",
    "Google Play 商店 有 8 项更新：Google 相册、Google 地图、Gmail、YouTube 和另外 4 个应用",
    "应用商店 有 6 项更新：地图、音乐、邮件、云空间和另外 2 个应用",
    "App Store 有 12 个可用更新：微信、支付宝、高德地图、钉钉和另外 8 个应用",
    "华为应用市场 有 9 个应用可更新：系统工具、输入法、浏览器和另外 6 个应用",
    "Google Play 商店 有 16 项更新：Google Chrome 浏览器、Google Drive、Gmail 和另外 13 个应用",
    "应用市场 有 5 项更新：地图、邮件、相册、日历和另外 1 个应用",
    "Google Play 商店 有 10 项更新 Google Chrome 浏览器、微软Edge浏览器、Google 相册和另外 7 个应用",
]

TELEGRAM_AD: list[str] = [
    "发片员 2号 全网热门搜索索引，快搜、蚂蚁搜索都支持，Telegram 找群、频道、视频和音乐更省事，点击体验 👇🏻",
    "发片员 3号 全能的群组搜索机器人，快搜、蚂蚁搜索，查找频道、视频、音乐更方便，点击体验 👇🏻",
    "发片员 1号 Telegram 资源搜索利器，聚合频道、群组、影视和音乐，一键直达，点击使用 👇🏻",
    "发片员 2号 全网热门频道索引，快搜帮你找到想看的群组和视频，Telegram 用户都在用 👇🏻",
    "发片员 4号 最强搜索机器人，快搜、蚂蚁搜索，频道、群组、视频、音乐全都有，立即体验 👇🏻",
    "发片员 2号 找不到想看的频道？快搜一键搜索 Telegram 群组、视频和音乐，点击试试 👇🏻",
    "发片员 5号 Telegram 必备搜索工具，频道导航、群组索引、影视音乐，一键查找 👇🏻",
    "发片员 3号 全网最好用的频道搜索，快搜和蚂蚁搜索都可以，资源一搜就有，点击体验 👇🏻",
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
                raise SystemExit(f"duplicate within v59: {text}")
            local_seen.add(key)
            rows.append({"text": text, "label": label, "source": SOURCE, "category": category,
                         "group": GROUP, "split": "train", "style": "feedback_blueprint_synthetic"})

    add(WECHAT_FP, 0, "wechat_project_chat_normal")
    add(TELECOM_AD, 1, "telecom_service_ad")
    add(APP_UPDATE_AD, 1, "app_update_notice_ad")
    add(TELEGRAM_AD, 1, "telegram_search_ad")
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
        "script": "ml/data/web_ads_20261226/build_v59.py",
        "dataset": "ml/data/hard_cases_v59_20261227.jsonl",
        "datasetSha256": sha,
        "total": len(rows),
        "labelCounts": {"normal": labels[0], "ad": labels[1]},
        "byCategory": by_cat,
        "sources": [
            "2026-12-27 four anonymous feedback envelopes: 13 unique valid rows (9 false_positive WeChat project-group chats, 1 missed_ad China Mobile AI-dou expiry reminder, 3 correct_ad rows: China Mobile flow query, Telegram search bot, Google Play updates)",
        ],
        "notes": [
            "All texts are newly written derivatives; exact user feedback rows remain only in the local feedback pipeline.",
            "Training-only; never included in locked/curated/public holdout evaluation sets.",
            "Negative rows are WeChat project-group technical chats; positives cover telecom credit/usage reminders, app-store update notices and Telegram search-index promos.",
        ],
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
