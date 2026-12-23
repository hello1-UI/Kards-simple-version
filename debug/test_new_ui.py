# -*- coding: utf-8 -*-
"""GUI：签到 / 成就与对局记录 / 卡组分享码 的实机验证（系统 Python + tkinter）

运行：
    python debug/test_new_ui.py

注意：受管 Python 没有 tkinter，必须用系统 Python。
"""
import os
import sys
import tempfile
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ["KARDS_DATA_DIR"] = tempfile.mkdtemp(prefix="kards_newui_")
sys.argv += ["--no-fullscreen", "--no-update-check"]

import kards_i18n as i18n          # noqa: E402
import kards_deckcode as deckcode  # noqa: E402
import KARDS as gui                # noqa: E402

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  [OK] " if cond else "  [!!] ") + name + (f"  {extra}" if extra else ""))


def pump(root, times=2):
    for _ in range(times):
        try:
            root.update_idletasks()
            root.update()
        except tk.TclError:
            return


def find_toplevels(root, role=None):
    out = []
    try:
        kids = root.winfo_children()
    except tk.TclError:
        return out
    for w in kids:
        if not isinstance(w, tk.Toplevel):
            continue
        try:
            if not w.winfo_exists():
                continue
        except tk.TclError:
            continue
        if role is not None and getattr(w, "role", None) != role:
            continue
        out.append(w)
    return out


def close_all_tops(root):
    for w in find_toplevels(root):
        try:
            w.destroy()
        except tk.TclError:
            pass
    pump(root, 3)


def walk(w):
    out = []
    try:
        kids = w.winfo_children()
    except tk.TclError:
        return out
    for c in kids:
        out.append(c)
        out.extend(walk(c))
    return out


def labels_of(w):
    try:
        return [c.cget("text") for c in walk(w) if isinstance(c, tk.Label)]
    except tk.TclError:
        return []


def buttons_of(w):
    try:
        return [c for c in walk(w) if isinstance(c, tk.Button)]
    except tk.TclError:
        return []


def texts_of(w):
    return [c.cget("text") for c in buttons_of(w)]


def find_button(w, text, startswith=False):
    for b in buttons_of(w):
        try:
            t = str(b.cget("text"))
        except tk.TclError:
            continue
        if (t.startswith(text) if startswith else t == text):
            return b
    return None


