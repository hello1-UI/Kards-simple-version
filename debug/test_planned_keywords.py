# -*- coding: utf-8 -*-
"""原版关键词实装回归：隐蔽 / 抑制 / 控制 / 情报X / 流亡。"""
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


def new_game(seed=777):
    db = E.card_database()
    g = E.Game(E.Player("A", "英国", E.build_deck("英国", db)),
               E.Player("B", "德国", E.build_deck("德国", db)),
               interactive=False, rng_seed=seed)
    g.players[0].kredits = 12
    g.players[1].kredits = 12
    for p in g.players:
        p.hand = list(p.deck[:4])
        del p.deck[:4]
    return g, db


def place(g, card, p, pos="后方", slot=1, **attrs):
    u = E.Unit(card, p)
    u.position = pos
    u.slot = slot
    u.can_attack = True
    u.fresh_deploy = False
    for k, v in attrs.items():
        setattr(u, k, v)
    p.board.append(u)
    return u


def quiet(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **k)


# ---- 1. 隐蔽 ----
g, db = new_game()
me, foe = g.players
cam = place(g, db["勃兰登堡部队"], foe, "后方", 1)
check("隐蔽单位部署后为暗置", cam.hidden is True)
# 敌方指令目标列表排除隐蔽单位
targets = g._order_targets(me, foe)
check("敌方指令无法指定隐蔽单位", cam not in targets, [u.name for u in targets])
# 火力覆盖（mk_deal_all）不伤隐蔽单位
before = cam.defense
quiet(lambda: [g.damage_unit(u, 2) for u in g._order_targets(me, foe)])
check("隐蔽单位不受伤（未被指令命中）", cam.defense == before)
# 攻击揭示
att = place(g, db["波兰流亡军团"], me, "前线", 2)
quiet(g.do_attack, att, cam)
check("被攻击后揭示[隐蔽]", cam.hidden is False)
# 移动不揭示
cam2 = place(g, db["勃兰登堡部队"], foe, "后方", 3)
quiet(g.move_unit, cam2, "前线")
check("移动不会失去隐蔽", cam2.hidden is True)

# ---- 2. 抑制 ----
g, db = new_game()
me, foe = g.players
target = E.Unit(db["第 8 空降猎兵团"], foe)   # 带闪击/奋战、operate=1
target.position = "后方"
target.slot = 1
foe.board.append(target)
target.attack += 3
target.defense += 3
target.max_defense += 3
extra_kw = list(target.keywords)
quiet(g.suppress_unit, target)
check("抑制后失去关键词", target.has("奋战") is False and target.keywords == [])
check("抑制后攻防重置", (target.attack, target.defense) ==
      (target.card.attack, target.card.defense),
      f"{target.attack}/{target.defense}")
check("抑制后行动费重置", target.operate == int(getattr(target.card, "operate", 0)))
check("抑制后奋战失效", target.max_attacks == 1)
check("抑制后词条清空", target.traits == {})
armor_u = E.Unit(db["四号坦克"], foe)
armor_u.suppressed = True
check("抑制后装甲失效", armor_u.armor == 0)

# 用「无线电干扰」指令触发抑制
g, db = new_game()
me, foe = g.players
strong = place(g, db["第 8 空降猎兵团"], foe, "后方", 1)
me.hand.append(db["无线电干扰"])
idx = len(me.hand) - 1
quiet(g.play_card, me, idx)
check("无线电干扰触发抑制", strong.suppressed is True and strong.keywords == [])

# ---- 3. 控制 ----
g, db = new_game()
me, foe = g.players
unit = place(g, db["二号坦克 C 型"], foe, "后方", 1)   # 攻击力 1 ≤ 3
me.hand.append(db["策反行动"])
idx = len(me.hand) - 1
quiet(g.play_card, me, idx)
check("策反行动获得控制权", unit in me.board and unit not in foe.board)
check("控制后 owner 变更", unit.owner is me)
check("控制后加入支援线", unit.position == "后方")
check("控制当回合不可攻击", unit.can_attack is False)
# 前线唯一单位：保持原位
g, db = new_game()
me, foe = g.players
only = place(g, db["二号坦克 C 型"], foe, "前线", 2)
ok = quiet(g.take_control, only, me)
check("前线唯一单位被控制后保持前线", ok and only.position == "前线" and only in me.board)
# 支援线已满：拒绝
g, db = new_game()
me, foe = g.players
for s in range(4):
    place(g, db["二号坦克 C 型"], me, "后方", s)
far = place(g, db["二号坦克 C 型"], foe, "后方", 1)
check("支援线已满时无法控制", quiet(g.take_control, far, me) is False
      and far.owner is foe)

# ---- 4. 情报X ----
g, db = new_game()
me, foe = g.players
g.revealed_hand = {p: set() for p in g.players}
revealed = quiet(g.reveal_hand, foe, 2)
check("情报揭开 2 张手牌", len(revealed) == 2)
check("情报记录已揭示卡牌", all(id(c) in g.revealed_hand[foe] for c in revealed))
more = quiet(g.reveal_hand, foe, 1)
check("重复情报不重复揭示同一张",
      not any(id(c) in {id(x) for x in revealed} for c in more) or len(more) == 0)
# 情报侦察：揭开 2 + 抽 1
g, db = new_game()
me, foe = g.players
hand_before = len(me.hand)
me.hand.append(db["情报侦察"])
quiet(g.play_card, me, len(me.hand) - 1)
check("情报侦察打出后抽 1 张（净 +1）", len(me.hand) == hand_before + 1)
check("情报侦察揭开对手手牌", len(getattr(g, "revealed_hand", {}).get(foe, ())) == 2)

# ---- 5. 流亡 ----
db = E.card_database()
exile = db["波兰流亡军团"]
check("流亡卡可用于流亡国（英国）",
      any(c.name == "波兰流亡军团" for c in E.allowed_cards("英国", db)))
check("流亡卡不可用于非流亡国（德国）",
      not any(c.name == "波兰流亡军团" for c in E.allowed_cards("德国", db)))
check("流亡卡不可用于非流亡国（苏联）",
      not any(c.name == "波兰流亡军团" for c in E.allowed_cards("苏联", db)))
deck_uk = E.build_deck("英国", db)
ok_uk, msg_uk = E.validate_deck(deck_uk, "英国", db)
check("英国推荐卡组合法", ok_uk, msg_uk)
# 用流亡卡替换一张英国卡，校验应通过
deck_test = list(deck_uk)
deck_test[0] = exile
ok2, msg2 = E.validate_deck(deck_test, "英国", db)
check("英国卡组可带流亡卡", ok2, msg2)
# 德国卡组带流亡卡应被拒
deck_de = E.build_deck("德国", db)
deck_de[0] = exile
ok3, msg3 = E.validate_deck(deck_de, "德国", db)
check("德国卡组不能带波兰流亡军团", not ok3, msg3)

print(f"==== 原版关键词实装回归: {ok} 通过 / {len(bad)} 失败 ====")
for b in bad:
    print("  FAIL:", b)
sys.exit(1 if bad else 0)
