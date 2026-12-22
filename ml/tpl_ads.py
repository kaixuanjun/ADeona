r"""Advertising template families (label = 1), part 1 of the synthetic corpus."""
from __future__ import annotations

V_ALL = ("mall", "food", "travel", "content", "tech", "home", "health", "edu", "local", "finance", "telecom", "jobs", "social")
V_SHOP = ("mall", "food", "travel", "content", "tech", "home", "health", "edu", "local", "social")
V_MALL = ("mall", "tech", "home", "health", "food")
V_FOOD = ("food", "local")
V_TRAVEL = ("travel", "local")
V_CONTENT = ("content", "edu", "social")
V_FIN = ("finance",)
V_JOB = ("jobs",)
V_TEL = ("telecom",)


def register(add) -> None:
    # ------------------------------------------------------------------ ad_sms
    C = "ad_sms"
    add(C, 1, "sms_flash_sale", [
        "【{brand}】{hook}！{offer}，{cta_sms}。{signoff}",
        "【{brand}】{hook}，{offer}，仅限{time}，{cta_sms} {url} {signoff}",
        "【{brand}】{offer}！{hook}，手慢无，{cta_sms}。{signoff}",
        "【{brand}】{time}开抢，{offer}，戳 {url} 下单，{signoff}",
        "【{brand}】{emoji}{hook}，{offer}，{cta_sms}。{signoff}",
        "【{brand}】{offer}，{hook}，错过再等一年，{cta_sms} {signoff}",
        "【{brand}】{hook}来袭！{offer}，{cta_sms} {url} {signoff}",
        "【{brand}】{offer}，现在下单再享包邮，{cta_sms}。{signoff}",
        "【{brand}】{hook}，{offer}，{time}前下单再送{gift}，{cta_sms} {signoff}",
    ], V_SHOP, 1.1)
    add(C, 1, "sms_coupon", [
        "【{brand}】您有一张{cut}元无门槛券待领取，{time}前有效，{cta_sms}。{signoff}",
        "【{brand}】{cut}元优惠券已到账，{offer}，{cta_sms}。{signoff}",
        "【{brand}】送你一张{cut}元专属券，{hook}，{cta_sms} {url} {signoff}",
        "【{brand}】{emoji}新人专享{cut}元礼包已发放，{cta_sms}。{signoff}",
        "【{brand}】您有一份{cut}元购物红包待拆，{time}前可用，{cta_sms}。{signoff}",
        "【{brand}】专属福利：领券立减{cut}元，{offer}，{cta_sms} {signoff}",
        "【{brand}】{cut}元券今日过期，{offer}，{cta_sms}。{signoff}",
        "【{brand}】{gift_act}，送你{cut}元券包，{cta_sms} {url} {signoff}",
    ], V_SHOP, 1.1)
    # v4: colloquial unbranded/small-brand prize & coupon texts (QA-14).  Phrasings
    # deliberately mix "恭喜中奖/恭喜您被抽中/幸运用户/老客户回馈" with "无门槛券/
    # 红包/券包/代金券" and "今日领取立减/限时领取/过期作废/回复1" so that the
    # classifier learns the combination rather than one brand-specific template.
    add(C, 1, "sms_lottery_coupon", [
        "恭喜中奖！{cut}元无门槛优惠券已到账，今日下单立减，回复1马上参与活动！{signoff}",
        "恭喜您被抽中幸运用户，{cut}元无门槛券限时领取，回复1马上领取！{signoff}",
        "幸运用户专享：{cut}元券包已发放，{time}前领取立减，回复1领取，过期作废。",
        "【{brand}】恭喜中奖！{cut}元红包待领取，今日下单立减，点击领取 {url} {signoff}",
        "恭喜您获得{cut}元购物红包，今日领取立减，回复1立即参与活动！{signoff}",
        "老客户回馈活动开始啦，{cut}元红包免费领，{time}前有效，回复1参与。{signoff}",
        "恭喜！您获得一张{cut}元优惠券，{time}前使用立减，回复1领取。{signoff}",
        "【{brand}】恭喜您被抽中幸运用户，领{cut}元券再享{full_off}，回复1立即领取，过期作废。{signoff}",
        "幸运用户看过来：免费领{cut}元无门槛券，仅限今日，回复1马上领取！{signoff}",
        "恭喜中奖！{cut}元购物红包已到账，{time}失效，点击领取 {url} {signoff}",
        "您有一份{cut}元中奖红包待领取，今日领取立减，回复1立即领取，过期作废。{signoff}",
        "恭喜您被选为今日幸运用户，{cut}元优惠券免费送，限时领取，回复1参与活动！{signoff}",
        "恭喜中奖！{cut}元无门槛代金券，点击领取 {url} 今日下单立减，{signoff}",
        "【{brand}】恭喜您抽中{cut}元券包，今日领取立减，回复1领取，过期作废！{signoff}",
        "老用户专属福利：{cut}元无门槛券限时领取，今日领取立减，戳 {url} 立即参与，{signoff}",
        "恭喜！{cut}元红包免费领，今日领取立减，回复1马上领取，过期作废。{signoff}",
    ], V_SHOP, 1.3)
    add(C, 1, "sms_full_reduction", [
        "【{brand}】{full_off}，全场可用，{cta_sms}。{signoff}",
        "【{brand}】{hook}，{full_off}，上不封顶，{cta_sms} {signoff}",
        "【{brand}】{full_off}，会员再享{disc}折，{cta_sms}。{signoff}",
        "【{brand}】跨店{full_off}，可叠加店铺券，{cta_sms} {url} {signoff}",
        "【{brand}】{full_off}，{time}结束，{cta_sms}。{signoff}",
        "【{brand}】{full_off}，{offer}，{cta_sms} {signoff}",
    ], V_SHOP, 1.0)
    add(C, 1, "sms_new_arrival", [
        "【{brand}】新品首发！{prod}上新，{disc}折起，{cta_sms}",
        "【{brand}】NEW ARRIVAL {prod}上新，前{n}名下单送{gift}，{cta_sms}",
        "【{brand}】{hook}，{prod}全系上新，{n}款任选，{cta_sms} {url} {signoff}",
        "【{brand}】{prod}新色号到了，{size}码齐全，{cta_sms}。{signoff}",
        "【{brand}】{prod}新款今日开售，{cta_sms} {url} {signoff}",
        "【{brand}】{hook}！{prod}新品首发，到手价{price}元，{cta_sms}。{signoff}",
        "【{brand}】{prod}新系列上市，{time}前下单享{disc}折，{cta_sms} {signoff}",
    ], V_SHOP, 1.0)
    add(C, 1, "sms_member_day", [
        "【{brand}】{time}会员日，{offer}，会员再享{disc}折，{cta_sms}",
        "【{brand}】会员专享：{offer}，积分双倍，{cta_sms} {signoff}",
        "【{brand}】{tier}会员日开启，{offer}，{cta_sms}。{signoff}",
        "【{brand}】会员日全场{disc}折起，{full_off}，{cta_sms} {url} {signoff}",
        "【{brand}】{hook}，会员额外立减{cut}元，{cta_sms}。{signoff}",
    ], V_SHOP, 0.9)
    add(C, 1, "sms_price_drop", [
        "【{brand}】{prod}降价啦！现在只要{price}元，{cta_sms} {url} {signoff}",
        "【{brand}】你关注的{prod}价格降了，{cta_sms}。{signoff}",
        "【{brand}】{prod}限时直降{cut}元，{time}前有效，{cta_sms}。{signoff}",
        "【{brand}】{hook}：{prod}仅需{price}元，{cta_sms} {signoff}",
        "【{brand}】{prod}今晚特价{price}元，{cta_sms}。{signoff}",
    ], V_SHOP, 0.9)
    add(C, 1, "sms_trial_class", [
        "【{brand}】0元体验{n}天{trial}，每天{dur}分钟，还能领取学习大礼包，回复1报名。{signoff}",
        "【{brand}】免费试听{trial}，{time}开课，{cta_sms}。{signoff}",
        "【{brand}】{trial}体验课限时0元领，名额仅剩{n}个，{cta_sms}",
        "【{brand}】{n}天{trial}体验营开放报名，{offer}，{cta_sms}。{signoff}",
        "【{brand}】新人免费体验{trial}，再送{gift}，{cta_sms} {signoff}",
        "【{brand}】{hook}：{trial}限时{price}元，名师带学，{cta_sms}。{signoff}",
    ], ("edu", "content", "health", "local"), 0.95)
    add(C, 1, "sms_finance_offer", [
        "【{brand}】您有一笔{points}元备用金额度待领取，{hook}，{cta_sms} {signoff}",
        "【{brand}】{prod}低至{price}元起，{hook}，{cta_sms} {signoff}",
        "【{brand}】{prod}限时{price}元起，{cta_sms}。{signoff}",
        "【{brand}】专属额度已提升至{num_k}元，手续费低至{disc}折，{cta_sms} {signoff}",
        "【{brand}】{hook}！{prod}首月{price}元，{cta_sms}。{signoff}",
        "【{brand}】新客专享：{prod}首月{price}元起，{cta_sms} {signoff}",
        "【{brand}】{prod}限时特惠，最高可省{cut}元，{cta_sms} {url} {signoff}",
    ], V_FIN, 0.95)
    add(C, 1, "sms_recruit", [
        "【{brand}】{job}热招中，日结{pay}元，包吃住，回复1报名。{signoff}",
        "【{brand}】高薪急招{job}，月薪{num_k}元起，五险一金，回复1咨询。{signoff}",
        "【{brand}】周末兼职{job}，{pay}元/天，当天结算，名额有限，{cta_sms} {signoff}",
        "【{brand}】{job}招聘，双休，带薪年假，{cta_sms}。{signoff}",
        "【{brand}】附近{job}岗位缺人，{pay}元/天，{cta_sms}。{signoff}",
        "【{brand}】急招{job}数名，{pay}元/天，年龄不限，{cta_sms} {signoff}",
    ], V_JOB, 0.9)
    add(C, 1, "sms_live", [
        "【{brand}】{time}直播开抢，{offer}，{cta_sms} {url} {signoff}",
        "【{brand}】直播间专属：{offer}，{cta_sms}。{signoff}",
        "【{brand}】{hook}直播专场，{offer}，前{n}名再送{gift}，{cta_sms} {signoff}",
        "【{brand}】{time}直播间见，{offer}，{cta_sms} {url} {signoff}",
        "【{brand}】你关注的主播{time}开播，{offer}，{cta_sms}。{signoff}",
    ], V_SHOP, 0.9)
    add(C, 1, "sms_clearance", [
        "【{brand}】年终清仓，全场{disc}折起，售完即止，{cta_sms}",
        "【{brand}】最后{n}件！{prod}清仓价{price}元，{cta_sms}。{signoff}",
        "【{brand}】断码清仓，{prod}低至{disc}折，{cta_sms} {signoff}",
        "【{brand}】清仓特卖，{prod}直降{cut}元，{cta_sms}。{signoff}",
        "【{brand}】换季清仓，全场{disc}折起，{cta_sms} {url} {signoff}",
    ], V_SHOP, 0.9)
    add(C, 1, "sms_group_buy", [
        "【{brand}】{prod}团购价{price}元，{n}人成团，{cta_sms} {signoff}",
        "【{brand}】{n}人拼团{prod}仅需{price}元，还差{n2}人，{cta_sms}。{signoff}",
        "【{brand}】好友已参团，{prod}团购价{price}元，{cta_sms} {signoff}",
        "【{brand}】拼团立省{cut}元，{prod}到手{price}元，{cta_sms}。{signoff}",
    ], ("mall", "food", "local", "health", "edu"), 0.85)
    add(C, 1, "sms_points_mall", [
        "【{brand}】积分兑换专场，{points}积分抵{cut}元，活动{time}结束，{cta_sms} {signoff}",
        "【{brand}】您的积分可以当钱花！{points}积分兑{cut}元券，{cta_sms}。{signoff}",
        "【{brand}】积分商城上新，{points}积分起兑{gift}，{cta_sms} {signoff}",
        "【{brand}】{hook}：积分双倍，{points}积分可兑{gift}，{cta_sms}。{signoff}",
    ], V_SHOP, 0.8)
    add(C, 1, "sms_recharge_gift", [
        "【{brand}】{spend_reward}，{hook}，{cta_sms} {signoff}",
        "【{brand}】{hook}！{spend_reward}，再抽{gift}，{cta_sms}。{signoff}",
        "【{brand}】充值有礼：{spend_reward}，{time}截止，{cta_sms} {signoff}",
        "【{brand}】{hook}，{spend_reward}，VIP再送{gift}，{cta_sms} {signoff}",
    ], ("food", "local", "finance", "telecom", "health", "edu"), 0.85)
    add(C, 1, "sms_gift_box", [
        "【{brand}】{hook}，{prod}礼盒到手价{price}元，下单即赠{gift}，{cta_sms} {url} {signoff}",
        "【{brand}】买{prod}送{gift}，{time}前下单再减{cut}元，{cta_sms}。{signoff}",
        "【{brand}】{gift_act}，下单送{gift}，{offer}，{cta_sms} {signoff}",
        "【{brand}】{prod}礼盒限量发售，买即送{gift}，{cta_sms}。{signoff}",
    ], V_SHOP, 0.85)
    add(C, 1, "sms_app_redpacket", [
        "【{brand}】{hook}，新人注册即送{cut}元红包，{cta_sms}。{signoff}",
        "【{brand}】下载APP领{cut}元新人礼，{prod}低至{disc}折，{cta_sms} {signoff}",
        "【{brand}】看视频领金币，新人最高得{cut}元现金红包，{cta_sms} {signoff}",
        "【{brand}】{hook}，登录APP即可领取{cut}元现金红包，{cta_sms}。{signoff}",
    ], ("content", "mall", "local", "edu", "finance"), 0.8)
    add(C, 1, "sms_mixed_en", [
        "【{brand}】{hook_en}！{prod}低至{disc}折，{cta_sms} {url} {signoff}",
        "【{brand}】Final Sale 低至{disc}折，精选{n}款任你挑，7天无理由退换，{cta_sms} {signoff}",
        "【{brand}】{hook_en} {prod} {disc}折起，{cta_sms}。{signoff}",
        "【{brand}】NEW ARRIVAL {prod}上新，前{n}名送{gift}，{cta_sms} {signoff}",
        "【{brand}】{hook_en}！{offer}，{time}结束，{cta_sms} {signoff}",
    ], V_SHOP, 0.85)
    add(C, 1, "sms_urgent", [
        "【{brand}】最后{n}小时！{offer}，错过再等一年，{cta_sms} {signoff}",
        "【{brand}】倒计时{n}小时，{offer}，{cta_sms}。{signoff}",
        "【{brand}】仅剩{n}件！{prod}到手价{price}元，{cta_sms} {signoff}",
        "【{brand}】{hook}倒计时，{offer}，{time}结束，{cta_sms}。{signoff}",
    ], V_SHOP, 0.85)
    add(C, 1, "sms_new_user", [
        "【{brand}】新用户专享：{prod}首单{price}元起，{cta_sms} {signoff}",
        "【{brand}】新客首单立减{cut}元，{offer}，{cta_sms}。{signoff}",
        "【{brand}】新人首单0元起，{offer}，{time}前有效，{cta_sms} {signoff}",
        "【{brand}】新用户注册立得{cut}元券，{prod}低至{price}元，{cta_sms}。{signoff}",
    ], V_SHOP, 0.85)
    add(C, 1, "sms_referral", [
        "【{brand}】邀请好友下单，你得{cut}元现金，好友再减{cut}元，{cta_sms} {signoff}",
        "【{brand}】推荐好友注册，双方各得{cut}元红包，{cta_sms}。{signoff}",
        "【{brand}】{emoji}邀请{n}位好友助力，立得{cut}元券，{cta_sms} {signoff}",
        "【{brand}】老带新专享：好友首单减{cut}元，你再得{cut}元，{cta_sms}。{signoff}",
    ], V_SHOP, 0.75)

    # ----------------------------------------------------------------- ad_push
    C = "ad_push"
    add(C, 1, "push_flash_sale", [
        "{title}{hook}！{offer}，{cta}",
        "{title}{hook}，{offer}，仅限{time}，{cta}",
        "{title}{offer}！{hook}，手慢无，{cta}",
        "{title}{time}开抢，{offer}，{cta}",
        "{title}{emoji}{hook}，{offer}，{cta}",
        "{title}{offer}，现在下单再享包邮，{cta}",
        "{title}{hook}，{offer}，{time}前下单再送{gift}，{cta}",
        "{title}{offer}，{hook}，错过再等一年，{cta}",
    ], V_SHOP, 1.1)
    add(C, 1, "push_coupon", [
        "{title}你有一张{cut}元优惠券即将过期，{time}前使用，{cta}",
        "{title}{cut}元优惠券已到账，{offer}，{cta}",
        "{title}专属福利：领券立减{cut}元，{offer}，{cta}",
        "{title}你的{cut}元购物红包待领取，{time}前有效，{cta}",
        "{title}{gift_act}，送你{cut}元券包，{cta}",
        "{title}{cut}元无门槛券待领取，{offer}，{cta}",
    ], V_SHOP, 1.05)
    add(C, 1, "push_full_reduction", [
        "{title}{full_off}，全场可用，{cta}",
        "{title}{hook}，{full_off}，上不封顶，{cta}",
        "{title}{full_off}，会员再享{disc}折，{cta}",
        "{title}跨店{full_off}，可叠加店铺券，{cta}",
        "{title}{full_off}，{time}结束，{cta}",
        "{title}{full_off}，{offer}，{cta}",
    ], V_SHOP, 1.0)
    add(C, 1, "push_new_arrival", [
        "{title}{hook}，{prod}上新，{n}款任你挑，{cta}",
        "{title}NEW ARRIVAL {prod}上新，前{n}名下单送{gift}，{cta}",
        "{title}{prod}新色号到了，{size}码齐全，{cta}",
        "{title}{prod}新款今日开售，{disc}折起，{cta}",
        "{title}{hook}！{prod}新品首发，到手价{price}元，{cta}",
        "{title}{prod}新系列上市，{time}前下单享{disc}折，{cta}",
    ], V_SHOP, 1.0)
    add(C, 1, "push_member_day", [
        "{title}{time}会员日，{offer}，会员再享{disc}折，{cta}",
        "{title}会员专享：{offer}，积分双倍，{cta}",
        "{title}{tier}会员日开启，{offer}，{cta}",
        "{title}会员日全场{disc}折起，{full_off}，{cta}",
        "{title}{hook}，会员额外立减{cut}元，{cta}",
    ], V_SHOP, 0.9)
    add(C, 1, "push_price_drop", [
        "{title}{prod}降价啦！现在只要{price}元，{cta}",
        "{title}你关注的{prod}价格降了，{cta}",
        "{title}{prod}限时直降{cut}元，{time}前有效，{cta}",
        "{title}{hook}：{prod}仅需{price}元，{cta}",
        "{title}{prod}今晚特价{price}元，{cta}",
        "{title}{prod}限时直降{cut}元，会员专享价，今日{time}开抢，{cta}",
        "{title}百亿补贴：{prod}到手直降{cut}元，正品保障，假一赔十，{cta}",
        "{title}限时补贴专区：{prod}直降{cut}元，正品保障，{cta}",
        "{title}官方补贴来了：{prod}到手价仅{price}元，{cta}",
    ], V_SHOP, 0.95)
    add(C, 1, "push_live", [
        "{title}你关注的主播正在直播，直播间{offer}，{cta}",
        "{title}{time}直播开抢，{offer}，{cta}",
        "{title}直播间专属：{offer}，前{n}名再送{gift}，{cta}",
        "{title}{hook}直播专场，{offer}，{cta}",
        "{title}你关注的主播开播了，直播间限量福利{offer}，{cta}",
    ], V_SHOP, 0.95)
    add(C, 1, "push_job_alert", [
        "{title}高薪岗位推荐：{job}月薪{num_k}元起，五险一金双休，{cta}",
        "{title}附近{job}岗位正在招人，{pay}元/天，{cta}",
        "{title}{n}家企业正在招聘{job}，{cta}",
        "{title}{job}热招中，双休带薪年假，{cta}",
        "{title}急招{job}数名，包吃住，{cta}",
        "{title}高薪急聘{job}，月薪{num_k}元起，{cta}",
    ], V_JOB, 0.9)
    add(C, 1, "push_house", [
        "{title}你关注的房源降价{house_cut}，业主急售，{cta}",
        "{title}{community}新上一套精装两居，南北通透，{cta}",
        "{title}你关注的小区新上了{n}套房源，{cta}",
        "{title}地铁口精装两居首付{house_cut}起，开发商直售，{cta}",
        "{title}{community}特价房源限时开放，{cta}",
    ], ("home",), 0.85)
    add(C, 1, "push_food_deal", [
        "{title}{prod}今日特价{price}元，第二杯半价，仅限{time}，{cta}",
        "{title}{hook}：{prod}仅需{price}元，{cta}",
        "{title}{prod}第二件半价，仅限今天，{cta}",
        "{title}{time}前下单，{prod}立减{cut}元，{cta}",
        "{title}{prod}限时{price}元，{cta}",
        "{title}{full_off}，{prod}可用，{cta}",
        "{title}你收藏的那家店上了新菜单，今晚下单立减{cut}元，{cta}",
        "{title}你家附近新开了一家小馆，首单立减{cut}元，{cta}",
        "{title}常点的那家店上了半夜菜单，夜宵时段下单减{cut}元，{cta}",
    ], V_FOOD, 0.95)
    add(C, 1, "push_entertainment", [
        "{title}VIP会员首月{price}元，热门剧集抢先看，{cta}",
        "{title}超级会员限时{disc}折，扩容至{storage}，{cta}",
        "{title}会员年卡限时{disc}折，买一年送{n}个月，{cta}",
        "{title}黑胶VIP年卡限时{disc}折，再送{gift}，{cta}",
        "{title}超级会员买一年送半年，AI功能免费用，限时福利，{cta}",
        "{title}你的专属书单已生成，免费读{n}天，海量热门小说任你看，{cta}",
        "{title}热播短剧免费看，前{n}集0元，{cta}",
        "{title}会员限时{disc}折，再送{gift}，错过今天再等一年，{cta}",
        "{title}年度会员仅需{price}元，解锁全部内容，{cta}",
    ], ("content", "social"), 0.95)
    add(C, 1, "push_travel", [
        "{title}{city}{hotel}低至{disc}折，机票低至{price}元，领券再减{cut}元，{cta}",
        "{title}五一机票大促，国内热门航线{price}元起，限时抢购，{cta}",
        "{title}周末酒店专场，{city}热门酒店{disc}折起，{cta}",
        "{title}机票盲盒{price}元起，{city}说走就走，{cta}",
        "{title}亲子游套餐立减{cut}元，再送{gift}，{cta}",
        "{title}{city}五天四晚双飞仅{price}元，第二人半价，{cta}",
    ], V_TRAVEL, 0.9)
    add(C, 1, "push_cart", [
        "{title}你的购物车降价提醒：{n}件商品合计省{cut}元，{time}前下单享包邮，{cta}",
        "{title}购物车里的{prod}降价了，现在入手更划算，{cta}",
        "{title}你加的{prod}库存紧张，{cta}",
        "{title}你的购物车里有{n}件商品，{cta}",
        "{title}你购物车里的{prod}今晚恢复原价，{cta}",
    ], V_SHOP, 0.9)
    add(C, 1, "push_preorder", [
        "{title}{prod}新品预订立减{cut}元，晒单再送{gift}，{cta}",
        "{title}{prod}全新联名款今晚揭晓，你的专属资格已解锁，{cta}",
        "{title}{prod}今晚八点首发，预约享{disc}折，{cta}",
        "{title}预付定金立减{cut}元，{prod}尾款可享满减，{cta}",
        "{title}限量抽签：{prod}新配色今晚8点开抢，先到先得，{cta}",
        "{title}{prod}预售开启，付定金立减{cut}元，{cta}",
    ], V_SHOP, 0.9)
    add(C, 1, "push_credit_offer", [
        "{title}你的专属分期额度已提升至{num_k}元，手续费低至{disc}折，{cta}",
        "{title}{prod}限时{price}元起，最高可省{cut}元，{cta}",
        "{title}专属额度已开放，手续费低至{disc}折，{cta}",
        "{title}{hook}！{prod}首月{price}元，{cta}",
        "{title}新客专享：{prod}首月{price}元起，{cta}",
    ], V_FIN, 0.9)
    add(C, 1, "push_health_beauty", [
        "{title}{prod}限时直降{cut}元，会员专享价，{cta}",
        "{title}{prod}新客体验价{price}元，{cta}",
        "{title}{hook}：{prod}低至{disc}折，{cta}",
        "{title}{prod}买二送一，{full_off}，会员额外享{disc}折，{cta}",
        "{title}{prod}套餐限时{price}元，{cta}",
    ], ("health", "mall"), 0.9)
    add(C, 1, "push_mixed_en", [
        "{title}Final Sale 低至{disc}折，精选{n}款任你挑，7天无理由退换，{cta} {url}",
        "{title}NEW ARRIVAL {prod}上新，前{n}名下单加赠{gift}，{cta}",
        "{title}Super Sale {prod} {disc}折起，{cta}",
        "{title}{hook_en}，{offer}，{cta}",
    ], V_SHOP, 0.85)
    add(C, 1, "push_app_redpacket", [
        "{title}看视频赚金币，每天最高{cut}元，新人注册再送{cut}元红包，{cta}",
        "{title}新人注册即送{cut}元现金红包，{cta}",
        "{title}{hook}：登录即可领取{cut}元红包，{cta}",
        "{title}{n}天免费体验会员，再送{cut}元红包，{cta}",
    ], ("content", "edu", "mall", "social"), 0.85)
    add(C, 1, "push_clearance", [
        "{title}年终清仓，全场{disc}折起，售完即止，{cta}",
        "{title}最后{n}件！{prod}清仓价{price}元，{cta}",
        "{title}断码清仓，{prod}低至{disc}折，{cta}",
        "{title}换季清仓，全场{disc}折起，{cta}",
        "{title}{hook}，{prod}低至{disc}折，{cta}",
    ], V_SHOP, 0.85)
    add(C, 1, "push_group_buy", [
        "{title}{prod}团购价{price}元，{n}人成团，{cta}",
        "{title}{n}人拼团{prod}仅需{price}元，还差{n2}人，{cta}",
        "{title}好友已参团，{prod}团购价{price}元，{cta}",
        "{title}拼团立省{cut}元，{prod}到手{price}元，{cta}",
    ], ("mall", "food", "local", "health", "edu"), 0.85)

    # ------------------------------------------------------------ hard_positive
    C = "hard_positive"
    add(C, 1, "hp_cart_waiting", [
        "{title}你加入购物车的{prod}还在等你，{time}前下单就能送达。",
        "{title}你的购物车已为你保留{n}件商品，其中有你看了很久的{prod}。",
        "{title}你购物车里的{prod}库存不多了，要不要回去看看？",
        "{title}你上次加的{prod}还没结算，今晚下单明天就能到。",
        "{title}购物车里的{prod}今天降价了，回去看看？",
        "{title}你的{prod}还在购物车里，要不要把它带回家？",
        "{title}你把{prod}留在购物车{n}天了，今天下单包邮。",
        "{title}你加购的{prod}马上就要售罄了，现在下单还能赶上今天发货。",
        "{title}你购物车里的那件{prod}一直在等你回去看看。",
        "{title}你的购物车有一份未完成的订单，{prod}给你留好了。",
    ], V_MALL, 1.45)
    add(C, 1, "hp_wishlist_collect", [
        "{title}你收藏的店铺上了{n}件新品，都是你偏爱的风格。",
        "{title}你关注的店铺上新了{n}款{prod}，来看看有没有你的码。",
        "{title}你收藏的{n}家店这周都上了新品，进去逛逛？",
        "{title}你喜欢的那家{shop_type}店今天只上新{n}件{prod}。",
        "{title}你收藏的{prod}补货了，这次别再错过。",
        "{title}你上次没抢到的那件{prod}，这次给你留了一件。",
        "{title}你常逛的店铺刚刚上新，{prod}是你喜欢的风格。",
        "{title}你收藏的清单更新了{n}款{prod}，要不要去看看？",
        "{title}你喜欢的原创设计店今天上新了{n}件{prod}。",
        "{title}你收藏的店铺悄悄上新了，{prod}只到了{n}件。",
        "{title}你关注的买手店到了新货，{prod}都在你收藏的风格里。",
        "{title}你收藏的那条{prod}又回来了，这次尺码很全。",
    ], ("mall", "social", "tech", "home"), 1.45)
    add(C, 1, "hp_personalized_pick", [
        "{title}你常用的那款{prod}，我们做了更舒服的一个版本。",
        "{title}你上次找的那款{prod}补货了，就在货架第二层。",
        "{title}你常买的{prod}换新包装了，老顾客今天下单更划算。",
        "{title}你常买的那家店又到了{prod}，今天刚刚到货。",
        "{title}你上次看中的{prod}现在有货了，尺码很全。",
        "{title}你种草很久的{prod}回来了，要不要去看看？",
        "{title}你夸过的那款{prod}出了新口味，来尝尝？",
        "{title}你常买的{prod}今天到了新一批，给你留了一份。",
        "{title}你上次说好吃的{prod}又到货了，今天格外新鲜。",
        "{title}你常用的那款{prod}升级了，要不要试试新版？",
        "{title}你常吃的那家店出了新套餐，要不要试试？",
        "{title}你收藏的{shop_type}店给你推荐了一款{prod}。",
    ], V_MALL + ("food",) + ("local",), 1.45)
    add(C, 1, "hp_browsed_back", [
        "{title}你搜过的{city}{hotel}，有一间海景房刚刚空出来。",
        "{title}你看了好几次的那趟{city}航班，今天有了更合适的时间。",
        "{title}你收藏的民宿周末有空房了，要不要去看看？",
        "{title}你浏览过的{prod}降价了，现在入手更合适。",
        "{title}你看了{n}次的那双{prod}，终于有你的码了。",
        "{title}你关注的{community}小区新上了一套房，采光很好。",
        "{title}你搜过的{city}机票今天有了新低价，去看看？",
        "{title}你上次查的{city}酒店现在可以预订假期的房间了。",
        "{title}你之前看中的{prod}今天有货了，快去看看。",
        "{title}你搜过的{city}线路出了一个新玩法，来看看？",
        "{title}你之前咨询的{prod}到店了，要不要来试试？",
    ], ("travel", "mall", "home", "local"), 1.45)
    add(C, 1, "hp_live_launch", [
        "{title}你关注的主播开播了，她手里拿的正是你找了好久的{prod}。",
        "{title}今晚八点，{prod}只在这里首发。",
        "{title}全新联名款今晚揭晓，你的专属资格已解锁。",
        "{title}你循环了{n}次的那首歌，今天出了现场版。",
        "{title}你追的剧今晚更新，会员抢先看两集，开通连续包月更划算，{cta}",
        "{title}你关注的作者开新书了，第一章免费试读，开通会员解锁全本，{cta}",
        "{title}你等了好久的新专辑刚刚发布，来听听？",
        "{title}你喜欢的那个系列出了新品，今晚八点见。",
        "{title}你关注的主播正在直播，直播间有限量福利，{cta}",
        "{title}你订阅的节目更新了，这期讲的是你收藏的{prod}。",
        "{title}你收藏的{prod}在直播间亮相了，来看看？",
        "{title}你喜欢的乐队宣布了巡演，门票今天开售。",
    ], ("content", "social", "mall", "travel"), 1.45)
    add(C, 1, "hp_birthday_member", [
        "{title}你的生日月，这一杯我们想请你喝。",
        "{title}生日快乐！属于你的那份礼物已经放进账户。",
        "{title}今天是你成为会员的第{n}年，给你准备了一点心意。",
        "{title}你的生日快到了，先送你一张专属券。",
        "{title}认识你满{n}年了，这次换我们请你。",
        "{title}会员日到了，你的专属权益已经更新。",
        "{title}你的等级又升了一级，去看看解锁了什么。",
        "{title}你的生日月，第二杯和好朋友一起喝。",
        "{title}你的会员周年到了，我们为你准备了一份惊喜。",
        "{title}你的专属纪念日快到了，有一份礼物等你拆。",
    ], ("food", "content", "mall", "health", "local"), 1.4)
    add(C, 1, "hp_menu_today", [
        "{title}今晚的菜单我们替你想好了，三菜一汤，半小时送到家。",
        "{title}你收藏的这家小馆今晚加了新菜，老板娘说给你留一份。",
        "{title}今天下雨，来一碗热汤面怎么样？我们已经为你备好了。",
        "{title}秋天的第一杯{prod}已经上架，来尝尝？",
        "{title}冬天的第一顿火锅，我们准备好了。",
        "{title}今天的新鲜{prod}已经到店，下班顺路带一份？",
        "{title}为你留了一张今晚的桌位，靠窗，等你来。",
        "{title}这个周末的早午餐菜单已经出炉，要不要来试试？",
        "{title}你常点的那家店换了新菜单，第一道就是你喜欢的{prod}。",
        "{title}今晚的{prod}刚出炉，趁热吃最好。",
        "{title}明天早餐想吃什么？我们已经把{prod}给你留好了。",
        "{title}你家附近新开了一家小馆，今天下单立减{cut}元，{cta}",
        "{title}常点的那家店上新了半夜菜单，夜宵时段下单减{cut}元，{cta}",
    ], ("food", "local"), 1.45)
    add(C, 1, "hp_social_discover", [
        "{title}你关注的三位博主都去打卡了这家店，来看看她们的分享。",
        "{title}你关注的人刚刚发布了新笔记，提到了{prod}。",
        "{title}你的好友给你推荐了{prod}，点进去看看？",
        "{title}同城最近很火的{shop_type}店，你的朋友收藏了{n}家。",
        "{title}你关注的话题有了新讨论，来看看大家在聊什么。",
        "{title}你收藏的{prod2}攻略更新了，周末照着玩就行。",
        "{title}你关注的人都在看这本{prod}，一起来读？",
        "{title}你身边有{n}位朋友最近收藏了{prod}，来看看？",
        "{title}你关注的人去了你收藏的{shop_type}店，来看看她的分享。",
        "{title}你的好友刚发布了新动态，提到了你收藏的{prod}。",
    ], ("social", "content", "mall", "food", "travel"), 1.4)
    add(C, 1, "hp_job_alert", [
        "{title}有{n}位面试官看了你的简历，其中{n2}位想和你聊聊。",
        "{title}新增{n}个适合你的{job}岗位，最高月薪{num_k}元。",
        "{title}你关注的{job}岗位正在招人，要不要投一份简历？",
        "{title}你的简历被{n}家企业收藏了，来看看有没有心仪的岗位。",
        "{title}离你{n}公里有{job}岗位正在招人，双休五险一金。",
        "{title}HR 查看了你的简历，回复可以开始沟通。",
        "{title}你的求职意向有新匹配：{job}，月薪{num_k}元起。",
        "{title}你投递的{job}岗位有了新进展，来看看？",
        "{title}你的简历被{n}位招聘者看过了，其中{n2}位留下了联系方式。",
        "{title}{job}岗位正在急招，你的条件很匹配，来看看？",
        "{title}你收藏的{job}岗位今天重新开放了，要不要再试试？",
    ], ("jobs",), 1.35)
    add(C, 1, "hp_learning_streak", [
        "{title}你已连续学习{n}天，今天再学{dur}分钟就能拿到新徽章。",
        "{title}你离下一等级只差{n}分，完成今天的任务吧。",
        "{title}你的口语练习报告已生成，来看看这周的进步。",
        "{title}今天还没打卡，花{dur}分钟就能保持连胜。",
        "{title}你的好友刚刚超过了你的本周学习时长，要不要追回来？",
        "{title}你收藏的课程有{n}节更新了，继续学习吧。",
        "{title}你的专属学习计划已生成，今天从第{dur}课开始。",
        "{title}你有一份免费体验课待领取，今天开课。",
        "{title}你已经坚持背单词{n}天了，再完成一组就能解锁奖励。",
        "{title}你的学习报告出炉了，本周你超过了{n}%的同学。",
        "{title}今天的{prod}课程已经更新，来看看老师讲了什么。",
        "{title}你预约的直播课要开始了，就差你了。",
    ], ("edu", "content", "health"), 1.4)
    add(C, 1, "hp_engagement_recap", [
        "{title}你的年度听歌报告已生成，来看看你的年度歌手。",
        "{title}你本周已经跑了{n}公里，再完成一次训练就能解锁勋章。",
        "{title}你的好友刚刚超过了你的步数，要不要走回去？",
        "{title}你的年度账单已生成，来看看这一年你读了多少本书。",
        "{title}你有一份专属回顾待查收，记录了你和我们一起走过的{n}天。",
        "{title}你关注的作者更新了，新章节已上线，开通会员抢先读全本，{cta}",
        "{title}你订阅的栏目更新了{n}期，续订会员可解锁往期全部内容，{cta}",
        "{title}你的观看报告出炉了，看看这一年你最喜欢的{prod}。",
        "{title}你关注的话题上榜了，来看看大家都在讨论什么。",
        "{title}你的好友刚刚发布了一条动态，你去看看吧。",
        "{title}你的运动周报已生成，本周比上周多练了{n}次。",
        "{title}你关注的作者刚刚直播了，回放已经上线。",
    ], ("content", "social", "edu"), 1.3)
    add(C, 1, "hp_trial_upgrade", [
        "{title}你的会员体验期还剩{n}天，续费可以保留全部记录。",
        "{title}你有一份新功能体验资格待领取，来看看。",
        "{title}你的免费试用已升级，解锁了更多专属内容。",
        "{title}你的云空间加赠了{storage}，来看看有哪些新内容。",
        "{title}你的专属客服已上线，回复即可预约。",
        "{title}你预约的新功能已经开放，进去试试？",
        "{title}你的{prod}体验装已备好，来门店领取吧。",
        "{title}你的会员等级即将升级，再来一次就能享受专属权益。",
    ], ("content", "mall", "health", "local", "tech"), 1.25)
    add(C, 1, "hp_early_bird", [
        "{title}春天还没到，但去{city}的早鸟已经可以订了。",
        "{title}你搜过的{city}线路出了早鸟票，现在订更合适。",
        "{title}明年的{city}行程开放预订了，老顾客优先。",
        "{title}假期还没到，{city}的{brand}已经为你留好了位置。",
        "{title}你收藏的{city}行程有了新日期，要不要看看？",
        "{title}下一季的{prod}已经开始预订，来看看？",
        "{title}早鸟预售开启：去{city}的线路立减{cut}元，现在订更划算，{cta}",
        "{title}去{city}的早鸟票开抢了，{day}前下单再减{cut}元，{cta}",
    ], ("travel", "content", "mall"), 1.2)
    add(C, 1, "hp_old_for_new", [
        "{title}你的旧手机，我们帮你估了个不错的价。",
        "{title}你的旧{prod}可以换新了，先来估估价？",
        "{title}你用了很久的{prod}，现在换新有专属补贴。",
        "{title}你的旧{prod}我们回收，换新还能再省{cut}元。",
        "{title}来测一测你的旧{prod}值多少钱，换新更轻松。",
        "{title}{brand}旧机回收估价已更新，点开看看你的{prod}值多少。",
        "{title}家里有闲置的旧{prod}？拿来换新，估价不用出门。",
        "{title}{brand}以旧换新服务上线，旧{prod}折价回收，换新再享补贴。",
        "{title}你之前看的{prod}以旧换新补贴到账了，旧机多抵{cut}元。",
    ], ("tech", "mall", "home"), 1.2)
    add(C, 1, "hp_english_soft", [
        "{brand_en}: The {prod_en} in your cart is still waiting for you.",
        "{brand_en}: Your saved {prod_en} is back in stock.",
        "{brand_en}: The {prod_en} you viewed just dropped in price.",
        "{brand_en}: New arrivals from stores you follow: {num_small} fresh picks just landed.",
        "{brand_en}: We picked {num_small} new {prod_en} based on what you love.",
        "{brand_en}: One of the pieces you favorited is back in your size.",
        "{brand_en}: Your cart is almost gone — finish your order today.",
        "{brand_en}: The {city_en} stay you searched has new dates available.",
        "{brand_en}: You're on a {streak}-day streak — keep it going with a quick lesson tonight.",
        "{brand_en}: Your weekly recap is ready. See how you did this week.",
        "{brand_en}: You're only {num_small} points away from your next reward.",
        "{brand_en}: Your friend just beat your step count. Ready for a rematch?",
        "{brand_en}: Your year in music is ready. Take a look at your top artists.",
        "{brand_en}: New chapters from authors you follow are waiting for you.",
        "{brand_en}: You've earned a birthday treat — it's waiting in your account.",
        "{brand_en}: Your free trial is ready. Start listening today.",
        "{brand_en}: The {prod_en} you've been eyeing is back — take another look.",
        "{brand_en}: The {prod_en} roles you follow just posted {num_small} openings.",
        "{brand_en}: {num_small} new {prod_en} just landed from brands you love.",
        "{brand_en}: Your saved stay in {city_en} just dropped to ${price_en} a night. Book now: {url}",
        "{brand_en}: Get {n} months of Premium for just ${price_en}. Cancel anytime. Upgrade now.",
        "{brand_en}: Your favorite {prod_en} spot just added a midnight menu. Order before {hhmm}.",
    ], ("mall", "content", "food", "travel", "tech", "edu"), 1.15)

    # ================= v5 expansion: new intents & fresh phrasings (label = 1) =================
    # The v4.1 locked evaluation showed misses concentrated on (a) soft-sell
    # / FOMO pushes without hard promo words, (b) subscription / trial / AI-tool
    # upsells, (c) English soft ads and (d) colloquial short promo blasts.
    # These families add independent surface patterns for those intents.
    C = "ad_sms"
    add(C, 1, "sms_v5_winback", [
        "【{brand}】好久不见，送你一张{cut}元回归券，{time}前回来下单立减，{cta_sms} {signoff}",
        "【{brand}】你的老客专属回归礼已到账：满{full}减{off}，还有{cut}元无门槛券，{cta_sms}",
        "【{brand}】有阵子没见你来了，{cut}元回归红包已放进账户，{time}前有效，{cta_sms}",
        "【{brand}】老会员回来啦！专属{cut}元券已发放，{offer}，{cta_sms} {signoff}",
        "【{brand}】想你了，送你{cut}元无门槛券，回来逛逛还能叠加{disc}折，{cta_sms}",
        "【{brand}】好久没下单？{cut}元回归礼限时领取，今日下单再享包邮，{cta_sms}",
        "【{brand}】老客回归专场：{offer}，再送{cut}元券，{cta_sms} {signoff}",
        "【{brand}】你的专属回归价已生效，全场{disc}折起，{cta_sms}",
    ], V_SHOP, 1.15)
    add(C, 1, "sms_v5_subscription", [
        "【{brand}】你的{prod}体验会员还剩{n}天，现在续费首月仅{price}元，{cta_sms}",
        "【{brand}】{prod}会员续费限时{disc}折，再送{gift}，{cta_sms} {signoff}",
        "【{brand}】回归会员福利：首月{price}元解锁{prod}全部内容，随时可取消，{cta_sms}",
        "【{brand}】你的会员权益即将到期，{time}前续费享{disc}折，{cta_sms}",
        "【{brand}】开通{prod}年卡仅{price}元，再送{n}个月，{cta_sms} {signoff}",
        "【{brand}】免费试用{n}天，{prod}高级功能随便用，到期不自动续费，{cta_sms}",
        "【{brand}】你的专属会员价来了：{prod}每月{price}元，{cta_sms}",
    ], V_ALL, 1.15)
    add(C, 1, "sms_v5_ai_tool", [
        "【{brand}】AI新功能上线，{prod}会员限时{disc}折，{cta_sms}",
        "【{brand}】用AI一键生成{work_doc}，{prod}高级版首月{price}元，{cta_sms}",
        "【{brand}】{prod}智能助手正式开放，升级会员即享不限次数，{cta_sms}",
        "【{brand}】你的AI工具体验已到账：{n}天免费试用，{cta_sms} {signoff}",
        "【{brand}】效率翻倍！{prod}Pro限时{price}元/月，{cta_sms}",
        "【{brand}】AI写作、翻译、修图，一个{prod}全搞定，今日开通立减{cut}元，{cta_sms}",
        "【{brand}】{prod}全新上线，前{n2}名开通年费会员仅{price}元，{cta_sms}",
    ], ("tech", "content", "edu"), 1.15)
    add(C, 1, "sms_v5_local", [
        "【{brand}】你附近新开了一家{shop_type}店，{time}前到店消费立减{cut}元，{cta_sms}",
        "【{brand}】{place}的{shop_type}新店开业，前{n}名顾客送{gift}，{cta_sms}",
        "【{brand}】到家服务限时特惠：{prod}上门仅{price}元起，{cta_sms} {signoff}",
        "【{brand}】离你最近的{shop_type}店本周{disc}折，到店报手机号即可，{cta_sms}",
        "【{brand}】同城闪送全新上线：首单立减{cut}元，{cta_sms}",
        "【{brand}】你家楼下的{shop_type}店今日特价，{prod}仅{price}元，{cta_sms}",
    ], ("local", "food", "mall", "health"), 1.15)
    add(C, 1, "sms_v5_festival", [
        "【{brand}】{time}大促开启，{offer}，再享{full_off}，{cta_sms} {signoff}",
        "【{brand}】年终盛典来了！全场{disc}折起，满{full}减{off}，{cta_sms}",
        "【{brand}】换季大促：{prod}低至{disc}折，再送{cut}元券，{cta_sms}",
        "【{brand}】狂欢节倒计时{n}天，{offer}，{cta_sms}",
        "【{brand}】今日限定：{prod}直降{cut}元，前{n}名加赠{gift}，{cta_sms}",
        "【{brand}】周末特卖开始，{full_off}，{time}结束，{cta_sms} {signoff}",
        "【{brand}】开门红：{offer}，下单再抽{gift}，{cta_sms}",
    ], V_SHOP, 1.2)
    add(C, 1, "sms_v5_colloquial", [
        "姐妹！{brand}今天{offer}，我囤了{n}件，你也快去看看，{cta_sms}",
        "【{brand}】家人们冲！{prod}只要{price}元，手慢真的没了，{cta_sms}",
        "【{brand}】这波真的划算，{full_off}，我都心动了，{cta_sms}",
        "【{brand}】宝子们，{prod}限时{disc}折，错过等一年，{cta_sms}",
        "【{brand}】别划走！{cut}元券直接领，{time}前下单立减，{cta_sms}",
        "【{brand}】给我冲！{prod}买一送一，今天最后一天，{cta_sms}",
        "【{brand}】真心推荐：{prod}新客价{price}元，不好用包退，{cta_sms} {signoff}",
    ], V_SHOP, 1.15)
    add(C, 1, "sms_v5_food", [
        "【{brand}】今天{prod}买一送一，{time}前下单再减{cut}元，{cta_sms}",
        "【{brand}】新品尝鲜价{price}元，第二杯半价，{cta_sms} {signoff}",
        "【{brand}】下午茶套餐限时{disc}折，{cta_sms}",
        "【{brand}】{prod}今日特惠：满{full}减{off}，免配送费，{cta_sms}",
        "【{brand}】夜宵时间到！{prod}套餐仅{price}元，{cta_sms}",
        "【{brand}】你常点的{prod}降价了，今天下单再送{gift}，{cta_sms}",
    ], V_FOOD, 1.15)
    add(C, 1, "sms_v5_travel", [
        "【{brand}】{city}酒店{disc}折起，{day}前预订再减{cut}元，{cta_sms}",
        "【{brand}】{city}机票低至{price}元，限时抢购，{cta_sms} {signoff}",
        "【{brand}】周末逃离计划：{city}{hotel}两晚套餐仅{price}元，{cta_sms}",
        "【{brand}】旅游季大促，{city}线路立减{cut}元，{cta_sms}",
        "【{brand}】{city}自由行套餐{disc}折，含酒店+门票，{cta_sms}",
        "【{brand}】你的{city}专享优惠已解锁，订酒店立减{cut}元，{cta_sms}",
    ], V_TRAVEL, 1.15)
    add(C, 1, "sms_v5_finance", [
        "【{brand}】你的专属借款额度{num_k}元已开放，日息低至{disc}折，{cta_sms}",
        "【{brand}】{tier}专享：借钱最高{num_k}元，{time}前申请免手续费，{cta_sms}",
        "【{brand}】新客首借免息{n}天，额度最高{num_k}元，{cta_sms} {signoff}",
        "【{brand}】信用卡分期限时{disc}折，{cta_sms}",
        "【{brand}】理财新客专享：年化{pct}%，{num_small}元起投，{cta_sms}",
        "【{brand}】你的授信额度已提升至{num_k}元，点击查看利率，{cta_sms}",
    ], V_FIN, 1.15)
    add(C, 1, "sms_v5_course", [
        "【{brand}】{n}天训练营今天开营，前{n2}名报名仅{price}元，{cta_sms}",
        "【{brand}】{prod}课程限时{price}元，学完可领证书，{cta_sms} {signoff}",
        "【{brand}】免费试听{n}节{prod}课，名额有限，{cta_sms}",
        "【{brand}】零基础也能学！{prod}系统课限时{disc}折，{cta_sms}",
        "【{brand}】今晚直播公开课，报名即送{gift}，{cta_sms}",
        "【{brand}】考证冲刺班最后{n}个名额，不过退费，{cta_sms}",
    ], ("edu", "content"), 1.15)
    add(C, 1, "sms_v5_points", [
        "【{brand}】你的{points}积分即将到期，可抵{cut}元现金，{cta_sms}",
        "【{brand}】积分商城上新，{points}积分可兑换{gift}，{cta_sms}",
        "【{brand}】会员积分翻倍进行中，消费满{full}元再送{points}积分，{cta_sms}",
        "【{brand}】你有一份{cut}元积分兑换券待使用，{time}前有效，{cta_sms} {signoff}",
        "【{brand}】积分当钱花！{points}积分立减{cut}元，{cta_sms}",
    ], V_SHOP, 1.1)
    add(C, 1, "sms_v5_short", [
        "【{brand}】{offer}，{cta_sms}",
        "【{brand}】{cut}元券已到账，{cta_sms} {signoff}",
        "【{brand}】限时{disc}折，仅限今天，{cta_sms}",
        "【{brand}】{prod}直降{cut}元，手慢无！{cta_sms}",
        "【{brand}】{time}开抢，{full_off}，{cta_sms}",
        "【{brand}】{hook}，戳 {url} {cta_sms}",
    ], V_SHOP, 1.05)

    C = "ad_push"
    add(C, 1, "push_v5_soft_fomo", [
        "{title}你关注的那款{prod}刚刚补货，库存有限，{cta}",
        "{title}只剩{n}件！{prod}今天{disc}折，卖完就恢复原价，{cta}",
        "{title}手慢无：{prod}新客价{price}元，仅限{time}，{cta}",
        "{title}再不下单就来不及了，{full_off}，{time}结束，{cta}",
        "{title}你心动的那款{prod}今天{disc}折，只剩{n}件，{cta}",
        "{title}最后{n}小时！{prod}直降{cut}元，{cta}",
        "{title}{hook}，{prod}到手价仅{price}元，{cta}",
    ], V_SHOP, 1.15)
    add(C, 1, "push_v5_winback", [
        "{title}好久没见你来了，{cut}元回归礼已放进你的账户，{cta}",
        "{title}我们想你了，回来就送{cut}元无门槛券，{cta}",
        "{title}你的老客专属价已生效，{offer}，{cta}",
        "{title}好久不见，你的{prod}专属折扣还有{time}到期，{cta}",
        "{title}回归有礼：全场{disc}折，再送{cut}元券，{cta}",
        "{title}你不在的这段时间，我们上了{n}款新品，回来看看吧，{cta}",
        "{title}老客专享：{cut}元回归券已到账，{time}前使用，{cta}",
    ], V_SHOP, 1.15)
    add(C, 1, "push_v5_subscription", [
        "{title}首月仅{price}元，畅享{prod}全部内容，随时可取消，{cta}",
        "{title}你的{prod}会员还剩{n}天，现在续费享{disc}折，{cta}",
        "{title}限时{price}元开通{prod}年卡，再送{n}个月，{cta}",
        "{title}免费试用{n}天{prod}会员，到期不自动续费，{cta}",
        "{title}{prod}连续包月首月{price}元，解锁全部高级功能，{cta}",
        "{title}升级{prod}会员，本月立省{cut}元，{cta}",
        "{title}年度会员限时{disc}折，再送{gift}，{cta}",
    ], V_ALL, 1.15)
    add(C, 1, "push_v5_ai_tool", [
        "{title}AI帮你写好{n}份周报，{brand}{prod}会员限时{disc}折，{cta}",
        "{title}{prod}接入全新AI模型，现在升级会员免费试用{n}天，{cta}",
        "{title}一键总结会议纪要，{prod}Pro限时{price}元/月，{cta}",
        "{title}AI修图、AI翻译、AI写作，{prod}会员全部解锁，{cta}",
        "{title}{brand}全新AI助手已上线，快来体验，{cta}",
        "{title}你的AI工具免费体验资格已到账，{cta}",
        "{title}{prod}智能版发布：效率提升{n}倍，首月仅{price}元，{cta}",
    ], ("tech", "content", "edu"), 1.15)
    add(C, 1, "push_v5_course", [
        "{title}{n}节实战课限时{price}元，学完可领证书，{cta}",
        "{title}{prod}训练营限时{disc}折，仅剩{n}个名额，{cta}",
        "{title}零基础学{prod}，{n}天速成班今天开课，{cta}",
        "{title}报名{prod}公开课，免费领{gift}，{cta}",
        "{title}考证冲刺班最后{n}个名额，不过退费，{cta}",
        "{title}{prod}课程今日特价{price}元，{time}恢复原价，{cta}",
        "{title}你的免费试听资格已到账：{prod}精品课{n}节，{cta}",
    ], ("edu", "content"), 1.15)
    add(C, 1, "push_v5_local", [
        "{title}你附近{n}家{shop_type}店正在做活动，到店出示此消息立减{cut}元，{cta}",
        "{title}{place}新开了一家{shop_type}店，开业前{n}天{disc}折，{cta}",
        "{title}同城特惠：{prod}上门服务仅{price}元起，{cta}",
        "{title}你家楼下的{shop_type}店今日{prod}特价{price}元，{cta}",
        "{title}周末市集{n}个摊位限时打卡，领{cut}元无门槛券，{cta}",
        "{title}附近{shop_type}店限时满{full}减{off}，{time}结束，{cta}",
        "{title}新店开业福利：到店消费就送{gift}，{cta}",
    ], ("local", "food", "mall", "health"), 1.15)
    add(C, 1, "push_v5_travel", [
        "{title}{city}周末酒店{disc}折起，{day}前预订再减{cut}元，{cta}",
        "{title}{city}机票低至{price}元，{time}开抢，{cta}",
        "{title}{city}{hotel}两晚套餐仅{price}元，含双早，{cta}",
        "{title}错峰出游：{city}线路立减{cut}元，{cta}",
        "{title}你的{city}专享优惠已解锁，订酒店立减{cut}元，{cta}",
        "{title}{city}亲子游套餐{disc}折，再送{gift}，{cta}",
    ], V_TRAVEL, 1.15)
    add(C, 1, "push_v5_food", [
        "{title}今晚{prod}买一送一，{time}前下单免配送费，{cta}",
        "{title}{prod}新品上市，尝鲜价{price}元，{cta}",
        "{title}下午茶套餐限时{disc}折，{cta}",
        "{title}{prod}今日特惠：满{full}减{off}，再送{gift}，{cta}",
        "{title}夜宵专场：{prod}套餐仅{price}元，{cta}",
        "{title}你常点的{prod}降价了，现在下单立减{cut}元，{cta}",
    ], V_FOOD, 1.15)
    add(C, 1, "push_v5_finance", [
        "{title}{tier}专享借款额度{num_k}元，{cta}",
        "{title}新客首借免息{n}天，最高{num_k}元，{cta}",
        "{title}信用卡分期限时{disc}折，{cta}",
        "{title}理财新客专享年化{pct}%，{num_small}元起投，{cta}",
        "{title}你的授信额度已提升至{num_k}元，点击查看利率，{cta}",
        "{title}借钱不用等：{time}前申请，最快{n}分钟到账，{cta}",
    ], V_FIN, 1.15)
    add(C, 1, "push_v5_english_soft", [
        "{title_en}Your {prod_en} is back in stock — grab it before it sells out.",
        "{title_en}Just for you: {pct_en}% off {prod_en} this week only.",
        "{title_en}Your {prod_en} trial ends in {n} days. Keep it for ${price_en}/month.",
        "{title_en}{n} people you follow just bought this {prod_en}. See why.",
        "{title_en}New season, new {prod_en}. Members get first access — join free.",
        "{title_en}Your points are about to expire — redeem them for {prod_en} today.",
        "{title_en}Weekend flash sale: {cut_en}% off almost everything. Ends tonight.",
    ], ("mall", "food", "travel", "content", "tech", "home"), 1.1)

    C = "hard_positive"
    add(C, 1, "hp_v5_fomo", [
        "{title}你心动的那款{prod}今天{disc}折，只剩{n}件，{cta}",
        "{title}最后{n}小时，{prod}直降{cut}元，错过等一年，{cta}",
        "{title}手慢无：{prod}新客价{price}元，仅限{time}，{cta}",
        "{title}仅剩{n}个名额，{prod}体验课限时{price}元，{cta}",
        "{title}{time}恢复原价，{prod}现在下单立省{cut}元，{cta}",
    ], V_MALL, 1.3)
    add(C, 1, "hp_v5_social", [
        "{title}{n}个朋友都在用{prod}，你也来试试？",
        "{title}你关注的人都在晒{prod}，点进来看看他们的体验。",
        "{title}{n}位好友最近收藏了{prod}，其中{n2}位已经下单。",
        "{title}你关注的博主刚刚推荐了{prod}，来看看他的使用心得。",
        "{title}你所在的{group}小组里，有{n}条关于{prod}的新讨论。",
    ], ("social", "content", "mall", "food", "travel"), 1.3)
    add(C, 1, "hp_v5_habit", [
        "{title}连续签到{n}天即可领取{gift}，今天别忘了打卡。",
        "{title}你本周已完成{n}次训练，再完成一次即可领取礼包，{cta}",
        "{title}你的每日任务还有{n}项未完成，完成后可兑换{points}积分。",
        "{title}本周阅读排行榜更新了，你排第{n}名，继续加油。",
        "{title}你已经坚持记录{n}天，今天继续写下你的第一笔。",
    ], ("content", "health", "edu"), 1.25)
