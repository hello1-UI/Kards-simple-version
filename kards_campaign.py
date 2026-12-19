# -*- coding: utf-8 -*-
"""战役模式 —— 12 场二战经典战役（纯数据模块，无 I/O / 无 tkinter / 无网络）。

设计要点
--------
· 每场战役有：名称、时间、交战双方、简要结果、历史意义（zh/en/ja 三语言）。
· 玩家进入战役时二选一：**进攻** 或 **防守**，扮演交战双方之一；对手恒为 AI。
· 卡组固定：每方一套写死的卡组（|进攻|防守|各一份），用卡名列表表达，不随机、
  不受玩家卡组影响。`build_campaign_deck()` 把名字解析成卡牌对象。
· 解锁规则（账号级、永久，规则见 kards_account）：
    达到 15 段 → 免费永久开启；否则花 38 钻立即开启，日后达到 15 段自动退还。
    一经开启，永不再关闭（与赛季/掉段无关）。

数据来源：用户提供的战役表；翻译为直译，保持简洁。
"""

# 段位门槛：tier 数字越小越高（25 最低、1 最高）。15 段 = tier <= 15。
UNLOCK_TIER = 15
# 提前开启价（钻石），达到 UNLOCK_TIER 后一次性退还。
UNLOCK_DIAMONDS = 38

# ---------------------------------------------------------------- 战役数据
# 每条：id / 三语言字段 / attacker(进攻方阵营名,游戏内国家) / defender(防守方阵营名)
# attacker_cards / defender_cards：固定卡组（卡名 × 张数），39 张 + 总部卡。
# 游戏内只有 5 个主国（德国/苏联/美国/英国/日本）有总部卡，历史交战方就近映射。

