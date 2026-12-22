r"""Lexicons, coherent slot banks and template renderer for the synthetic data.

Design goals (round 2, after the first model was found to exploit template
artifacts instead of semantics):
  * slots are sampled from an industry *vertical* so brand/product/sender stay
    coherent (no "Apple ID logged in near the canteen" nonsense, no 满5减200);
  * every rendered message is a natural sentence with a clear label boundary:
      - ad: pushed by a business, aims to sell / bring the user back / promote
        engagement, including *implicit* marketing without any discount word;
      - normal: transactional notices (OTP, bank, courier, calendar, work,
        order/ride status) and interpersonal conversation, including
        conversations / bank records / work talk that merely mention promos.
  * a large pool of independent templates is used so no single template makes
    up more than a small share of the corpus.
"""
from __future__ import annotations

import random
import re
from typing import Any

# --------------------------------------------------------------------------- #
# Verticals: brand <-> product coherence
# --------------------------------------------------------------------------- #
VERTICALS: dict[str, dict[str, list[str]]] = {
    "mall": {
        "brands": ["京东", "淘宝", "天猫", "拼多多", "唯品会", "得物", "网易严选", "苏宁易购",
                   "抖音商城", "快手小店", "小红书商城", "当当", "山姆会员商店", "盒马", "小米商城",
                   "名创优品", "屈臣氏", "孩子王"],
        "products": ["羽绒服", "连衣裙", "卫衣", "球鞋", "运动鞋", "双肩包", "行李箱", "智能手表",
                     "蓝牙耳机", "充电宝", "机械键盘", "显示器", "电饭煲", "空气炸锅", "扫地机器人",
                     "净水器", "四件套", "床垫", "台灯", "书桌", "猫粮", "狗粮", "洗衣液", "抽纸",
                     "防晒霜", "口红", "精华液", "面膜", "香水", "儿童书包", "乐高积木", "奶粉",
                     "纸尿裤", "有机牛奶", "坚果礼盒", "咖啡豆", "苹果", "车厘子", "草莓", "橙子",
                     "牛排", "速冻水饺", "露营帐篷", "折叠椅", "自行车", "绘本", "图书", "手机", "平板"],
        "brands_en": ["StyleHub", "Shoply", "NordMart", "BloomBox", "UrbanFit", "Prism Store", "Fern & Co"],
        "products_en": ["sneakers", "hoodie", "coat", "dress", "handbag", "watch", "jeans", "backpack",
                        "suitcase", "desk lamp", "headphones", "coffee maker", "skincare set", "perfume"],
    },
    "food": {
        "brands": ["美团", "饿了么", "瑞幸咖啡", "星巴克", "蜜雪冰城", "喜茶", "奈雪的茶", "霸王茶姬",
                   "库迪咖啡", "海底捞", "肯德基", "麦当劳", "必胜客", "叮咚买菜", "朴朴超市",
                   "盒马", "西贝", "太二酸菜鱼", "老乡鸡", "茶百道", "古茗", "沪上阿姨"],
        "products": ["生椰拿铁", "美式咖啡", "丝绒拿铁", "珍珠奶茶", "柠檬茶", "冰鲜柠檬水", "汉堡",
                     "炸鸡", "披萨", "火锅套餐", "烤肉套餐", "小龙虾", "麻辣烫", "三明治", "沙拉",
                     "甜品", "蛋糕", "鲜榨果汁", "冰淇淋", "车厘子", "草莓", "有机蔬菜", "牛排",
                     "三文鱼", "虾仁", "速冻水饺", "早餐套餐", "下午茶套餐", "夜宵套餐", "双人餐",
                     "酸菜鱼", "烤鸭", "拉面", "意面", "炒饭"],
        "brands_en": ["TastyGo", "FreshBite", "CafeNest", "BurgerLab", "SushiBox", "Ramen House", "Wok Street"],
        "products_en": ["burger", "ramen", "pizza", "latte", "sushi", "tacos", "iced coffee", "meal box",
                        "breakfast wrap", "veggie bowl"],
    },
    "travel": {
        "brands": ["携程旅行", "去哪儿", "飞猪", "同程旅行", "马蜂窝", "爱彼迎", "途家", "租租车",
                   "南方航空", "中国国航", "东方航空", "厦门航空", "滴滴出行", "高德打车", "哈啰出行"],
        "products": ["三亚酒店", "海景房", "民宿", "机票", "往返机票", "跟团游", "自由行套餐",
                     "亲子游", "门票", "温泉票", "租车", "接送机服务", "经济舱次卡", "周末度假套餐",
                     "露营套餐", "迪士尼门票", "早鸟票", "京都民宿", "江景房", "亲子房"],
        "brands_en": ["Airbnb", "Voyagr", "TripNest", "FlyDeal", "StayGo", "Uber Eats"],
        "products_en": ["saved stay", "beach hotel", "flight", "weekend cabin", "city tour", "airport transfer"],
    },
    "content": {
        "brands": ["抖音", "快手", "哔哩哔哩", "小红书", "网易云音乐", "QQ音乐", "咪咕音乐", "番茄小说",
                   "红果短剧", "七猫小说", "起点读书", "微博", "知乎", "爱奇艺", "腾讯视频", "优酷",
                   "芒果TV", "喜马拉雅", "得到", "百度网盘", "WPS", "Keep", "多邻国", "百词斩", "扇贝",
                   "酷狗音乐", "今日头条"],
        "products": ["会员年卡", "会员月卡", "黑胶VIP", "超级会员", "畅听会员", "阅读会员", "体育会员",
                     "学生会员", "连续包月", "季卡", "年卡", "热门剧集", "独播综艺", "新歌", "有声书",
                     "电子书", "训练课程", "口语课", "健身计划", "直播课", "思维课", "阅读课",
                     "AI功能", "云空间", "加速包", "黑胶唱片", "演唱会门票", "新专辑", "现场版"],
        "brands_en": ["Streamly", "FitPulse", "CloudNest", "Readly", "TuneIn", "Duolingo", "Kindle", "Spotify"],
        "products_en": ["Premium", "audiobook", "new album", "live session", "workout plan", "language course",
                        "reading pass", "exclusive episode", "new chapter"],
    },
    "tech": {
        "brands": ["小米", "华为", "苹果", "OPPO", "vivo", "荣耀", "联想", "戴尔", "华硕", "索尼",
                   "松下", "飞利浦", "格力", "美的", "海尔", "老板电器", "方太", "九阳", "苏泊尔"],
        "products": ["手机", "平板", "笔记本", "智能手表", "蓝牙耳机", "音箱", "路由器", "充电宝",
                     "显示器", "机械键盘", "空调", "冰箱", "洗衣机", "油烟机", "燃气灶", "热水器",
                     "智能门锁", "空气净化器", "电饭煲", "空气炸锅", "吸尘器", "电动牙刷"],
        "brands_en": ["TechNest", "GadgetGo", "Volt", "Aero", "Lumo"],
        "products_en": ["phone", "laptop", "smartwatch", "earbuds", "speaker", "robot vacuum"],
    },
    "home": {
        "brands": ["贝壳找房", "链家", "自如", "安居客", "我爱我家", "贝壳装修", "宜家", "无印良品",
                   "林氏家居", "全友家居", "顾家家居", "喜临门", "慕思"],
        "products": ["租房", "二手房", "新房", "精装两居", "三居室", "合租单间", "整租一居", "装修套餐",
                     "全屋定制", "床垫", "沙发", "餐桌", "衣柜", "书桌", "四件套", "床品", "窗帘", "地毯"],
        "brands_en": ["HomeNest", "Casa", "Dwell", "Nook"],
        "products_en": ["sofa", "mattress", "dining table", "bookshelf", "bedding set", "floor lamp"],
    },
    "health": {
        "brands": ["美团买药", "阿里健康", "叮当快药", "京东健康", "平安健康", "美年大健康", "爱康国宾",
                   "瑞尔齿科", "拜博口腔", "屈臣氏", "丝芙兰", "完美日记", "珀莱雅", "花西子", "薇诺娜"],
        "products": ["体检套餐", "口腔检查", "洗牙套餐", "洁牙卡", "感冒药", "维生素C", "钙片", "蛋白粉",
                     "益生菌", "体温计", "血压计", "口罩", "护手霜", "面膜", "精华液", "防晒霜", "口红",
                     "粉底液", "香水", "身体乳", "洗发水"],
        "brands_en": ["GlowBar", "Sephora", "HealthGo", "CarePlus"],
        "products_en": ["skincare set", "lipstick", "vitamins", "checkup package", "cleaning kit"],
    },
    "edu": {
        "brands": ["学而思", "猿辅导", "作业帮", "新东方", "高途", "粉笔", "中公教育", "轻学课堂",
                   "流利说", "沪江网校", "极客时间", "得到", "多邻国", "百词斩"],
        "products": ["口语课", "考研课", "雅思课", "托福课", "编程课", "绘画课", "钢琴课", "书法课",
                     "思维课", "物理课", "数学课", "公考课", "教师编课", "早教课", "体验课", "冲刺班",
                     "押题卷", "学习资料", "绘本", "有声书", "系统班", "一对一辅导"],
        "brands_en": ["SkillUp", "Learnly", "CodeCamp", "TutorGo"],
        "products_en": ["coding course", "language course", "exam prep", "drawing class", "trial lesson"],
    },
    "local": {
        "brands": ["美团", "大众点评", "抖音", "快手", "盒马", "永辉生活", "沃尔玛", "山姆会员商店",
                   "滴滴出行", "高德打车", "哈啰出行", "顺丰同城", "闪送", "中国移动", "中国联通", "中国电信"],
        "products": ["火锅双人餐", "四人餐", "自助餐", "下午茶", "洗车服务", "美容护理", "美甲套餐",
                     "美发套餐", "按摩", "足疗", "家政保洁", "开荒保洁", "搬家服务", "洗衣套餐",
                     "空调清洗", "打车券", "骑行卡", "地铁乘车券", "宽带套餐", "流量包", "话费充值", "电费券"],
        "brands_en": ["LocalEats", "QuickRide", "CleanGo", "GlowNails"],
        "products_en": ["dinner for two", "car wash", "massage", "home cleaning", "manicure", "bike pass"],
    },
    "jobs": {
        "brands": ["智联招聘", "BOSS直聘", "前程无忧", "猎聘", "脉脉", "58同城", "赶集直招", "拉勾"],
        "products": ["五险一金", "带薪年假", "周末双休", "包吃住", "节日福利", "免费班车", "弹性工作",
                     "年终奖", "培训机会", "晋升空间"],
        "brands_en": ["JobNest", "Hirely", "CareerGo"],
        "products_en": ["remote roles", "design jobs", "marketing roles", "open positions"],
    },
    "finance": {
        "brands": ["招行信用卡", "交通银行信用卡", "建设银行", "工商银行", "平安银行", "中信银行",
                   "广发银行", "浦发银行", "平安好车主", "众安保险", "中国人保", "太平洋保险", "支付宝",
                   "微信支付", "京东金融", "度小满", "平安普惠", "微众银行"],
        "products": ["信用卡", "白金卡", "分期额度", "车险", "医疗险", "意外险", "重疾险", "旅行险",
                     "账单分期", "现金分期", "加油券", "还款金", "消费贷", "经营贷", "备用金", "基金定投"],
        "brands_en": ["CardWise", "PayFlow", "SureCover", "Lendly"],
        "products_en": ["cashback card", "travel insurance", "installment plan", "savings account"],
    },
    "telecom": {
        "brands": ["中国移动", "中国联通", "中国电信", "中国广电"],
        "products": ["流量包", "大流量套餐", "宽带套餐", "千兆宽带", "5G套餐", "家庭套餐", "语音包",
                     "副卡", "视频会员权益", "云盘空间", "国际漫游包"],
        "brands_en": ["TelcoOne", "MobilePlus"],
        "products_en": ["data plan", "fiber plan", "family plan", "roaming pass"],
    },
    "social": {
        "brands": ["抖音", "快手", "小红书", "微博", "知乎", "豆瓣", "哔哩哔哩", "微信", "QQ", "小红书"],
        "products": ["旅行攻略", "穿搭清单", "探店笔记", "读书笔记", "健身教程", "菜谱", "影评", "歌单",
                     "播客", "专栏", "话题讨论", "直播回放"],
        "brands_en": ["Chirp", "Postly", "Snapz"],
        "products_en": ["photo dump", "city guide", "outfit ideas", "book list", "recipe collection"],
    },
}

