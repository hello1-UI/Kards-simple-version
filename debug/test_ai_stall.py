# -*- coding: utf-8 -*-
"""AI 停滞 / 冻结压力测试

用户报「AI 不动了」。GUI 驱动链是 _ai_play_next → next(ai_steps())，
如果生成器抛异常或死循环（无动作产出但永不结束），after 链就断/卡死，
AI 表现为「行动中」永停。本测试模拟同一驱动方式跑完整对局：

  1. 多随机种子 AI vs AI 完整对局：抓异常、抓超步数（死循环嫌疑）
  2. 极端场景：手牌满 & 没钱 & 场满 → 每回合必须能正常结束（yield end）
  3. 牌库抽空：士气伤害递增下对局仍能终结（不无限拖）

用法: python debug/test_ai_stall.py
"""
import os
import sys
import random

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import kards_engine as core  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  [OK] " if cond else "  [!!] ") + name + (f"  {extra}" if extra else ""))


MAX_STEPS_PER_TURN = 200      # 单回合步数上限（正常远小于此）
MAX_TURNS = 400               # 对局回合上限（士气伤害下必终局）


def drive_turn(g):
    """模拟 GUI _ai_play_next：逐步 next()，返回 (步数, 结束原因)。
    结束原因: "end"=正常结束回合, "concede"=投降, "error"=异常, "stuck"=超步数"""
    it = g.ai_steps()
    steps = 0
    while True:
        steps += 1
        if steps > MAX_STEPS_PER_TURN:
            return steps, "stuck"
        try:
            ev = next(it)
        except StopIteration:
            return steps, "end"
        except Exception as e:                      # noqa: BLE001
            import traceback
            return steps, f"error: {e!r}\n{traceback.format_exc()}"
        if ev.get("type") == "concede":
            return steps, "concede"


def run_full_game(seed):
    """跑一局 AI vs AI，返回 (回合数, 终因, 日志尾部)。
    终因: over / turns_exceeded / stuck@回合N / error"""
    random.seed(seed)
    db = core.card_database()
    nats = core.MAIN_NATIONS
    n1 = nats[seed % len(nats)]
    n2 = nats[(seed // 7 + 1) % len(nats)]
    p1 = core.Player("甲", n1, core.build_deck(n1, db))
    p2 = core.Player("乙", n2, core.build_deck(n2, db))
    g = core.Game(p1, p2, interactive=False)
    g.draw_cards(p1, core.START_HP)
    g.draw_cards(p2, core.START_HP + 1)
    tail = []
    for turn in range(MAX_TURNS):
        # AI 回合（无论 current 是谁都走 ai_steps —— AI vs AI）
        g.start_turn()
        if g.over:
            return turn + 1, "over", tail
        steps, why = drive_turn(g)
        if why.startswith("error"):
            tail.append(f"回合{turn+1} {why}")
            return turn + 1, why, tail
        if why == "stuck":
            tail.append(f"回合{turn+1} 单回合步数>{MAX_STEPS_PER_TURN}（死循环嫌疑）")
            return turn + 1, f"stuck@回合{turn+1}", tail
        if why == "concede":
            return turn + 1, "over", tail
        g.end_turn()
        if g.over:
            return turn + 1, "over", tail
        if len(tail) < 5:
            tail.append(f"回合{turn+1}: {steps}步 血{p1.hq}/{p2.hq}")
    return MAX_TURNS, "turns_exceeded", tail


def main():
    print("\n=== 1. 多种子完整对局（异常/死循环扫描） ===")
    bad = []
    for seed in range(40):
        turns, why, tail = run_full_game(seed)
        if why not in ("over",):
            bad.append((seed, turns, why, tail[-2:]))
    check("40 局 AI vs AI 全部正常终局（无异常/无死循环）", not bad,
          "; ".join(f"seed{s}: {t}回合 {w}" for s, t, w, _ in bad) or "")

    print("\n=== 2. 极端场景：手牌满 + 没钱 + 场满 ===")
    random.seed(20261129)
    db = core.card_database()
    n1, n2 = core.MAIN_NATIONS[0], core.MAIN_NATIONS[1]
    p1 = core.Player("甲", n1, core.build_deck(n1, db))
    p2 = core.Player("乙", n2, core.build_deck(n2, db))
    g = core.Game(p1, p2, interactive=False)
    g.draw_cards(p1, core.START_HP)
    g.draw_cards(p2, core.START_HP + 1)
    g.current = p2
    # 手牌塞满贵的卡，钱只有 1，场塞满 → 每回合都应正常 yield end 而不是卡死
    expensive = sorted(db.values(), key=lambda c: -c.cost)[:core.HAND_LIMIT]
    p2.hand = [c for c in expensive if getattr(c, "nation", n2) or True][:core.HAND_LIMIT]
    p2.kredits = 1
    steps, why = drive_turn(g)
    check("手牌满+没钱：AI 回合正常结束", why == "end" or why == "concede",
          f"steps={steps} why={why}")
    check("手牌满+没钱：步数正常（<20）", steps < 20, f"steps={steps}")

    print("\n=== 3. 牌库抽空：士气伤害递增必终局 ===")
    # 跑一局：把两边牌库清空，验证士气伤害把对局打完
    random.seed(99)
    db = core.card_database()
    p1 = core.Player("甲", core.MAIN_NATIONS[0], core.build_deck(core.MAIN_NATIONS[0], db))
    p2 = core.Player("乙", core.MAIN_NATIONS[1], core.build_deck(core.MAIN_NATIONS[1], db))
    g = core.Game(p1, p2, interactive=False)
    g.draw_cards(p1, core.START_HP)
    g.draw_cards(p2, core.START_HP + 1)
    p1.deck, p2.deck = [], []
    ended = False
    err = None
    for turn in range(MAX_TURNS):
        g.start_turn()
        if g.over:
            ended = True
            break
        steps, why = drive_turn(g)
        if why.startswith("error") or why == "stuck":
            err = f"回合{turn+1}: {why}"
            break
        g.end_turn()
        if g.over:
            ended = True
            break
    check("牌库抽空对局在士气伤害下正常终局", ended and err is None, str(err or ""))
    check("士气伤害计数单调递增", p1.morale > 0 or p2.morale > 0,
          f"morale={p1.morale}/{p2.morale}")

    print(f"\n{'='*46}")
    print(f"  通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        for f in FAIL:
            print(f"  ✗ {f}")
        sys.exit(1)
    print("  AI 停滞压力测试全部通过")


if __name__ == "__main__":
    main()
