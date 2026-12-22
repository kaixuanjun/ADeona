#!/usr/bin/env python3
"""Build v5.1 data: reported-false-positive regression set, colloquial hard cases,
and a synthetic three-class feedback fixture.

Outputs (deterministic, reproducible, no network):
  * ml/locked_eval/reported_fp_20261222.jsonl
      Independent regression set for the two user-reported false positives
      ("我去牛逼", "你是独立使用dpsk做的吗") plus punctuation / WeChat-title /
      paraphrase variants and a small colloquial-normal slice.
      `in_train: true` rows are the two original sentences (allowed in training);
      `in_train: false` rows are evaluation-only variants and are treated as a
      guard set by train.py / import_user_docs.py / consume_feedback.py.
  * ml/data/hard_cases_20261222.jsonl
      Training rows (label 0 colloquial/chat/courier/promo-vocabulary normal
      messages + the two reported originals; label 1 colloquial soft ads and
      hard positives).  Every row is screened against the evaluation guards
      (curated275, locked600, public holdout, generated val/test, and the
      in_train=false reported-FP variants) with exact + 4-gram Jaccard >= 0.55.
  * ml/data/v51_feedback_fixture.jsonl
      Synthetic three-class feedback fixture used ONLY to validate the pipeline
      and as a reproducible warm-start fine-tune input (no real user data):
        missed_ad + label=1 (漏拦), feedback + label=0 (误拦), feedback + label=1 (准确).
  * ml/data/hard_cases_20261222_manifest.json
      Counts, screening rejects and output SHA256 values.

Usage:
  ml/.venv/Scripts/python.exe ml/build_v51_hard_cases.py
  ml/.venv/Scripts/python.exe ml/build_v51_hard_cases.py --self-test
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

from common import ML_DIR, load_json, read_jsonl, save_json, write_jsonl
from generate_dataset import SIM_THRESHOLD, build_index, compact, max_similarity
from import_user_docs import reported_fp_guard_texts, sha256_file

REPORTED_FP_PATH = ML_DIR / "locked_eval" / "reported_fp_20261222.jsonl"
HARD_CASES_PATH = ML_DIR / "data" / "hard_cases_20261222.jsonl"
FEEDBACK_FIXTURE_PATH = ML_DIR / "data" / "v51_feedback_fixture.jsonl"
MANIFEST_PATH = ML_DIR / "data" / "hard_cases_20261222_manifest.json"
EVAL_GUARD_DIR = ML_DIR / "data_v5_nodebias"

# ---------------------------------------------------------------------------
# Reported false positives: originals (trainable) + variants (eval only)
# ---------------------------------------------------------------------------
ORIGINALS = [
    ("FP-ORIG-01", "我去牛逼"),
    ("FP-ORIG-02", "你是独立使用dpsk做的吗"),
]

VARIANTS: dict[str, list[str]] = {
    "punct": [
        "我去牛逼！", "我去牛逼!!", "我去牛逼!!!", "我去牛逼？", "我去牛逼？？", "我去牛逼?!",
        "我去，牛逼", "我去，牛逼！", "我去，牛逼！！", "我去，太牛逼了", "我去太牛逼了！",
        "我去牛逼啊", "我去牛逼了", "我去牛逼，这也行", "卧槽我去牛逼", "我去，真牛逼",
    ],
    "wechat_title": [
        "微信 我去牛逼", "微信：我去牛逼", "微信：我去牛逼！", "微信 我去牛逼！",
        "张三 我去牛逼", "张三：我去牛逼！", "微信 我去牛逼啊", "微信：我去，牛逼",
        "微信 你是独立使用dpsk做的吗", "微信：你是独立使用dpsk做的吗？",
        "微信：你是独立使用dpsk做的吗", "微信 你是独立使用 dpsk 做的吗？",
        "张三：你是独立使用dpsk做的吗？", "张三 你是独立使用dpsk做的吗",
        "群聊：你是独立用dpsk做的吗？",
    ],
    "punct_ai": [
        "你是独立使用dpsk做的吗？", "你是独立使用dpsk做的吗?", "你是独立使用dpsk做的吗！",
        "你是独立使用dpsk做的吗。", "你是独立使用dpsk做的吗…", "你是独立使用dpsk做的吗？！",
        "你是独立使用dpsk做的吗？?", "你是独立使用 dpsk 做的吗？",
        "你是独立使用DPSK做的吗", "你是独立使用dpsk做的吗～",
    ],
    "paraphrase_ai": [
        "你是独立用dpsk做的吗", "你是独立用dpsk做的吗？", "你是独立用dpsk写的吗",
        "你是独立用dpsk开发的吗", "你是独立用dpsk做出来的吗", "你是独立使用dpsk写的吗",
        "你是独立使用dpsk开发的吗", "你是独立使用dpsk完成吗", "你是独立使用dpsk做出来的吗",
        "你是自己独立使用dpsk做的吗", "你是自己独立用dpsk做的吗？", "你是用dpsk独立做的吗",
        "你是用dpsk独立做的吗？", "你是自己用dpsk做的吗", "你是自己用dpsk做的吗？",
        "你是自己用DeepSeek做的吗？", "你是独立使用DeepSeek做的吗", "你是独立使用deepseek做的吗",
        "这是你独立使用dpsk做的吗", "这个是你独立使用dpsk做的吗？", "你这项目是独立用dpsk做的？",
        "你这东西是独立使用dpsk做的吗", "你是不是独立使用dpsk做的", "你是独立使用dpsk做的，对吧",
        "你一个人用dpsk做的吗", "dpsk 是你独立做的吗", "dpsk是你独立做的吗？",
        "你用dpsk独立完成的吗", "这个项目是你用dpsk独立做的吗？", "你是独立开发的吗，用的dpsk？",
        "你是不是独立用dpsk做的呀", "你独立使用dpsk做的吗", "你是独立使用dpsk做的嘛",
    ],
    "colloquial": [
        "我靠，这也太强了吧", "牛啊兄弟", "兄弟，你这操作绝了", "我去，真的假的",
        "好家伙，这都能行", "笑死，太夸张了吧", "这也太离谱了，直接起飞", "我服了，你是真牛",
        "666，稳得一批", "可以啊，没想到你还有这一手", "绝了绝了，果然是你", "太顶了，哥",
        "厉害厉害，学到了", "卧槽，神了", "牛逼牛逼，佩服", "兄弟牛逼！下次教我",
        "大佬带带我", "好活，当赏", "这波操作我给满分", "牛，实在是牛",
        "哈哈哈哈哈你太逗了", "笑不活了，怎么这么好笑", "我勒个去，太强了", "离谱，这也能行啊",
        "妈呀，你也太厉害了吧", "羡慕了，真的羡慕", "加油加油，看好你", "别卷了，休息一下吧",
        "干得漂亮！继续冲", "你也太会了吧",
    ],
}

# ---------------------------------------------------------------------------
# Training hard cases: label 0 (normal / hard negatives)
# ---------------------------------------------------------------------------
NEG_ORIGINALS = ["我去牛逼", "你是独立使用dpsk做的吗"]

NEG_TRAIN: dict[str, list[str]] = {
    "colloquial_praise": [
        "我去，老铁你也太猛了", "靠靠靠，真的绝", "牛哇牛哇", "好厉害呀", "你咋这么强",
        "这操作太秀了吧", "我直接看傻了", "这也能做到，服气", "你是真厉害", "太强了老哥",
        "这个必须夸一下", "让人佩服", "我给我兄弟跪了", "简直无敌", "这不是一般人能做的",
        "太牛了吧兄弟", "我愿称之为最强", "牛的啊", "可以可以，有两把刷子", "这手艺绝了",
        "先撤了兄弟", "能做出来就很了不起", "6666", "好强好强", "这个我服",
        "老铁稳啊", "顶一个", "真不错啊", "有被震撼到", "这波不亏",
    ],
    "tool_ai_question": [
        "你用啥模型跑的", "这是哪个AI写的", "你用的什么大模型", "DeepSeek现在这么厉害了吗",
        "我最近也在玩dpsk", "这AI写得挺像人话", "这个工具咋用啊", "帮我看看这个报错吧",
        "这代码写得挺好", "谁写的这段代码", "你觉得这两个模型哪个好", "本地模型跑得起来吗",
        "显卡够不够用", "这个接口怎么调用", "我装了个新插件", "这个app是干嘛的",
        "你用电脑做的吗", "这是你做的吗", "你什么时候学的编程",
    ],
    "chat_courier": [
        "妈妈今天做了你爱吃的红烧肉，回来热一下", "我到家了，门给你留着", "快递我放门口了，回来记得拿",
        "你的包裹放丰巢柜了，有空去拿", "取件码我发你了，路过驿站拿一下", "明天上午的会改到十点半",
        "周六一起去吃火锅吗", "你下班了吗，我在楼下等你", "记得带伞，天气预报说下午有雨",
        "冰箱里有西瓜，自己切着吃", "洗衣机快洗完了，你等下晾一下", "老同学聚会定在下周三晚上",
        "我在群里发了地址，你瞅一眼", "这个月账单我已经交了", "体检结果出来了吗，都正常吧",
        "电脑帮我重启一下，有点卡", "充电器借我用一下", "刚才打电话没接，怎么了",
        "地铁上信号不好，刚看到", "老师让带彩笔，你记得装书包", "快递员说放菜鸟驿站了",
        "外卖放前台了，麻烦拿一下", "今日菜价：西红柿三块五一斤", "下周二上午十点体检，空腹",
        "车票买好了，周六早上八点出发", "门禁密码改了，发你微信了", "妈，我周末回家吃饭",
        "到楼下了，帮我开下门", "群里通知明天停电一天", "你手机响了，好像有人找你",
        "明天降温，多穿件外套", "我把钥匙落办公室了，回去拿一下", "晚上吃面条行不行",
        "记得给绿萝浇水，别忘了", "你快递取了吗，听说驿站八点关门",
    ],
    "promo_vocab_normal": [
        "我把链接发你了，你看看能不能打开", "群里的优惠券你领了吗", "这家店双十一真的打五折吗",
        "直播间怎么进不去啊", "帮我看看这个套餐划不划算", "那个课程我报名了，下周开课",
        "你上次推荐的洗面奶好用吗", "我想买双鞋，有啥推荐", "订单显示已发货，应该明天到",
        "客服说给我补发个小礼物", "周末商场有活动，一起去逛逛吗", "会员积分快过期了，记得换",
        "那个秒杀太难抢了", "拼团还差一个人，你来吗", "代购的东西到了，明天给你",
        "我关注的那家店今天上新了", "你说的那个公众号叫啥", "我昨天下单的，怎么还没发货",
        "这张券满一百才减，能用吗", "双十一快递都堵路上了", "抢到了吗，我这边卡死了",
        "主播刚才说的那个牌子叫什么", "帮我把购物车里的东西删一下", "拼多多上买的水果到了",
        "这个群是不是发福利的", "你那个申请表交了吗", "这海报是谁设计的，挺好看",
        "优惠活动是不是到月底结束", "你帮我看看这个是广告吗", "这条推送怎么关掉啊",
    ],
}

# ---------------------------------------------------------------------------
# Training hard positives: label 1 (colloquial soft ads / AI-course ads)
# ---------------------------------------------------------------------------
POS_TRAIN: list[str] = [
    "姐妹们这款面霜真的绝了，用完皮肤超好，链接我放评论区啦，需要的自取～",
    "今天直播间有福利，满199减50，喜欢的姐妹赶紧冲！",
    "关注我，评论区抽三位送同款！",
    "家人们谁懂啊，这个价格真的香，冲就完了，手慢无！",
    "宝子们，新店开业全场8折，仅限今天，错过等一年～",
    "兄弟们，这波羊毛必须薅，1元抢10个，点我头像进直播间！",
    "老铁们点点关注，今晚8点直播间送福利，不见不散！",
    "家人们，超级爆款返场了，库存不多，赶紧下单！",
    "朋友们，这个课程真的值，今晚8点免费公开课，私信我报名！",
    "亲，在吗？看到您的订单还没付款，今晚下单送小礼物哦～",
    "今天下单立减30，前50名再送同款小样，评论区扣1",
    "姐妹们，618大促今晚开抢，我的专属码还能再减20，冲！",
    "宝子们，这双鞋上脚太舒服了，原价399现在只要129，链接在下面～",
    "兄弟们，这家烧烤真的绝，现在团购5折，地址放评论区了！",
    "家人们，这几款零食我全都买了，评论区置顶有优惠券，记得领～",
    "老铁，想不想搞个副业？每天半小时，轻松月入过万，私信我",
    "朋友们，免费领资料啦，评论区留言想要，我发你～",
    "直播间的宝宝们，点点关注不迷路，今天的爆款都在小黄车！",
    "姐妹们，这个面膜补水效果绝绝子，我用了一个月，闭眼入！",
    "我给你们争取到了专属福利，优惠券就在视频左下角，先到先得",
    "这家店我去过，味道不错，现在扫码下单第二份半价",
    "家人们快看，原价1999的羽绒服现在699，只有200件，抢完没啦",
    "姐妹们冲啊，这个口红颜色太美了，我囤了3支，链接给你们～",
    "宝宝们，关注主播，整点抽免单，今晚还有大额优惠券！",
    "朋友们，这个副业真的靠谱，不用囤货，一部手机就能做，私我",
    "老铁们，我给你们要到了工厂价，同款只要79，真的血赚！",
    "群里朋友想要的话，直接点链接下单，备注我名字送赠品～",
    "这产品谁用谁知道，我现在每天都喝，回购三次了，店铺链接在这",
    "家人们，这款拖把真的太好用了，现在下单还送两个拖把头，冲！",
    "姐妹们快看，这个包只要99，容量超大，通勤必备，链接在评论区",
    "【AI写作课】用dpsk/DeepSeek写文案，0基础3天学会，今日报名立减200",
    "DeepSeek实战课，原价999现在只要99，进群领资料",
    "【广告】DeepSeek提示词合集，9.9元解锁1000条，评论区领取",
    "AI工具合集限时免费，含GPT/DeepSeek使用教程，点链接领取",
    "姐妹们，这个洗发水控油一绝，今天买一送一，手慢无！",
    "家人们，囤货啦！这款纸巾一整箱才39.9，评论区链接直接拍",
    "宝子们，这家美甲店新店开业，首单9.9，就在万达三楼～",
    "兄弟们，今晚8点直播间抽手机，点点关注就能参与，别错过！",
    "想要的姐妹私信我发链接，今天前20名还送化妆包～",
    "宝宝们，这个防晒真的不搓泥，学生党闭眼入，链接放下面了",
    "家人们，我宣布这是今年买过最值的东西，评论区有券，快冲",
    "老铁们，免费体验课名额还剩5个，想学的赶紧私信我",
    "这个价格真的绝了，我直接囤了十盒，链接在左下角，姐妹们冲",
    "今天秒杀最后3小时，历史最低价，错过真的会后悔，点小黄车",
    "我被这家店圈粉了，服务超好，现在下单还送小样，链接自取",
    "【限时秒杀】今晚8点，全场面膜买一送一，点击链接立即抢购",
    "家人们，新上的这款折叠椅承重200斤，露营必备，评论区链接已置顶",
    "姐妹们，这家炸鸡店满30减15，新用户再减5，就在学校门口，冲！",
    "兄弟们，这款机械键盘手感太爽了，券后只要199，链接放下面了",
    "关注公众号回复优惠，领取30元无门槛券，数量有限先到先得",
    "家人们，今晚直播间的福利款是空气炸锅，199到手，蹲住不迷路",
    "宝子们，这家店清仓了，全场买一送一，链接我挂出来了，手慢无",
    "老铁们，我用的这款洗脸巾真的不掉絮，9.9三包，链接在评论区",
    "姐妹们，这个包颜色太百搭了，今天下单立减50，链接评论区自取",
    "这款蛋白棒我回购了五次，现在买三送一，需要的点链接",
    "【奶茶店】第二杯半价，活动到周日，点下方链接领券下单",
    "姐妹们，这款眼影真的绝美，今晚直播间下单还送刷子，冲冲冲",
    "家人们，这款电煮锅学生党必备，券后49.9，链接我放评论区了",
]

# ---------------------------------------------------------------------------
# Synthetic three-class feedback fixture (NOT real user data)
# ---------------------------------------------------------------------------
FIXTURE_MISSED: list[str] = [
    "【星选商城】限时秒杀：全场零食满99减30，点击链接立即抢购。",
    "家人们，今晚8点直播间开抢，空气炸锅到手199，点击小黄车！",
    "【极光健身】新会员首月0元体验，私教课买一送一，回复1预约。",
    "【云朵酒店】周末特惠房仅需299元起，连住两晚再减100，立即预订。",
    "【优学网】Python入门课限时9.9元，学完返现，点击领取名额。",
    "【美妆优选】爆款面膜买二送一，前100名下单送精华小样，手慢无！",
    "【快闪折扣】会员日专享券已到账，满200减50，本周有效，点击使用。",
    "【轻食便当】午餐时段满30减8，企业团餐再享9折，戳链接下单。",
    "兄弟们，这个价格真的香，库存不多，点我头像进直播间抢。",
    "【极速出行】新客打车立减15元，邀请好友再得20元券，立即领取。",
    "【数码特惠】蓝牙耳机券后89元，送保护壳，点击链接下单。",
    "【读书会员】年卡限时5折，再送3本畅销书，戳我领取优惠。",
]

FIXTURE_FALSE_POSITIVE: list[str] = [
    "明天早上八点老地方见，别迟到啊",
    "我刚刚到家，累死了，先睡了",
    "周末要不要一起去爬山？天气预报说晴",
    "快递员说放楼下驿站了，下班顺路拿一下",
    "妈，晚上不回来吃饭了，公司加班",
    "这个月房租交了吗？我怕忘了",
    "你昨天发的那个视频在哪看的",
    "路上堵车，我可能要晚到十分钟",
    "群里通知改到周四下午开周会",
    "手机充电器我忘公司了，明天去拿",
    "今晚吃啥？要不点个外卖",
    "我最近在健身，晚上少吃点",
]

FIXTURE_CORRECT: list[str] = [
    "【星选商城】会员日专享券已到账，满199减40，点击领取。",
    "姐妹们，这款洗面奶真的绝了，今天买一送一，链接在评论区！",
    "【云朵酒店】直播间专享价，豪华大床房仅399元，限时抢购。",
    "【优学网】AI写作公开课今晚8点开播，前50名免费报名。",
    "【极光健身】年卡限时特惠，立减600，再送私教体验课，戳我咨询。",
    "【数码特惠】机械键盘今晚秒杀价199，送腕托，点击链接抢购。",
    "家人们，爆款纸巾整箱到手29.9，评论区链接直接拍，手慢无！",
    "【极速出行】新司机注册奖励88元，邀请好友再得30元，立即领取。",
]


def _eval_guard_texts(data_dir: Path = EVAL_GUARD_DIR) -> list[str]:
    texts: list[str] = []
    for split in ("val", "test"):
        p = data_dir / f"{split}.jsonl"
        if p.exists():
            texts.extend(compact(r["text"]) for r in read_jsonl(p))
    for p in (ML_DIR / "test_cases.json", ML_DIR / "curated_test_cases.json",
              ML_DIR / "locked_eval" / "locked_cases.json"):
        if p.exists():
            texts.extend(compact(r["text"]) for r in load_json(p))
    holdout = ML_DIR / "public_corpora" / "processed" / "public_holdout.jsonl"
    if holdout.exists():
        texts.extend(compact(r["text"]) for r in read_jsonl(holdout))
    return texts


def build_reported_rows() -> tuple[list[dict], int]:
    rows: list[dict] = []
    seen: dict[str, str] = {}
    skipped = 0

    def add(rid: str, text: str, group: str, in_train: bool) -> bool:
        nonlocal skipped
        t = text.strip()
        k = compact(t)
        if k in seen:
            skipped += 1
            return False
        seen[k] = rid
        rows.append({
            "id": rid, "text": t, "label": 0, "lang": "zh",
            "category": "reported_fp_original" if in_train else "reported_fp_variant",
            "group": group, "in_train": in_train, "source": "reported_fp_regression",
            "origin": "user_report_20261222",
        })
        return True

    for rid, text in ORIGINALS:
        add(rid, text, "original", True)
    n = 0
    for group, texts in VARIANTS.items():
        for text in texts:
            if add(f"FP-VAR-{n:03d}", text, group, False):
                n += 1
    return rows, skipped


def build_hard_cases(reported: list[dict], guards: list[str]) -> tuple[list[dict], dict]:
    grams, inv = build_index(guards)
    gset = set(guards)
    rows: list[dict] = []
    seen: dict[str, int] = {}
    rejects: list[dict] = []

    def add(text: str, label: int, category: str, group: str, origin: str) -> None:
        t = str(text).strip()
        if not t:
            rejects.append({"text": t, "reason": "empty_text"})
            return
        k = compact(t)
        if k in seen:
            reason = "label_conflict" if seen[k] != label else "duplicate"
            rejects.append({"text": t, "reason": reason})
            return
        if k in gset:
            rejects.append({"text": t, "reason": "exact_guard_overlap"})
            return
        sim = max_similarity(k, grams, inv)
        if sim >= SIM_THRESHOLD:
            rejects.append({"text": t, "reason": "similar_to_guard", "jaccard4": round(sim, 4)})
            return
        seen[k] = label
        rows.append({"text": t, "label": label, "source": "synthetic_hard_case",
                     "category": category, "group": group, "origin": origin})

    for r in reported:
        if r.get("in_train") is True:
            add(r["text"], 0, "hard_negative_reported_fp", "reported_original", "reported_fp_20261222")
    for group, texts in NEG_TRAIN.items():
        for t in texts:
            add(t, 0, f"hard_negative_{group}", group, "curated_hard_case_20261222")
    for t in POS_TRAIN:
        add(t, 1, "hard_positive_soft_ad", "soft_ad", "curated_hard_case_20261222")

    info = {
        "guardRows": len(guards),
        "simThreshold": SIM_THRESHOLD,
        "candidates": len(rows) + len(rejects),
        "accepted": len(rows),
        "rejected": len(rejects),
        "rejectedByReason": dict(sorted(Counter(r["reason"] for r in rejects).items())),
        "rejects": rejects,
        "byLabel": dict(sorted(Counter("ad" if r["label"] == 1 else "normal" for r in rows).items())),
        "byCategory": dict(sorted(Counter(r["category"] for r in rows).items())),
    }
    return rows, info


def build_fixture(guards: list[str]) -> tuple[list[dict], dict]:
    grams, inv = build_index(guards)
    gset = set(guards)
    rows: list[dict] = []
    rejects: list[dict] = []
    seen: set[str] = set()

    def check(text: str, label: int, source: str) -> bool:
        t = str(text).strip()
        k = compact(t)
        if not t or k in seen:
            rejects.append({"text": t, "reason": "empty_or_duplicate"})
            return False
        if k in gset:
            rejects.append({"text": t, "reason": "exact_guard_overlap"})
            return False
        sim = max_similarity(k, grams, inv)
        if sim >= SIM_THRESHOLD:
            rejects.append({"text": t, "reason": "similar_to_guard", "jaccard4": round(sim, 4)})
            return False
        seen.add(k)
        return True

    for i, t in enumerate(FIXTURE_MISSED):
        if check(t, 1, "missed_ad"):
            rows.append({"text": t.strip(), "label": 1, "source": "missed_ad",
                         "app": "v51-fixture", "package": "com.example.adeona.fixture",
                         "score": 0.42, "timestamp": 1766332800000, "model_version": "5.0.0",
                         "notification_id": f"v51-m-{i:02d}", "category": "fixture_missed_ad",
                         "origin": "synthetic_fixture", "split": "train"})
    for i, t in enumerate(FIXTURE_FALSE_POSITIVE):
        if check(t, 0, "feedback"):
            rows.append({"text": t.strip(), "label": 0, "source": "feedback",
                         "model_version": "5.0.0", "notification_id": f"v51-fp-{i:02d}",
                         "category": "fixture_false_positive", "origin": "synthetic_fixture",
                         "split": "train"})
    for i, t in enumerate(FIXTURE_CORRECT):
        if check(t, 1, "feedback"):
            rows.append({"text": t.strip(), "label": 1, "source": "feedback",
                         "model_version": "5.0.0", "notification_id": f"v51-ok-{i:02d}",
                         "category": "fixture_correct", "origin": "synthetic_fixture",
                         "split": "train"})
    info = {
        "candidates": len(FIXTURE_MISSED) + len(FIXTURE_FALSE_POSITIVE) + len(FIXTURE_CORRECT),
        "accepted": len(rows),
        "rejected": len(rejects),
        "rejects": rejects,
        "bySourceLabel": dict(sorted(Counter(f"{r['source']}:{r['label']}" for r in rows).items())),
    }
    return rows, info


def build_all(write: bool = True) -> dict:
    reported, deduped = build_reported_rows()
    # reported variants guard the hard cases, EXCEPT variants that are near-duplicates of a
    # trainable original (they stay eval-only; the originals must be able to enter training).
    rp_guard = reported_fp_guard_texts(reported)
    rp_all = [compact(r["text"]) for r in reported if r.get("in_train") is not True]
    not_guarded = [t for t in dict.fromkeys(rp_all) if t not in set(rp_guard)]
    guards = list(dict.fromkeys(_eval_guard_texts() + rp_guard))
    hard_cases, hard_info = build_hard_cases(reported, guards)
    fixture, fixture_info = build_fixture(guards)
    manifest = {
        "tool": "ml/build_v51_hard_cases.py",
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "simThreshold": SIM_THRESHOLD,
        "reportedFp": {
            "path": str(REPORTED_FP_PATH),
            "rows": len(reported),
            "originals": sum(1 for r in reported if r["in_train"]),
            "variantsEvalOnly": sum(1 for r in reported if not r["in_train"]),
            "dedupedNormalizedVariants": deduped,
            "byGroup": dict(sorted(Counter(r["group"] for r in reported).items())),
            "guardExcludedNearOriginal": not_guarded,
        },
        "hardCases": {"path": str(HARD_CASES_PATH), **hard_info},
        "feedbackFixture": {"path": str(FEEDBACK_FIXTURE_PATH), "synthetic": True, **fixture_info},
        "evalGuards": {"dataDir": str(EVAL_GUARD_DIR), "rows": len(guards),
                       "sets": ["data_v5_nodebias/val", "data_v5_nodebias/test", "test_cases.json",
                                "curated_test_cases.json", "locked_cases.json", "public_holdout",
                                "reported_fp_*.jsonl in_train=false excl. near-original variants"]},
    }
    if write:
        REPORTED_FP_PATH.parent.mkdir(parents=True, exist_ok=True)
        HARD_CASES_PATH.parent.mkdir(parents=True, exist_ok=True)
        write_jsonl(reported, REPORTED_FP_PATH)
        write_jsonl(hard_cases, HARD_CASES_PATH)
        write_jsonl(fixture, FEEDBACK_FIXTURE_PATH)
        manifest["sha256"] = {
            "reportedFp": sha256_file(REPORTED_FP_PATH),
            "hardCases": sha256_file(HARD_CASES_PATH),
            "feedbackFixture": sha256_file(FEEDBACK_FIXTURE_PATH),
        }
        save_json(manifest, MANIFEST_PATH)
    return manifest


def self_test() -> int:
    m = build_all(write=False)
    checks = {
        "originals_two_trainable": m["reportedFp"]["originals"] == 2,
        "variants_present": m["reportedFp"]["variantsEvalOnly"] >= 100,
        "hard_cases_balanced": m["hardCases"]["accepted"] >= 120 and m["hardCases"]["byLabel"].get("ad", 0) >= 30,
        "fixture_three_classes": all(v > 0 for v in m["feedbackFixture"]["bySourceLabel"].values())
        and set(m["feedbackFixture"]["bySourceLabel"]) == {"missed_ad:1", "feedback:0", "feedback:1"},
        "fixture_synthetic_marked": m["feedbackFixture"]["synthetic"] is True,
    }
    ok = all(checks.values())
    for k, v in checks.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}")
    print(json.dumps(m["reportedFp"], ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in m["hardCases"].items() if k != "rejects"}, ensure_ascii=False, indent=2))
    print(json.dumps(m["feedbackFixture"], ensure_ascii=False, indent=2))
    print("SELF-TEST " + ("PASSED" if ok else "FAILED"))
    return 0 if ok else 1


def main() -> None:
    ap = argparse.ArgumentParser(description="Build v5.1 reported-FP regression set, hard cases and synthetic feedback fixture")
    ap.add_argument("--self-test", action="store_true", help="build in memory only and verify counts")
    args = ap.parse_args()
    if args.self_test:
        sys.exit(self_test())
    m = build_all(write=True)
    print(json.dumps(m, ensure_ascii=False, indent=2))
    print(f"wrote {REPORTED_FP_PATH}")
    print(f"wrote {HARD_CASES_PATH}")
    print(f"wrote {FEEDBACK_FIXTURE_PATH}")
    print(f"wrote {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
