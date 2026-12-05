# -*- coding: utf-8 -*-
"""走完整真实路径复现「AI 不动了」。

和 test_gui_ai_drive.py 的关键区别（那个测不出问题是因为绕开了真实链）：
  · 用 GUIGame（不是 core.Game）
  · _activate_pyboard() 挂 pygame 视图替身（unit_widgets / anim_* 全是 pygame 的）
  · 玩家先手，走真实 on_end_turn → _ai_phase_then_human → _ai_play_next
  · 主循环同时驱动 b.step(dt)（推进动画 on_done）和 app.update()（泵 Tk after）
  · anim_enabled=True（真实默认），走 attack/move 动画分支

为了加速，压缩所有延时（after / 动画时长），并抓 report_callback_exception。
"""
import os
import sys
import time
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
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


class Case:
    def __init__(self):
        self.errors = []

    def report_callback_exception(self, exc, val, tb):
        import traceback as tbmod
        s = "".join(tbmod.format_exception(exc, val, tb))
        self.errors.append(s)
        print("    [Tk 回调异常]\n" + s[-1200:])


def compress_timers(app, board):
    """把所有延时压缩到 1~2ms，加速复现，不改变链结构。"""
    app.ai_step_ms = 1
    orig_after = app.after

    def fast_after(ms, cb=None, *rest):
        return orig_after(min(2, max(1, int(ms))), cb, *rest) if cb else orig_after(ms)
    app.after = fast_after
    # 动画补间时长压缩（tweens 里每项 dur）
    orig_tween = board.tween if hasattr(board, "tween") else None
    return orig_after


def run_one(app, board, case, seed, max_turns=12):
    """跑一局：玩家每回合立刻结束回合，观察 AI 能否推进并交还。"""
    random.seed(seed)
    db = core.card_database()
    nats = core.MAIN_NATIONS
    p1 = core.Player("你", nats[seed % len(nats)], core.build_deck(nats[seed % len(nats)], db))
    p2 = core.Player("AI", nats[(seed // 7 + 1) % len(nats)],
                     core.build_deck(nats[(seed // 7 + 1) % len(nats)], db))
    g = gui.GUIGame(p1, p2, app.add_log, app.on_game_event)
    app.game = g
    app._activate_pyboard()
    board = app._pyboard
    compress_timers(app, board)
    app.busy = True
    app.refresh()
    app.initiative = "你"
    g.draw_cards(p1, core.START_HP)
    g.draw_cards(p2, core.START_HP)
    g.draw_cards(p2, 1)          # 后手多抽
    # 玩家先手
    app.begin_human_turn()
    board.start_intro()
    # intro 直接跳过（设 t_now 越过），避免开场动画阻塞
    if board.intro is not None:
        board.intro["t0"] = -10000

    player_turns = 0
    last_progress = time.time()
    last_key = None
    t0 = time.time()
    while time.time() - t0 < 40.0 and player_turns < max_turns and not g.over:
        board.step(16)
        app.update()
        if case.errors:
            return "error", player_turns, "回调异常"
        # 玩家回合：立刻点结束回合
        if not app.busy and g.current is p1 and not g.over:
            player_turns += 1
            app.on_end_turn()
            last_progress = time.time()
            last_key = f"p{player_turns}"
            continue
        # 进展检测：AI 手牌/场面/日志变化视为有进展
        key = (len(p2.hand), len(p2.board), len(p1.board), p1.hq, p2.hq,
               getattr(app, "_ai_iter", None) is not None, app.busy,
               g.current is p1)
        if key != last_key:
            last_key = key
            last_progress = time.time()
        # AI 回合卡住：busy=True、current=p2、iter 活着、8s 无任何进展
        if (app.busy and g.current is p2 and time.time() - last_progress > 8.0):
            return ("stuck", player_turns,
                    f"busy={app.busy} iter={getattr(app,'_ai_iter',None) is not None} "
                    f"over={g.over} 血={p1.hq}/{p2.hq} 手牌={len(p2.hand)} "
                    f"场={len(p2.board)} 日志尾={board.log_lines[-3:]}")
        time.sleep(0.003)

    if g.over:
        return "over", player_turns, ""
    if player_turns >= max_turns:
        return "ok", player_turns, ""
    return "timeout", player_turns, f" total={time.time()-t0:.1f}s"


def main():
    case = Case()
    app = gui.App()
    app.report_callback_exception = case.report_callback_exception
    gui.account.stats_add = lambda *a, **k: None

    def _noop_destroy(self, *a, **kw):
        return None
    gui.App.destroy = _noop_destroy

    print("\n=== 真实路径：GUIGame + pygame + on_end_turn，多种子扫描 ===")
    bad = []
    for seed in range(6):
        why, turns, extra = run_one(app, None, case, seed)
        print(f"  seed{seed}: {why}（玩家回合 {turns}）{('  ' + extra) if extra else ''}")
        if why not in ("ok", "over"):
            bad.append((seed, why, extra))
        # 复位
        for aid in app.tk.call("after", "info"):
            try:
                app.after_cancel(aid)
            except Exception:
                pass
        app._deactivate_pyboard()
        app.game = None
        app._ai_iter = None
        app.busy = False
        case.errors.clear()

    check("6 局真实路径 AI 回合均能推进并交还", not bad,
          "; ".join(f"s{s}:{w}({e})" for s, w, e in bad))
    print(f"\n{'='*46}")
    print(f"  通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        sys.exit(1)
    print("  真实路径复现：未发现 AI 停滞")


if __name__ == "__main__":
    main()