BANK_NAMES = ["工商银行", "建设银行", "招商银行", "交通银行", "中国银行", "农业银行", "邮储银行",
              "浦发银行", "中信银行", "平安银行", "光大银行", "广发银行", "民生银行", "兴业银行", "华夏银行"]
BANK_NAMES_EN = ["Chase", "Bank of America", "Wells Fargo", "Citibank", "Capital One"]
CARRIERS = ["中国移动", "中国联通", "中国电信", "中国广电"]
COURIERS = ["顺丰速运", "中通快递", "圆通速递", "申通快递", "韵达快递", "京东物流", "极兔速递", "德邦快递", "中国邮政"]
COURIERS_EN = ["FedEx", "UPS", "DHL", "USPS"]
APPS = ["支付宝", "微信", "美团", "京东", "淘宝", "拼多多", "抖音", "快手", "小红书", "携程旅行", "滴滴出行",
        "高德地图", "百度地图", "哔哩哔哩", "网易云音乐", "QQ音乐", "爱奇艺", "腾讯视频", "优酷", "芒果TV",
        "钉钉", "飞书", "企业微信", "百度网盘", "WPS", "知乎", "微博", "豆瓣", "Keep", "多邻国", "百词斩",
        "美团买药", "盒马", "叮咚买菜", "饿了么", "瑞幸咖啡", "星巴克", "蜜雪冰城", "喜茶", "肯德基", "麦当劳",
        "海底捞", "山姆会员商店", "沃尔玛", "永辉生活", "淘宝", "天猫", "闲鱼", "得物", "唯品会", "网易严选",
        "小米商城", "华为商城", "苹果", "OPPO", "vivo", "荣耀", "三星", "微软", "Google", "Apple",
        "招商银行", "工商银行", "建设银行", "支付宝", "云闪付", "中国移动", "中国联通", "中国电信"]