CAMPAIGNS = [
    {
        "id": "poland",
        "name": {"zh": "波兰战役", "en": "Invasion of Poland", "ja": "ポーランド侵攻"},
        "date": {"zh": "1939.9", "en": "Sep 1939", "ja": "1939.9"},
        "sides": {"zh": "德国、苏联 VS 波兰", "en": "Germany & USSR vs Poland",
                  "ja": "ドイツ・ソ連 vs ポーランド"},
        "result": {"zh": "波兰迅速沦陷", "en": "Poland fell swiftly",
                   "ja": "ポーランドは急速に陥落"},
        "significance": {"zh": "二战全面爆发", "en": "WWII broke out in full",
                         "ja": "第二次世界大戦が全面化"},
        "attacker": "德国", "defender": "苏联",
        "attacker_cards": {
            "第一步兵团": 4,
            "第18步兵团": 4,
            "三号突击炮": 4,
            "Bf-109战斗机": 3,
            "斯图卡俯冲轰炸机": 3,
            "四号坦克": 2,
            "闪电战": 2,
            "反坦克炮": 2,
            "88毫米炮": 2,
        },
        "defender_cards": {
            "步兵第 89 团": 4,
            "近卫步兵": 4,
            "T-70": 3,
            "波波沙冲锋队": 3,
            "动员兵": 3,
            "总攻命令": 2,
            "T-34坦克": 2,
        },
    },
    {
        "id": "dunkirk",
        "name": {"zh": "敦刻尔克大撤退", "en": "Dunkirk Evacuation", "ja": "ダンケルクの撤退"},
        "date": {"zh": "1940.5–6", "en": "May–Jun 1940", "ja": "1940.5–6"},
        "sides": {"zh": "德 VS 英法联军", "en": "Germany vs British & French",
                  "ja": "ドイツ vs 英仏連合軍"},
        "result": {"zh": "英法主力成功撤离", "en": "Allied main force evacuated",
                   "ja": "連合軍主力は撤退に成功"},
        "significance": {"zh": "保存大量盟军有生力量", "en": "Saved much of the Allied strength",
                         "ja": "連合軍の戦力を温存"},
        "attacker": "德国", "defender": "英国",
        "attacker_cards": {
            "第一步兵团": 3,
            "三号突击炮": 4,
            "Bf-109战斗机": 4,
            "斯图卡俯冲轰炸机": 4,
            "第 3 空降猎兵团": 3,
            "四号坦克": 2,
            "闪电战": 2,
            "反坦克炮": 2,
            "88毫米炮": 2,
        },
        "defender_cards": {
            "第 5 伞兵旅": 4,
            "本土防卫军": 3,
            "喷火战斗机": 4,
            "2 磅炮": 3,
            "丘吉尔坦克": 2,
            "战地医疗": 2,
            "战术撤退": 3,
            "特种空勤团": 2,
        },
    },
    {
        "id": "britain",
        "name": {"zh": "不列颠之战", "en": "Battle of Britain", "ja": "イギリス空戦"},
        "date": {"zh": "1940.7–10", "en": "Jul–Oct 1940", "ja": "1940.7–10"},
        "sides": {"zh": "德 VS 英国", "en": "Germany vs Britain", "ja": "ドイツ vs イギリス"},
        "result": {"zh": "英国获胜", "en": "British victory", "ja": "イギリスの勝利"},
        "significance": {"zh": "德国海狮计划破产", "en": "Operation Sea Lion collapsed",
                         "ja": "シーライオン作戦は破綻"},
        "attacker": "德国", "defender": "英国",
        "attacker_cards": {
            "Bf-109战斗机": 6,
            "斯图卡俯冲轰炸机": 5,
            "空中闪击": 3,
            "第 3 空降猎兵团": 3,
            "Fw 190A 百舌鸟": 3,
            "88毫米炮": 3,
            "闪电战": 2,
            "反坦克炮": 2,
        },
        "defender_cards": {
            "喷火战斗机": 6,
            "喷火 Mk II": 4,
            "本土防卫军": 3,
            "25 磅炮": 3,
            "战地医疗": 3,
            "皇家海军炮击": 2,
            "暴风 Mk V": 2,
            "战术撤退": 2,
        },
    },
    {
        "id": "moscow",
        "name": {"zh": "莫斯科保卫战", "en": "Battle of Moscow", "ja": "モスクワの戦い"},
        "date": {"zh": "1941.9–1942.1", "en": "Sep 1941–Jan 1942", "ja": "1941.9–1942.1"},
        "sides": {"zh": "德 VS 苏联", "en": "Germany vs USSR", "ja": "ドイツ vs ソ連"},
        "result": {"zh": "苏军击退德军", "en": "Soviets repelled the Germans",
                   "ja": "ソ連軍がドイツ軍を撃退"},
        "significance": {"zh": "打破德军不可战胜的神话", "en": "Shattered the myth of German invincibility",
                         "ja": "ドイツ軍無敵の神話を打ち破る"},
        "attacker": "德国", "defender": "苏联",
        "attacker_cards": {
            "第一步兵团": 4,
            "第18步兵团": 4,
            "第102掷弹兵团": 4,
            "三号突击炮": 4,
            "四号坦克": 4,
            "斯图卡俯冲轰炸机": 3,
            "Bf-109战斗机": 3,
            "闪电战": 2,
            "反坦克炮": 3,
            "88毫米炮": 2,
        },
        "defender_cards": {
            "步兵第 89 团": 4,
            "动员兵": 4,
            "近卫步兵": 4,
            "T-34坦克": 4,
            "喀秋莎": 3,
            "伊尔-2攻击机": 3,
            "冬季战争": 2,
            "为了祖国": 2,
        },
    },
    {
        "id": "pearlharbor",
        "name": {"zh": "偷袭珍珠港", "en": "Attack on Pearl Harbor", "ja": "真珠湾攻撃"},
        "date": {"zh": "1941.12", "en": "Dec 1941", "ja": "1941.12"},
        "sides": {"zh": "日本 VS 美国", "en": "Japan vs USA", "ja": "日本 vs アメリカ"},
        "result": {"zh": "美国太平洋舰队遭重创", "en": "US Pacific Fleet crippled",
                   "ja": "米太平洋艦隊は大打撃"},
        "significance": {"zh": "太平洋战争爆发，美国参战", "en": "Pacific War began; USA entered the war",
                         "ja": "太平洋戦争勃発、アメリカ参戦"},
        "attacker": "日本", "defender": "美国",
        "attacker_cards": {
            "虎！虎！虎！": 3,
            "D3A1 九九舰爆": 4,
            "零式战斗机": 4,
            "九七式坦克": 3,
            "神风特攻队": 3,
            "海军特别陆战队": 3,
            "大和号战列舰": 1,
            "九零式野战炮": 3,
            "步兵联队": 3,
        },
        "defender_cards": {
            "第 7 步兵团": 4,
            "伞兵连": 3,
            "F4F-3 野猫": 4,
            "谢尔曼坦克": 3,
            "步兵增援": 2,
            "防空火力": 2,
            "动员": 2,
            "M7 牧师": 2,
            "第 32 步兵团": 3,
        },
    },
    {
        "id": "midway",
        "name": {"zh": "中途岛海战", "en": "Battle of Midway", "ja": "ミッドウェー海戦"},
        "date": {"zh": "1942.6", "en": "Jun 1942", "ja": "1942.6"},
        "sides": {"zh": "日本 VS 美国", "en": "Japan vs USA", "ja": "日本 vs アメリカ"},
        "result": {"zh": "美军大胜，日军航母损失惨重", "en": "Decisive US win; Japanese carriers lost",
                   "ja": "米軍の大勝、日本空母は壊滅"},
        "significance": {"zh": "太平洋战场转折点", "en": "Turning point in the Pacific",
                         "ja": "太平洋戦線の転換点"},
        "attacker": "日本", "defender": "美国",
        "attacker_cards": {
            "D3A1 九九舰爆": 4,
            "D4Y 彗星舰爆": 3,
            "零式战斗机": 5,
            "九七式坦克": 3,
            "神风特攻队": 3,
            "B6N 天山舰攻": 3,
            "舰炮支援": 2,
            "步兵联队": 3,
            "九零式野战炮": 3,
        },
        "defender_cards": {
            "F4F-3 野猫": 4,
            "P-38 闪电": 3,
            "谢尔曼坦克": 4,
            "海军陆战队": 3,
            "防空火力": 2,
            "步兵增援": 2,
            "动员": 2,
            "TBF-1 复仇者": 2,
            "第 7 步兵团": 3,
        },
    },
    {
        "id": "elalamein",
        "name": {"zh": "阿拉曼战役", "en": "Battle of El Alamein", "ja": "エル・アラメインの戦い"},
        "date": {"zh": "1942.10–11", "en": "Oct–Nov 1942", "ja": "1942.10–11"},
        "sides": {"zh": "德意联军 VS 英军", "en": "German-Italian vs British",
                  "ja": "独伊連合軍 vs イギリス軍"},
        "result": {"zh": "英军取胜", "en": "British victory", "ja": "イギリス軍の勝利"},
        "significance": {"zh": "北非战场转折点", "en": "Turning point in North Africa",
                         "ja": "北アフリカ戦線の転換点"},
        "attacker": "德国", "defender": "英国",
        "attacker_cards": {
            "第一步兵团": 3,
            "第 3 空降猎兵团": 4,
            "三号突击炮": 4,
            "四号坦克": 4,
            "88毫米炮": 4,
            "斯图卡俯冲轰炸机": 3,
            "闪电战": 2,
            "反坦克炮": 3,
            "第361非洲兵团": 3,
            "黑衫军": 2,
        },
        "defender_cards": {
            "第 5 伞兵旅": 3,
            "廓尔喀步枪团": 3,
            "长程沙漠群": 3,
            "第25澳新营": 3,
            "25 磅炮": 3,
            "克伦威尔坦克": 3,
            "喷火战斗机": 3,
            "RAAF飓风": 2,
            "战地医疗": 2,
            "租借法案": 2,
        },
    },
    {
        "id": "stalingrad",
        "name": {"zh": "斯大林格勒战役", "en": "Battle of Stalingrad", "ja": "スターリングラードの戦い"},
        "date": {"zh": "1942.7–1943.2", "en": "Jul 1942–Feb 1943", "ja": "1942.7–1943.2"},
        "sides": {"zh": "德 VS 苏联", "en": "Germany vs USSR", "ja": "ドイツ vs ソ連"},
        "result": {"zh": "苏军全歼德军主力", "en": "Soviets annihilated the German main force",
                   "ja": "ソ連軍がドイツ軍主力を全滅"},
        "significance": {"zh": "整个二战最重要转折点", "en": "The decisive turning point of WWII",
                         "ja": "第二次世界大戦最大の転換点"},
        "attacker": "德国", "defender": "苏联",
        "attacker_cards": {
            "第一步兵团": 5,
            "第102掷弹兵团": 5,
            "第18步兵团": 4,
            "三号突击炮": 4,
            "四号坦克": 4,
            "88毫米炮": 3,
            "斯图卡俯冲轰炸机": 3,
            "闪电战": 2,
            "反坦克炮": 3,
            "虎式坦克": 1,
        },
        "defender_cards": {
            "步兵第 89 团": 5,
            "动员兵": 5,
            "近卫步兵": 5,
            "波波沙冲锋队": 4,
            "T-34坦克": 4,
            "喀秋莎": 3,
            "伊尔-2攻击机": 3,
            "为了祖国": 2,
            "IS-2重型坦克": 1,
        },
    },
    {
        "id": "kursk",
        "name": {"zh": "库尔斯克会战", "en": "Battle of Kursk", "ja": "クルスクの戦い"},
        "date": {"zh": "1943.7–8", "en": "Jul–Aug 1943", "ja": "1943.7–8"},
        "sides": {"zh": "德 VS 苏联", "en": "Germany vs USSR", "ja": "ドイツ vs ソ連"},
        "result": {"zh": "苏军获胜", "en": "Soviet victory", "ja": "ソ連軍の勝利"},
        "significance": {"zh": "东线主动权彻底转入苏军手中", "en": "Eastern Front initiative passed to the Soviets",
                         "ja": "東部戦線の主導権はソ連軍へ"},
        "attacker": "德国", "defender": "苏联",
        "attacker_cards": {
            "四号坦克": 5,
            "豹式坦克 G 型": 3,
            "虎式坦克": 2,
            "三号突击炮": 4,
            "第14装甲掷弹兵团": 3,
            "88毫米炮": 4,
            "斯图卡俯冲轰炸机": 3,
            "闪电战": 2,
            "反坦克炮": 3,
            "第一步兵团": 3,
        },
        "defender_cards": {
            "T-34坦克": 5,
            "IS-2重型坦克": 2,
            "步兵第 89 团": 4,
            "近卫步兵": 4,
            "喀秋莎": 4,
            "伊尔-2攻击机": 3,
            "ISU-152": 2,
            "动员兵": 4,
        },
    },
    {
        "id": "normandy",
        "name": {"zh": "诺曼底登陆", "en": "Normandy Landings", "ja": "ノルマンディー上陸作戦"},
        "date": {"zh": "1944.6", "en": "Jun 1944", "ja": "1944.6"},
        "sides": {"zh": "美英等同盟 VS 德国", "en": "Allies vs Germany", "ja": "連合軍 vs ドイツ"},
        "result": {"zh": "盟军成功登陆法国", "en": "Allies landed in France",
                   "ja": "連合軍はフランスに上陸"},
        "significance": {"zh": "开辟欧洲第二战场", "en": "Opened the Second Front in Europe",
                         "ja": "ヨーロッパ第二戦線を開設"},
        "attacker": "美国", "defender": "德国",
        "attacker_cards": {
            "游骑兵": 5,
            "第 7 步兵团": 4,
            "伞兵连": 3,
            "海军陆战队": 3,
            "谢尔曼坦克": 4,
            "M4A3E8": 2,
            "P-51野马": 4,
            "防空火力": 2,
            "动员": 2,
            "远程榴弹炮": 2,
        },
        "defender_cards": {
            "第一步兵团": 4,
            "第102掷弹兵团": 4,
            "四号坦克": 4,
            "88毫米炮": 4,
            "三号突击炮": 3,
            "豹式坦克 G 型": 2,
            "反坦克炮": 3,
            "闪电战": 2,
            "第 3 空降猎兵团": 3,
        },
    },
    {
        "id": "berlin",
        "name": {"zh": "柏林战役", "en": "Battle of Berlin", "ja": "ベルリンの戦い"},
        "date": {"zh": "1945.4–5", "en": "Apr–May 1945", "ja": "1945.4–5"},
        "sides": {"zh": "苏联 VS 德国", "en": "USSR vs Germany", "ja": "ソ連 vs ドイツ"},
        "result": {"zh": "苏军攻占柏林", "en": "Soviets captured Berlin",
                   "ja": "ソ連軍がベルリンを占領"},
        "significance": {"zh": "欧洲战事结束", "en": "End of the war in Europe",
                         "ja": "ヨーロッパの戦闘は終結"},
        "attacker": "苏联", "defender": "德国",
        "attacker_cards": {
            "IS-2重型坦克": 3,
            "T-34坦克": 5,
            "步兵第 89 团": 5,
            "近卫步兵": 5,
            "喀秋莎": 4,
            "伊尔-2攻击机": 4,
            "ISU-152": 2,
            "动员兵": 4,
            "冬季攻势": 1,
        },
        "defender_cards": {
            "第一步兵团": 5,
            "第102掷弹兵团": 4,
            "四号坦克": 4,
            "88毫米炮": 4,
            "三号突击炮": 3,
            "反坦克炮": 3,
            "虎式坦克": 2,
            "闪电战": 2,
            "第 8 空降猎兵团": 1,
        },
    },
    {
        "id": "okinawa",
        "name": {"zh": "冲绳战役", "en": "Battle of Okinawa", "ja": "沖縄戦"},
        "date": {"zh": "1945.4–6", "en": "Apr–Jun 1945", "ja": "1945.4–6"},
        "sides": {"zh": "日本 VS 美军", "en": "Japan vs US forces", "ja": "日本 vs アメリカ軍"},
        "result": {"zh": "美军取胜", "en": "American victory", "ja": "アメリカ軍の勝利"},
        "significance": {"zh": "太平洋最后大规模岛屿攻坚战", "en": "Last major island assault in the Pacific",
                         "ja": "太平洋最後の大規模島嶼攻撃戦"},
        "attacker": "美国", "defender": "日本",
        "attacker_cards": {
            "海军陆战队": 5,
            "游骑兵": 4,
            "第 7 步兵团": 4,
            "谢尔曼坦克": 4,
            "P-51野马": 4,
            "M4A3E8": 2,
            "TBF-1 复仇者": 2,
            "防空火力": 2,
            "动员": 2,
            "远程榴弹炮": 2,
        },
        "defender_cards": {
            "零式战斗机": 5,
            "九七式坦克": 4,
            "神风特攻队": 4,
            "步兵联队": 4,
            "海军特别陆战队": 3,
            "大和号战列舰": 1,
            "九零式野战炮": 3,
            "万岁冲锋": 2,
            "九五式轻战车": 3,
        },
    },
]

