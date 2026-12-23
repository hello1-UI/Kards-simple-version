# -*- coding: utf-8 -*-
"""卡组分享码：把一套卡组压成一段可粘贴的文本（纯逻辑，无 GUI）。

格式
--------------------------------------------------------------------------
    KARDS1-<base64url( zlib( json {"n": 国家, "c": {卡名: 张数}} ) )>

· 前缀 `KARDS1-` 用来和原版「卡牌清单」导入文本区分（导入框两种都认）。
· 卡名用游戏内的规范中文名（数据口径，与界面语言无关），不依赖卡库顺序，
  以后增删卡牌也不会错位；zlib 压缩 + base64url（去掉 `=` 填充）。
· 解码容错：丢掉未知卡名（跨版本新卡）、张数夹到单卡上限（clamp_counts）、
  国家不在五个主国里直接报错；张数非正数的条目忽略。
· `extract_code()` 能从一整段聊天文字里把分享码抠出来，方便直接粘贴。
"""
import base64
import json
import zlib

import kards_engine as core

PREFIX = "KARDS1-"

# 卡牌编号表（分享码里的下标就是这张表的位置）。
# ⚠ 只允许在末尾追加新卡，已有序号不能变，否则旧分享码会解出错卡。
CARD_TABLE = (
    "Bf-109战斗机", "四号坦克", "88毫米炮", "三号突击炮", "追猎者坦克歼击车", "斯图卡俯冲轰炸机", "虎式坦克", "闪电战",
    "反坦克炮", "动员兵", "波波沙冲锋队", "近卫步兵", "拉-7战斗机", "T-34坦克", "惩戒营", "SU-85坦克歼击车",
    "伊尔-2攻击机", "喀秋莎", "IS-2重型坦克", "为了祖国", "游骑兵", "伞兵连", "海军陆战队", "谢尔曼坦克",
    "P-51野马", "M10狼獾", "远程榴弹炮", "M4A3E8", "B-17空中堡垒", "步兵增援", "防空火力", "本土防卫军",
    "特种空勤团", "廓尔喀步枪团", "喷火战斗机", "克伦威尔坦克", "德哈维兰蚊式", "丘吉尔坦克", "兰开斯特轰炸机", "战地医疗",
    "皇家海军炮击", "总动员", "战术欺骗", "步兵联队", "九五式轻战车", "丛林渗透队", "零式战斗机", "海军特别陆战队",
    "隼式战斗机", "九七式坦克", "神风特攻队", "大和号战列舰", "万岁冲锋", "舰炮支援", "黑衫军", "M13/40坦克",
    "意大利炮兵团", "炮火准备", "山地伏击", "殖民步兵", "索玛S35", "抵抗网络", "地下抵抗", "波兰枪骑兵",
    "华沙守军", "翼骑兵冲锋", "华沙战士", "长程沙漠群", "第25澳新营", "RAAF飓风", "澳新风暴", "澳新军团精神",
    "滩头阵地", "Pak36反坦克炮", "二号坦克 C 型", "第 4 先锋营", "35(t)指挥车", "亨舍尔 Hs 123", "第 104 装甲掷弹兵团", "第 3 空降猎兵团",
    "第 8 空降猎兵团", "150毫米榴弹炮", "Fw 200 秃鹰", "三号坦克 G 型", "三号突击炮 G 型", "四号突击炮", "第 980 国民掷弹兵团", "BF 109E-7 热带型",
    "三号坦克 H 型", "斯图卡 B2", "第 81 步兵团", "第一步兵团", "第102掷弹兵团", "第158补给营", "第18步兵团", "第28猎兵团",
    "第30步兵团", "第432步兵团", "第56猎兵团", "第738猎兵团", "第95山地工兵营", "卡茨曼团", "山地人营", "第1097国民掷弹兵团",
    "第141山地猎兵团", "第15侦察营", "第22步兵团", "第27燧发枪兵团", "第36摩托化步兵营", "第50步兵团", "第59装甲掷弹兵团", "第62步兵团",
    "第64装甲掷弹兵团", "第74装甲掷弹兵团", "第87掷弹兵团", "第957国民掷弹兵团", "第96步兵团", "库尔马克侦察营", "第101步兵团", "第13山地猎兵团",
    "第136山地猎兵团", "第14装甲掷弹兵团", "第3装甲掷弹兵团", "第304装甲掷弹兵团", "第33装甲掷弹兵团", "第342燧发枪兵营", "第361非洲兵团", "第39装甲掷弹兵团",
    "第4空降猎兵团", "第5装甲掷弹兵团", "第989步兵团", "统帅堂装甲掷弹兵师", "蓝色军团", "溃军", "生产", "爆破",
    "计划", "105毫米轻型榴弹炮", "容克 Ju 88 A", "豹式坦克 G 型", "Fw 190A 百舌鸟", "Me 410 大黄蜂", "BP-42 装甲列车", "步兵第 554 团",
    "步兵第 89 团", "海军步兵第 6 旅", "T-70", "伊-15 海鸥", "步兵第 456 团", "海军陆战队第 2 营", "雅克-7", "佩-2",
    "摩托化步兵第 15 团", "步兵第 35 团", "步兵第 84 团", "T-60", "步兵第 1005 团", "近卫步兵第 1 团", "雅克-3", "BP-43 装甲列车",
    "日托米尔第 71 团", "步兵第 461 团", "米格-3", "KV-1 1939", "海军步兵第 83 旅", "ISU-152", "步兵第 756 团", "M8 灰狗",
    "第 32 步兵团", "F4F-3 野猫", "T19 榴弹炮", "第 99 步兵营", "A-20 浩劫", "M18 地狱猫", "M7 牧师", "德州第 1 步兵团",
    "第 332 工兵团", "A-24 女妖", "P-38 闪电", "第 106 军需连", "第 7 步兵团", "A-26 入侵者", "F4U-1C 海盗", "P-61 黑寡妇",
    "A-36 阿帕齐", "加州第 2 步兵团", "TBF-1 复仇者", "第 5 伞兵旅", "剑鱼 Mk I", "2 磅炮", "水牛 Mk I", "青花鱼 Mk I",
    "P-40 小鹰", "冷溪近卫团", "瓦伦丁 Mk III", "阿盖尔郡高地人团", "25 磅炮", "台风 Mk IB", "喷火 Mk II", "第 22 卫队旅",
    "M4 萤火虫", "因尼斯基林燧发枪团", "皇家西肯特郡团", "A34 彗星", "斯特林 Mk I S3", "9.2英寸岸防炮", "暴风 Mk V", "九三式装甲车",
    "姬路联队", "福山自行车联队", "静冈联队", "D3A1 九九舰爆", "Ki-51 九九轻爆", "八八式高射炮", "秋田联队", "D4Y 彗星舰爆",
    "九七式改中战车", "水户联队", "鹿儿岛联队", "Ki-21 九七重爆", "M6A1 晴岚特攻", "九零式野战炮", "B6N 天山舰攻", "Ki-61 三式战 飞燕",
    "三式中战车", "大阪联队", "Ki-61 三式战改 飞燕", "菲亚特 C.R.42", "萨伏依骑兵团", "马基 C.202", "SM.79 食雀鹰", "第 73 步兵团",
    "75毫米野战炮", "莫拉纳 M.S.406", "第 2 旅", "PZL P.7", "西里西亚第 74 步兵团", "飓风 PL", "伊尔-2M PL", "冬季战争",
    "总参二局", "总攻命令", "战术撤退", "突然袭击", "虎！虎！虎！", "空中闪击", "HX 175 护航队", "致命一击",
    "死神降临", "动员", "租借法案", "冬季攻势", "俾斯麦号", "勃兰登堡部队", "无线电干扰", "策反行动",
    "情报侦察", "波兰流亡军团", "第1战斗群", "第13步兵团", "洛塔组织", "西苏精神",
)
_INDEX = {n: i for i, n in enumerate(CARD_TABLE)}

