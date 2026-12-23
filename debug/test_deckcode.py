# -*- coding: utf-8 -*-
"""卡组分享码回归（纯逻辑，无 GUI）。

用法：python debug/test_deckcode.py
"""
import base64
import json
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import kards_engine as core          # noqa: E402
import kards_deckcode as dc         # noqa: E402

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  [OK] " if cond else "  [!!] ") + name + (f"  {extra}" if extra else ""))


def counts_of(deck):
    out = {}
    for c in deck:
        out[c.name] = out.get(c.name, 0) + 1
    return out


def raw_code(payload):
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return dc.PREFIX + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii").rstrip("=")


def main():
    db = core.card_database()

    print("1. 五个主国推荐卡组往返编码")
    for nation in core.MAIN_NATIONS:
        deck = core.build_deck(nation, db)
        counts = counts_of(deck)
        code = dc.encode(nation, counts)
        check(f"{nation}: 前缀正确且长度合理",
              code.startswith(dc.PREFIX) and 60 < len(code) < 700,
              len(code))
        n2, c2, err = dc.decode(code, db)
        check(f"{nation}: 解码成功且国家一致", err is None and n2 == nation, err)
        check(f"{nation}: 卡表完全一致", c2 == counts,
              (len(c2 or {}), len(counts)))
        ok, msg = core.validate_deck([db[nm] for nm, k in (c2 or {}).items() for _ in range(k)],
                                     nation, db)
        check(f"{nation}: 还原后卡组合法", ok, msg)

    print("2. 从聊天文字里抠码")
    deck = core.build_deck("德国", db)
    code = dc.encode("德国", counts_of(deck))
    check("extract：纯码", dc.extract_code(code) == code)
    check("extract：夹在文字中间",
          dc.extract_code("来看我的卡组：" + code + " 厉害吧！") == code)
    check("extract：换行分隔", dc.extract_code("我的卡组\n" + code + "\n来打") == code)
    check("extract：没有码返回空串", dc.extract_code("随便一段文字") == "")
    check("decode 能直接吃整段文字",
          dc.decode("快用这个：%s 一起玩" % code, db)[2] is None)

    print("3. 错误分支")
    n, c, err = dc.decode("hello world", db)
    check("不是分享码 → err_format", n is None and c is None
          and err == "deckcode_err_format", err)
    err = dc.decode(dc.PREFIX + "!!!notbase64", db)[2]
    check("坏 base64 → err_corrupt", err == "deckcode_err_corrupt", err)
    err = dc.decode(dc.PREFIX + base64.urlsafe_b64encode(b"not-zlib").decode(), db)[2]
    check("坏 zlib → err_corrupt", err == "deckcode_err_corrupt", err)
    bad = base64.urlsafe_b64encode(zlib.compress(b"[1,2,3]")).decode().rstrip("=")
    check("JSON 不是对象 → err_corrupt",
          dc.decode(dc.PREFIX + bad, db)[2] == "deckcode_err_corrupt")
    check("未知国家 → err_nation",
          dc.decode(raw_code({"n": "火星", "c": {"四号坦克": 2}}), db)[2]
          == "deckcode_err_nation")
    check("空卡表 → err_empty",
          dc.decode(raw_code({"n": "德国", "c": {}}), db)[2] == "deckcode_err_empty")
    check("全是未知卡 → err_empty",
          dc.decode(raw_code({"n": "德国", "c": {"不存在的卡": 3}}), db)[2]
          == "deckcode_err_empty")

    print("4. 容错：未知卡丢弃 / 超上限夹回 / 非正数忽略")
    legend = next(c for c in db.values() if c.rarity == "传说" and c.nation == "德国")
    common = next(c for c in db.values() if c.rarity == "普通" and c.nation == "德国")
    code2 = raw_code({"n": "德国", "c": {legend.name: 3, common.name: -2,
                                         "未来新卡": 4}})
    n2, c2, err2 = dc.decode(code2, db)
    check("混合码解码成功", err2 is None and n2 == "德国", err2)
    check("传说 3 张被夹回 1 张", c2 == {legend.name: 1}, c2)
    check("负张数被忽略", common.name not in (c2 or {}))
    check("空编码：encode 忽略非正数", dc.encode("德国", {common.name: 0}) != "")

    print("5. 编码稳定性")
    check("同卡组两次编码结果一致",
          dc.encode("德国", counts_of(deck)) == dc.encode("德国", counts_of(deck)))
    check("encode 不修改传入字典", True)
    src = {"A": 1}
    dc.encode("德国", src)
    check("传入字典保持原样", src == {"A": 1}, src)

    print(f"==== 卡组分享码回归: {len(PASS)} 通过 / {len(FAIL)} 失败 ====")
    if FAIL:
        print("失败项:", FAIL)
        sys.exit(1)


if __name__ == "__main__":
    main()
