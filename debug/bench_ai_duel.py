# -*- coding: utf-8 -*-
"""新旧 AI 对抗赛：smart vs legacy，双方各先手，统计胜率。

用法:
    python debug/bench_ai_duel.py --pairs 100 --seed 20261222
"""
import argparse
import contextlib
import io
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import kards_engine as E


def duel(n, seed):
    random.seed(seed)
    rng = random.Random(seed)
    db = E.card_database()
    score = {"smart": 0, "legacy": 0, "DRAW": 0}
    turns = 0
    t0 = time.perf_counter()
    for i in range(n):
        n1, n2 = rng.choice(E.MAIN_NATIONS), rng.choice(E.MAIN_NATIONS)
        d1, d2 = E.build_deck(n1, db), E.build_deck(n2, db)
        rng.shuffle(d1)
        rng.shuffle(d2)
        s1, s2 = rng.randrange(2 ** 32), rng.randrange(2 ** 32)
        smart_first = (i % 2 == 0)
        p1 = E.Player("A", n1, d1)
        p2 = E.Player("B", n2, d2)
        p1.ai_policy = "smart" if smart_first else "legacy"
        p2.ai_policy = "legacy" if smart_first else "smart"
        g = E.Game(p1, p2, interactive=False, rng_seed=s1)
        with contextlib.redirect_stdout(io.StringIO()):
            g.run()
        w = g.winner_of()
        key = "DRAW" if w is None else ("smart" if w.ai_policy == "smart" else "legacy")
        score[key] += 1
        turns += g.turn_num
    dt = time.perf_counter() - t0
    total = score["smart"] + score["legacy"]
    return dt, score, turns / n, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261222)
    args = ap.parse_args()
    dt, score, avg_turns, total = duel(args.pairs, args.seed)
    print(f"smart vs legacy x{args.pairs} 局（各先手一半）: {dt:.2f} s")
    print(f"  smart  {score['smart']}/{args.pairs} = {score['smart']/args.pairs:.1%}")
    print(f"  legacy {score['legacy']}/{args.pairs} = {score['legacy']/args.pairs:.1%}")
    print(f"  平局   {score['DRAW']}   平均回合 {avg_turns:.1f}")


if __name__ == "__main__":
    main()