BANK_APPS = ["支付宝", "微信", "云闪付", "招商银行", "工商银行", "建设银行", "中国银行", "农业银行", "交行", "邮储银行", "中信银行", "平安银行", "浦发银行"]
CITIES = ["北京", "上海", "广州", "深圳", "杭州", "成都", "重庆", "武汉", "西安", "南京", "苏州", "厦门",
          "青岛", "长沙", "昆明", "三亚", "哈尔滨", "天津", "郑州", "福州"]
CITIES_EN = ["Kyoto", "Tokyo", "Paris", "Rome", "Lisbon", "Bali", "Seoul", "Barcelona", "New York", "Sydney"]
PLACES = ["A101", "B203", "3楼会议室", "5楼大会议室", "302会议室", "第一会议室", "钉钉会议", "腾讯会议",
          "公司前台", "行政楼", "图书馆", "市人民医院", "人民公园", "体育中心", "地铁站", "机场", "火车站",
          "小区东门", "物业办公室", "学校门口", "三号教学楼", "星巴克", "海底捞", "食堂二楼", "客户公司"]
FRIENDS = ["老婆", "老公", "妈妈", "爸爸", "姐姐", "哥哥", "弟弟", "妹妹", "老张", "老李", "小王", "小刘",
           "阿远", "琳琳", "乐乐", "陈晨", "李娜", "王磊", "闺蜜", "室友", "房东", "邻居", "表哥", "表姐",
           "老同学", "周周", "小美", "阿杰", "刘医生", "王经理", "赵女士", "孙师傅", "陈老师", "林小姐"]
