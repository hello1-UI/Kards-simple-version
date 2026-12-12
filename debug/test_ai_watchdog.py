# -*- coding: utf-8 -*-
"""验证 AI 回合看门狗：after 链断裂时强制交还控制权，不让对局永久卡死。

用户症状「一直 AI 行动中、无任何动作」= _ai_play_next 的 after 链静默断裂
（打包版无控制台，回调异常被 Tk 吞）。看门狗是最后一道保险：
  · AI 回合开始挂看门狗，超时（AI_TURN_WATCHDOG_MS）仍 busy 就强制 end_turn + 交还
  · 异常步骤走 _ai_guard_failure，记日志 + 安全交还

本测试模拟两种断裂：
  1. next(_ai_iter) 抛非 StopIteration 异常 → _ai_guard_failure 立即交还
  2. AI 回合开始后把 _ai_play_next 的 after 全掐断 → 看门狗超时交还

用系统 Python（tkinter）。
"""
import os
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv.append("--no-fullscreen")
sys.argv.append("--no-update-check")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import KARDS as gui                           # noqa: E402
import kards_engine as core                   # noqa: E402

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  [OK] " if cond else "  [!!] ") + name + (f"  {extra}" if extra else ""))


def make_game(seed=7):
    random_seed = seed
    import random
    random.seed(random_seed)
    db = core.card_database()
    n = core.MAIN_NATIONS[0]
    p1 = core.Player("我", n, core.build_deck(n, db))
    p2 = core.Player("AI", core.MAIN_NATIONS[1], core.build_deck(core.MAIN_NATIONS[1], db))
    g = core.Game(p1, p2, interactive=False)
    g.draw_cards(p1, core.START_HP)
    g.draw_cards(p2, core.START_HP)
    return g, p1, p2


def pump(app, seconds):
    t0 = time.time()
    while time.time() - t0 < seconds:
        try:
            app.update()
        except Exception:
            pass
        time.sleep(0.01)


def main():
    app = gui.App()
    gui.account.stats_add = lambda *a, **k: None
    app.report_callback_exception = lambda *a: None

    def _noop_destroy(self, *a, **kw):
        return None
    gui.App.destroy = _noop_destroy

    logs = []
    app.add_log = lambda msg: logs.append(str(msg))

    print("\n=== 1. next() 抛异常 → 立即安全交还 ===")
    g, p1, p2 = make_game(1)
    app.game = g
    g.current = p2
    g.start_turn()
    app.busy = True

    class BrokenIter:
        def __next__(self):
            raise ValueError("模拟特定卡效果崩溃")
    app._ai_iter = BrokenIter()
    app._ai_turn_token = 1
    app._ai_turn_started = time.time()
    app.after(1, app._ai_play_next)
    pump(app, 3.0)
    check("异常步骤：busy 解除", not app.busy, f"busy={app.busy}")
    check("异常步骤：回合回到玩家", g.current is p1)
    check("异常步骤：日志记录了原因",
          any("AI 行动异常" in s for s in logs), str(logs[-2:]))

    print("\n=== 2. after 链断裂 → 看门狗超时交还 ===")
    logs.clear()
    g2, p1b, p2b = make_game(2)
    app.game = g2
    g2.current = p2b
    g2.start_turn()
    app.busy = True
    app._ai_iter = g2.ai_steps()
    # 缩短看门狗以便测试，模拟「AI 行动中但链断了」
    app.AI_TURN_WATCHDOG_MS = 1500
    app._ai_turn_token = 2
    app._ai_turn_started = time.time()
    app._schedule_ai_watchdog(2)
    # 故意不调度 _ai_play_next —— 模拟 after 链丢失，busy 永远 True
    pump(app, 6.0)
    check("看门狗：busy 解除", not app.busy, f"busy={app.busy}")
    check("看门狗：回合回到玩家", g2.current is p1b)
    check("看门狗：日志记录了超时",
          any("行动超时" in s for s in logs), str(logs[-2:]))

    print("\n=== 3. 残留回调不得结束玩家回合 ===")
    # 场景：AI 认输/对局结束后，after 链上还排着一次 _ai_play_next。
    # 此时 _ai_iter=None、busy=False、current=玩家。旧代码会 next(None) 抛
    # TypeError → 兜底无条件 end_turn()，把玩家刚开始的回合吃掉。
    logs.clear()
    g3, p1c, p2c = make_game(3)
    app.game = g3
    g3.current = p1c
    app.busy = False
    app._ai_iter = None
    hand_before = len(p1c.hand)
    app._ai_play_next()                       # 残留回调
    check("残留回调：回合仍属玩家", g3.current is p1c,
          f"current={g3.current.name}")
    check("残留回调：busy 未被改动", app.busy is False)
    check("残留回调：没被记成 AI 异常",
          not any("AI 行动异常" in s for s in logs), str(logs[-2:]))
    check("残留回调：玩家手牌未受影响", len(p1c.hand) == hand_before,
          f"{hand_before} → {len(p1c.hand)}")

    print(f"\n{'='*46}")
    print(f"  通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        sys.exit(1)
    print("  AI 看门狗兜底测试全部通过")


if __name__ == "__main__":
    main()