_B64_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


def _b36(n, width=2):
    chars = "0123456789abcdefghijklmnopqrstuvwxyz"
    n = max(0, int(n))
    out = ""
    while n:
        out = chars[n % 36] + out
        n //= 36
    return out.rjust(width, "0")[-width:] if width else out


def _unb36(txt):
    return int(txt, 36)


def encode(nation, counts):
    """{卡名: 张数} + 主国 → 分享码字符串。

    卡牌用 CARD_TABLE 下标表示（2 位 36 进制）+ 张数（1 位 36 进制），
    30 张左右的卡组压成 ~200 字符；表里没有的新卡退回原名写进 x 字段。
    """
    parts, extra = [], {}
    for name, n in (counts or {}).items():
        try:
            n = int(n)
        except (TypeError, ValueError):
            continue
        if n <= 0:
            continue
        idx = _INDEX.get(name)
        if idx is None:
            extra[str(name)] = n
        else:
            parts.append(_b36(idx, 2) + _b36(min(n, 35), 1))
    parts.sort()
    payload = {"n": str(nation or ""), "c": "".join(parts)}
    if extra:
        payload["x"] = extra
    raw = json.dumps(payload, ensure_ascii=False,
                     separators=(",", ":")).encode("utf-8")
    body = base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii")
    return PREFIX + body.rstrip("=")


