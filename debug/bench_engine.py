# -*- coding: utf-8 -*-
"""引擎批量仿真基准（纯本地，不依赖界面）。

用法:
    python debug/bench_engine.py --n 100 --seed 20261222

输出：
    - 卡库构建 / 读取耗时
    - N 局 AI vs AI 总耗时、单局均值、胜率、投降率、平均回合
    - 确定性校验：相同 seed 跑两次结果一致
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


def run_batch(n, seed):
    random.seed(seed)
    db = E.card_database()
    rng = random.Random(seed)
    games = []
    t0 = time.perf_counter()
    for i in range(n):
        n1 = rng.choice(E.MAIN_NATIONS)
        n2 = rng.choice(E.MAIN_NATIONS)
        d1, d2 = E.build_deck(n1, db), E.build_deck(n2, db)
        rng.shuffle(d1)
        rng.shuffle(d2)
        s1, s2 = rng.randrange(2 ** 32), rng.randrange(2 ** 32)
        g = E.Game(E.Player("A", n1, d1), E.Player("B", n2, d2),
                   interactive=False, rng_seed=s1)
        with contextlib.redirect_stdout(io.StringIO()):
            g.run()
        games.append((n1, n2, g.turn_num, g.conceded is not None,
                      g.winner_of().name if g.winner_of() else "DRAW"))
    dt = time.perf_counter() - t0
    return dt, games


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261222)
    args = ap.parse_args()

    t0 = time.perf_counter()
    for _ in range(50):
        db = E.card_database()
    db_dt = time.perf_counter() - t0
    print(f"card_database x50: {db_dt * 1000:.2f} ms ({db_dt / 50 * 1000:.3f} ms/call), "
          f"cards={len(db)}")

    dt, games = run_batch(args.n, args.seed)
    wins = sum(1 for g in games if g[4] == "A")
    draws = sum(1 for g in games if g[4] == "DRAW")
    concedes = sum(1 for g in games if g[3])
    turns = sum(g[2] for g in games) / max(1, len(games))
    print(f"AI vs AI x{args.n}: {dt:.2f} s ({dt / args.n * 1000:.2f} ms/game)")
    print(f"  A胜率 {wins / max(1, len(games)):.1%}  平局 {draws}  投降 {concedes} "
          f"  平均回合 {turns:.1f}")

    # 确定性与稳定性：同 seed 复跑，结果序列必须完全一致
    k = min(args.n, 10)
    _, sig = run_batch(k, args.seed)
    _, sig2 = run_batch(k, args.seed)
    assert sig == sig2, "同 seed 结果不一致：引擎存在非确定性随机！"
    print(f"  确定性校验：前 {k} 局两次完全一致 ✓")


if __name__ == "__main__":
    main()
