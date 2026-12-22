r"""Hand-written curated evaluation set for ADeona.

The cases in this file are authored independently of the synthetic template
generator in ``generate_dataset.py``.  They deliberately include wording that
the templates never produce (different structure, mixed languages, noisy real
life phrasing, hard negatives that contain promotion vocabulary, and hard
positives that are pure marketing without the usual keywords).

Running this script writes ``ml/curated_test_cases.json``; ``generate_dataset.py``
then uses it as the held-out test source and removes any normalized collision
from the generated train/val/test splits.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

# (category, text) -- labels are derived from category to avoid mistakes.
CASES: list[tuple[str, str]] = [
    # ------------------------------------------------------------------ OTP --
    ("normal_otp", "【支付宝】验证码 739204，您正在登录支付宝，验证码 5 分钟内有效，请勿泄露给他人。"),
    ("normal_otp", "【微信】验证码：6158。您正在绑定新手机，请于 10 分钟内完成验证。"),
    ("normal_otp", "【招商银行】您正在进行大额转账，验证码 905317，金额 28,000.00 元，请核对后输入。"),
    ("normal_otp", "京东 验证码 482913，用于修改账户支付密码，请勿转发给任何人。"),
    ("normal_otp", "【美团】您的动态验证码为 8341，用于登录美团账号，3 分钟内有效。"),
    ("normal_otp", "【中国移动】尊敬的客户，您本次办理业务的服务密码验证码为 117604，请妥善保管。"),
    ("normal_otp", "【钉钉】登录验证码 529041，如非本人操作请立即修改密码并联系管理员。"),
    ("normal_otp", "飞书 你的验证码是 317928，用于加入企业「星河科技」，15 分钟内有效。"),
    ("normal_otp", "【Apple】Your Apple ID code is 827461. Don't share it with anyone."),
    ("normal_otp", "Microsoft account: Security code 6029. Use it to verify your sign-in request."),
    ("normal_otp", "【B站】验证码 449102，用于找回账号，请勿告诉他人。"),
    ("normal_otp", "【12306】您的手机核验验证码为 7052，请在 30 分钟内完成核验。"),
    ("normal_otp", "【顺丰速运】您正在修改寄件人手机号，验证码 638489，请勿泄露。"),
    ("normal_otp", "Google verification code: G-482917. This code expires in 10 minutes."),
    # ----------------------------------------------------------------- BANK --
    ("normal_bank", "【工商银行】您尾号 3872 的储蓄卡 12 月 21 日 14:32 支出人民币 86.50 元，余额 4,213.70 元，对方户名：星河便利店。"),
    ("normal_bank", "【建设银行】您的账户于 12/21 09:18 收到转账 3,500.00 元，付款人：张伟，当前余额 12,806.45 元。"),
    ("normal_bank", "【交通银行】您尾号 0921 的信用卡本期账单已生成：应还 2,468.30 元，最低还款 246.83 元，到期还款日 1 月 8 日。"),
    ("normal_bank", "招商银行：您尾号 6610 的信用卡于 12 月 20 日 20:41 在海底捞消费 326.00 元，可用额度 18,200.00 元。"),
    ("normal_bank", "【农业银行】您尾号 4521 的借记卡 12 月工资入账 12,850.00 元，余额 23,109.62 元。"),
    ("normal_bank", "【中国银行】您尾号 7703 的账户 12 月 21 日收到跨境汇款 USD 520.00，请登录手机银行查看明细。"),
    ("normal_bank", "【邮储银行】您尾号 1185 的储蓄卡于 12 月 21 日 08:05 在自助设备取款 1,000.00 元，手续费 0.00 元，余额 6,540.30 元。"),
    ("normal_bank", "【中信银行】您尾号 3390 的信用卡还款 1,560.00 元已到账，本期剩余应还 0.00 元。"),
    ("normal_bank", "【浦发银行】您尾号 6048 的账户自动扣缴电费 187.20 元，余额 3,921.56 元。"),
    ("normal_bank", "【平安银行】您尾号 2217 的借记卡开户成功，请携带身份证前往网点激活。"),
    ("normal_bank", "【广发银行】您尾号 8900 的信用卡已通过自动还款设置，扣款账户为储蓄卡尾号 1234。"),
    ("normal_bank", "Bank of America: A debit of $54.20 on your card ending 7781 at Whole Foods. Available balance: $2,310.44."),
    ("normal_bank", "Chase: Your payment of $1,200.00 to your card ending 3345 was received. Thank you."),
    ("normal_bank", "【工商银行】您尾号 5512 的医保账户于 12 月 20 日入账 1,280.00 元，余额 5,640.00 元。"),
    # -------------------------------------------------------------- COURIER --
    ("normal_courier", "【顺丰速运】您的快件已由本人签收，签收时间 12 月 21 日 15:02，运单号 SF1432897635120。"),
    ("normal_courier", "菜鸟驿站 您的申通包裹已到「万科城 3 号柜」，取件码 8-2-6041，请今晚 21 点前取件。"),
    ("normal_courier", "【中通快递】快递员李师傅正在为您派送，预计 16:30 前送达，联系电话 13800138000。"),
    ("normal_courier", "【京东物流】您的订单已出库，由北京亚洲一号仓发出，预计 12 月 23 日送达。"),
    ("normal_courier", "【圆通速递】您的包裹已到达上海转运中心，正在发往杭州，请耐心等待。"),
    ("normal_courier", "【韵达快递】您的快递已存放至小区东门快递柜，取件码 5-1-2025，超时 24 小时后将收取保管费。"),
    ("normal_courier", "【极兔速递】您的退货包裹已揽收，运单号 JT5239876012345，商家收到后将为您退款。"),
    ("normal_courier", "【德邦快递】您预约的上门取件时间已改为 12 月 22 日 10:00-12:00，快递员会提前联系您。"),
    ("normal_courier", "【中国邮政】您的录取通知书已投递至本人，签收人：考生本人，祝您前程似锦。"),
    ("normal_courier", "FedEx: Your package 784512369012 was delivered on Dec 21 at 11:42 AM. Signature required."),
    ("normal_courier", "UPS: Your parcel is scheduled to arrive tomorrow between 9:00 AM and 1:00 PM."),
    ("normal_courier", "【丰巢】您的包裹已入柜，取件码 3-6-8821，请在 18 小时内取件，谢谢配合。"),
    # ------------------------------------------------------------- SCHEDULE --
    ("normal_schedule", "日历 12 月 22 日 周二 上午 9:30 项目周会，会议室 B203，提前 10 分钟到场。"),
    ("normal_schedule", "提醒 明天下午 4 点 去牙科诊所复诊，记得带医保卡。"),
    ("normal_schedule", "日程提醒：12 月 24 日 18:30 和大学室友聚餐，地点：老地方火锅店。"),
    ("normal_schedule", "日历 每周三晚上 7 点 瑜伽课，教练临时换成 Lily，课程时间不变。"),
    ("normal_schedule", "提醒 今天 20:00 前提交孩子的手抄报作业拍照。"),
    ("normal_schedule", "日历 12 月 25 日 上午 10 点 体检，需空腹 8 小时，请携带身份证。"),
    ("normal_schedule", "提醒 明天早上 7 点半 叫孩子起床，校车 8 点到小区门口。"),
    ("normal_schedule", "日程 12 月 26 日 15:00 客户拜访，地点：张江科技园 2 号楼。"),
    ("normal_schedule", "日历 1 月 3 日 妈妈复查，挂号科室：心内科，陪同人员：王芳。"),
    ("normal_schedule", "提醒 下周一 上午 11 点 交季度报表，别忘了找财务盖章。"),
    ("normal_schedule", "Calendar: Dentist appointment on Dec 23 at 2:30 PM, bring your insurance card."),
    ("normal_schedule", "Reminder: Parent-teacher conference tomorrow at 5 PM in Room 204."),
    ("normal_schedule", "Calendar: Flight CA1856 to Shanghai departs Friday at 8:15 AM, check in online."),
    ("normal_schedule", "日程提醒：12 月 31 日 23:00 前完成年度个税专项附加扣除确认。"),
    # ----------------------------------------------------------------- WORK --
    ("normal_work", "钉钉 陈敏：明天的需求评审改到 14:30，会议室换到 5 楼大会议室，请同步给测试同学。"),
    ("normal_work", "飞书 赵磊：接口文档我更新到 v2.3 了，增减了几个字段，你抽空 review 一下。"),
    ("normal_work", "企业微信 周婷：客户合同已经盖章寄出，快递单号 SF1029384756，预计周三到。"),
    ("normal_work", "钉钉 张总：Q4 预算表发你邮箱了，重点看下市场费用那一栏。"),
    ("normal_work", "飞书 刘洋：刚跑完回归，两个用例失败，日志我贴到群里了，麻烦看下。"),
    ("normal_work", "企业微信 王芳：下午 3 点和供应商开会，聊下季度的采购价格，你一起参加。"),
    ("normal_work", "钉钉 孙浩：周报模板更新了，以后按新模板写，周五 18 点前提交。"),
    ("normal_work", "飞书 李娜：明天我去上海出差，周四回来，期间有事打我电话。"),
    ("normal_work", "邮件提醒 王经理：关于 2026 年第一季度排期的会议邀请已接受，时间 1 月 6 日 10:00。"),
    ("normal_work", "钉钉 吴磊：生产环境发版窗口定在今晚 22:00，请确认变更单是否审批通过。"),
    ("normal_work", "飞书 产品组：新版本需求池已整理完毕，请各位在本周内完成优先级评估。"),
    ("normal_work", "企业微信 人事部：请各位同事于 12 月 25 日前完成年度信息登记。"),
    ("normal_work", "Slack Sarah: Can you review the Q1 roadmap draft before Thursday's meeting?"),
    ("normal_work", "Teams Michael: The client moved the kickoff call to 10:30 AM tomorrow."),
    ("normal_work", "Slack Priya: I pushed the fix to the release branch. Please run the regression suite."),
    ("normal_work", "飞书 财务部：12 月报销单据请在 26 日前提交，逾期将顺延到下月处理。"),
    # ----------------------------------------------------------------- CHAT --
    ("normal_chat", "妈妈 今晚想吃什么？我下班路过菜市场买点菜。"),
    ("normal_chat", "老婆 今天降温了，你出门多穿件外套，别感冒了。"),
    ("normal_chat", "老张 周末去钓鱼不？我看天气预报说周六晴天。"),
    ("normal_chat", "阿杰 你上次推荐的那家拉面馆真不错，改天再去。"),
    ("normal_chat", "小姨 你表弟下个月结婚，到时候一定要来喝喜酒啊。"),
    ("normal_chat", "大学室友 我下周去你那边出差，有空出来吃个饭吗？"),
    ("normal_chat", "邻居王阿姨 你们家快递放我家门口了，回来记得拿一下。"),
    ("normal_chat", "李姐 我儿子昨天发烧，今天请假在家照顾他，工作上的事麻烦帮我盯一下。"),
    ("normal_chat", "爸爸 老家的桃子熟了，我给你寄了一箱，记得查收。"),
    ("normal_chat", "闺蜜 我跟你说，今天路上遇到一只超可爱的小猫，拍了照片给你看。"),
    ("normal_chat", "陈晨 明天早上一起跑步吗？六点半小区门口见。"),
    ("normal_chat", "房东 下个月房租还是老时间转我就行，水电费单子我发你微信了。"),
    ("normal_chat", "舅舅 你妈说你最近工作挺忙的，注意身体，别老熬夜。"),
    ("normal_chat", "同事小赵 你昨天借我的充电宝放你桌上啦，记得还我哈。"),
    ("normal_chat", "林林 我抢到两张周末音乐节的票，你要不要一起去？"),
    ("normal_chat", "妈妈 冰箱里给你留了汤，回来热一下就能喝。"),
    ("normal_chat", "Mark: Hey, are you free for a quick call after lunch?"),
    ("normal_chat", "小雨: 刚才的地铁上信号好差，消息现在才看到，不好意思～"),
    ("normal_chat", "王老师 孩子最近上课很认真，这次数学小测进步挺大的。"),
    ("normal_chat", "室友群 今晚谁先回宿舍？帮我收一下衣服，要下雨了。"),
    ("normal_chat", "表姐 下周末来我家吃饭吧，我妈从老家来了，做了很多好吃的。"),
    ("normal_chat", "同事小刘 中午一起去楼下新开的面馆吗？我请你。"),
    # ----------------------------------------------------------- MARKETING --
    ("normal_sms", "【中国移动】尊敬的客户，您本月已使用流量 12.6GB，剩余 7.4GB，套餐外资费 5 元/GB。回复 CXLL 查询详情。"),
    ("normal_sms", "【中国联通】您 12 月账单金额为 89.00 元，已通过银行卡自动扣缴，当前余额 31.20 元。"),
    ("normal_sms", "【中国电信】您已成功订购 30 元 10GB 流量月包，12 月 1 日生效，退订可回复 TD。"),
    ("normal_sms", "【中国移动】您本月积分 2,480 分，将于 2027 年 12 月 31 日清零。回复 JFDH 查询可兑换礼品。"),
    ("normal_sms", "【中国联通】您的宽带将于 2027 年 1 月 15 日到期，请携带身份证到营业厅或登录 APP 续约。"),
    ("normal_sms", "【中国电信】您尾号 8821 的宽带账号于 12 月 21 日 10:12 发生故障，工程师将在 4 小时内上门处理。"),
    ("normal_sms", "【支付宝】您已成功缴纳 12 月电费 186.40 元，缴费户号 3201****7789。"),
    ("normal_sms", "【微信支付】您已向「星河书店」支付 68.00 元，交易单号 4200002291202612210012345678。"),
    ("normal_sms", "【豆瓣】你关注的小组「都市夜跑」有新回复，点击查看。"),
    ("normal_sms", "【知乎】你关注的「机器学习」话题下新增了 3 条回答。"),
    ("normal_sms", "【国家政务服务平台】您预约的出入境证件办理已成功，请于 12 月 24 日 9:00-11:00 前往出入境办证大厅。"),
    ("normal_sms", "【交管 12123】您的小型汽车浙 A·12345 的检验有效期至 2027 年 2 月 28 日，请及时办理检验业务。"),
    ("normal_sms", "【网易邮箱】您的账号于 12 月 21 日在广州登录，如非本人操作请立即修改密码。"),
    ("normal_sms", "【淘宝】您的订单 238475610293 已签收，感谢您的惠顾。如商品有问题，可在 APP 内申请售后。"),
    # --------------------------------------------------------- HARD NEGATIVE --
    ("hard_negative", "老婆 双 11 你买的那箱抽纸多少钱？我算下这个月超支没有。"),
    ("hard_negative", "老张 我们部门要办双 12 活动，你上周说的那个满减规则发我一下。"),
    ("hard_negative", "【招商银行】您尾号 6621 的信用卡本期账单 3,280.00 元，参加「月月享好礼」获得的 50 元返现已入账。"),
    ("hard_negative", "【中国移动】您已成功参加「流量翻倍」活动，本月赠送的 10GB 流量已到账，活动结束后自动恢复原套餐。"),
    ("hard_negative", "妈妈 楼下超市这周末奶粉满 500 减 80，你回来的时候要不要顺便带两罐？"),
    ("hard_negative", "同事小王 促销海报的文案我改了第三版，你帮我看下还有没有错别字。"),
    ("hard_negative", "闺蜜 你上次说的那家美甲店现在充 500 送 200，划算吗？我想去做个指甲。"),
    ("hard_negative", "爸爸 家里的空调坏了，我看网上这几天有以旧换新补贴，周末陪我去看看？"),
    ("hard_negative", "客户刘总 合同里的折扣条款我们法务看过了，问题不大，明天可以签字。"),
    ("hard_negative", "姐姐 你帮我看看这个拼团链接是不是真的，我想给小侄子买个书包。"),
    ("hard_negative", "李老师 学校附近的书店在搞开学促销，满 100 送文具，家长可以自愿参加。"),
    ("hard_negative", "【建设银行】您尾号 4471 的账户于 12 月 21 日消费 238.00 元，参与商户「满 200 减 20」活动，实际扣款 218.00 元。"),
    ("hard_negative", "【顺丰速运】您的快件已到网点，取件码 5-2-3381，请今日 20:00 前领取，逾期将产生保管费。"),
    ("hard_negative", "【菜鸟驿站】您的包裹已入库，请凭取件码 2-4-9007 取件。如需送货上门，可点击本通知内的「需要送货」按钮。"),
    ("hard_negative", "钉钉 张敏：明天上午 10 点开会，讨论下个月的年货节方案，带上预算表。"),
    ("hard_negative", "飞书 王磊：优惠券模块的测试用例我写完了，你什么时候方便评审？"),
    ("hard_negative", "企业微信 市场部：双 11 复盘报告已上传到共享文档，请大家周五前补充意见。"),
    ("hard_negative", "团队群 李娜：客户临时把直播时间改到 20:30，主播和场控注意一下。"),
    ("hard_negative", "豆瓣小组 管理员：本组的团购信息请统一发到置顶帖，勿单独开贴刷屏。"),
    ("hard_negative", "【招商银行】您尾号 3320 的信用卡积分 1,280 分将于 12 月 31 日过期，可兑换咖啡券或视频会员。"),
    ("hard_negative", "【中国联通】您本月话费 66 元，参加「预存有礼」活动赠送的 20 元话费已到账。"),
    ("hard_negative", "妈妈 你表哥下个月结婚，你记得把红包准备好，别忘了。"),
    ("hard_negative", "老婆 超市满 199 减 100 的券你领了没有？今晚是最后一天。"),
    ("hard_negative", "老同事 公司年会的抽奖奖品是我负责采购的，你觉得买键盘还是耳机好？"),
    ("hard_negative", "房东 物业通知说双 12 有预交物业费送米面油的活动，你要不要参加？"),
    ("hard_negative", "老张：The client wants to add a promo banner to the checkout page. Can you send me the copy?"),
    ("hard_negative", "Sarah: Don't forget the coupon code for the team lunch is in the shared drive."),
    ("hard_negative", "Mom: I bought the kids some clothes on sale at the mall today."),
    ("hard_negative", "小刘 快递员说明天上午送来我们团购的那箱橙子，你在家吗？"),
    ("hard_negative", "【支付宝】您参与的「天天领红包」活动获得的 3.28 元红包已存入余额，可随时提现。"),
    ("hard_negative", "健身房教练 你上次问的年卡现在有活动，老会员推荐可以减 300，不过你确定要办的话我再帮你问。"),
    ("hard_negative", "【工商银行】您尾号 8812 的信用卡于 12 月 20 日消费 1,099.00 元，分期手续费优惠后的首期费用为 0.00 元。"),
    ("hard_negative", "王经理 这个季度的广告投放预算砍了 15%，你把投放计划重新排一下。"),
    ("hard_negative", "同事陈晨 中午拼单奶茶吗？满 30 减 8，还差两个人。"),
    # --------------------------------------------------------- HARD POSITIVE --
    ("hard_positive", "京东 你购物车里的那件羽绒服一直在等你，今晚下单明天就能到。"),
    ("hard_positive", "淘宝 你收藏的店铺上了 8 件新品，都是你偏爱的风格。"),
    ("hard_positive", "拼多多 你常买的那家水果店又香又甜，今天刚刚到货。"),
    ("hard_positive", "美团 为你留了一张今晚的桌位，靠窗，等你来。"),
    ("hard_positive", "小红书 你关注的三位博主都去打卡了这家店，来看看她们的分享。"),
    ("hard_positive", "得物 那双你看了三次的球鞋，终于有你的码了。"),
    ("hard_positive", "瑞幸咖啡 今天下午三点前，生椰拿铁第二杯和好朋友一起喝。"),
    ("hard_positive", "星巴克 你的生日月，这一杯我们想请你喝。"),
    ("hard_positive", "盒马 你上次找的那款有机牛奶补货了，就在货架第二层。"),
    ("hard_positive", "叮咚买菜 今晚的菜单我们替你想好了，三菜一汤，半小时送到家。"),
    ("hard_positive", "携程旅行 你搜过的三亚酒店，有一间海景房刚刚空出来。"),
    ("hard_positive", "飞猪 你收藏的民宿周末有空房了，要不要去看看？"),
    ("hard_positive", "同程旅行 你看了好几次的那趟航班，今天有了更合适的时间。"),
    ("hard_positive", "智联招聘 有 5 位面试官看了你的简历，其中 3 位想和你聊聊。"),
    ("hard_positive", "贝壳找房 你关注的阳光花园小区新上了一套房，南北通透。"),
    ("hard_positive", "网易严选 你常用的那款床品，我们做了更软的一个版本。"),
    ("hard_positive", "唯品会 你上次没抢到的那条裙子，这次给你留了一件。"),
    ("hard_positive", "抖音 你关注的主播开播了，她手里拿的正是你找了好久的那个色号。"),
    ("hard_positive", "抖音商城 今晚八点，这个秋冬最好穿的靴子只在这儿首发。"),
    ("hard_positive", "得物 全新联名款今晚揭晓，你的专属资格已解锁。"),
    ("hard_positive", "快手 你老家那家老字号刚刚开了线上店，第一波是手工挂面。"),
    ("hard_positive", "拼多多 果园里刚摘下的苹果，从枝头到你家只要两天。"),
    ("hard_positive", "美团买药 你常买的维 C 换新包装了，老顾客今天下单更划算。"),
    ("hard_positive", "饿了么 你收藏的这家小馆今晚加了新菜，老板娘说给你留一份。"),
    ("hard_positive", "淘宝 你浏览过的露营装备，这个周末陪你去看星星。"),
    ("hard_positive", "京东 你的旧手机，我们帮你估了个不错的价。"),
    ("hard_positive", "小红书 你上次种草的那支口红光回来了。"),
    ("hard_positive", "网易云音乐 你循环了 38 次的那首歌，今天出了现场版。"),
    ("hard_positive", "携程旅行 春天还没到，但去昆明的那班早鸟已经可以订了。"),
    ("hard_positive", "美团 你收藏了 3 家店，这周它们都上了只有老顾客才看得到的菜单。"),
    ("hard_positive", "淘宝 你喜欢的那家原创设计店，今天只上新 12 件。"),
    ("hard_positive", "Amazon: You looked at this. It's still in your cart — and it's almost gone."),
    ("hard_positive", "Uber Eats: Your favorite ramen spot just added a midnight menu. Order before 11."),
    ("hard_positive", "Duolingo: You're so close to your first streak! One lesson tonight?"),
    ("hard_positive", "Airbnb: Your saved stay in Kyoto dropped to $89 a night."),
    # --------------------------------------------------------------- AD SMS --
    ("ad_sms", "【鲸选商城】双旦狂欢来袭！全场低至 3 折起，满 300 减 50，点击 https://u.example.com/abc123 立即抢购，回 TD 退订。"),
    ("ad_sms", "【星品会】您有一张 100 元无门槛券待领取，仅限今日，戳 http://t.example.cn/x8k2 领取，过期作废。"),
    ("ad_sms", "【惠选】为您精选秋冬保暖专场，羽绒服、羊绒大衣低至 2 折，包邮到家，点击链接马上抢。"),
    ("ad_sms", "【美家生活】国庆家装节，全屋定制立减 5000 元，再送全屋灯具，回复 1 预约免费量房。"),
    ("ad_sms", "【亮点教育】考研冲刺班限时 199 元，名师押题密卷免费送，名额仅剩 30 个，点击报名。"),
    ("ad_sms", "【速聘招聘】高薪急招分拣员，日结 260 元，包吃住，年龄不限，回复 1 立即报名。"),
    ("ad_sms", "【云途出行】周五会员日，打车 5 折起，最高减 20 元，点击领取打车券。"),
    ("ad_sms", "【安家找房】地铁口精装两居首付 28 万起，开发商直售，中介勿扰，回复 1 看房。"),
    ("ad_sms", "【乐龄健康】体检套餐低至 3 折，父母双人体检卡仅 999 元，赠送报告解读，点击抢购。"),
    ("ad_sms", "【星河数码】新品手机首发预订立减 300 元，晒单再送蓝牙耳机，点击查看详情。"),
    ("ad_sms", "【甜蜜优选】周年庆全场 6 折，买一送一，仅限前 100 名，错过再等一年！"),
    ("ad_sms", "【花间集】520 礼遇季，口红礼盒到手价 199 元，下单即赠香水小样，戳 https://s.example.net/520 立即购买。"),
    ("ad_sms", "【云集优选】新用户注册即送 200 元优惠券礼包，首单 0 元起，点击链接领取。"),
    ("ad_sms", "【中国电信】限时福利：100GB 大流量仅需 19 元/月，点击 https://m.example.com/p/12345 立即办理，退订回 TD。"),
    ("ad_sms", "【招行信用卡】掌上生活还款金已到账，最高可领 88 元，点击领取，回 TD 退订。"),
    ("ad_sms", "【鲜丰优选】水果大促，车厘子 5 斤装 138 元包邮，坏果包赔，戳链接下单。"),
    ("ad_sms", "【奇妙乐园】亲子年卡限时 2.5 折，两大一小仅 599 元，全年不限次游玩，立即抢购。"),
    ("ad_sms", "【轻学课堂】0 元体验 7 天口语课，每天 15 分钟，还能领取学习大礼包，回复 1 报名。"),
    ("ad_sms", "【萌爪宠物】猫粮买二送一，满 199 减 40，会员额外享 9 折，点击下单。"),
    ("ad_sms", "【优品仓】积分兑换专场，2000 积分抵 50 元，活动今天 24 点结束，速来抢兑。"),
    ("ad_sms", "【短视频极速版】看视频领金币，新人最高得 66 元现金红包，点击下载。"),
    ("ad_sms", "【悦购】年终清仓，全场 1.5 折起，售完即止，快来挑选你的新年战袍！"),
    ("ad_sms", "【飞鸟旅行】三亚 5 天 4 晚双飞仅 2999 元，第二人半价，再送旅拍，点击预订。"),
    ("ad_sms", "【速聘招聘】周末兼职促销员 200 元/天，当天结算，名额有限，加微信报名。"),
    ("ad_sms", "【惠选】Final Sale 低至 1 折，精选 2000+ 款任你挑，7 天无理由退换，点击进入会场。"),
    ("ad_sms", "【星河数码】以旧换新最高补贴 800 元，旧机免费估价，到店再送 100 元配件券。"),
    # -------------------------------------------------------------- AD PUSH --
    ("ad_push", "京东 你的购物车降价提醒：3 件商品合计省 126 元，今晚 24 点前下单享包邮，点击查看。"),
    ("ad_push", "淘宝 天猫双 11 预售开启，付定金立减 50 元，尾款可享跨店满减，点击进入会场。"),
    ("ad_push", "拼多多 百亿补贴：iPhone 到手直降 800 元，正品保障，假一赔十，戳我抢购。"),
    ("ad_push", "美团 外卖神券已到账，满 30 减 15，仅限今天，点击领取。"),
    ("ad_push", "饿了么 红包雨来了！最高领 20 元无门槛红包，手慢无，点击领取。"),
    ("ad_push", "抖音 你关注的主播正在直播，直播间限量福利低至 9.9 元包邮，点击进入。"),
    ("ad_push", "小红书 你收藏的秋季穿搭清单有更新，今日下单立减 30 元，点击查看。"),
    ("ad_push", "得物 限量抽签：AJ 新配色今晚 8 点开抢，先到先得，点击参与。"),
    ("ad_push", "瑞幸咖啡 生椰拿铁今日特价 9.9 元，第二杯半价，仅限 14 点前，点击下单。"),
    ("ad_push", "携程旅行 三亚酒店 5 折起，机票低至 299 元，领券再减 100 元，点击预订。"),
    ("ad_push", "去哪儿 五一机票大促，国内热门航线 199 元起，限时抢购。"),
    ("ad_push", "智联招聘 高薪岗位推荐：月薪 15000 元起，五险一金双休，点击查看。"),
    ("ad_push", "贝壳找房 你关注的房源降价 12 万，业主急售，点击预约看房。"),
    ("ad_push", "网易严选 周年庆全场 6 折起，会员再享 95 折，满 199 包邮，点击抢购。"),
    ("ad_push", "小米商城 米粉节开启，手机直降 300 元，以旧换新最高补贴 1000 元，立即抢购。"),
    ("ad_push", "网易云音乐 黑胶 VIP 年卡限时 5 折，买一年送三个月，点击开通。"),
    ("ad_push", "爱奇艺 VIP 会员首月 6 元，热门剧集抢先看，立即开通。"),
    ("ad_push", "Keep 会员年卡限时 3 折，再送体脂秤，错过今天再等一年，点击抢购。"),
    ("ad_push", "番茄小说 你的专属书单已生成，免费读 7 天，海量热门小说任你看，点击领取。"),
    ("ad_push", "红果短剧 热播短剧免费看，前 10 集 0 元，点击继续观看。"),
    ("ad_push", "百度网盘 超级会员限时 4 折，扩容至 5T，点击开通。"),
    ("ad_push", "WPS 超级会员买一年送半年，AI 功能免费用，限时福利，点击抢购。"),
    ("ad_push", "屈臣氏 会员日全场 3 折起，满 199 减 100，新人再减 20，点击领取。"),
    ("ad_push", "平安好车主 车险续保立减 300 元，加油券免费送，点击报价。"),
    ("ad_push", "招商银行信用卡 你的专属分期额度已提升至 50000 元，手续费低至 2.2 折，点击查看。"),
    ("ad_push", "蜜雪冰城 冰鲜柠檬水第二杯半价，仅限今天，点击下单。"),
    ("ad_push", "盒马 帝王蟹限时直降 300 元，会员专享价，今日 18 点开抢。"),
    ("ad_push", "快手极速版 看视频赚金币，每天最高 50 元，新人注册再送 88 元红包，点击下载。"),
    # ------------------------------------------------------------ ENGLISH AD --
    ("english_ad", "StyleHub: FLASH SALE — 50% off everything! Use code SAVE50 at checkout. Shop now: https://u.example.com/sale"),
    ("english_ad", "Your cart is waiting! Finish checkout today and enjoy free shipping on orders over $35."),
    ("english_ad", "Last chance: our weekend sale ends at midnight. Up to 70% off selected styles."),
    ("english_ad", "NEW ARRIVAL The Cloud Runner 2 is here. Get 20% off if you order in the next 24 hours."),
    ("english_ad", "We've got a little gift for you: $15 off your next order. Claim it now."),
    ("english_ad", "Top brands, up to 60% off — this week only. Don't miss out!"),
    ("english_ad", "Your wishlist just got a price drop! Shop your saved items before they're gone."),
    ("english_ad", "Get 3 months of Premium for just $0.99. Cancel anytime. Upgrade now."),
    ("english_ad", "Hurry! Only 4 seats left at 40% off. Book your trip today."),
    ("english_ad", "Members save more: take an extra 25% off sale items this weekend."),
    ("english_ad", "You've earned 500 bonus points! Redeem them for rewards before Dec 31."),
    ("english_ad", "Tap to unlock your exclusive 30% discount on your first order."),
    ("english_ad", "The waitlist is open! Claim your spot and get early access."),
    ("english_ad", "New job alerts: 12 companies are hiring near you. Apply now."),
    ("english_ad", "Your free trial is ready. Start streaming today and cancel anytime."),
    ("english_ad", "BOGO alert: buy one get one free on all hoodies, today only."),
    ("english_ad", "Deal of the day: the coat you've been eyeing is now $79.99 (was $199)."),
    ("english_ad", "Join our VIP club today and get free delivery for a whole year."),
    ("english_ad", "We saved your spot! Your invite to the new season collection is waiting inside."),
    ("english_ad", "Fast food deal: 2 burgers + fries for $12.99, only in the app. Order now!"),
    # -------------------------------------------------------- ENGLISH NORMAL --
    ("english_normal", "Use code 482913 to verify your phone number. It will expire in 10 minutes."),
    ("english_normal", "Capital One: A debit of $86.50 was made at Starbucks on your card ending 4127."),
    ("english_normal", "Your Chase statement for account ending 9082 is ready to view."),
    ("english_normal", "FedEx: Your package was delivered at 2:15 PM and left at the front door."),
    ("english_normal", "Reminder: Your dentist appointment is tomorrow at 9:30 AM. Reply C to confirm."),
    ("english_normal", "Mom: Don't forget to pick up the kids from school at 5."),
    ("english_normal", "Alex: Can we move our meeting to Thursday at 3 PM? Something came up."),
    ("english_normal", "Your flight AA 1234 boards at 6:40 PM at gate B12."),
    ("english_normal", "Your order #8374612 has shipped and will arrive Thursday."),
    ("english_normal", "Your appointment with Dr. Patel is confirmed for Dec 24 at 11:00 AM."),
    ("english_normal", "Bank alert: Your balance is $2,340.18. No action is needed."),
    ("english_normal", "Your payment of $42.50 to Corner Pharmacy was successful."),
    ("english_normal", "Hi, this is the clinic calling to remind you to bring your insurance card tomorrow."),
    ("english_normal", "Slack: Sarah Chen mentioned you in #product-team — “Can you review the draft?”"),
    ("english_normal", "Your prescription is ready for pickup at Walgreens, 123 Main Street."),
    ("english_normal", "Weather alert: Heavy rain expected tonight. Avoid driving on flooded roads."),
    ("english_normal", "Your table for 4 is confirmed at 7:30 PM tonight at Olive Garden."),
    ("english_normal", "Netflix: New episode of Your Show S8E1 is now available to stream."),
    ("english_normal", "Dad: I'm coming over on Sunday to help with the fence. Can you get some paint?"),
    ("english_normal", "Your password was changed successfully. If this wasn't you, contact support immediately."),
]

NORMAL_CATEGORIES = {
    "normal_otp", "normal_bank", "normal_courier", "normal_schedule", "normal_work",
    "normal_chat", "normal_sms", "hard_negative", "english_normal",
}
AD_CATEGORIES = {"ad_sms", "ad_push", "hard_positive", "english_ad"}


def build() -> list[dict]:
    rows: list[dict] = []
    seen: set[str] = set()
    for category, text in CASES:
        text = text.strip()
        assert text, "empty curated text"
        assert text not in seen, f"duplicate curated text: {text!r}"
        seen.add(text)
        if category in NORMAL_CATEGORIES:
            label = 0
        elif category in AD_CATEGORIES:
            label = 1
        else:
            raise ValueError(f"unknown category: {category}")
        rows.append({"text": text, "label": label, "category": category})
    return rows


def main() -> None:
    rows = build()
    out = HERE / "curated_test_cases.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    from collections import Counter

    print(f"wrote {len(rows)} curated cases -> {out}")
    labels = Counter(r["label"] for r in rows)
    print("labels:", dict(labels))
    for category, count in sorted(Counter(r["category"] for r in rows).items()):
        print(f"  {category}: {count}")


if __name__ == "__main__":
    main()