NAMES = ["张伟", "李娜", "王磊", "刘洋", "陈晨", "赵敏", "周杰", "吴静", "徐磊", "孙悦", "马超", "朱琳",
         "胡军", "郭婷", "何伟", "高洁", "林然", "郑爽", "谢楠", "唐宇", "许诺", "沈晨"]
NAMES_EN = ["Sarah", "Mike", "Emma", "David", "Amy", "Tom", "Lucy", "Alex", "Jenny", "Chris"]
MERCHANTS = ["星河便利店", "海底捞", "永辉超市", "全家便利店", "盒马鲜生", "山姆会员店", "星巴克", "美团外卖",
             "滴滴出行", "中国石化", "国家电网", "京东商城", "京东商城", "拼多多平台商户", "携程旅行", "铁路12306",
             "苹果商店", "小米之家", "喜茶", "瑞幸咖啡", "沃尔玛", "屈臣氏", "中国移动", "美团买菜", "小猫充电"]
MERCHANTS_EN = ["Whole Foods", "Starbucks", "Amazon", "Target", "Uber", "Shell", "Netflix", "Trader Joe's"]

PRODUCTS_EN = ["sneakers", "hoodie", "coat", "dress", "handbag", "watch", "jeans", "backpack", "suitcase",
               "desk lamp", "headphones", "coffee maker", "skincare set", "perfume", "running shoes",
               "yoga mat", "jacket", "sunglasses", "book", "puzzle", "phone", "robot vacuum", "camera"]

# --------------------------------------------------------------------------- #
# Slots
# --------------------------------------------------------------------------- #
HOOKS = ["限时秒杀", "今日特惠", "会员专享", "周末大促", "品牌闪购", "超级品牌日", "新品首发", "清仓特卖",
         "倒计时开始", "最后一天", "今日开抢", "福利来了", "宠粉专场", "狂欢开启", "惊喜放价", "好价来袭",
         "早鸟特惠", "粉丝福利", "周年庆", "限时特卖", "夏日特惠", "暖冬特惠", "开年大促", "开学季",
         "年终盛典", "双旦狂欢", "焕新季", "好物节", "超级补贴日", "会员日专场", "夜宵专享", "早餐特惠",
         "周末放价", "品牌钜惠", "精选特卖", "新品尝鲜", "限时返场", "今日必抢", "人气推荐", "超值特惠"]
HOOKS_EN = ["FLASH SALE", "LIMITED TIME", "NEW ARRIVAL", "BIG SAVINGS", "FINAL SALE", "WEEKEND DEAL",
            "JUST DROPPED", "MEMBER DAY", "DAILY DEAL", "HOT RIGHT NOW", "EARLY ACCESS", "LAST CHANCE"]
CTAS = ["点击查看", "点击领券", "立即抢购", "马上抢", "去逛逛", "戳我查看详情", "点击预订", "立即下单",
        "点击报名", "去看看", "戳链接下单", "点击参与", "立即领取", "马上领取", "立即购买", "点击开通",
        "点击进入会场", "点击预约", "点击抢购", "立即预订", "戳我抢", "点击领取", "赶快去看看"]
CTAS_SOFT = ["来看看", "要不要去看看？", "等你来", "记得来", "来看看吧", "别错过", "去看看吧", "一起来试试",
             "给你留了一份", "记得来拿", "来看看有没有你喜欢的", "帮你留好了", "要不要回来看看？", "快去看看吧",
             "来看看吧，应该会喜欢", "先到先得哦", "等你来拿", "来看看今天的新品", "来看看有什么惊喜"]
CTAS_SMS = ["点击链接立即抢购", "点击链接领取", "戳链接马上抢", "立即点击抢购", "戳我查看详情", "点击查看详情",
            "立即下单", "马上抢购", "立即领取", "点击立即报名", "回复1立即预约", "回复1马上办理", "回复1咨询",
            "点击链接查看", "戳链接领取", "回复1报名", "点击链接预订", "复制链接到浏览器打开"]
