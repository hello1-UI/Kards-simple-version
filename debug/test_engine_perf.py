# -*- coding: utf-8 -*-
"""引擎处理优化回归（v1.8.2.1）：
- 日志时间戳按秒缓存，输出格式不变
- allowed_cards 缓存：返回副本、不被外部修改污染、自定义卡池不受缓存影响
- build_deck 用 bisect 直接抽样，结果与旧版 random.choices(weights=...) 完全一致（同种子同牌序）
- counts_to_deck 自动补齐仍合法（39 张、遵守稀有度/盟国上限）
- 战斗目标筛选（烟幕/守护/警卫/拦截）语义不变
"""
import contextlib
import io
import os
import random
import re
import sys
import tempfile

os.environ["KARDS_DATA_DIR"] = tempfile.mkdtemp(prefix="kards_perf_")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import kards_engine as E

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


# ---------- 1) 日志时间戳 ----------
ts = E._log_time_text()
check(re.match(r"^\d{2}:\d{2}:\d{2}$", ts), ts)
check(E._log_time_text() == ts)
E.write_game_log("perf-probe-line")
E.flush_game_log()
with open(os.path.join(E.LOGS_DIR, "log.log"), encoding="utf-8") as f:
    lines = f.read().splitlines()
check(any(re.match(r"^\[\d{2}:\d{2}:\d{2}\] perf-probe-line$", ln) for ln in lines), lines[-3:])

# ---------- 2) allowed_cards 缓存 ----------
db = E.card_database()
a1 = E.allowed_cards("德国", db)
a2 = E.allowed_cards("德国", db)
check(a1 == a2 and a1 is not a2, "缓存应返回副本")
check(a1 == sorted((c for c in db.values() if E.card_usable_by(c, "德国")),
                   key=lambda c: (c.cost, c.name)))
a1.clear()
check(len(E.allowed_cards("德国", db)) == len(a2), "外部清空返回值不应污染缓存")
# 不同国家各自缓存
check(E.allowed_cards("苏联", db) != E.allowed_cards("德国", db))
# 自定义卡池（非全局 db）不走缓存，按自身内容计算
custom = {"德国卡": E.UnitCard("测试甲", "德国", 1, 1, 1, [], "步兵"),
          "英国卡": E.UnitCard("测试乙", "英国", 2, 2, 2, [], "步兵")}
got = E.allowed_cards("德国", custom)
check({c.name for c in got} == {"测试甲"}, [c.name for c in got])
got2 = E.allowed_cards("德国", {"只有甲": custom["德国卡"]})
check({c.name for c in got2} == {"测试甲"})
# card_database 重建后缓存跟着重置
E._CARD_DB_CACHE = None
_db2 = E.card_database()
E.allowed_cards("德国", _db2)
check(E._ALLOWED_CACHE["db"] is E._CARD_DB_CACHE, "重建卡池后缓存应指向新卡池")


# ---------- 3) build_deck 与旧算法逐一等价 ----------
def legacy_build_deck(nation, db, size=E.DECK_SIZE):
    """优化前的原始实现（random.choices(weights=...) 每次重算累加表）"""
    pool = E.allowed_cards(nation, db)
    weights = [E.COST_WEIGHT.get(c.cost, 1) for c in pool]
    counts = {}
    ally_n = 0
    deck = []
    guard = 0
    while len(deck) < size and guard < 200000:
        guard += 1
        c = random.choices(pool, weights=weights, k=1)[0]
        if counts.get(c.name, 0) >= E.max_copies(c):
            continue
        if c.nation in E.ALLY_NATIONS and ally_n >= E.ALLY_LIMIT:
            continue
        counts[c.name] = counts.get(c.name, 0) + 1
        if c.nation in E.ALLY_NATIONS:
            ally_n += 1
        deck.append(c)
    random.shuffle(deck)
    return [c.name for c in deck]


for seed in (1, 7, 20261222, 987654321):
    for nation in E.MAIN_NATIONS:
        random.seed(seed)
        new_deck = [c.name for c in E.build_deck(nation, db)]
        random.seed(seed)
        old_deck = legacy_build_deck(nation, db)
        check(new_deck == old_deck, f"seed={seed} {nation} 牌序应与旧算法一致")
        check(len(new_deck) == E.DECK_SIZE, len(new_deck))
        ally = sum(1 for n in new_deck if db[n].nation in E.ALLY_NATIONS)
        check(ally <= E.ALLY_LIMIT, ally)
        cnt = {}
        for n in new_deck:
            cnt[n] = cnt.get(n, 0) + 1
        check(all(v <= E.max_copies(db[n]) for n, v in cnt.items()), cnt)

