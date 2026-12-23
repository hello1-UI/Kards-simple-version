# -*- coding: utf-8 -*-
"""战役模式回归测试：数据 / 固定卡组 / 解锁规则 / 账号隔离 / GUI 开局。

必须用系统 Python（tkinter + pygame）：
    py debug/test_campaign.py
"""
import os
import sys
import tempfile
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.argv.append("--no-fullscreen")
sys.argv.append("--no-update-check")
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  [OK] " if cond else "  [!!] ") + name + (f"  {extra}" if extra else ""))


# ============================================================ 1. 数据完整性
print("== 1. 战役数据完整性 ==")
import kards_campaign as C
import kards_engine as core

check("12 场战役", len(C.CAMPAIGNS) == 12, f"实际 {len(C.CAMPAIGNS)}")
ids = [c["id"] for c in C.CAMPAIGNS]
check("id 唯一", len(set(ids)) == len(ids))
langs = ("zh", "en", "ja")
fields = ("name", "date", "sides", "result", "significance")
missing = [(c["id"], f, lg) for c in C.CAMPAIGNS for f in fields
           for lg in langs if not c.get(f, {}).get(lg)]
check("三语言五字段齐全", not missing, str(missing[:3]))
bad_nation = [(c["id"], r) for c in C.CAMPAIGNS for r in ("attacker", "defender")
              if c.get(r) not in core.MAIN_NATIONS]
check("双方阵营都是游戏内主国", not bad_nation, str(bad_nation))
# 交战双方映射到不同国家（内战也允许，但记录一下）
same = [(c["id"], c["attacker"]) for c in C.CAMPAIGNS
        if c["attacker"] == c["defender"]]
check("无双方同国（无内战）", not same, str(same))

# ============================================================ 2. 固定卡组
print("== 2. 固定卡组 ==")
db = core.card_database()
for c in C.CAMPAIGNS:
    for role in ("attacker", "defender"):
        d1 = C.build_campaign_deck(c["id"], role, db)
        d2 = C.build_campaign_deck(c["id"], role, db)
        names = [x.name for x in d1]
        check(f"{c['id']}/{role} 39张且确定性",
              len(d1) == core.DECK_SIZE and names == [x.name for x in d2])
        nat = C.nation_of(c["id"], role)
        bad = [x.name for x in d1
               if x.nation != nat and x.nation not in core.ALLY_NATIONS]
        check(f"{c['id']}/{role} 卡牌国籍合法", not bad, str(bad[:2]))

# ============================================================ 3. 解锁规则
print("== 3. 解锁规则（账号层，临时目录隔离）==")
import kards_account as A
import kards_rank as rank
_tmp = tempfile.mkdtemp(prefix="campaign_test_")
A._CAMPAIGN_FILE = os.path.join(_tmp, "campaign.json")
A._CURRENCY_FILE = os.path.join(_tmp, "currency.json")
A._BACKEND = "local"
sid = rank.season_id()


def mkuser(name, tier, diamonds=0):
    dbx = A._load()
    dbx["users"][name] = {"pw": "x", "rank": {
        "tier": tier, "stars": 0, "season": sid, "best": tier}}
    A._save(dbx)
    if diamonds:
        A.currency_add(diamonds=diamonds, name=name)


mkuser("甲", 20, diamonds=50)
before = A.get_currency("甲")["diamonds"]
check("初始未解锁", not A.is_campaign_unlocked("甲"))
ok, err, refunded = A.campaign_unlock("甲")
check("低段花钻开启", ok and err == "" and A.campaign_state("甲")["paid"] == 38)
check("扣了38钻", A.get_currency("甲")["diamonds"] == before - 38,
      str(A.get_currency("甲")))
check("重复开启被拒", A.campaign_unlock("甲")[1] == "already")

dbx = A._load()
dbx["users"]["甲"]["rank"]["tier"] = 15
A._save(dbx)
check("到15段退38钻", A.campaign_refund_if_eligible("甲") == 38
      and A.get_currency("甲")["diamonds"] == before)
check("只退一次", A.campaign_refund_if_eligible("甲") == 0)

dbx = A._load()
dbx["users"]["甲"]["rank"]["tier"] = 25
A._save(dbx)
check("掉段后仍永久解锁", A.is_campaign_unlocked("甲"))

mkuser("乙", 10)
check("达标免费开启", A.campaign_unlock("乙")[0]
      and A.campaign_state("乙")["paid"] == 0)