FOOTERS = ["回TD退订", "回T退订", "退订回T", "回复TD退订", "拒收请回复R", "退订回TD", "回TD退订", "回复T退订"]
SIGNOFFS = ["回TD退订", "回T退订", "退订回T", "拒收请回复R"]
EMOJIS = ["🔥", "✨", "🎁", "🎉", "❤️", "⭐", "🛒", "😊", "👉", "📢", "⏰"]
OFFER_PATTERNS = [
    "{prod}低至{disc}折", "{prod}到手价{price}元", "{prod}直降{cut}元", "{full_off}",
    "{prod}第二件半价", "{prod}买一送一", "{prod}限时{price}元", "{prod}立减{cut}元",
    "{prod}低至{price}元", "{prod}仅需{price}元", "{prod}{disc}折起", "全场{disc}折起",
    "{prod}省{cut}元", "{prod}买{n}送{n2}", "满{full}减{off}", "{prod}第二份半价",
]
FULL_OFF_PAIRS = [("99", "10"), ("129", "15"), ("159", "20"), ("199", "20"), ("199", "30"), ("259", "30"),
                  ("299", "40"), ("399", "50"), ("499", "60"), ("599", "80"), ("999", "100"), ("1999", "200"),
                  ("2999", "300"), ("4999", "600")]
SPEND_REWARD_PAIRS = [("200", "50"), ("300", "100"), ("500", "200"), ("1000", "300"), ("2000", "500"),
                      ("3000", "800")]
PRICES = ["9.9", "19.9", "29.9", "39", "49", "59", "69", "79", "89", "99", "129", "159", "199", "259",
          "299", "399", "499", "599", "799", "999", "1299", "1999", "2999", "3999", "5999"]
CUTS = [10, 15, 20, 30, 50, 80, 100, 150, 200, 300, 500, 800, 1000]
DISCOUNTS = ["1.5", "2", "2.5", "3", "3.5", "4", "4.5", "5", "5.5", "6", "6.5", "7", "7.5", "8", "8.5", "9"]
NC = [2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30, 50]
GIFTS = ["蓝牙耳机", "香水小样", "护手霜", "帆布袋", "定制水杯", "洗漱包", "小样礼盒", "鼠标垫", "钥匙扣",
         "零食礼包", "旅行装", "面膜两片", "保温杯", "便携风扇", "数据线"]
SERVICE_TRIALS = ["口语课", "绘画课", "编程课", "瑜伽课", "健身体验", "洗牙服务", "肩颈按摩", "家政保洁",
                  "私教课", "书法课", "钢琴课", "烘焙课", "英语体验课", "考研规划课", "求职辅导"]
MEETING_TOPICS = ["季度复盘", "项目周会", "产品评审", "需求对齐", "月度总结", "客户方案讨论", "预算评审",
                  "技术分享", "年度规划", "上线准备会", "设计评审", "数据复盘", "招聘面试", "培训分享"]
WORK_TOPICS = ["年货节方案", "会员日活动", "优惠券模块", "新版首页", "支付流程", "推荐算法", "数据报表",
               "客户交付", "春季上新", "双11复盘", "品牌联名", "积分体系", "新用户引导", "内容审核"]
WORK_DOCS = ["预算表", "需求文档", "测试用例", "周报", "合同", "设计稿", "排期表", "复盘报告", "报价单",
             "会议纪要", "上线清单", "报价方案"]
DEPTS = ["市场部", "产品部", "运营部", "研发部", "设计部", "销售部", "人事部", "财务部", "客服部"]
JOBS = ["外卖骑手", "分拣员", "促销员", "客服专员", "门店店员", "仓库管理员", "司机", "保安", "数据标注员",
        "前端工程师", "产品经理", "运营专员", "会计", "设计师", "销售顾问", "行政助理", "电话客服", "家教",
        "摄影师助理", "咖啡师", "面包师", "理货员", "收银员", "幼教", "护理员"]
ROLES = ["医生", "老师", "经理", "师傅", "教练", "房东", "客户", "律师", "设计师", "HR", "店长"]
TOPICS = ["周末计划", "旅行安排", "生日聚会", "家庭聚餐", "项目进度", "搬家事宜", "孩子上学", "体检安排",
          "装修预算", "假期值班", "同学聚会", "买菜清单", "锻炼计划", "读书计划", "学车进度"]
HOTELS = ["海景房", "江景房", "亲子房", "大床房", "双床房", "温泉套房", "度假别墅", "花园房"]
COMMUNITIES = ["阳光花园", "翠湖湾", "锦绣城", "金桂苑", "星河湾", "春天里", "橡树湾", "翡翠城", "云栖里"]
SHOP_TYPES = ["甜品", "咖啡", "火锅", "烧烤", "面包", "花艺", "手作", "烘焙", "买手", "母婴", "宠物", "户外", "面馆", "茶饮"]
THINGS = ["快递", "护照", "证件", "体检报告", "干洗的衣服", "维修好的电脑", "预订的蛋糕", "钥匙", "发票", "教材"]
DAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日", "明天", "后天", "下周一", "下周三", "这周五", "周末", "今晚", "明晚"]
DAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "tomorrow", "this weekend"]
TIMES = ["今晚8点", "明晚7点半", "今天下午3点前", "明天上午10点", "本周五", "周六上午10点", "今晚24点前",
         "本周日", "明晚8点", "今天18点", "中午12点前", "今晚9点", "周日晚8点", "12月31日24点前", "明天中午12点",
         "今天下午6点前", "明天早上9点", "下午2点", "上午10点半", "今晚7点", "明早8点"]