# ---------- 4) counts_to_deck 自动补齐 ----------
counts = {"Bf-109战斗机": 2}
deck = E.counts_to_deck(counts, "德国", db)
check(len(deck) == E.DECK_SIZE, len(deck))
check(all(db[c.name] is c for c in deck))
check(sum(1 for c in deck if c.name == "Bf-109战斗机") >= 2)
check(sum(1 for c in deck if c.nation in E.ALLY_NATIONS) <= E.ALLY_LIMIT)
# 已满 39 张不补齐
full_counts = {}
for c in E.allowed_cards("德国", db):
    cap = E.max_copies(c)
    if c.nation in E.ALLY_NATIONS:
        cap = min(cap, max(0, E.ALLY_LIMIT - sum(full_counts.values()) + sum(v for k, v in full_counts.items() if db[k].nation not in E.ALLY_NATIONS)))
    if cap <= 0:
        continue
    for _ in range(cap):
        if sum(full_counts.values()) >= E.DECK_SIZE:
            break
        full_counts[c.name] = full_counts.get(c.name, 0) + 1
full_deck = E.counts_to_deck(full_counts, "德国", db)
check(len(full_deck) == E.DECK_SIZE, len(full_deck))

# ---------- 5) 目标筛选语义：烟幕 / 守护 / 警卫 / 拦截 ----------
def mk_unit(owner, name, utype, atk, dfn, kws=(), slot=None, trait=None):
    c = E.UnitCard(name, owner.nation, 1, atk, dfn, list(kws), utype, traits=trait or {})
    u = E.Unit(c, owner)
    if slot is not None:
        u.slot = slot
    owner.board.append(u)
    return u


A = E.Player("甲", "德国", [])
B = E.Player("乙", "苏联", [E.UnitCard("占位", "苏联", 1, 1, 1, [], "步兵")])
g = E.Game(A, B, interactive=False, rng_seed=1)
g.log = lambda *a, **k: None
g.emit = lambda *a, **k: None
smoke_u = mk_unit(B, "烟幕甲", "步兵", 2, 2, ["烟幕"], slot=0)
normal_u = mk_unit(B, "普通乙", "步兵", 2, 2, [], slot=1)
atk_inf = mk_unit(A, "攻方", "步兵", 3, 3, [], slot=0)
atk_inf.position = "前线"
t = g.attack_targets(atk_inf)
check(t == [normal_u], [u.name for u in t])                    # 烟幕单位不可被选
# 守护：slot=1 有守护时，邻位 slot=0 被守护（不可打），守护者自身可打
B.board.clear()
guard_u = mk_unit(B, "守护者", "步兵", 1, 3, ["守护"], slot=1)
ward_u = mk_unit(B, "被守护", "步兵", 1, 1, [], slot=0)
far_u = mk_unit(B, "远处", "步兵", 1, 1, [], slot=3)
t = g.attack_targets(atk_inf)
check(guard_u in t and far_u in t and ward_u not in t, [u.name for u in t])
# 炮兵无视守护/警卫
art = mk_unit(A, "炮", "炮兵", 2, 2, [], slot=0)
t = g.attack_targets(art)
check(ward_u in t and guard_u in t, [u.name for u in t])
# 防空拦截：敌方有战斗机时轰炸机只能打战斗机
bomber = mk_unit(A, "轰", "轰炸机", 3, 3, [], slot=1)
B.board.clear()
enemy_f = mk_unit(B, "敌机", "战斗机", 2, 2, [], slot=2)
enemy_inf = mk_unit(B, "敌步", "步兵", 2, 2, [], slot=0)
check(g.attack_targets(bomber) == [enemy_f])
ok_hq, _ = g.can_hit_hq(bomber)
check(ok_hq is False)
# 破掉战斗机后可以打其他单位
B.board.remove(enemy_f)          # 战斗机被击落后移出战场
check(enemy_inf in g.attack_targets(bomber))
# 总部警卫：敌方 #0 位有警卫，近战不能打总部；炮兵可以
B.board.clear()
hq_guard = mk_unit(B, "警卫队", "步兵", 1, 2, ["警卫"], slot=0)
ok_inf, _ = g.can_hit_hq(atk_inf)
ok_art, _ = g.can_hit_hq(art)
check(ok_inf is False and ok_art is True)

# ---------- 6) AI 对局冒烟（多局无异常、结果可复现） ----------
def play(seed, n=12):
    random.seed(seed)          # build_deck / shuffle 走全局 random
    rng = random.Random(seed)
    dbx = E.card_database()
    res = []
    for _ in range(n):
        n1, n2 = rng.choice(E.MAIN_NATIONS), rng.choice(E.MAIN_NATIONS)
        d1, d2 = E.build_deck(n1, dbx), E.build_deck(n2, dbx)
        rng.shuffle(d1)
        rng.shuffle(d2)
        gg = E.Game(E.Player("A", n1, d1), E.Player("B", n2, d2),
                    interactive=False, rng_seed=rng.randrange(2 ** 32))
        with contextlib.redirect_stdout(io.StringIO()):
            gg.run()
        res.append((gg.turn_num, gg.winner_of().name if gg.winner_of() else None))
    return res


r1 = play(42)
r2 = play(42)
check(r1 == r2 and len(r1) == 12, "同种子对局结果应完全一致")
check(all(t >= 1 for t, _ in r1))

print(f"引擎处理优化回归 OK（{ok} 项）")
