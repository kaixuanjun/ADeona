r"""Non-ad / transactional / conversational template families (label = 0), plus
English ads (label = 1). Part 2 of the synthetic corpus."""
from __future__ import annotations

V_ALL = ("mall", "food", "travel", "content", "tech", "home", "health", "edu", "local", "finance", "telecom", "jobs", "social")
V_CHAT = ("content", "social", "mall", "food", "local", "travel", "tech", "edu", "health", "finance")
V_BANK = ("finance",)
V_CARRIER = ("telecom", "local")
V_SHOPPING = ("mall", "food", "travel", "tech", "home", "health", "edu", "local", "content")


def register(add) -> None:
    # --------------------------------------------------------------- normal_otp
    C = "normal_otp"
    add(C, 0, "otp_login", [
        "{title}验证码 {code}，用于登录当前设备，{dur}分钟内有效。如非本人操作，请忽略本消息。",
        "{title}您的登录验证码是 {code}，请勿泄露给他人。",
        "{title}您正在登录，短信验证码 {code}，{dur}分钟内有效。",
        "{title}登录验证码 {code}。工作人员不会向你索取，请勿告知他人。",
        "{title}您正在新设备上登录，验证码 {code}，{dur}分钟内有效。如非本人操作，请及时修改密码。",
        "{title}本次登录验证码为 {code}，用于身份确认，请勿转发。",
        "{title}您的验证码为 {code}，用于本次登录验证，{dur}分钟内有效。",
    ], V_ALL, 1.1)
    add(C, 0, "otp_register", [
        "{title}欢迎注册！您的验证码是 {code}，{dur}分钟内输入有效。",
        "{title}您正在注册新账号，验证码 {code}，请勿告知他人。",
        "{title}注册验证码：{code}，用于创建账号。如非本人操作请忽略。",
        "{title}感谢注册，您的手机验证码为 {code}，{dur}分钟内有效。",
        "{title}请输入验证码 {code} 完成账号注册，请勿将验证码转发给他人。",
    ], V_ALL, 1.0)
    add(C, 0, "otp_reset_password", [
        "{title}您正在重置密码，验证码 {code}，{dur}分钟内有效。如非本人操作请忽略。",
        "{title}找回密码验证码 {code}。请勿将验证码透露给任何人。",
        "{title}请使用验证码 {code} 完成密码修改，{dur}分钟内有效。",
        "{title}您申请了修改登录密码，验证码为 {code}，请勿泄露。",
        "{title}安全验证：修改密码需要验证码 {code}，{dur}分钟内有效。",
    ], V_ALL, 1.0)
    add(C, 0, "otp_bind", [
        "{title}验证码 {code}，用于绑定手机号。请确认是本人操作。",
        "{title}您正在绑定新手机，验证码 {code}，{dur}分钟内有效。",
        "{title}您的验证手机号 {code}，用于账号安全验证。",
        "{title}您正在更换绑定手机号，验证码为 {code}，请勿告知他人。",
        "{title}为保障账号安全，请输入验证码 {code} 完成手机号绑定。",
    ], V_ALL, 0.95)
    add(C, 0, "otp_sms_bracket", [
        "【{app}】您的验证码为 {code}，{dur}分钟内有效，请勿转发给他人。",
        "【{app}】验证码 {code}，{dur}分钟内有效，请勿泄露。",
        "【{app}】您的动态验证码为 {code}，用于手机号验证，请勿告知他人。",
        "【{app}】验证码 {code}。您正在找回支付密码，如非本人操作请忽略。",
        "【{app}】您好，本次操作的验证码是 {code}，{dur}分钟内有效。",
    ], V_ALL, 1.0)
    add(C, 0, "otp_english", [
        "{brand_en}: Your verification code is {code}. It expires in {dur} minutes. Never share it with anyone.",
        "{brand_en}: {code} is your login code. If this wasn't you, ignore this message.",
        "{brand_en}: Use code {code} to verify your phone number. Do not share this code.",
        "{brand_en}: Your password reset code is {code}. It expires in {dur} minutes.",
        "{brand_en}: {code} is your one-time code. We'll never ask you for it.",
        "{brand_en}: Enter {code} to sign in. This code expires in {dur} minutes.",
    ], V_ALL, 1.0)

    # -------------------------------------------------------------- normal_bank
    C = "normal_bank"
    add(C, 0, "bank_spend", [
        "{title}您尾号{last4}的银行卡于{md} {hhmm}在{merchant}消费{amount}元，可用余额{bal}元。",
        "{title}【交易提醒】您的账户{last4}刚刚支出{amount}元，商户：{merchant}，时间 {date} {hhmm}。",
        "{title}账户{last4}发生一笔支出{amount}元（{merchant}），当前余额{bal}元。",
        "{title}您尾号{last4}的信用卡在{merchant}消费{amount}元，{md} {hhmm}，入账后余额以实际为准。",
        "{title}您尾号{last4}的账户转出{amount}元至{name}，余额{bal}元。如有疑问请致电客服。",
        "{title}您的储蓄卡{last4}于{date}{hhmm}完成一笔线上支付{amount}元，余额{bal}元。",
        "{title}您尾号{last4}的借记卡在{merchant}扣款{amount}元，余额{bal}元。",
    ], V_BANK, 1.1)
    add(C, 0, "bank_income", [
        "{title}您尾号{last4}的账户于{md} {hhmm}收入{amount}元，余额{bal}元。",
        "{title}【入账提醒】您尾号{last4}的账户收到转账{amount}元，当前余额{bal}元。",
        "{title}您的账户{last4}收到一笔款项{amount}元，付款方：{party}，余额{bal}元。",
        "{title}尾号{last4}的账户工资入账{amount}元，余额{bal}元。",
        "{title}您尾号{last4}的账户于{md} {hhmm}转入{amount}元，摘要：{name}转账，余额{bal}元。",
    ], V_BANK, 1.0)
    add(C, 0, "bank_statement_notice", [
        "{title}您尾号{last4}的信用卡本期账单金额{amount}元，最后还款日{bill_day}，请按时还款。",
        "{title}您的借记卡{last4}即将到期，请携带证件到任意网点更换新卡。",
        "{title}尊敬的客户，我行系统将于{date} {hhmm}至次日{hhmm}进行升级，期间部分业务暂停办理。",
        "{title}您尾号{last4}的账户已开通动账提醒服务，本短信免费。",
        "{title}您的银行预留身份证件将于{bill_day}前到期，请及时通过手机银行更新。",
        "{title}您尾号{last4}的信用卡本期应还{amount}元，已自动还款{amount}元，请核对账户余额。",
        "{title}您尾号{last4}的账户当前余额{bal}元，交易明细可通过手机银行查询。",
    ], V_BANK, 1.0)
    add(C, 0, "bank_security", [
        "{title}您的账号于{md} {hhmm}在{place}登录，如非本人操作请立即拨打客服电话。",
        "{title}您尾号{last4}的银行卡连续输入密码错误，为保障资金安全账户已临时锁定，请前往网点或手机银行解锁。",
        "{title}【安全提醒】我们没有工作人员会向您索要验证码，请勿向任何人提供短信验证码。",
        "{title}您尾号{last4}的账户签约了新的设备，若不是本人操作请及时联系客服。",
        "{title}您尾号{last4}的银行卡已成功挂失，新卡将在{dur}个工作日内寄出。",
    ], V_BANK, 1.0)
    add(C, 0, "bank_english", [
        "{bank_en}: A charge of ${usd} was made on your card ending in {last4} at {merchant_en} on {date_en}. Available balance: ${usd}.",
        "{bank_en}: Your statement for card ending {last4} is ready. Minimum payment of ${usd} is due on {date_en}.",
        "{bank_en}: We received a payment of ${usd} to your account ending in {last4}. Thank you.",
        "{bank_en}: Your card ending in {last4} was used at {merchant_en}. If this wasn't you, call us right away.",
        "{bank_en}: Your account ending in {last4} is now below ${usd}. No action is needed unless you expected a payment.",
    ], V_BANK, 0.95)
    add(C, 0, "bank_sms_bracket", [
        "【{bank}】您尾号{last4}的储蓄卡于{md} {hhmm}支出{amount}元，余额{bal}元。",
        "【{bank}】您尾号{last4}的账户于{md} {hhmm}存入{amount}元，余额{bal}元。",
        "【{bank}】您尾号{last4}的信用卡本期账单{amount}元，到期还款日{bill_day}。",
        "【{bank}】您尾号{last4}的账户于{md} {hhmm}在{merchant}消费{amount}元，余额{bal}元。",
    ], V_BANK, 1.0)

    # ------------------------------------------------------------ normal_courier
    C = "normal_courier"
    add(C, 0, "courier_arrive", [
        "{title}您的快递已到达{place}，取件码 {code_short}，请于{hhmm}前凭码领取。",
        "{title}您的包裹已存入{place}快递柜，取件码 {code_short}，{dur}小时内免费保管。",
        "{title}快递员已把您的包裹放在{place}，凭取件码 {code_short} 领取。",
        "{title}您有一个包裹已到{place}，请及时签收。",
        "{title}【取件通知】您的快递已到{place}，取件码{code_short}。",
    ], V_SHOPPING, 1.05)
    add(C, 0, "courier_transit", [
        "{title}您的快递{track}已从{city}发出，预计{day}送达，请保持电话畅通。",
        "{title}您的包裹已到达{city}转运中心，正在派送中，快递员{name}，电话{phone}。",
        "{title}您的快递已由前台代收，签收人：{name}，如有疑问请联系快递员。",
        "{title}您的包裹{track}已到达{city}，预计{day}{hhmm}前送达。",
        "{title}您的快递正在派送中，快递员{name}（{phone}）预计{hhmm}前送达。",
    ], V_SHOPPING, 1.0)
    add(C, 0, "courier_pickup_dropoff", [
        "{title}您预约的{day}{hhmm}上门取件已确认，快递员{name}会提前与您联系。",
        "{title}您的寄件订单已生成，运单号{track}，请将包裹交给快递员并核对地址。",
        "{title}您的包裹因地址不详暂未派送，请回复正确地址或联系{phone}。",
        "{title}您寄出的快递已揽收，运单号{track}，预计{day}送达对方。",
        "{title}您预约的退货上门取件已安排，快递员将在{day}{hhmm}前联系您。",
        "{title}您的退件{track}已签收，退款将由商家处理，请留意订单状态。",
    ], V_SHOPPING, 0.95)
    add(C, 0, "courier_english", [
        "{courier_en}: Your package {track} is out for delivery today. We'll leave it at your front door if you're not home.",
        "{courier_en}: Your parcel was delivered to your front desk on {date_en}. Tracking number: {track}.",
        "{courier_en}: Your package {track} is on its way and should arrive by {day_en}.",
        "{courier_en}: We missed you today. Your package will be delivered again on {day_en}.",
    ], V_SHOPPING, 0.9)

    # ----------------------------------------------------------- normal_schedule
    C = "normal_schedule"
    add(C, 0, "schedule_event", [
        "日程提醒：{day} {hhmm} {chat_topic}，地点：{place}。",
        "提醒：{day} {hhmm} 要去{place}，别忘了。",
        "{title}您的日程「{chat_topic}」将于{day} {hhmm}开始，地点{place}。",
        "您设置的日程：{day} {hhmm} {chat_topic}。",
        "{title}日程变更：原定{day}的「{chat_topic}」改为{hhmm}，地点{place}。",
        "【日历】{day} {hhmm} {chat_topic}，提前{dur}分钟提醒。",
    ], V_ALL, 1.05)
    add(C, 0, "schedule_meeting", [
        "{title}提醒您：{day} {hhmm} 有{topic}，地点{place}。请提前{dur}分钟到场。",
        "{title}会议邀请：{topic}，{day} {hhmm}，{place}，请确认是否参加。",
        "{title}您预约的{day} {hhmm} {topic}即将开始，点击进入会议。",
        "{title}会议改期通知：{topic}调整到{day} {hhmm}，地点{place}。",
        "{title}【会议提醒】{name}邀请您参加{day} {hhmm}的{topic}，地点{place}。",
    ], V_ALL, 1.05)
    add(C, 0, "schedule_deadline", [
        "{title}截止提醒：{work_doc}需在{day} {hhmm}前提交。",
        "{title}您设置的提醒：{day} {hhmm} 交{work_doc}。",
        "{title}您有一项待办今天到期：提交{work_doc}。",
        "{title}距离{work_doc}截止还有{dur}小时，请尽快完成。",
        "待办提醒：{day} {hhmm} 前完成{work_doc}。",
        "{title}您有一条待办即将到期：{work_topic}总结，{day} {hhmm}截止。",
    ], V_ALL, 1.0)
    add(C, 0, "schedule_travel", [
        "{title}行程提醒：您乘坐的航班将于{day} {hhmm} 起飞，请提前{dur}小时到达机场。",
        "{title}入住提醒：您预订的{hotel}将于{day}办理入住，请携带身份证。",
        "{title}列车提醒：您预订的{day} {hhmm} 车次即将检票，请前往候车室。",
        "{title}值机提醒：您{day}的航班已开放网上值机，可在订单中办理。",
        "{title}行程提醒：您预约的{day} {hhmm} 接送机已确认，司机{name}会提前联系您。",
    ], ("travel", "local"), 1.0)
    add(C, 0, "schedule_change", [
        "日历 每周{weekday} {hhmm} {trial}，教练临时换成 {name_en}，课程时间不变。",
        "日历 每周{weekday} {hhmm} {trial}，老师临时换成{name}，时间不变。",
        "{title}课程通知：{day} {hhmm} 的{trial}由{name}代课，时间不变。",
        "{title}提醒：{day} {hhmm} 的{trial}换到{place}上课，时间不变。",
        "{title}您预约的{day} {hhmm} {trial}老师临时调整，由{name}代课。",
        "{title}每周{weekday}的{trial}照常进行，带课老师临时换成{name}。",
    ], ("edu", "health"), 1.05)
    add(C, 0, "schedule_english", [
        "Calendar reminder: {day_en} at {hhmm} — your appointment with {name_en}.",
        "Calendar: Team sync on {day_en} at {hhmm}. Meeting link: https://meet.example.com/{code_word}.",
        "Reminder: Your appointment is on {day_en} at {hhmm}.",
        "Don't forget: {day_en} at {hhmm} is your dentist appointment.",
        "Your event starts in {dur} minutes: Weekly check-in at {hhmm}.",
        "Calendar: {day_en} {hhmm} — lunch with {name_en}.",
    ], V_ALL, 1.0)

    # --------------------------------------------------------------- normal_work
    C = "normal_work"
    add(C, 0, "work_meeting", [
        "{sender}消息：{name}邀请你参加{topic}，{day} {hhmm}，{place}。",
        "{sender}提醒：{day} {hhmm} 的{topic}改到{place}，请知悉。",
        "{sender}：{name}：{topic}的会议纪要已经发到群里了，有空看一下。",
        "{sender}：{name}：{work_doc}我改完了，放在共享盘了，你帮忙看下。",
        "{sender}：{name}：{day} {hhmm} 的{topic}你方便参加吗？",
    ], V_ALL, 1.05)
    add(C, 0, "work_task", [
        "{sender}：{name}：{work_topic}的需求{dept}这边已经确认了，就按这个方案做。",
        "{sender}：{name}：今天下班前把{work_doc}发我一份，明天开会要用。",
        "{sender}：{name}：{day}的{work_topic}评审麻烦你主持一下，我那天出差。",
        "{sender}：{name}：客户那边要的{work_doc}我收到了，已经转给{dept}。",
        "{sender}：{name}：麻烦把{work_topic}的进度同步一下，谢谢。",
        "{sender}：{name}：{work_doc}里报价那几项还需要再核对一下。",
        "{sender}：{name}：{dept}的同事说{work_topic}下周一上线，测试那边已经排期了。",
    ], V_ALL, 1.05)
    add(C, 0, "work_hr_admin", [
        "{sender}：{name}的请假申请已获批，时间{day}全天，请安排好交接。",
        "{sender}：{name}提交了{day}的加班申请，请及时审批。",
        "{sender}：报销单{work_doc}已通过财务审核，预计{dur}个工作日内到账。",
        "{sender}：{name}，你的转正申请已提交，请补充{work_doc}。",
        "{sender}：{name}，{day} {hhmm} 的面试安排了三名候选人，会议室在{place}。",
    ], V_ALL, 1.0)
    add(C, 0, "work_campaign_talk", [
        "{sender}：{name}：{work_topic}的优惠券方案{dept}看了吗？满减门槛这样定合适吗？",
        "{sender}：{name}：双11的活动复盘我放共享盘了，转化率比去年高。",
        "{sender}：{name}：这次{work_topic}的促销预算批下来了，你按{work_doc}上的数字走。",
        "{sender}：{name}：会员日那天的券已经配好了，你那边测试一下领取流程。",
        "{sender}：{name}：新用户礼包的成本压到{cut}元以内，运营那边说可以接受。",
        "{sender}：{name}：{work_topic}的宣传文案{dept}改了三版，你选一下用哪版。",
        "{sender}：{name}：明天{hhmm}和渠道方开会，聊一下{work_topic}的投放节奏。",
    ], V_ALL, 1.05)

    # --------------------------------------------------------------- normal_chat
    C = "normal_chat"
    add(C, 0, "chat_plan", [
        "{friend}：{day}有空吗？想约你一起{chat_topic}。",
        "{friend}：周末一起吃饭吗？{place}旁边新开了一家店。",
        "{friend}：你{day}几点下班？我顺路去接你。",
        "{friend}：刚才给你打电话没接，看到回我一下。",
        "{friend}：明天一起去{place}吧，我上午{hhmm}到。",
        "{friend}：我{day}到{place}，你那边方便碰个面吗？",
        "{friend}：中午一起吃饭吗？还在老地方见。",
        "{friend}：明天中午有空吗？一起吃个饭。",
    ], V_CHAT, 1.05)
    add(C, 0, "chat_daily", [
        "{friend}：家里没米了，你下班顺路买一袋。",
        "{friend}：今晚想吃什么？我准备做饭。",
        "{friend}：孩子明天要交手工作业，你记得签字。",
        "{friend}：我到家了，你到哪了？",
        "{friend}：快递我帮你拿了，放门口鞋柜上。",
        "{friend}：明天降温，记得多穿点。",
        "{friend}：洗衣机里的衣服好了，你记得晾一下。",
        "{friend}：我手机快没电了，晚点再打给你。",
        "{friend}：冰箱里有昨天剩的菜，你热一下吃吧。",
        "{friend}：楼下在修路，你回来走东门。",
        "{friend}：这个月的物业费你交了吗？",
        "{friend}：锅里给你留了汤，回来记得热一下。",
        "{friend}：孩子今天数学小测进步挺大的，老师刚发了消息表扬他。",
        "{friend}：你昨天放在玄关的伞我收起来了。",
    ], V_CHAT, 1.05)
    add(C, 0, "chat_share", [
        "{friend}：给你看一个特别搞笑的视频，等下发你。",
        "{friend}：你上次说的那家店我也去了，味道确实不错。",
        "{friend}：照片我发你邮箱了，你看看行不行。",
        "{friend}：我把链接转你了，你帮我看看这个价格值不值。",
        "{friend}：这个周末我回了趟老家，给你带了点特产。",
        "{friend}：你借我的那本书我看完了，写得真好。",
        "{friend}：我昨天去{place}了，人特别多。",
        "{friend}：你发的那个教程我照着做了，真的成功了。",
        "{friend}：谢谢你今天帮我搬东西，改天请你吃饭。",
        "{friend}：你最近怎么样？好久没聊了。",
    ], V_CHAT, 1.05)
    add(C, 0, "chat_promo_talk", [
        "{friend}：你看到那家店的满减活动没？我在想要不要凑个单。",
        "{friend}：你上次说那个优惠券怎么领的？我找半天没找到入口。",
        "{friend}：我在纠结这两件，第二件半价值不值得买。",
        "{friend}：618你买了啥？我就买了两箱牛奶。",
        "{friend}：那个秒杀太难抢了，我提前进都没抢到。",
        "{friend}：这个券今天过期，你用了没？",
        "{friend}：我想等降价再买，现在这个价格还是有点贵。",
        "{friend}：会员日那天你去了吗？我看人太多了就没进去。",
        "{friend}：我购物车里放了好几件，一直没下决心。",
        "{friend}：昨天半夜付了尾款，今天一看又降了二十块。",
        "{friend}：你说这件衣服等双十一买会不会更便宜？",
        "{friend}：直播间抢的，感觉也没便宜多少。",
        "{friend}：这个月花超了，下半个月得省着点了。",
        "{friend}：我把那个会员自动续费关了，用不上。",
    ], V_CHAT, 1.15)
    # v4: friends congratulating a friend who won a prize — keeps "恭喜/中奖/请客"
    # conversational so the prize/coupon ad family is not learned from keywords alone.
    add(C, 0, "chat_congrats_prize", [
        "{friend}：恭喜中奖！运气也太好了，记得请客啊。",
        "{friend}：听说你中奖了？恭喜恭喜，周末有空一起吃个饭庆祝下！",
        "{friend}：恭喜恭喜，手气真不错，沾沾你的好运。",
        "{friend}：你中奖啦？太幸运了吧，周末聚餐你请客。",
        "{friend}：可以啊，居然中了一等奖，必须请客！",
        "{friend}：看到你朋友圈了，恭喜拿奖，回头一起庆祝。",
        "{friend}：中奖了别装低调，请客请客！",
        "{friend}：运气真好，我也去试试手气，回头告诉你。",
    ], V_CHAT, 1.1)
    add(C, 0, "chat_english", [
        "Hey {name_en}, are you free {day_en}? Want to grab lunch?",
        "{name_en}: I just got home. See you at {hhmm}?",
        "{name_en}: Can you pick up some milk on your way back?",
        "{name_en}: I found a great cafe near your place, let's go this weekend.",
        "{name_en}: Did you see the game last night? What a finish!",
        "{name_en}: Remind me to return your book, I keep forgetting.",
        "{name_en}: Thanks again for dinner, it was delicious!",
        "{name_en}: I'm running about {dur} minutes late, sorry!",
        "{name_en}: Happy birthday! Hope you have a wonderful day. 🎂",
        "{name_en}: Are you still at the office? I left my umbrella there.",
        "{name_en}: Did you get my message about Saturday?",
        "Morning {name_en}, did you sleep well? Let's grab breakfast before work.",
        "{name_en}: Could you send me the photos from yesterday when you have a minute?",
        "{name_en}: Just landed, will call you once I get my luggage.",
        "{name_en}: The movie was so good, we should watch the sequel together.",
        "{name_en}: What time does your train get in tomorrow?",
        "{name_en}: I'll bring the snacks, you bring the board games!",
        "{name_en}: Long day at work, want to grab a drink tonight?",
        "Hey {name_en}, are we still having lunch tomorrow?",
        "{name_en}, are we still meeting for coffee this afternoon?",
        "Hey {name_en}, do you still want to carpool to work tomorrow?",
        "{name_en}: Did you remember to bring the charger?",
    ], V_CHAT, 1.05)

    # ------------------------------------------------------------ normal_service
    C = "normal_service"
    add(C, 0, "service_ride", [
        "{title}订单提醒：您预约的{day} {hhmm} 用车已派单，司机{name}，车牌尾号{last4}，请按时到达上车点。",
        "{title}您的行程已结束，本次费用{amount}元，已从账户自动扣款。",
        "{title}司机{name}距离您还有{num_small}分钟，请前往{place}上车。",
        "{title}您的行程已取消，本次不收取费用。",
        "{title}您的预约单已改派，新司机{name}将于{hhmm}到达{place}。",
    ], ("travel", "local"), 1.0)
    add(C, 0, "service_order", [
        "{title}您的订单已支付成功，实付{amount}元，预计{hhmm}送达{place}。",
        "{title}您的订单{last4}已由商家接单，正在准备中。",
        "{title}您的订单已送达{place}，感谢您的耐心等待。",
        "{title}您的订单已退款{amount}元，将原路退回，请留意到账通知。",
        "{title}商家已出餐，骑手{name}正在取餐，预计{num_small}分钟后送达。",
        "{title}您预约的{day} {hhmm} 自提订单已备好，请凭取货码{code}到店。",
    ], V_SHOPPING, 1.0)
    add(C, 0, "service_appointment", [
        "{title}您预约的{day} {hhmm} {trial}已确认，请提前{dur}分钟到店。",
        "{title}您的{branch}网点预约已成功，时间{day} {hhmm}。",
        "{title}您预约的到店自提时间已确认：{day} {hhmm}，地址{place}。",
        "{title}您的排队号已叫号，请尽快到{place}办理。",
        "{title}您预约的{day} {hhmm} 服务已改期至{day} {hhmm}，请知悉。",
        "{title}预约成功：{day} {hhmm}，{trial}，地址{place}，请携带身份证。",
    ], V_ALL, 1.0)
    add(C, 0, "service_account", [
        "{title}您的账号于{md} {hhmm}在另一台设备登录，如非本人操作请及时修改密码。",
        "{title}您的订阅已于{date}到期，当前不再自动续费，可在账户设置中重新开通。",
        "{title}您已关闭连续包月服务，当前会员权益可使用至{date}。",
        "{title}您已成功注销账号，相关数据将在{dur}天后清除。",
        "{title}您的密码修改成功，如非本人操作请立即联系客服。",
        "{title}您的邮箱已更换，后续通知将发送至新邮箱。",
    ], V_ALL, 1.0)

    # -------------------------------------------------------------- normal_sms
    C = "normal_sms"
    add(C, 0, "sms_carrier_bill", [
        "【{carrier}】尊敬的客户，您本月账单金额为{amount}元，请于{bill_day}前缴费，逾期将影响正常使用。",
        "【{carrier}】您已成功办理{prod}，本月生效，如需退订请回复0。",
        "【{carrier}】您本月剩余流量{num}GB，套餐外流量按标准资费计费。",
        "【{carrier}】您的话费余额为{amount}元，为保障正常通信请及时充值。",
        "【{carrier}】您已开通自动扣费服务，下月将在{date}扣除套餐费{amount}元。",
        "【{carrier}】您的宽带将于{day} {hhmm} 进行线路检修，预计中断{dur}分钟。",
    ], V_CARRIER, 1.0)
    add(C, 0, "sms_account_notice", [
        "【{app}】您的账户于{md} {hhmm}在{place}完成登录，如非本人操作请及时修改密码。",
        "【{app}】您申请注销账号的请求已受理，{dur}个工作日内完成处理。",
        "【{app}】您发布的内容已通过审核。",
        "【{app}】您提交的实名认证已通过，现在可以正常使用全部功能。",
        "【{app}】您的账号因多次输错密码已被临时锁定，请通过找回密码重置。",
        "【{app}】您之前反馈的问题已处理完毕，处理结果可在消息中心查看。",
    ], V_ALL, 1.0)
    add(C, 0, "sms_utilities", [
        "【{app}】您位于{community}的房屋本月电费{amount}元，已自动扣缴。",
        "【{app}】您的水费账单已出账：{amount}元，请于{bill_day}前完成缴纳。",
        "【{app}】您已成功预约{day} {hhmm} 上门维修，师傅{name}会提前联系您。",
        "【{app}】您申请的开户业务已办结，请携带身份证到{branch}领取。",
        "【{app}】您的门禁卡已挂失，补办工本费{cut}元。",
    ], ("local", "home", "telecom", "finance"), 0.95)
    add(C, 0, "sms_government", [
        "【{app}】您办理的{work_doc}已审核通过，可登录政务服务平台查看结果。",
        "【{app}】您预约的{day} {hhmm} {branch}业务已取号成功，请按时前往。",
        "【{app}】您的{work_doc}已寄出，运单号{track}。",
        "【{app}】您提交的{work_doc}材料缺少一项，请于{day}前补正。",
        "【{app}】您的缴费已成功，金额{amount}元，电子票据可在平台下载。",
    ], ("local", "finance", "edu", "health"), 0.9)
    add(C, 0, "sms_content_update", [
        "【{豆瓣|知乎|微博|小红书}】你关注的小组「{group}」有新回复，点击查看。",
        "【{知乎|微博|豆瓣}】你关注的「{hot_topic}」话题下新增了 {num_small} 条回答。",
        "【{微博|小红书|抖音|哔哩哔哩}】你关注的博主{name}发布了新动态，点击查看。",
        "【{哔哩哔哩|腾讯视频|喜马拉雅|爱奇艺}】你订阅的合集「{hot_topic}」更新了 {num_small} 集，点击查看。",
        "【{知乎|豆瓣|微博}】你参与的「{hot_topic}」讨论有新消息，点击查看。",
        "【{小红书|哔哩哔哩|知乎}】你收藏的内容有新评论，点击查看。",
        "【{豆瓣|微博|小红书}】你关注的书影音条目有新的短评，点击查看。",
        "【{知乎|微博|豆瓣}】你订阅的「{hot_topic}」话题新增了 {num_small} 条讨论，点击查看。",
    ], ("content", "social"), 1.2)
    add(C, 0, "sms_english", [
        "{brand_en}: Your order {last4} has shipped and is expected to arrive on {day_en}.",
        "{brand_en}: Your appointment on {day_en} at {hhmm} has been confirmed.",
        "{brand_en}: Your payment of ${usd} has been received. Thank you for your order.",
        "{brand_en}: Your account was accessed from a new device. If this wasn't you, please reset your password.",
        "{brand_en}: Your refund of ${usd} has been issued to your original payment method.",
        "{brand_en}: Your delivery is scheduled for {day_en} between {hhmm} and {hhmm}.",
    ], V_ALL, 0.9)

    add(C, 0, "en_stream_update_english", [
        "{stream}: New episode of {show} {episode} is now available to stream.",
        "{stream}: Season {num_small} of {show} is now streaming.",
        "{stream}: New episodes of {show} arrive every {day_en}.",
        "{stream}: {show} is back with a new season. Watch it now.",
        "{stream}: Your show {show} has a new episode ready for you.",
        "{stream}: The latest season of {show} just landed.",
    ], ("content",), 1.15)

    # v3.1: pharmacy pickup notices (English, transactional — not ads)
    add(C, 0, "sms_pharmacy_pickup", [
        "{pharmacy_en}: A prescription for {name_en} is ready to collect at our {us_street} location. Please bring photo ID.",
        "{pharmacy_en}: Your refill is ready for pickup at {us_street}. A valid photo ID is required at the counter.",
        "{pharmacy_en}: Prescription pickup notice — your medication is ready at {us_street}. Counter closes at {hhmm}.",
        "{pharmacy_en}: Your prescription will be ready for pickup after {hhmm} today at {us_street}. Bring your photo ID.",
        "{pharmacy_en}: Ready for pickup: your prescription at {us_street}. Please show photo ID when collecting.",
        "{pharmacy_en}: Your refill prescription is waiting for you at {us_street}. Pickup available after {hhmm}, photo ID required.",
        "{pharmacy_en}: Prescription ready — collect at {us_street} during pharmacy hours. Remember to bring photo ID.",
        "{pharmacy_en}: An order for {name_en} is ready for pickup at {us_street}. Please bring photo ID and this notice.",
        "{pharmacy_en}: Your prescription is ready for pickup at {us_street}. If you cannot collect it today, call the pharmacy.",
        "{pharmacy_en}: Refill ready for pickup at {us_street}. The pharmacy counter is open until {hhmm} today.",
    ], ("health",), 1.5)

    # v4.1: transactional points / balance / refund notices — counter-examples to
    # the colloquial prize/coupon family so that 到账/积分/查看 alone stay normal.
    add(C, 0, "sms_points_balance", [
        "【{brand}】您的会员积分已入账，点击查看积分明细。",
        "【{brand}】本月消费累积的{points}积分已到账，可在会员中心查看明细。",
        "【{app}】您的积分余额为{points}分，有效期至{time}，具体规则见会员页。",
        "【{brand}】积分到账提醒：本次消费获得{points}积分，感谢您的支持。",
        "【{app}】您的账户余额已更新为{amount}元，可在账单明细中查看。",
        "【{brand}】您有{points}积分即将到期，请登录会员中心查看可用积分。",
        "【{app}】会员等级已更新，当前可用积分{points}分，点击进入会员中心查看。",
        "【{brand}】您有一笔退款{amount}元已原路退回，可在订单详情中查看进度。",
    ], V_ALL, 0.9)

    # ------------------------------------------------------------- hard_negative
    C = "hard_negative"
    add(C, 0, "hn_ad_complaint", [
        "{friend}：你看这个短信，又让我领券，我根本没注册过这家店。",
        "{friend}：现在广告短信太多了，我昨天刚退订了一个。",
        "{friend}：这个满减活动真的假的？我怎么感觉先涨价再打折。",
        "{name}：客户说我们的推送太频繁了，让把营销开关做得明显一点。",
        "{name}：刚收到一条推销电话，说是什么贷款额度，我直接挂了。",
        "{name}：这个月会员自动续费了，我记得我明明关了的。",
        "{friend}：帮我看下这条短信是不是诈骗，说我有{cut}元红包没领。",
        "{friend}：别点那些短信里的链接，我同事上次点了一个差点被盗号。",
        "{name}：我在地铁上听到广播说不要轻信陌生人的中奖信息。",
        "{friend}：你说这些商家怎么天天发消息，烦死了。",
        "{friend}：我把那个购物APP的通知权限全关了。",
        "{name}：今天接到了个机器人电话，问我要不要办分期，我挂了。",
    ], V_CHAT, 1.15)
    add(C, 0, "hn_official_warning", [
        "【{bank}】温馨提示：我行未授权任何机构以银行名义向您推销贷款或优惠活动，请勿轻信。",
        "【{carrier}】您本月消费满{full}元可获赠{off}元话费，该活动无需回复，自动参与。",
        "【{merchant}】您已成功退出会员营销短信服务，我们将不再向您发送促销信息。",
        "【{app}】您已关闭个性化推荐，我们仍会向您发送必要的服务通知。",
        "【{bank}】积分兑换相关活动不会要求您提供密码或验证码，请提高警惕。",
        "【{app}】警惕以“领取补贴”“中奖”为名的诈骗短信，不要点击陌生链接或提供验证码。",
        "【{app}】近期有不法分子冒充客服以“退款”“理赔”为由实施诈骗，请您注意核实。",
        "【{carrier}】我们不会以任何理由索要您的银行卡密码或短信验证码。",
        "【{bank}】您尾号{last4}的账户收到一笔{amount}元退款，商户：{merchant}。",
        "【{bank}】您本月的信用卡消费返现已到账{amount}元，已计入账户余额。",
        "【{bank}】您使用{prod}在{merchant}消费，获得{points}积分，积分可兑换礼品，详情见手机银行。",
        "【{app}】应监管要求，我们不会通过短信向未成年人推销酒类或烟草商品。",
    ], ("finance", "telecom", "mall", "local", "content"), 1.1)
    add(C, 0, "hn_plan_with_friend", [
        "{friend}：周末去{place}那家店吃吗？我听说有{full_off}。",
        "{friend}：我们几个人拼一下单吧，满{full}减{off}，比单点便宜。",
        "{friend}：你要不要一起买？第二件半价，正好我们一人一件。",
        "{friend}：这个券你领了吗？今天最后一天，领了咱们一起去吃。",
        "{friend}：明天那家店会员日，我们下班一起去吧。",
        "{friend}：我想给妈妈买个生日礼物，你陪我去逛逛？",
        "{friend}：你上次说的那家新开的咖啡店，周六去看看？",
        "{friend}：我有张券快过期了，咱们这周末把它用了吧。",
    ], V_CHAT, 1.15)
    add(C, 0, "hn_order_support", [
        "{title}关于您反馈的订单问题，客服已为您登记，将在{dur}小时内回电处理。",
        "{title}您申请的价保已通过，差额{cut}元将原路退回。",
        "{title}您投诉的商家已整改，感谢您的监督。",
        "{title}您反馈的配送超时问题已核实，补偿券已发放至账户。",
        "{title}您的退款申请已审核，{dur}个工作日内退回原支付账户。",
        "{title}您预约的送货时间已确认：{day} {hhmm}，请保持电话畅通。",
    ], V_SHOPPING, 0.95)
    add(C, 0, "hn_family_schedule", [
        "{friend}：你{day}有空吗？帮我看看孩子，我要去{place}开会。",
        "{friend}：周末的聚餐改到{day}晚上{hhmm}了，你那边能来吗？",
        "{friend}：我明天要去{place}，晚上可能晚点回来。",
        "{friend}：记得{day}上午{hhmm}带孩子去打疫苗。",
        "{friend}：妈说{day}过来吃饭，你早点回来。",
        "{friend}：我把{day}的票买好了，{hhmm}出发，别睡过头。",
    ], V_CHAT, 1.0)
    add(C, 0, "hn_english_received_promo", [
        "{name_en}: Did you see the sale at {brand_en}? I'm thinking about getting a new {prod_en}.",
        "{name_en}: I got a coupon for {brand_en} in the mail, do you want it?",
        "{name_en}: Have you tried the new {prod_en} from {brand_en}? My friend says it's on sale this week.",
        "{name_en}: I almost bought a {prod_en} yesterday, but I decided it can wait.",
        "{name_en}: Did you get the {brand_en} gift card I sent? It should be in your inbox.",
        "{name_en}: I unsubscribed from those {brand_en} promo emails, they were sending three a day.",
        "{name_en}: That ad for the {prod_en} is everywhere — I'm ignoring it.",
    ], V_CHAT, 1.1)
    add(C, 0, "hn_promo_referral", [
        "{friend}：你上次问的那张年卡现在有活动，老会员推荐能便宜些，你确定要办的话我帮你问问。",
        "{friend}：我办卡的这家店最近有优惠，你不是说想了解一下吗？要我帮你问吗？",
        "{friend}：你之前问的课程现在有活动价，我帮你问过了，你想报的话我再跟老师说。",
        "{friend}：你上次看的那款有折扣了，不急的话我帮你盯着，决定买告诉我。",
        "{friend}：教练说老学员推荐能减一点，你要去试课的话我帮你约。",
    ], V_CHAT, 1.15)
    add(C, 0, "hn_work_budget", [
        "{sender}：这个季度的推广预算下调了 {pct}%，你把投放计划重新排一下。",
        "{sender}：广告投放的预算砍了 {pct}%，{work_topic}的方案要调整。",
        "{sender}：客户把{work_doc}里的推广费用压低了，我们重新核一下报价。",
        "{sender}：市场部下周要过一遍{work_topic}预算，你准备好数据。",
        "{sender}：这个月推广费用超了，{dept}让说明一下原因。",
        "{sender}：{work_doc}里的折扣条款还要再改，改完发我。",
    ], V_ALL, 1.05)

    # --------------------------------------------------------------- english_ad
    C = "english_ad"
    add(C, 1, "ead_flash_sale", [
        "{brand_en}: Flash sale! {prod_en} up to {pct_en}% off today only. Shop now: {url}",
        "{brand_en}: Limited time: take {cut_en}% off the {prod_en} you've been eyeing. Use code {code_word} at checkout.",
        "{brand_en}: Huge savings this weekend — {prod_en} from just ${price_en}. Shop the sale now!",
        "{brand_en}: Sale ends tonight: {num_small} styles of {prod_en} at up to {pct_en}% off.",
        "{brand_en}: Just dropped prices: {prod_en} starting at ${price_en}. Grab yours before they're gone!",
        "{brand_en}: Weekend only: buy one {prod_en}, get one {pct_en}% off. Shop now.",
    ], ("mall", "food", "travel", "tech", "home", "health", "content"), 1.1)
    add(C, 1, "ead_coupon", [
        "{brand_en}: You've unlocked a ${cut_en} coupon for your next order. Use code {code_word} before it expires.",
        "{brand_en}: Here's ${cut_en} off just for you — apply code {code_word} at checkout today.",
        "{brand_en}: Your ${cut_en} welcome coupon is waiting. Use it on any {prod_en}.",
        "{brand_en}: Don't forget your ${cut_en} credit expires tonight. Shop now: {url}",
        "{brand_en}: Get ${cut_en} off orders over ${full_en} — your code is {code_word}. Shop today: {url}",
    ], ("mall", "food", "travel", "tech", "home", "health"), 1.05)
    add(C, 1, "ead_cart_back", [
        "{brand_en}: Still thinking it over? The {prod_en} in your cart is waiting. Complete your order today.",
        "{brand_en}: Your cart contains {num_small} items — including the {prod_en}. Check out now before your prices change.",
        "{brand_en}: Don't forget your cart! Complete your order at checkout with code {code_word} for {cut_en}% off.",
        "{brand_en}: The {prod_en} in your cart is nearly gone. Buy yours today.",
    ], ("mall", "food", "tech", "home", "health"), 1.05)
    add(C, 1, "ead_new_arrival", [
        "{brand_en}: New arrivals just landed: explore {num_small} new {product_en} picked for you.",
        "{brand_en}: The wait is over — the new {prod_en} is here. Check it out: {url}",
        "{brand_en}: Fresh drop: {num_small} new {product_en}, made to fly off the shelf. Shop now.",
        "{brand_en}: Your favorite {prod_en} just got an upgrade. See what's new.",
        "{brand_en}: Members get first access to the new {prod_en}. Join now to shop early.",
    ], ("mall", "food", "travel", "tech", "home", "health", "content"), 1.05)
    add(C, 1, "ead_trial", [
        "{brand_en}: Try {prod_en} free for {dur} days — upgrade anytime. Get started: {url}",
        "{brand_en}: Start your free trial today and enjoy {pct_en}% off your first {num} months of {prod_en}.",
        "{brand_en}: Unlock your free {prod_en} experience today. No commitment, cancel anytime.",
        "{brand_en}: Get your first {prod_en} session free when you sign up today: {url}",
        "{brand_en}: Your free trial is waiting — start now and save {pct_en}% on your first order.",
    ], ("content", "edu", "health", "food", "tech"), 1.05)
    add(C, 1, "ead_member", [
        "{brand_en}: Members save more: extra {cut_en}% off {prod_en} this week. Join now.",
        "{brand_en}: You're invited: VIP early access to the new {prod_en} starts now. Shop the collection: {url}",
        "{brand_en}: Only for members: free shipping on every {prod_en} order this weekend. Upgrade today.",
        "{brand_en}: Join our rewards club and get ${cut_en} off your next {prod_en} order. Sign up free.",
    ], ("mall", "food", "content", "tech", "health"), 1.0)
    add(C, 1, "ead_travel", [
        "{brand_en}: Escape to {city_en}: {pct_en}% off stays when you book by {day_en}. Book now: {url}",
        "{brand_en}: Flash fare: flights to {city_en} from ${usd}. Sale ends {day_en} — book now.",
        "{brand_en}: Your {city_en} getaway is waiting. Get ${cut_en} off your stay with code {code_word}.",
        "{brand_en}: Weekend deal: {city_en} hotels from ${price_en} a night. Book today: {url}",
    ], ("travel", "local"), 1.0)
    add(C, 1, "ead_engagement", [
        "{brand_en}: Keep your {streak}-day streak alive! Finish a quick lesson tonight to unlock your next reward.",
        "{brand_en}: You're only {num_small} points away from a reward. Keep going!",
        "{brand_en}: Your friend just beat your score. Play now to reclaim the top spot!",
        "{brand_en}: Come back today and receive {cut_en} bonus points on your next order.",
    ], ("content", "edu", "social"), 0.95)

    # ================= v5 expansion: broader normal coverage + harder negatives =================
    C = "normal_otp"
    add(C, 0, "otp_v5_english", [
        "Your verification code is {code}. It expires in {dur} minutes.",
        "{brand_en}: Use code {code} to sign in. Never share this code with anyone.",
        "Your one-time code is {code}. If you didn't request it, ignore this message.",
        "{code} is your {brand_en} confirmation code. Do not forward it.",
    ], V_ALL, 1.0)
    C = "normal_bank"
    add(C, 0, "bank_v5_english", [
        "{brand_en} alert: a payment of ${usd} was made on your card ending {last4} at {merchant_en}.",
        "Your account statement is ready. Balance: ${usd}. No action needed.",
        "A deposit of ${usd} was added to your account ending {last4}.",
        "Your payment to {merchant_en} was scheduled for {day_en}.",
    ], V_BANK, 1.0)
    C = "normal_courier"
    add(C, 0, "courier_v5_english", [
        "Your package will arrive {day_en}. We'll send another update when it's delivered.",
        "Your parcel was left at the front door. Proof of delivery is in the app.",
        "Sorry we missed you — your parcel is ready for pickup at the local depot.",
        "Your delivery is running late because of bad weather. Thanks for your patience.",
    ], ("mall", "local"), 0.95)
    C = "normal_schedule"
    add(C, 0, "schedule_v5_english", [
        "Reminder: your appointment with Dr. {name_en} is {day_en} at {hhmm}.",
        "The meeting has been moved to {hhmm} in room {num_small}.",
        "Don't forget to submit your report by {day_en}.",
        "Your table for {num_small} is booked for {hhmm} tonight.",
    ], V_ALL, 1.0)
    C = "normal_chat"
    add(C, 0, "chat_v5_english", [
        "hey {name_en}, are we still on for {day_en}?",
        "can you call me when you get home?",
        "I'm running {num_small} minutes late, start without me.",
        "did you remember to bring the charger?",
        "thanks for dinner last night, it was lovely.",
        "what time are you coming over {day_en}?",
        "I left my keys at your place, can I swing by?",
        "did you see the message in the group chat?",
    ], V_CHAT, 1.0)
    C = "normal_work"
    add(C, 0, "work_v5_english", [
        "Can you send me the latest version of the deck before the meeting?",
        "The client asked for two more options by {day_en}.",
        "I'll be working from home {day_en}, ping me if you need anything.",
        "Please review the contract and flag anything that looks off.",
        "Quick reminder: timesheets are due at the end of the week.",
    ], V_ALL, 1.0)
    C = "hard_negative"
    add(C, 0, "hn_v5_english", [
        "I saw an ad for the new {prod_en} but I'm not buying anything this month.",
        "They charge ${price_en} for delivery now — that's crazy.",
        "My cousin won a gift card at the school raffle, lucky her.",
        "The shop had a sale so I finally bought the {prod_en} I wanted.",
        "Don't order from that website, I read they sell fake {prod_en}.",
        "I'm returning the {prod_en} I bought yesterday, it was the wrong size.",
    ], V_CHAT, 1.05)

    C = "normal_work"
    add(C, 0, "work_v5_ads_report", [
        "{sender}：本周投放数据出来了：曝光{n2}万次，点击率{pct}%，转化率比上周高{pct}%，你整理一下发群里。",
        "{sender}：客户质疑广告费用太高，把{work_doc}里的投放明细重新算一遍。",
        "{sender}：竞品这周在做满{full}减{off}的活动，我们的{work_topic}也需要更新方案。",
        "{sender}：这篇文章里提到的“限时折扣”案例可以放进下周的分享，你觉得呢？",
        "{sender}：平台把优惠券功能的接口文档更新了，你对接一下{work_doc}的改动。",
    ], V_ALL, 1.05)

    C = "normal_chat"
    add(C, 0, "chat_v5_promo_talk", [
        "{friend}：我表姐在{place}开了家{shop_type}店，这周末有活动，我们一起去捧个场吧。",
        "{friend}：你上次推荐的那家店我去试了，味道不错，就是排队太久。",
        "{friend}：今天路过商场看到那件{prod}打{disc}折，我忍住了没买。",
        "{friend}：我去年双十一囤的{prod}到现在还没用完，今年不买了。",
        "{friend}：你那个{cut}元优惠券最后用了吗？我忘了过期了。",
        "{friend}：我对比了三家店的同款{prod}，差价有{cut}元，最后在第二家买的。",
        "{friend}：我把头发剪了，理发店说我升级会员能打折，我没办。",
        "{friend}：那家{shop_type}店的老板娘人挺好的，还给我推荐了她自己用的{prod}。",
        "{friend}：我妈把{place}的店逛了个遍，最后一分钱都没花，哈哈。",
        "{friend}：我在二手平台把旧{prod}卖了，比直接扔掉强。",
    ], V_CHAT, 1.15)

    C = "normal_service"
    add(C, 0, "service_v5_refund", [
        "{title}您的退款申请已受理，预计{dur}个工作日原路退回，请留意到账通知。",
        "{title}我们已收到您退回的{prod}，质检通过后将为您办理换货。",
        "{title}您的订单因缺货被取消，已为您发放一张{cut}元补偿券，可在“我的-卡券”查看。",
        "{title}您预约的维修服务改到{day} {hhmm}，工程师会提前与您联系。",
        "{title}您的账号注销申请已提交，{dur}天内可登录撤销。",
        "{title}您反馈的扣费问题已核实，多扣的{cut}元将于{dur}个工作日内退回。",
    ], V_SHOPPING, 0.95)

    C = "normal_bank"
    add(C, 0, "bank_v5_repay", [
        "{title}您尾号{last4}的信用卡本期应还{amount}元，还款日{md}，请按时还款。",
        "{title}您尾号{last4}的账单分期本月应还{amount}元，已成功扣款。",
        "{title}您本月房贷还款{amount}元已扣款成功，感谢您的按时还款。",
        "{title}您尾号{last4}的储蓄卡余额变动{amount}元，交易类型：工资入账。",
        "{title}您设置的自动转账{amount}元将于{md}执行，请确保余额充足。",
    ], V_BANK, 0.95)

    C = "normal_schedule"
    add(C, 0, "schedule_v5_calendar", [
        "{title}您{md} {hhmm}有一个会议：{topic}，地点{place}，请准时参加。",
        "{title}日历提醒：{md}上午{hhmm}去{place}办理{work_doc}。",
        "{title}您预约的体检时间是{day}上午{hhmm}，请空腹前往。",
        "{title}提醒：{md}是{friend}的生日，别忘了。",
        "{title}课程表更新：{day}的{hot_topic}课改到晚上{hhmm}。",
    ], V_ALL, 0.95)

    C = "normal_courier"
    add(C, 0, "courier_v5_pickup", [
        "{title}您的快递已到达{place}驿站，取件码{code_short}，请于{dur}天内领取。",
        "{title}快递员正在为您派送，预计{hhmm}前送达，请保持电话畅通。",
        "{title}您的包裹已由前台签收，签收人：{name}。",
        "{title}因天气原因，您的快件派送可能延迟，敬请谅解。",
        "{title}您的退货包裹已揽收，物流单号{track}，可在订单页查看进度。",
    ], V_SHOPPING, 0.95)

    C = "normal_hard_negative"
    add(C, 0, "hn_v5_classroom", [
        "{sender}：同学们注意，这篇阅读里出现“限时特惠”是商家的营销话术，题目问的是作者的态度。",
        "{sender}：这道题选B，广告里说的“最后一天”通常是制造紧迫感，不是真的只剩一天。",
        "{sender}：下周作文主题是“我见过的最夸张的广告”，大家周末先写提纲。",
        "{sender}：老师上课提到“买一送一”时，是在讲数学里的比例问题，不是让大家去买东西。",
        "{sender}：班里要办义卖，东西都是同学捐的，价格随便标，不为赚钱。",
    ], ("edu", "content"), 1.1)
    add(C, 0, "hn_v5_news", [
        "{friend}：今天新闻说，某商家用“中奖”短信骗了十几个人，大家注意别回复。",
        "{friend}：这篇文章分析了直播间“限量抢购”的套路，写得很透彻。",
        "{friend}：消费者协会提醒：遇到“免费领取”要先看清是否需要付邮费。",
        "{friend}：我看了篇报道，说现在的推送广告越来越难关了，你遇到过吗？",
        "{friend}：新闻里那个因为虚假中奖信息被骗的大爷，最后钱追回来了。",
    ], V_CHAT + ("edu", "content"), 1.1)
    add(C, 0, "hn_v5_job_talk", [
        "{friend}：我最近在改简历，想投{job}岗位，你觉得我的经历该怎么写？",
        "{friend}：面试官问我为什么离职，我说想找个更有成长空间的地方。",
        "{friend}：你们公司还招人吗？我有个同学在找{job}的工作。",
        "{friend}：我今天收到实习offer了，工资不高但能学到东西。",
        "{friend}：招聘会人太多了，我排了{n}分钟才投出去两份简历。",
        "{friend}：我想转行做{job}，但没经验，要不要先去报个班？",
    ], V_CHAT, 1.1)
    add(C, 0, "hn_v5_coupon_q", [
        "{friend}：这张{cut}元券满多少才能用？我刚才结账怎么没扣？",
        "{friend}：客服说优惠券只能本人用，是真的吗？",
        "{friend}：我明明领了券，付款的时候却显示不可用，你遇到过吗？",
        "{friend}：满{full}减{off}那个活动，退货之后券会退回来吗？",
        "{friend}：昨天抢的券今天看没了，是不是过期了？",
        "{friend}：我在APP里找不到优惠券入口，你帮我看看在哪。",
    ], V_CHAT, 1.15)
    add(C, 0, "hn_v5_retail_work", [
        "{sender}：店长让把“买一送一”的牌子挂了，再把{prod}的价签换一下。",
        "{sender}：今天收银系统坏了，顾客问优惠券的事你先记下来。",
        "{sender}：仓库说{prod}只剩{n}箱了，你把货架补一下。",
        "{sender}：明天促销活动开始，大家提前半小时到岗布置一下。",
        "{sender}：有个顾客来退换{prod}，说尺码不合适，你帮她处理一下。",
    ], V_SHOPPING + ("local",), 1.1)
    add(C, 0, "hn_v5_scam_warning", [
        "{title}社区民警提醒：凡是自称客服要你“退款”“理赔”并要求转账的，都是诈骗。",
        "{title}反诈中心提示：收到“中奖”“领取补贴”短信不要点击链接，不要提供验证码。",
        "{title}温馨提醒：医保部门不会通过电话或短信要求您转账，请提高警惕。",
        "{title}您已成功退订本平台的所有营销短信，退订后不会影响正常服务通知。",
        "{title}您已关闭“营销推荐”开关，我们不会再向您发送优惠券类推送。",
    ], ("finance", "telecom", "local", "content"), 1.1)
    add(C, 0, "hn_v5_member_q", [
        "{friend}：我的会员什么时候到期？我想看看续费多少钱。",
        "{friend}：这个APP自动续费怎么关？我找不到入口。",
        "{friend}：我上个月充了会员，怎么今天就看到要扣下次的费用了？",
        "{friend}：客服说积分年底清零，是真的吗？我要不要赶紧换点东西？",
        "{friend}：你知道那家店的会员卡能退吗？我搬家了用不上。",
    ], V_CHAT, 1.1)

    C = "english_ad"
    add(C, 1, "ead_v5_soft", [
        "{brand_en}: Your {prod_en} is waiting in your cart. Check out today and get {pct_en}% off.",
        "{brand_en}: It's back: the {prod_en} you saved just returned in your size.",
        "{brand_en}: New drops picked for you — {n} fresh {prod_en} just landed.",
        "{brand_en}: Your favorite {prod_en} spot added a late-night menu. Order by {hhmm}.",
        "{brand_en}: Members get early access to {prod_en} — join free today.",
    ], ("mall", "food", "travel", "content", "tech"), 1.05)
    add(C, 1, "ead_v5_winback", [
        "{brand_en}: We miss you! Here's ${cut_en} off your next {prod_en} order. Code: {code_word}.",
        "{brand_en}: Come back and enjoy {pct_en}% off {prod_en} this week only.",
        "{brand_en}: Your welcome-back gift is ready: ${cut_en} off plus free shipping.",
        "{brand_en}: Haven't seen you in a while — your {prod_en} is still on your wishlist.",
    ], ("mall", "food", "content", "tech"), 1.0)
    add(C, 1, "ead_v5_subscription", [
        "{brand_en}: Start your free {n}-day trial of {prod_en}. Cancel anytime.",
        "{brand_en}: Get your first {n} months of {prod_en} for just ${price_en}/month. Upgrade now.",
        "{brand_en}: Your {prod_en} membership is ending soon — renew today and save {pct_en}%.",
        "{brand_en}: Unlock unlimited {prod_en} with Premium. Only ${price_en} a month.",
    ], ("content", "edu", "tech", "health"), 1.0)