TITLES = ["王牌精英", "至尊黑卡", "甜心宝贝", "超级玩家", "城市猎人", "音乐达人", "学习之星", "健康达人", "生活家"]
DATES = ["今天", "明天", "后天", "本周五", "本周六", "本周日", "下周一", "下周三", "本月底", "12月31日"]
SIZES = ["S", "M", "L", "XL", "均码", "36码", "37码", "38码", "39码", "40码", "41码", "42码"]
STORAGES = ["1T", "2T", "5T", "10T", "200G", "500G"]
COLORS = ["黑色", "白色", "米色", "蓝色", "粉色", "灰色", "绿色", "红色", "卡其色"]
FLAVORS = ["原味", "香草", "草莓", "抹茶", "巧克力", "焦糖", "海盐", "青提"]
BRANCHES = ["浦东支行", "朝阳支行", "西湖支行", "天河支行", "市南支行", "高新支行", "火车站支行"]
GIFT_ACTS = ["生日月", "周年庆", "会员日", "新客专享", "老友回归", "周末专享", "开学季", "暖冬回馈"]


def _choice(rng: random.Random, seq):
    return rng.choice(seq)


def _digits(rng: random.Random, n: int) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(n))


def _url(rng: random.Random) -> str:
    domains = ["u.example.com", "t.example.cn", "s.example.net", "m.example.com", "x.example.cn", "go.example.org"]
    path_letters = "abcdefghjkmnpqrstuvwxyz"
    path = "".join(rng.choice(path_letters + "0123456789") for _ in range(rng.randint(4, 9)))
    return f"https://{rng.choice(domains)}/{rng.choice(['p', 's', 'd', 'x', 'promo'])}_{path}"


def _marketing_pair(rng: random.Random):
    return rng.choice(FULL_OFF_PAIRS)


def _render(pattern: str, rng: random.Random, ctx: dict[str, Any]) -> str:
    return render(pattern, rng, ctx)


def _offer(rng: random.Random, ctx: dict[str, Any]) -> str:
    return _render(rng.choice(OFFER_PATTERNS), rng, ctx)


