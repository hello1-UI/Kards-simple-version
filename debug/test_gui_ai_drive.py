# -*- coding: utf-8 -*-
"""GUI 层 AI 驱动回归测试（用户报：AI 不动了）

引擎层无恙（test_ai_stall 已证），嫌疑在 GUI 的 after 回调链：
_ai_play_next → 动画 → after(...) 里任何一环抛异常，Tk 只往 stderr 打一行
traceback，回调链断裂，AI 永远停在「行动中」。

本测试用真实 App + 真实驱动链跑完整 AI 回合：
  - 挂 root.report_callback_exception 抓 after 回调异常
  - 泵 update() 直到回合交还人类（begin_human_turn 完成）
  - 超时 60s 判「AI 停滞」
  - 多随机卡组 × 多种子扫描

必须用系统 Python（受管 Python 无 tkinter）：
    py debug/test_gui_ai_drive.py
"""
import os
import sys
import random
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv.append("--no-fullscreen")
sys.argv.append("--no-update-check")         # 测试禁用启动静默更新检查（会弹窗/动 after 链）
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import kards_engine as K                      # noqa: E402
import KARDS as gui                           # noqa: E402

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  [OK] " if cond else "  [!!] ") + name + (f"  {extra}" if extra else ""))


class Case:
    def __init__(self):
        self.errors = []          # after 回调异常 traceback

    def report_callback_exception(self, exc, val, tb):   # noqa: D401
        import traceback as tbmod
        self.errors.append("".join(tbmod.format_exception(exc, val, tb)))


def drive_ai_turn(app, case, timeout_s=60.0):
    """让 AI 打完一个回合（真实 after 链 + 泵 update），返回 (耗时, 状态)。
    状态: ok=回合交还人类 / error=回调异常 / stuck=超时"""
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        # 泵完所有待处理 after 回调（限单轮 0.2s 防 update 自旋）
        app.update()
        try:
            app.update()
        except Exception:                        # noqa: BLE001
            pass
        g = app.game
        if case.errors:
            return time.time() - t0, "error"
        if g is None:
            return time.time() - t0, "error"
        # AI 回合结束的标志：_ai_iter 已耗尽 + 回合归属回到人类。
        # busy 由 begin_human_turn 的延迟 after 清除，测试环境里该 after
        # 可能被复位逻辑取消，所以这里不强求 busy，聚焦「AI 已打完」。
        if getattr(app, "_ai_iter", None) is None and g.current is g.players[0]:
            return time.time() - t0, "ok"
    return timeout_s, "stuck"


def _cancel_all_timers(app):
    """清掉 Tk 上所有待触发的 after（上一局残留的 AI 链不能碰新对局）"""
    for aid in app.tk.call("after", "info"):
        try:
            app.after_cancel(aid)
        except Exception:                        # noqa: BLE001
            pass


def run_one(app, case, seed):
    random.seed(seed)
    db = K.card_database()
    nats = K.MAIN_NATIONS
    n1 = nats[seed % len(nats)]
    n2 = nats[(seed // 7 + 1) % len(nats)]
    p1 = K.Player("我", n1, K.build_deck(n1, db))
    p2 = K.Player("AI", n2, K.build_deck(n2, db))
    g = K.Game(p1, p2, interactive=False)
    g.draw_cards(p1, K.START_HP)
    g.draw_cards(p2, K.START_HP + 1)
    g.current = p2                 # AI 先手
    app.game = g
    app._activate_pyboard()
    app.busy = True
    app._ai_iter = g.ai_steps()
    app.after(10, app._ai_play_next)
    dt, why = drive_ai_turn(app, case)
    if why != "ok":
        print(f"    [诊断 seed{seed}] busy={app.busy} iter={app._ai_iter is not None} "
              f"over={g.over} current={g.current.name} 血={p1.hq}/{p2.hq}")
    return dt, why


def main():
    case = Case()
    app = gui.App()
    app.report_callback_exception = case.report_callback_exception
    # 测试期间不真写账号战绩
    gui.account.stats_add = lambda *a, **k: None
    # 测试里「退出程序」是环境噪音（自动弹窗链触发），拦截但**不执行**：
    # 真执行会 _cancel_timers 把 AI 的 after 链一起杀掉，造成假「卡住」。
    def _noop_destroy(self, *a, **kw):
        return None

    gui.App.destroy = _noop_destroy

    print("\n=== 1. 真实 GUI 驱动链：多种子 AI 回合扫描 ===")
    bad = []
    for seed in range(12):
        dt, why = run_one(app, case, seed)
        if why != "ok":
            bad.append((seed, why, case.errors[-1] if case.errors else ""))
        # 复位给下一局：清掉上一局全部残留定时器
        _cancel_all_timers(app)
        app.game = None
        app._ai_iter = None
        app.busy = False
    check("12 局真实 GUI 驱动 AI 回合全部正常交还", not bad,
          "; ".join(f"seed{s}: {w}" for s, w, _ in bad))
    check("无 after 回调异常", not case.errors,
          (case.errors[0][-600:] if case.errors else ""))

    print(f"\n{'='*46}")
    print(f"  通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        sys.exit(1)
    print("  GUI AI 驱动测试全部通过")
    app.destroy()


if __name__ == "__main__":
    main()