_BY_ID = {c["id"]: c for c in CAMPAIGNS}


def get(cid):
    """按 id 取战役数据，找不到返回 None。"""
    return _BY_ID.get(cid)


def field(cid, key, lang="zh"):
    """取某战役的三语言字段；缺语言回退中文。"""
    c = _BY_ID.get(cid)
    if c is None:
        return ""
    v = c.get(key)
    if isinstance(v, dict):
        return v.get(lang) or v.get("zh") or ""
    return v or ""


def nation_of(cid, role):
    """返回该方在游戏内的国家（用于总部卡/卡池）。role: 'attacker'/'defender'。"""
    c = _BY_ID.get(cid) or {}
    return c.get(role, "德国")


def build_campaign_deck(cid, role, db):
    """把固定卡组的名字列表解析成卡牌对象列表（39 张）。

    名字写错的卡会被跳过；若不足 39 张，用 build_deck 的同国随机卡补齐，
    保证永远能开出合法对局（不因数据笔误导致开局失败）。
    """
    import random as _random
    import kards_engine as core

    c = _BY_ID.get(cid) or {}
    nation = nation_of(cid, role)
    spec = c.get(role + "_cards") or {}
    deck = []
    for name, n in spec.items():
        card = db.get(name)
        if card is None:
            continue
        for _ in range(int(n)):
            deck.append(card)
    # 补齐到 DECK_SIZE：**确定性**（按 费用/名字 排序循环取），绝不用随机，
    # 保证同一战役的卡组每次开局完全一致。忽略单卡上限：战役配置允许定制。
    if len(deck) < core.DECK_SIZE:
        have = {card.name for card in deck}
        pool = core.allowed_cards(nation, db)
        while len(deck) < core.DECK_SIZE:
            added = False
            for card in pool:
                if card.name not in have:
                    deck.append(card)
                    have.add(card.name)
                    added = True
                    if len(deck) >= core.DECK_SIZE:
                        break
            if not added:      # 卡池全部用尽仍不足：允许重复低费卡兜底
                for card in pool[:core.DECK_SIZE]:
                    if len(deck) >= core.DECK_SIZE:
                        break
                    deck.append(card)
                break
    elif len(deck) > core.DECK_SIZE:
        deck = deck[:core.DECK_SIZE]
    return deck


def summary(cid, lang="zh"):
    """给测试/日志用的简短中文摘要。"""
    return "{}｜{}｜{}｜{}｜{}".format(
        field(cid, "name", lang), field(cid, "date", lang),
        field(cid, "sides", lang), field(cid, "result", lang),
        field(cid, "significance", lang))