def _cta(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(CTAS)


def _cta_soft(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(CTAS_SOFT)


def _cta_sms(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(CTAS_SMS)


def _full_off(rng: random.Random, ctx: dict[str, Any]) -> str:
    full, off = rng.choice(FULL_OFF_PAIRS)
    return f"满{full}减{off}"


def _full(rng: random.Random, ctx: dict[str, Any]) -> str:
    full, off = rng.choice(FULL_OFF_PAIRS)
    return full


def _off(rng: random.Random, ctx: dict[str, Any]) -> str:
    full, off = rng.choice(FULL_OFF_PAIRS)
    return off


def _spend_reward(rng: random.Random, ctx: dict[str, Any]) -> str:
    a, b = rng.choice(SPEND_REWARD_PAIRS)
    return f"充{a}送{b}"


def _price(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(PRICES)


def _cut(rng: random.Random, ctx: dict[str, Any]) -> str:
    return str(rng.choice(CUTS))


def _disc(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(DISCOUNTS)


def _n(rng: random.Random, ctx: dict[str, Any]) -> str:
    return str(rng.choice(NC))


def _n2(rng: random.Random, ctx: dict[str, Any]) -> str:
    return str(rng.choice([1, 2, 3, 4, 5, 6]))


def _amount(rng: random.Random, ctx: dict[str, Any]) -> str:
    vals = [12.50, 18.00, 25.80, 36.50, 48.00, 59.90, 68.00, 86.50, 99.00, 128.00, 156.00, 188.00, 238.00,
            268.00, 326.00, 388.00, 458.00, 520.00, 666.00, 798.00, 999.00, 1280.00, 1500.00, 2368.50, 3280.00,
            3500.00, 5200.00, 8800.00, 12500.00, 15800.00]
    v = rng.choice(vals)
    return f"{v:,.2f}"


def _balance(rng: random.Random, ctx: dict[str, Any]) -> str:
    vals = [120.50, 356.80, 520.00, 1024.30, 2500.00, 3688.80, 5213.70, 8600.50, 12806.45, 23109.62, 36800.00,
            52000.00, 64213.70, 88900.00]
    v = rng.choice(vals)
    return f"{v:,.2f}"


def _usd(rng: random.Random, ctx: dict[str, Any]) -> str:
    vals = [12.40, 18.90, 24.50, 36.20, 54.20, 68.00, 89.99, 120.00, 156.00, 268.50, 520.00, 1200.00]
    v = rng.choice(vals)
    return f"{v:,.2f}"


def _last4(rng: random.Random, ctx: dict[str, Any]) -> str:
    return _digits(rng, 4)


def _code(rng: random.Random, ctx: dict[str, Any]) -> str:
    return _digits(rng, rng.choice([4, 5, 6]))


def _code_short(rng: random.Random, ctx: dict[str, Any]) -> str:
    return f"{rng.randint(1, 9)}-{rng.randint(1, 9)}-{rng.randint(1000, 9999)}"


def _date(rng: random.Random, ctx: dict[str, Any]) -> str:
    return f"{rng.randint(1, 12)}月{rng.randint(1, 28)}日"


def _md(rng: random.Random, ctx: dict[str, Any]) -> str:
    return f"{rng.randint(1, 12)}/{rng.randint(1, 28)}"


def _date_en(rng: random.Random, ctx: dict[str, Any]) -> str:
    return f"{rng.choice(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'])} {rng.randint(1, 28)}"


def _hhmm(rng: random.Random, ctx: dict[str, Any]) -> str:
    return f"{rng.randint(7, 22):02d}:{rng.choice(['00', '15', '20', '30', '40', '45'])}"


def _hhmm_later(rng: random.Random, ctx: dict[str, Any]) -> str:
    h = rng.randint(8, 21)
    h2 = min(23, h + rng.randint(1, 3))
    return f"{h:02d}:00-{h2:02d}:00"


def _time(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(TIMES)


def _day(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(DAYS)


def _dur(rng: random.Random, ctx: dict[str, Any]) -> str:
    return str(rng.choice([1, 2, 3, 5, 10, 15, 20, 30]))


def _title(rng: random.Random, ctx: dict[str, Any]) -> str:
    style = rng.random()
    if style < 0.55:
        return f"{ctx['brand']} "
    if style < 0.8:
        return f"{ctx['brand']}："
    return f"【{ctx['brand']}】"


def _title_en(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice([f"{ctx['brand']}: ", f"{ctx['brand']} - ", f"{ctx['brand']}:"])


def _sender(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(["钉钉", "飞书", "企业微信", "团队群", "项目群"])


def _phone(rng: random.Random, ctx: dict[str, Any]) -> str:
    return f"1{rng.choice('35789')}{_digits(rng, 9)}"


def _track(rng: random.Random, ctx: dict[str, Any]) -> str:
    return f"{rng.choice(['SF', 'YT', 'ZT', 'ST', 'YD', 'JD'])}{_digits(rng, 12)}"


def _track_digits(rng: random.Random, ctx: dict[str, Any]) -> str:
    return _digits(rng, 12)


def _house_cut(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(["5万", "8万", "10万", "12万", "15万", "20万", "25万", "30万"])


def _points(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(["100", "200", "500", "1000", "1280", "2000", "5000", "10000"])


def _month_day_zh(rng: random.Random, ctx: dict[str, Any]) -> str:
    return rng.choice(["3月8日", "5月20日", "6月18日", "8月18日", "9月1日", "10月1日", "11月11日", "12月12日", "1月1日", "12月31日"])


SLOTS: dict[str, Any] = {
    "hook": HOOKS, "hook_en": HOOKS_EN, "cta": _cta, "cta_soft": _cta_soft, "cta_sms": _cta_sms,
    "offer": _offer, "footer": FOOTERS, "signoff": SIGNOFFS, "emoji": EMOJIS, "url": lambda rng, ctx: _url(rng),
    "pay": ["180", "200", "220", "260", "300", "350", "400", "450", "500"],
    "full_off": _full_off, "full": _full, "off": _off, "spend_reward": _spend_reward,
    "price": _price, "cut": _cut, "disc": _disc, "pct": [5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90],
    "n": _n, "n2": _n2, "amount": _amount, "bal": _balance, "usd": _usd, "minpay": _amount,
    "last4": _last4, "last4b": _last4, "code": _code, "code_short": _code_short,
    "date": _date, "md": _md, "date_en": _date_en, "hhmm": _hhmm, "span": _hhmm_later,
    "time": _time, "day": _day, "day_en": DAYS_EN, "dur": _dur, "title": _title, "title_en": _title_en,
    "brand": lambda rng, ctx: ctx["brand"], "prod": lambda rng, ctx: ctx["prod"],
    "prod2": lambda rng, ctx: ctx["prod2"],
    "brand_en": lambda rng, ctx: ctx["brand_en"], "prod_en": lambda rng, ctx: ctx["prod_en"],
    "bank": BANK_NAMES, "bank_en": BANK_NAMES_EN, "carrier": CARRIERS, "courier": COURIERS,
    "courier_en": COURIERS_EN, "app": APPS, "bank_app": BANK_APPS, "city": CITIES, "city_en": CITIES_EN,
    "place": PLACES, "friend": FRIENDS, "contact": FRIENDS, "name": NAMES, "name_en": NAMES_EN,
    "merchant": MERCHANTS, "merchant_en": MERCHANTS_EN, "party": NAMES, "party2": NAMES,
    "product_en": PRODUCTS_EN, "gift": GIFTS, "trial": SERVICE_TRIALS, "topic": MEETING_TOPICS,
    "work_topic": WORK_TOPICS, "work_doc": WORK_DOCS, "dept": DEPTS, "job": JOBS, "role": ROLES,
    "chat_topic": TOPICS, "hotel": HOTELS, "community": COMMUNITIES, "shop_type": SHOP_TYPES,
    "thing": THINGS, "size": SIZES, "storage": STORAGES, "color": COLORS, "flavor": FLAVORS,
    "branch": BRANCHES, "gift_act": GIFT_ACTS, "tier": TITLES, "house_cut": _house_cut, "points": _points,
    "bill_day": _month_day_zh, "phone": _phone, "track": _track, "track_digits": _track_digits,
    "sender": _sender,
    # v3.1: pharmacy pickup notification slots
    "pharmacy_en": ["CVS Pharmacy", "Walgreens", "Rite Aid", "CVS Pharmacy", "Walgreens Pharmacy", "Rite Aid Pharmacy"],
    "us_street": ["42 Oak Avenue", "317 Elm Street", "88 Maple Road", "1250 Pine Boulevard", "9 Cedar Lane",
                  "640 Washington Avenue", "204 Lake Drive", "77 Sunset Boulevard", "315 River Road", "1500 Market Street"],
    # v3: content-update / streaming / schedule slots
    "group": ["周末徒步", "城市摄影", "夜跑打卡", "家常菜谱", "旧书交换", "阳台种植", "咖啡探店", "手账拼贴"],
    "stream": ["Netflix", "Hulu", "Disney+", "Prime Video", "Max", "Apple TV+", "Spotify", "YouTube Premium"],
    "show": ["The Morning Club", "River Lights", "Small Town", "Night Shift", "The Bake House", "Northbound", "Second Chances", "The Quiet Ward"],
    "episode": ["S3E1", "S5E4", "S2E7", "S7E10", "S1E2", "Season 4"],
    "weekday": ["周三", "周五", "周二", "周四", "周一", "周六"],
    "hot_topic": ["机器学习", "城市骑行", "家庭烘焙", "阳台种植", "旧书交换", "职场成长", "电影推荐", "旅行攻略", "睡眠健康", "读书笔记"],
    # English-specific number strings
    "num": lambda rng, ctx: str(rng.choice([2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 50, 80, 100, 120, 150, 200])),
    "num_small": lambda rng, ctx: str(rng.choice([2, 3, 4, 5, 6, 8, 10])),
    "num_k": lambda rng, ctx: rng.choice(["5,000", "8,000", "12,000", "15,000", "20,000", "30,000", "50,000"]),
    "price_en": lambda rng, ctx: rng.choice(["4.99", "6.99", "9.99", "12.99", "14.99", "19.99", "24.99", "29.99",
                                            "39.99", "49.99", "79.99", "89", "99", "129", "199", "299"]),
    "pct_en": lambda rng, ctx: str(rng.choice([10, 15, 20, 25, 30, 40, 50, 60, 70, 80])),
    "cut_en": lambda rng, ctx: str(rng.choice([5, 10, 15, 20, 25, 30, 50, 75, 100])),
    "full_en": lambda rng, ctx: str(rng.choice([25, 35, 50, 75, 100, 150])),
    "code_word": lambda rng, ctx: f"{rng.choice(['SAVE', 'WELCOME', 'VIP', 'HELLO', 'FRIEND', 'SPRING'])}{rng.choice([10, 15, 20, 25, 30, 50])}",
    "miles": lambda rng, ctx: str(rng.choice([1, 2, 3, 5, 8, 10])),
    "streak": lambda rng, ctx: str(rng.choice([3, 5, 7, 10, 14, 21, 30, 50, 100])),
    "year": lambda rng, ctx: str(rng.choice([2021, 2022, 2023, 2024, 2025])),
    "month": lambda rng, ctx: str(rng.randint(1, 12)),
    "year_num": lambda rng, ctx: str(rng.randint(2019, 2025)),
}

INLINE_RE = re.compile(r"\{([^{}|]*(?:\|[^{}|]*)+)\}")
NAMED_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


def _slot(name: str, rng: random.Random, ctx: dict[str, Any]) -> str:
    if name not in SLOTS:
        raise KeyError(f"unknown slot {{{name}}}")
    val = SLOTS[name]
    if callable(val):
        val = val(rng, ctx)
    elif isinstance(val, list):
        val = rng.choice(val)
    return str(val)


def render(template: str, rng: random.Random, ctx: dict[str, Any]) -> str:
    text = INLINE_RE.sub(lambda m: rng.choice(m.group(1).split("|")), template)
    text = NAMED_RE.sub(lambda m: _slot(m.group(1), rng, ctx), text)
    return re.sub(r"[ \t]+", " ", text).strip()


def make_context(rng: random.Random, vertical_keys: tuple[str, ...]) -> dict[str, Any]:
    """Sample one coherent vertical brand/product context."""
    vkey = rng.choice(vertical_keys)
    v = VERTICALS[vkey]
    brand = rng.choice(v["brands"])
    products = v["products"]
    if len(products) >= 2:
        prod, prod2 = rng.sample(products, 2)
    else:
        prod = prod2 = products[0]
    brand_en = rng.choice(v.get("brands_en", v["brands"]))
    prod_en_pool = v.get("products_en", [])
    prod_en = rng.choice(prod_en_pool) if prod_en_pool else rng.choice(PRODUCTS_EN)
    return {
        "vkey": vkey, "brand": brand, "prod": prod, "prod2": prod2,
        "brand_en": brand_en, "prod_en": prod_en,
    }