def main():
    msgs = []
    gui.messagebox.showinfo = lambda title, msg, **kw: msgs.append(("info", title, msg))
    gui.messagebox.showwarning = lambda title, msg, **kw: msgs.append(("warn", title, msg))
    gui.messagebox.showerror = lambda title, msg, **kw: msgs.append(("err", title, msg))
    gui.App._account_dialog = lambda self, for_server=False: None
    gui.App.open_update_dialog = lambda self, auto=False: None

    i18n.set_lang("zh")
    app = gui.App()
    app.geometry("1100x760+30+20")
    app.deiconify()
    app.lift()
    pump(app, 16)
    close_all_tops(app)
    app.busy = False

    # ---------------------------------------------------------- 1
    print("1. 主菜单新增入口")
    check("签到按钮存在", getattr(app, "checkin_btn", None) is not None)
    check("成就按钮存在", getattr(app, "profile_btn", None) is not None)
    cb = str(app.checkin_btn.cget("text"))
    pb = str(app.profile_btn.cget("text"))
    check("签到按钮带红点（今天未签）", "签到" in cb and "●" in cb, cb)
    check("成就按钮初始无红点", "成就" in pb and "●" not in pb, pb)
    check("签到快捷键 N 已映射", gui.App.HOTKEYS.get("n") == "open_checkin_dialog")
    check("成就快捷键 B 已映射", gui.App.HOTKEYS.get("b") == "open_profile_dialog")

    # ---------------------------------------------------------- 2
    print("2. 签到窗口：领取 / 重复打开 / 窗口单例")
    app.open_checkin_dialog()
    pump(app, 6)
    wins = find_toplevels(app, role="checkin")
    check("签到窗已打开", len(wins) == 1, len(wins))
    win = wins[0]
    labs = labels_of(win)
    check("含标题", i18n.t("checkin_title") in labs)
    check("含 7 天卡片（第 1~7 天）",
          all(i18n.t("checkin_day", n=d) in labs for d in range(1, 8)),
          [x for x in labs if "天" in x][:9])
    check("含今日标记", i18n.t("checkin_today") in labs)
    check("含未签到提示", i18n.t("checkin_streak_zero") in labs)
    g0 = gui.account.get_currency(app.account)["gold"]
    btn = find_button(win, i18n.t("checkin_claim"))
    check("有「签到领取」按钮", btn is not None)
    msgs.clear()
    if btn is not None:
        btn.invoke()
        pump(app, 6)
    g1 = gui.account.get_currency(app.account)["gold"]
    check("领取后金币 +60", g1 - g0 == 60, (g0, g1))
    check("弹窗提示签到成功（+60）",
          any(m[0] == "info" and "+60" in m[2] for m in msgs), msgs)
    check("窗口仍开着（单例刷新不重建）", len(find_toplevels(app, role="checkin")) == 1)
    labs2 = labels_of(win)
    check("已领标记出现", labs2.count(i18n.t("checkin_claimed")) >= 1,
          labs2.count(i18n.t("checkin_claimed")))
    check("显示连续 1 天", i18n.t("checkin_streak", n=1) in labs2)
    check("显示累计签到 1 天", i18n.t("checkin_total", n=1) in labs2)
    btn2 = find_button(win, i18n.t("checkin_done_today"))
    check("按钮变为「今日已签到」且禁用",
          btn2 is not None and str(btn2.cget("state")) == "disabled")
    check("主菜单签到红点消失", "●" not in str(app.checkin_btn.cget("text")),
          app.checkin_btn.cget("text"))
    check("成就按钮出现红点（初次签到可领）", "●" in str(app.profile_btn.cget("text")),
          app.profile_btn.cget("text"))
    # 单例：再开一次返回同一个窗口
    again = app.open_checkin_dialog()
    check("重复打开返回同一窗口", again is win, again)
    win.destroy()
    pump(app, 4)

    # ---------------------------------------------------------- 3
    print("3. 成就窗口：列表 / 领取 / 页签切换")
    msgs.clear()
    app.open_profile_dialog()
    pump(app, 6)
    pws = find_toplevels(app, role="profile")
    check("成就窗已打开", len(pws) == 1, len(pws))
    pw = pws[0]
    labs = labels_of(pw)
    check("含「成就与战绩」标题", i18n.t("ach_title") in labs)
    check("含两个页签按钮",
          find_button(pw, i18n.t("ach_tab_ach")) is not None
          and find_button(pw, i18n.t("ach_tab_history")) is not None)
    check("含分组标题（对战/联机/战役/日常）",
          all(i18n.t(k) in labs for k in ("ach_grp_battle", "ach_grp_online",
                                          "ach_grp_campaign", "ach_grp_daily")),
          [x for x in labs if x in ("对战", "联机", "战役", "日常")])
    check("含成就「首战告捷」和「初次签到」",
          "首战告捷" in labs and "初次签到" in labs)
    check("含进度 1/1（初次签到）", "1/1" in labs, [x for x in labs if "/" in x][:6])
    claim_btns = [b for b in buttons_of(pw) if str(b.cget("text")) == i18n.t("ach_claim")]
    check("有 1 个可领取的成就按钮", len(claim_btns) == 1, len(claim_btns))
    d0 = gui.account.get_currency(app.account)["diamonds"]
    g0 = gui.account.get_currency(app.account)["gold"]
    msgs.clear()
    if claim_btns:
        claim_btns[0].invoke()
        pump(app, 6)
    g1 = gui.account.get_currency(app.account)["gold"]
    check("领取成就奖励 +50 金", g1 - g0 == 50, (g0, g1))
    check("领取弹窗提示", any(m[0] == "info" and "+50" in m[2] for m in msgs), msgs)
    check("领取后无更多可领按钮",
          not [b for b in buttons_of(pw) if str(b.cget("text")) == i18n.t("ach_claim")])
    check("成就按钮红点消失", "●" not in str(app.profile_btn.cget("text")),
          app.profile_btn.cget("text"))
    labs = labels_of(pw)
    check("出现「已领取」", i18n.t("ach_claimed") in labs)

    # 记录一场对局：解锁首战告捷 + 历史出现
    gui.achievements.record_game("win", nation="德国", my_hq=10,
                                 opp_nation="苏联", opponent="AI",
                                 mode="ai", name=app.account)
    app._refresh_profile_btn()
    check("新成就可领 → 成就按钮出现红点",
          "●" in str(app.profile_btn.cget("text")), app.profile_btn.cget("text"))
    # 切到「对局记录」页签
    hb = find_button(pw, i18n.t("ach_tab_history"))
    hb.invoke()
    pump(app, 6)
    hists = find_toplevels(app, role="profile")
    check("切页签后窗口仍在（内容重建）", len(hists) == 1)
    labs = labels_of(pw)
    check("对局记录出现场次计数「最近 1 场」", i18n.t("hist_count", n=1) in labs,
          [x for x in labs if "最近" in x])
    check("记录行含「胜」与「人机对战」",
          i18n.t("hist_win") in labs and i18n.t("hist_mode_ai") in labs)
    check("记录行含国家对阵与总部比分",
          any("德国  vs  苏联" in x for x in labs)
          and i18n.t("hist_hq", a=10, b=0) in labs, labs[-6:])
    # 切回成就页签
    find_button(pw, i18n.t("ach_tab_ach")).invoke()
    pump(app, 6)
    check("切回成就页签出现「首战告捷」", "首战告捷" in labels_of(pw))
    pw.destroy()
    pump(app, 3)

    # ---------------------------------------------------------- 4
    print("4. 卡组分享码：分享窗 / 复制 / 导入还原 / 自动切国家")
    app._build_deck_builder("德国", mp=False, casual=False)
    pump(app, 6)
    bf = app.builder_frame
    check("组卡页有「分享」按钮", find_button(bf, i18n.t("btn_share")) is not None,
          texts_of(bf))
    app._auto_fill()
    pump(app, 2)
    src_counts = dict(app.deck_counts)
    total_src = sum(src_counts.values())
    check("推荐卡组已填满 39 张", total_src == 39, total_src)
    msgs.clear()
    sw = app.on_share_deck()
    pump(app, 4)
    check("分享窗已打开", sw is not None and len(find_toplevels(app, role="deck_share")) == 1)
    code = getattr(sw, "code", "")
    check("分享码编码与模块一致", code == deckcode.encode("德国", src_counts))
    check("分享码已复制到剪贴板", app.clipboard_get() == code)
    labs = labels_of(sw)
    check("分享窗含提示与「已复制」",
          i18n.t("share_prompt") in labs and i18n.t("share_copied") in labs)
    check("分享窗含「复制分享码」按钮", find_button(sw, i18n.t("share_copy")) is not None)
    sw.destroy()
    pump(app, 3)

    # 清空后从导入框粘贴分享码
    app._auto_fill(clear=True)
    pump(app, 2)
    check("清空后卡组为空", sum(app.deck_counts.values()) == 0)
    app.on_import_deck()
    pump(app, 4)
    wins = [w for w in find_toplevels(app)
            if any(isinstance(c, tk.Text) for c in walk(w))]
    check("导入窗已打开", len(wins) >= 1, len(find_toplevels(app)))
    iw = wins[0]
    text_w = [c for c in walk(iw) if isinstance(c, tk.Text)][0]
    text_w.insert("1.0", "来看我的卡组：" + code + " 来打一局")
    msgs.clear()
    find_button(iw, i18n.t("btn_import_go")).invoke()
    pump(app, 6)
    check("分享码卡组已还原（39 张、完全一致）",
          app.deck_counts == src_counts and sum(app.deck_counts.values()) == 39,
          sum(app.deck_counts.values()))
    check("导入成功弹窗（含国家）",
          any(m[0] == "info" and "德国" in m[2] and "39" in m[2] for m in msgs), msgs)
    check("开始按钮已可用", str(app.start_btn.cget("state")) == "normal")

    # 自动切国家：切到苏联组卡页，再导入德国分享码
    app._build_deck_builder("苏联", mp=False, casual=False)
    pump(app, 4)
    check("当前国家为苏联", app.deck_nation == "苏联")
    app.on_import_deck()
    pump(app, 4)
    iw2 = [w for w in find_toplevels(app) if any(isinstance(c, tk.Text)
                                                for c in walk(w))][0]
    [c for c in walk(iw2) if isinstance(c, tk.Text)][0].insert("1.0", code)
    msgs.clear()
    find_button(iw2, i18n.t("btn_import_go")).invoke()
    pump(app, 8)
    check("导入德国码后自动切回德国组卡页", app.deck_nation == "德国")
    check("卡表仍完全一致", app.deck_counts == src_counts,
          (sum(app.deck_counts.values()), app.deck_nation))

    # 无效分享码：给出明确提示且不改动卡组
    before = dict(app.deck_counts)
    app.on_import_deck()
    pump(app, 4)
    iw3 = [w for w in find_toplevels(app) if any(isinstance(c, tk.Text)
                                                for c in walk(w))][0]
    [c for c in walk(iw3) if isinstance(c, tk.Text)][0].insert("1.0", "KARDS1-@@@bad")
    msgs.clear()
    find_button(iw3, i18n.t("btn_import_go")).invoke()
    pump(app, 5)
    check("损坏分享码给出提示", any(m[0] == "warn" for m in msgs), msgs)
    check("损坏分享码不改动卡组", app.deck_counts == before)
    try:
        iw3.destroy()
    except tk.TclError:
        pass
    pump(app, 2)

    app.destroy()
    print()
    if FAIL:
        print(f"FAILED: {len(FAIL)}/{len(PASS) + len(FAIL)}")
        for f in FAIL:
            print("  -", f)
        sys.exit(1)
    print(f"ALL OK ({len(PASS)} checks)")


if __name__ == "__main__":
    main()