mkuser("丙", 20)
check("钻石不足拒绝", A.campaign_unlock("丙")[1] == "no_diamonds")
check("游客拒绝", A.campaign_unlock(A.GUEST)[1] == "guest")

# 账号隔离：甲的解锁不影响乙/丙
check("账号间状态隔离", A.is_campaign_unlocked("甲")
      and A.is_campaign_unlocked("乙") and not A.is_campaign_unlocked("丙"))

# 删除账号清理
A._purge_campaign("甲")
check("删号清理解锁状态", not A.is_campaign_unlocked("甲"))

shutil.rmtree(_tmp, ignore_errors=True)

# ============================================================ 4. GUI 开局
print("== 4. GUI 战役开局（真实 App + headless）==")
try:
    import KARDS as gui
    has_tk = True
except Exception as exc:                          # noqa: BLE001
    print("  跳过 GUI 测试（无 tkinter/pygame）:", exc)
    has_tk = False

if has_tk:
    gui.App._account_dialog = lambda self, for_server=False: None
    gui.App.open_update_dialog = lambda self, auto=False: None
    A.is_campaign_unlocked = lambda name=None: True
    app = gui.App()
    app.geometry("1200x800")
    app.account = "战役测试员"
    app.update()
    # 逐个战役 × 进攻/防守，只验证开局构造，不真跑完整对局（太慢）
    bad_open = []
    for c in C.CAMPAIGNS:
        for role in ("attacker", "defend"):
            try:
                if role == "attacker":
                    my_nat = C.nation_of(c["id"], "attacker")
                    ai_nat = C.nation_of(c["id"], "defender")
                    deck = C.build_campaign_deck(c["id"], "attacker", app.db)
                else:
                    my_nat = C.nation_of(c["id"], "defender")
                    ai_nat = C.nation_of(c["id"], "attacker")
                    deck = C.build_campaign_deck(c["id"], "defender", app.db)
                p1 = core.Player("你", my_nat, deck)
                p2 = core.Player("AI", ai_nat, C.build_campaign_deck(
                    c["id"], "defender" if role == "attacker" else "attacker", app.db))
                g = gui.GUIGame(p1, p2, lambda m: None, None)
                g.draw_cards(p1, core.START_HP)
                g.draw_cards(p2, core.START_HP)
                g.start_turn()
                if len(p1.deck) < 0 or p1.hq_card.nation != my_nat:
                    bad_open.append((c["id"], role, "hq"))
            except Exception as exc:               # noqa: BLE001
                bad_open.append((c["id"], role, repr(exc)))
    check("12战役×攻守 开局构造无异常", not bad_open, str(bad_open[:3]))
    # AI 能推进（取一场验证引擎能走 AI 步）
    try:
        import kards_engine as K2
        c = C.CAMPAIGNS[7]  # 斯大林格勒
        d1 = C.build_campaign_deck(c["id"], "attacker", app.db)
        d2 = C.build_campaign_deck(c["id"], "defender", app.db)
        p1 = core.Player("你", "德国", d1)
        p2 = core.Player("AI", "苏联", d2)
        g = core.Game(p1, p2, interactive=False)
        g.log = lambda *a, **k: None
        g.draw_cards(p1, core.START_HP); g.draw_cards(p2, core.START_HP)
        g.current = p2
        steps = list(g.ai_steps())
        check("AI 回合能产出行动", len(steps) > 0, f"{len(steps)} 步")
    except Exception as exc:                       # noqa: BLE001
        check("AI 回合能产出行动", False, repr(exc))
    # 战役结算文案分支：patch show_end_animation 捕获 rank_line
    import kards_i18n as I
    captured = {}
    orig_end = app.show_end_animation

    def fake_end(won, on_done=None, nation=None, rank_line=""):
        captured["rank_line"] = rank_line
        # 不触发动画/after，直接收敛
        app._finishing = False

    app.show_end_animation = fake_end
    gui.account.stats_add = lambda *a, **k: None
    gui.account.currency_reward = lambda *a, **k: {"gold": 0, "diamonds": 0}
    gui.account.campaign_refund_if_eligible = lambda *a, **k: 0

    def make_finished_game(win):
        from kards_engine import Player, Game, DECK_SIZE, card_database
        d = card_database()
        p1 = Player("你", "德国", [d["近卫步兵"]] * DECK_SIZE)
        p2 = Player("AI", "苏联", [d["动员兵"]] * DECK_SIZE)
        g = Game(p1, p2, interactive=False)
        g.log = lambda *a, **k: None
        g.draw_cards(p1, 3); g.draw_cards(p2, 3)
        p1.hq = 20 if win else 0
        p2.hq = 0 if win else 20
        return g

    app._campaign_id = "stalingrad"
    app.game = make_finished_game(True)
    app.finish()
    check("战役胜利结算文案",
          (captured.get("rank_line") or "").startswith(I.t("campaign_result_win")),
          repr(captured.get("rank_line")))
    app._finishing = False
    app.game = make_finished_game(False)
    app.finish()
    check("战役失败结算文案",
          (captured.get("rank_line") or "").startswith(I.t("campaign_result_lose")),
          repr(captured.get("rank_line")))

    app.show_end_animation = orig_end
    app._campaign_id = None

    # ============================================================ 4b. 战役开局：每局洗牌 + AI 也用固定卡组
    print("== 4b. 战役开局洗牌与双方固定卡组 ==")

    def _names(deck):
        return sorted(x.name for x in deck)

    cap_calls = []
    orig_new_game = app.new_game
    app.new_game = lambda *a, **k: cap_calls.append((a, k))
    try:
        for _ in range(10):
            app._start_campaign("dunkirk", "attacker")
        app._start_campaign("dunkirk", "defend")
    finally:
        app.new_game = orig_new_game
    exp_att = C.build_campaign_deck("dunkirk", "attacker", app.db)
    exp_def = C.build_campaign_deck("dunkirk", "defender", app.db)
    exp_att_names, exp_def_names = _names(exp_att), _names(exp_def)
    ok_args = (len(cap_calls) == 11 and
               all(k.get("campaign_id") == "dunkirk" and k.get("casual") is True
                   and k.get("deck") is not None and k.get("ai_deck") is not None
                   for _a, k in cap_calls))
    check("战役开局把双方固定卡组传入 new_game", ok_args)
    if ok_args:
        att_calls, def_call = cap_calls[:10], cap_calls[10]
        check("进攻方：玩家=进攻固定卡组 / AI=防守固定卡组",
              all(a[0] == C.nation_of("dunkirk", "attacker")
                  and _names(k["deck"]) == exp_att_names
                  and _names(k["ai_deck"]) == exp_def_names
                  for a, k in att_calls))
        da, dk = def_call
        check("防守方：玩家=防守固定卡组 / AI=进攻固定卡组",
              da[0] == C.nation_of("dunkirk", "defender")
              and _names(dk["deck"]) == exp_def_names
              and _names(dk["ai_deck"]) == exp_att_names)
        my_orders = {tuple(x.name for x in k["deck"]) for _a, k in att_calls}
        ai_orders = {tuple(x.name for x in k["ai_deck"]) for _a, k in att_calls}
        check("玩家卡组每局重新洗牌（顺序不再固定）", len(my_orders) > 1,
              f"{len(my_orders)} 种顺序")
        check("AI 卡组每局重新洗牌（顺序不再固定）", len(ai_orders) > 1,
              f"{len(ai_orders)} 种顺序")

    # 走真实 new_game（桩掉 pygame 棋盘与 after 调度），核对实际拿到的牌
    real_games = []
    orig_activate = gui.App._activate_pyboard
    orig_run = gui.App._run_pyboard
    gui.App._activate_pyboard = lambda self: True
    gui.App._run_pyboard = lambda self: real_games.append(self.game)
    app.after = lambda ms, fn=None, *a, **k: "stub"
    try:
        for _ in range(6):
            app._start_campaign("dunkirk", "attacker")
    finally:
        gui.App._activate_pyboard = orig_activate
        gui.App._run_pyboard = orig_run
        del app.after
    check("实际开局 6 局都建立了对局", len(real_games) == 6, str(len(real_games)))
    if len(real_games) == 6:
        def _all_cards(p):
            return p.deck + p.hand
        check("实战：玩家拿进攻固定卡组（含手牌共 39）",
              all(_names(_all_cards(g.players[0])) == exp_att_names
                  for g in real_games))
        check("实战：AI 拿防守固定卡组（非随机组牌）",
              all(_names(_all_cards(g.players[1])) == exp_def_names
                  for g in real_games))
        check("实战：玩家每局抽牌顺序不同",
              len({tuple(c.name for c in _all_cards(g.players[0])) for g in real_games}) > 1)
        check("实战：AI 每局抽牌顺序不同",
              len({tuple(c.name for c in _all_cards(g.players[1])) for g in real_games}) > 1)
    app.game = None
    app._campaign_id = None
    app.busy = False
    app.casual = False
    real_games.clear()

    # ============================================================ 5. 战役选择界面
    print("== 5. 战役选择界面（卡片选中/悬停/角色按钮/详情完整）==")
    app._build_campaign_select()
    app.update()
    views = getattr(app, "_campaign_card_views", {})
    sel = app._campaign_sel
    check("战役卡片 12 张", len(views) == len(C.CAMPAIGNS) == 12, str(len(views)))
    check("默认选中第一场", sel["cid"] == C.CAMPAIGNS[0]["id"], str(sel["cid"]))
    first = views[C.CAMPAIGNS[0]["id"]]
    check("选中卡金边+金名", first["frame"].cget("highlightbackground") == gui.GOLD
          and first["name"].cget("fg") == gui.GOLD)
    check("选中卡主色染底", first["frame"].cget("bg") == gui.CARD_SEL)

    app._campaign_pick("stalingrad")
    app.update()
    sg = views["stalingrad"]
    check("换选后旧卡恢复", first["frame"].cget("highlightbackground") == gui.BORDER
          and first["frame"].cget("bg") == gui.CARD_BG)
    check("新选中卡高亮", sg["frame"].cget("highlightbackground") == gui.GOLD
          and sel["cid"] == "stalingrad")

    # 悬停：未选中卡提亮；选中卡悬停不丢选中态
    app._campaign_hover_card("poland", True)
    check("悬停卡提亮", first["frame"].cget("bg") == gui.theme.hover_of(gui.CARD_BG, 0.10)
          and first["frame"].cget("highlightbackground") == gui.BORDER_HI)
    app._campaign_hover_card("poland", False)
    check("移出后恢复", first["frame"].cget("bg") == gui.CARD_BG)
    app._campaign_hover_card("stalingrad", True)
    check("选中卡悬停不丢选中态", sg["frame"].cget("highlightbackground") == gui.GOLD)
    app._campaign_hover_card("stalingrad", False)

    # 详情：角色按钮文案带对应国家（按钮 role 用 defend，数据键是 defender）
    app._campaign_pick("poland")
    app.update()
    rb = app._campaign_role_btns
    check("角色按钮两个", set(rb) == {"attacker", "defend"})
    check("进攻方文案=德国", C.nation_of("poland", "attacker") in rb["attacker"].cget("text"))
    check("防守方文案=苏联",
          C.nation_of("poland", "defender") in rb["defend"].cget("text")
          and "苏联" in rb["defend"].cget("text"))
    check("默认选中进攻", rb["attacker"].cget("bg") == gui.PRIMARY
          and rb["defend"].cget("bg") == gui.BTN)
    rb["defend"].invoke()
    app.update()
    check("点防守后切换高亮", rb["defend"].cget("bg") == gui.PRIMARY
          and rb["attacker"].cget("bg") == gui.BTN and sel["role"] == "defend")
    rb["attacker"].invoke()
    app.update()

    # 全部 12 场：两个按钮都必须显示各自阵营的国家（防「防守错显进攻国」回归）
    import kards_i18n as I2
    bad_nat = []
    for c in C.CAMPAIGNS:
        app._campaign_pick(c["id"])
        app.update()
        btns = app._campaign_role_btns
        exp_a = I2.t("campaign_role_play", nation=C.nation_of(c["id"], "attacker"))
        exp_d = I2.t("campaign_role_play", nation=C.nation_of(c["id"], "defender"))
        if exp_a not in btns["attacker"].cget("text") or exp_d not in btns["defend"].cget("text"):
            bad_nat.append((c["id"], btns["attacker"].cget("text"), btns["defend"].cget("text")))
    check("12 场角色按钮国家全对", not bad_nat, str(bad_nat[:2]))
    app._campaign_pick("poland")
    app.update()

    # 详情中段（三块信息）必须拿到 >= 请求高度，不能被底部按钮区压掉
    detail = app._campaign_detail_area
    mids = detail.grid_slaves(row=1)
    check("详情中段存在", len(mids) == 1)
    if mids:
        mid = mids[0]
        check("详情信息块完整高度",
              mid.winfo_height() >= mid.winfo_reqheight(),
              f"h={mid.winfo_height()} req={mid.winfo_reqheight()}")

    app._destroy_alive("start_frame")
    app.update()
    app.destroy()

# ============================================================ 汇总
print("\n========================================")
print(f"通过 {len(PASS)} / 失败 {len(FAIL)}")
if FAIL:
    print("失败项:")
    for f in FAIL:
        print("  -", f)
    sys.exit(1)
print("战役模式全部测试通过")
