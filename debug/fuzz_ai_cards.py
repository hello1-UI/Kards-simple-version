# -*- coding: utf-8 -*-
"""AI 停滞 fuzz：从整个卡池随机组卡，走引擎 ai_steps，抓任何异常/死循环。

用户症状：人机对战「一直 AI 行动中、无任何动作」= _ai_play_next 的回调链
静默断裂。next(self._ai_iter) 只 except StopIteration，任何别的异常都会
逃出回调 → 打包版无控制台 → 玩家看不到报错，AI 永远停住。

标准 build_deck 测不出，因为只覆盖常见卡。这里随机塞进任意卡（含指令牌
effect / 特殊 traits），逼出会在 card.effect / do_attack 里抛异常的卡。

用法: python debug/fuzz_ai_cards.py
"""
import os
import sys
import random
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import kards_engine as core  # noqa: E402

db = core.card_database()
ALL_CARDS = list(db.values())
NATIONS = core.MAIN_NATIONS


def random_deck(rng):
    """从全卡池随机抽 39 张（不管阵营/上限，专测引擎鲁棒性）"""
    return [rng.choice(ALL_CARDS) for _ in range(core.DECK_SIZE)]


def drive_turn(g):
    it = g.ai_steps()
    steps = 0
    while True:
        steps += 1
        if steps > 300:
            return steps, "stuck"
        try:
            ev = next(it)
        except StopIteration:
            return steps, "end"
        except Exception as e:
            return steps, f"ERROR {type(e).__name__}: {e}\n{traceback.format_exc()}"
        if ev.get("type") == "concede":
            return steps, "end"


def run_game(seed):
    rng = random.Random(seed)
    nation1, nation2 = rng.choice(NATIONS), rng.choice(NATIONS)
    p1 = core.Player("你", nation1, random_deck(rng))
    p2 = core.Player("AI", nation2, random_deck(rng))
    g = core.Game(p1, p2, interactive=False)
    for p in g.players:
        g.draw_cards(p, core.START_HP)
    for turn in range(120):
        g.start_turn()
        if g.over:
            return "over", None
        # 两边都走 ai_steps（AI vs AI 压满引擎路径）
        steps, why = drive_turn(g)
        if why.startswith("ERROR"):
            return "error", (turn, steps, why)
        if why == "stuck":
            return "stuck", (turn, steps, "")
        g.end_turn()
        if g.over:
            return "over", None
    return "turns_exceeded", None


def main():
    errors = []
    stuck = []
    print(f"卡池 {len(ALL_CARDS)} 张，跑 300 局随机卡组 AI 对战...")
    # 引擎 log() 会 print 到 stdout 刷屏；跑的时候临时静音，结论自己 print
    import contextlib
    devnull = open(os.devnull, "w")
    for seed in range(300):
        with contextlib.redirect_stdout(devnull):
            result, detail = run_game(seed)
        if result == "error":
            turn, steps, tb = detail
            errors.append((seed, turn, steps, tb))
        elif result == "stuck":
            stuck.append((seed, detail))
    if errors:
        seed, turn, steps, tb = errors[0]
        print(f"\n=== 首个异常 seed{seed} 第{turn+1}回合 第{steps}步 ===\n{tb}")
    print(f"\n异常局数: {len(errors)} / 300")
    print(f"死循环局数: {len(stuck)} / 300")
    if stuck:
        print("死循环 seeds(前5):", [s for s, _ in stuck[:5]])
    if errors:
        # 归类异常类型
        from collections import Counter
        kinds = Counter()
        for seed, turn, steps, tb in errors:
            line = next((l for l in tb.splitlines() if "Error:" in l or "Exception:" in l), tb[:80])
            kinds[line.strip()] += 1
        print("\n异常类型分布:")
        for k, n in kinds.most_common(10):
            print(f"  {n:3d}× {k}")
        sys.exit(1)
    if stuck:
        sys.exit(2)
    print("\n全部通过：随机卡组未触发异常/死循环")


if __name__ == "__main__":
    main()