def extract_code(text):
    """从任意文本里找出一个分享码（没有返回空串）。"""
    if not text:
        return ""
    s = str(text)
    i = s.find(PREFIX)
    if i < 0:
        return ""
    tail = s[i:]
    j = len(PREFIX)
    while j < len(tail) and tail[j] in _B64_CHARS:
        j += 1
    return tail[:j]


def decode(code, db=None):
    """分享码 → (nation, counts, err_key)。

    err_key 为 None 表示成功；否则 ∈
      deckcode_err_format  不是分享码 / 前缀不对
      deckcode_err_corrupt 数据损坏（base64 / zlib / JSON 解不开）
      deckcode_err_nation  国家不合法
      deckcode_err_empty   没有任何可用卡牌
    """
    db = db if db is not None else core.card_database()
    text = extract_code(code) or str(code or "").strip()
    if not text.startswith(PREFIX):
        return None, None, "deckcode_err_format"
    body = text[len(PREFIX):]
    if not body:
        return None, None, "deckcode_err_corrupt"
    try:
        pad = "=" * (-len(body) % 4)
        raw = zlib.decompress(base64.urlsafe_b64decode(body + pad))
        payload = json.loads(raw.decode("utf-8"))
    except Exception:                              # noqa: BLE001
        return None, None, "deckcode_err_corrupt"
    if not isinstance(payload, dict):
        return None, None, "deckcode_err_corrupt"
    nation = payload.get("n")
    if nation not in getattr(core, "HQ_CARDS", {}):
        return None, None, "deckcode_err_nation"
    cards = payload.get("c")
    counts = {}
    if isinstance(cards, str):                     # 新格式：压缩后的下标串
        if len(cards) % 3:
            return None, None, "deckcode_err_corrupt"
        try:
            for i in range(0, len(cards), 3):
                idx = _unb36(cards[i:i + 2])
                cnt = _unb36(cards[i + 2])
                if idx >= len(CARD_TABLE) or cnt <= 0:
                    continue
                name = CARD_TABLE[idx]
                if name in db:
                    counts[name] = min(9, counts.get(name, 0) + cnt)
        except ValueError:
            return None, None, "deckcode_err_corrupt"
    elif isinstance(cards, dict):                  # 兼容：早期 {"卡名": 张数} 载荷
        for name, n in cards.items():
            if not isinstance(name, str) or name not in db:
                continue
            try:
                n = int(n)
            except (TypeError, ValueError):
                continue
            if n > 0:
                counts[name] = min(n, 9)
    else:
        return None, None, "deckcode_err_corrupt"
    extra = payload.get("x")                       # 表外新卡（原名直存）
    if isinstance(extra, dict):
        for name, n in extra.items():
            if isinstance(name, str) and name in db:
                try:
                    n = int(n)
                except (TypeError, ValueError):
                    continue
                if n > 0:
                    counts[name] = min(9, counts.get(name, 0) + n)
    if not counts:
        return None, None, "deckcode_err_empty"
    counts, _trim = core.clamp_counts(counts, db)
    if not counts:
        return None, None, "deckcode_err_empty"
    return nation, dict(counts), None
