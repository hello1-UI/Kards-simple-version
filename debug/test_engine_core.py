# -*- coding: utf-8 -*-
"""引擎内核重构回归测试：卡库缓存、日志落盘、部署分派、行动费支付、目标一致性。"""
import contextlib
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import kards_engine as E

ok = 0
bad = []


def check(name, cond, detail=""):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(f"{name} {detail}")


def new_game():
    db = E.card_database()
    g = E.Game(E.Player("A", "德国", E.build_deck("德国", db)),
               E.Player("B", "苏联", E.build_deck("苏联", db)),
               interactive=False, rng_seed=12345)
    g.players[0].kredits = 10
    g.players[1].kredits = 10
    return g, db


def place(g, card, p, pos="前线", slot=1):
    u = E.Unit(card, p)
    u.position = pos
    u.slot = slot
    u.can_attack = True
    u.fresh_deploy = False
    p.board.append(u)
    return u


# ---- 1. 卡库缓存：返回浅拷贝，调用方改 dict 不污染 ----
db1 = E.card_database()
n = len(db1)
db1["__sentinel__"] = None
db1.pop("Bf-109战斗机")
db2 = E.card_database()
check("卡库条数稳定", len(db2) == n, f"{len(db2)} vs {n}")
check("缓存不被外部 dict 修改污染", "__sentinel__" not in db2 and "Bf-109战斗机" in db2)
check("缓存命中高效", E.card_database() is not db2)

# ---- 2. 日志缓冲：写入后 flush 可见 ----
E.write_game_log("=== test_engine_core 标记行 ===")
E.flush_game_log()
with open(E._game_log_file().name, encoding="utf-8") as fh:
    check("日志落盘可读", "test_engine_core 标记行" in fh.read())

# ---- 3. 29 个 deploy 标签全部分派到已有方法 ----
tags = set()
for node in (E._build_card_database(),):
    for c in node.values():
        if c.kind == "unit" and getattr(c, "traits", None):
            d = c.traits.get("deploy")
            if d:
                tags.add(d)
for tag in tags:
    check(f"deploy 方法存在: {tag}", hasattr(E.Game, f"_deploy_{tag}"))
check("deploy 标签覆盖足够多", len(tags) >= 20, f"{len(tags)}")

# ---- 4. 行动费支付：do_attack 与 do_hq_attack 统一 ----
g, db = new_game()
me, foe = g.players
unit_card = next(c for c in db.values() if c.kind == "unit")
a = place(g, unit_card, me, "前线", 1)
a.operate = 2
b = place(g, unit_card, foe, "前线", 1)
b.attack = 0
b.defense = 9
b.max_defense = 9
before = me.kredits
with contextlib.redirect_stdout(io.StringIO()):
    g.do_attack(a, b)
check("do_attack 扣行动费", me.kredits == before - 2, f"{before}->{me.kredits}")

a2 = place(g, unit_card, me, "前线", 2)
a2.operate = 2
me.kredits = 1
hq_before = foe.hq
with contextlib.redirect_stdout(io.StringIO()):
    g.do_hq_attack(a2)
check("do_hq_attack 行动费不足取消", foe.hq == hq_before and me.kredits == 1)
me.kredits = 3
with contextlib.redirect_stdout(io.StringIO()):
    g.do_hq_attack(a2)
check("do_hq_attack 扣行动费", me.kredits == 1 and foe.hq < hq_before)

# ---- 5. 目标校验与总部判定一致性 ----
g, db = new_game()
me, foe = g.players
bmb = place(g, db["斯图卡 B2"], me, "后方", 1)
fighter = place(g, db["雅克-7"], foe, "前线", 1)
with contextlib.redirect_stdout(io.StringIO()):
    tg = g.attack_targets(bmb)
    can_hq, _ = g.can_hit_hq(bmb)
check("轰炸机遇战斗机只可选战斗机", tg == [fighter])
check("轰炸机遇战斗机不可空袭总部", not can_hq)
fighter.defense = 0
foe.board.remove(fighter)
with contextlib.redirect_stdout(io.StringIO()):
    can_hq, _ = g.can_hit_hq(bmb)
check("战斗机清除后轰炸机可空袭总部", can_hq)

print(f"==== 引擎内核回归: {ok} 通过 / {len(bad)} 失败 ====")
for b in bad:
    print("  FAIL:", b)
sys.exit(1 if bad else 0)
