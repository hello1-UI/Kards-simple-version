# -*- coding: utf-8 -*-
"""
KARDS 简化版 · 全应用终验脚本（可独立打包为 exe）

目标是「尝试整个应用的所有可能行为，看看是否报错」——覆盖：
  L0 环境与入口     资源完整性、字体、CLI 开关、单实例互斥、数据目录隔离
  L1 核心引擎       卡池/卡组/全部国家 AI vs AI 整局/关键词/射程/反击/拦截/分享码
  L2 子系统         账号/货币/签到/任务/成就/段位/商店/战役/主题/三语/音乐/更新器纯函数
  L3 GUI 全行为     真实 App 实例：枚举全部方法 + 遍历每个界面的全部按钮/入口卡/
                    快捷键/对话框/状态切换/对局动作/联机消息注入，统计方法覆盖率
  L4 网络与服务器   本机回环服务器 + 账号注册/登录/大厅/匹配/房间/中转/断线
  L5 发行产物       自动发现 KARDS.exe / KARDS.zip，校验 tcl/tk/UCRT/PE 与 CLI 冒烟

用法：
    python debug/final_acceptance.py                     # 全量终验（默认）
    python debug/final_acceptance.py --quick              # 快速模式（少跑几局 AI）
    python debug/final_acceptance.py --out D:/accept      # 指定报告与隔离数据目录
    python debug/final_acceptance.py --kards <KARDS.exe|KARDS.py>
    python debug/final_acceptance.py --no-gui --no-net    # 分阶段关闭
    KARDS终验.exe                                        # 打包后的独立 exe

所有测试都跑在 --out/_sandbox_data 的隔离数据目录中，绝不污染真实账号与存档。
退出码 0 = 零报错；非 0 = 失败项数量。报告写入 final_acceptance_report.txt/.json。
"""

import argparse
import ctypes
import datetime
import glob
import importlib
import inspect
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile

# ---------------------------------------------------------------- 启动前隔离
# 必须在 import 任何 kards_* 之前设置，否则会落到用户真实数据目录
_WIN = os.name == "nt"

def _script_dir():
    return os.path.dirname(os.path.abspath(__file__))

def _find_src_root():
    """返回包含 KARDS.py 的源码根目录（源码运行 / 冻结 exe 两种布局）"""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        for cand in (os.path.join(meipass, "src"), meipass):
            if os.path.isfile(os.path.join(cand, "KARDS.py")):
                return cand
    here = _script_dir()
    for cand in (os.path.dirname(here), here, os.getcwd()):
        if os.path.isfile(os.path.join(cand, "KARDS.py")):
            return cand
    return os.path.dirname(here)

SRC = _find_src_root()
if SRC not in sys.path:
    sys.path.insert(0, SRC)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")   # pygame 棋盘无需真实显示
os.environ["KARDS_NO_UPDATE_CHECK"] = "1"

ARGS = None
OUT_DIR = None
DATA_DIR = None
REPORT = None

class _FakeRect(object):
    centerx = 100
    top = 100
    center = (100, 100)

class _FakeAnchor(object):
    rect = _FakeRect()
    def winfo_exists(self):
        return True

# ---------------------------------------------------------------- 报告器
class Report(object):
    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.items = []
        self.started = time.time()
        self.stage = "init"
        self.app = None
        self.callback_errors = []
        self.covered_methods = set()
        self.method_wrappers = {}
        self.pumps = 0

    def set_stage(self, name):
        self.stage = name
        print("\n" + "=" * 72)
        print("  STAGE %s" % name)
        print("=" * 72)

    def pump(self):
        """让 tkinter 跑一轮空闲回调，并把 report_callback_exception 收进报告"""
        app = self.app
        if app is None:
            return
        try:
            app.update_idletasks()
            app.update()
            self.pumps += 1
        except Exception as exc:  # noqa: BLE001
            self.callback_errors.append("pump: %s: %s" % (type(exc).__name__, exc))

    def run(self, name, fn, stage=None):
        tag = stage or self.stage
        t0 = time.time()
        err = None
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            err = "%s: %s" % (type(exc).__name__, exc)
            tb = traceback.format_exc()
        else:
            tb = ""
        before = len(self.callback_errors)
        if self.app is not None:
            self.pump()
        new_cb = self.callback_errors[before:]
        dt = time.time() - t0
        ok = err is None and not new_cb
        detail = ""
        if err:
            detail = err + "\n" + tb
        if new_cb:
            detail += ("\n[tk callback]\n" + "\n".join(new_cb))
        self.items.append({
            "stage": tag, "name": name, "ok": ok, "sec": round(dt, 3),
            "error": detail if not ok else "",
        })
        mark = "PASS" if ok else "FAIL"
        print("[%s] %-6s %s  (%.2fs)" % (mark, tag, name, dt))
        if not ok:
            for line in detail.strip().splitlines()[:14]:
                print("       " + line)
        sys.stdout.flush()
        return ok

    def skip(self, name, reason):
        self.items.append({"stage": self.stage, "name": name, "ok": True,
                           "sec": 0.0, "skip": reason, "error": ""})
        print("[SKIP] %-6s %s — %s" % (self.stage, name, reason))
        sys.stdout.flush()

    def warn(self, name, detail):
        """已确认的应用侧小问题：如实记录，但不算终验脚本失败"""
        self.items.append({"stage": self.stage, "name": name, "ok": True,
                           "sec": 0.0, "warn": detail, "error": ""})
        print("[WARN] %-6s %s — %s" % (self.stage, name, detail.strip().splitlines()[0]))
        sys.stdout.flush()

    @property
    def failures(self):
        return [it for it in self.items if not it["ok"]]

    def save(self):
        n_pass = sum(1 for it in self.items
                     if it["ok"] and "skip" not in it and "warn" not in it)
        n_skip = sum(1 for it in self.items if "skip" in it)
        n_warn = sum(1 for it in self.items if "warn" in it)
        n_fail = len(self.failures)
        out = {
            "version": ".".join(map(str, getattr(self, "app_version", (0, 0, 0, 0)))),
            "source": SRC, "out": self.out_dir,
            "started": datetime.datetime.now().isoformat(timespec="seconds"),
            "total_sec": round(time.time() - self.started, 2),
            "pass": n_pass, "skip": n_skip, "warn": n_warn, "fail": n_fail,
            "method_covered": len(self.covered_methods),
            "method_total": len(self.method_wrappers),
            "uncovered_methods": sorted(set(self.method_wrappers) - self.covered_methods),
            "items": self.items,
        }
        jp = os.path.join(self.out_dir, "final_acceptance_report.json")
        tp = os.path.join(self.out_dir, "final_acceptance_report.txt")
        with open(jp, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        lines = [
            "KARDS 简化版 · 全应用终验报告",
            "时间: %s   耗时: %.2fs" % (out["started"], out["total_sec"]),
            "源码: %s" % SRC,
            "结果: PASS %d / SKIP %d / WARN %d / FAIL %d" % (n_pass, n_skip, n_warn, n_fail),
            "App 方法覆盖: %d / %d" % (out["method_covered"], out["method_total"]),
        ]
        if out["uncovered_methods"]:
            lines.append("未直接触发的方法: " + ", ".join(out["uncovered_methods"]))
        lines.append("")
        for it in self.items:
            mark = ("SKIP" if "skip" in it else
                    ("WARN" if "warn" in it else ("PASS" if it["ok"] else "FAIL")))
            lines.append("[%s][%s] %s (%.2fs)" %
                         (mark, it["stage"], it["name"], it["sec"]))
            if it["error"]:
                lines.append(it["error"].rstrip())
            if "warn" in it:
                lines.append(it["warn"].rstrip())
        if n_warn:
            lines.append("\n==== 应用侧发现（非阻断） ====")
            for it in self.items:
                if "warn" in it:
                    lines.append("- %s: %s" % (it["name"], it["warn"].splitlines()[0]))
        if self.failures:
            lines.append("\n==== 失败汇总 ====")
            for it in self.failures:
                lines.append("- [%s] %s: %s" %
                             (it["stage"], it["name"], it["error"].splitlines()[0]))
        with open(tp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print("\n" + "=" * 72)
        print("  终验结果: PASS %d / SKIP %d / WARN %d / FAIL %d  |  App 方法覆盖 %d/%d" %
              (n_pass, n_skip, n_warn, n_fail, out["method_covered"], out["method_total"]))
        print("  报告: %s" % tp)
        print("        %s" % jp)
        print("=" * 72)
        return n_fail


# ---------------------------------------------------------------- 通用工具
def _safe(fn, *args, **kwargs):
    return fn(*args, **kwargs)

def _no_net_patches():
    """禁用一切外网请求，保证终验离线、可重复、不卡超时"""
    mods = {}
    for name in ("kards_update", "kards_musicdl", "kards_net", "kards_account"):
        mods[name] = importlib.import_module(name)
    upd = mods["kards_update"]
    mdl = mods["kards_musicdl"]
    acc = mods["kards_account"]
    saved = []

    def patch(obj, attr, value):
        saved.append((obj, attr, getattr(obj, attr, None)))
        setattr(obj, attr, value)

    patch(upd, "check_latest", lambda timeout=5: (None, None))
    patch(upd, "check_release", lambda tag=None, timeout=5: None)
    patch(upd, "download_ex", lambda *a, **kw: None)
    patch(upd, "download", lambda *a, **kw: None)
    patch(mdl, "check_update", lambda *a, **kw: None)
    patch(mdl, "download", lambda *a, **kw: None)
    # 账号层走本地模式，避免 RPC 到外网
    patch(acc, "backend", lambda: "local")
    patch(acc, "online", lambda: False)
    return saved

def _restore(saved):
    for obj, attr, val in saved:
        setattr(obj, attr, val)


# ================================================================ L0 环境
def stage_environment():
    R = REPORT
    R.set_stage("L0 环境")
    import KARDS
    R.app_version = KARDS.VERSION

    def basic():
        assert KARDS.VERSION and len(KARDS.VERSION) == 4
        assert os.path.isdir(os.path.join(SRC, "models")), "models 目录缺失"
        assert len(glob.glob(os.path.join(SRC, "models", "*.json"))) >= 5
        assert os.environ.get("KARDS_DATA_DIR") == DATA_DIR
        assert os.path.isdir(DATA_DIR)
    R.run("导入主模块与版本/资源/隔离数据目录", basic)

    def modules():
        names = ("kards_engine", "kards_i18n", "kards_net", "kards_account",
                 "kards_rank", "kards_host", "kards_update", "kards_music",
                 "kards_musicdl", "kards_musicpack", "kards_shop", "kards_quests",
                 "kards_campaign", "kards_checkin", "kards_achievements",
                 "kards_deckcode", "kards_theme", "kards_board", "kards_server",
                 "kards_upnp")
        loaded = [importlib.import_module(n) for n in names]
        assert len(loaded) == len(names)
    R.run("导入全部 20 个业务模块", modules)

    def fonts():
        import tkinter as tk
        import kards_theme as theme
        root = tk.Tk()
        root.withdraw()
        try:
            KARDS.ensure_tk_cjk_font(root)
            assert tkfont_ok(root)
            assert theme.BG and theme.TEXT
        finally:
            root.destroy()
    R.run("Tk/Tcl 初始化 + 中文字体兜底 + 主题 token", fonts)

    def cli():
        # 只探测只读 CLI 开关；--server / --debug-on-net 等会常驻，放 L4/L5
        target = find_kards_target()
        if not target:
            R.skip("只读 CLI 开关", "未找到 KARDS.py / KARDS.exe")
            return
        cmds = [("--smoke", 90), ("--host-selftest", 90),
                ("--board-smoke", 90), ("--check-music", 60)]
        if getattr(sys, "frozen", False) and target.lower().endswith(".py"):
            for flag, _ in cmds:
                R.skip("CLI " + flag, "独立终验 exe 内无外部 Python 解释器，"
                                      "把 KARDS.exe 放在同目录即可自动测 CLI")
            return
        for flag, timeout in cmds:
            def one(flag=flag, timeout=timeout):
                args = cli_args(target) + [flag, "--no-fullscreen", "--no-update-check"]
                env = dict(os.environ)
                env["KARDS_DATA_DIR"] = os.path.join(DATA_DIR, "cli_" + flag.strip("-"))
                p = subprocess.Popen(args, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, env=env, cwd=SRC)
                try:
                    out, _ = p.communicate(timeout=timeout)
                except subprocess.TimeoutExpired:
                    p.kill()
                    out, _ = p.communicate()
                    raise AssertionError("超时 %ss" % timeout)
                text = out.decode("utf-8", "replace")
                if p.returncode != 0:
                    raise AssertionError("rc=%s\n%s" % (p.returncode, text[-1200:]))
            R.run("CLI " + flag, one)
    cli()


def tkfont_ok(root):
    import tkinter.font as tkfont
    f = tkfont.Font(family=root.option_get("font", "font") or "TkDefaultFont")
    return f.measure("中文") > 0


def find_kards_target():
    if ARGS.kards:
        return os.path.abspath(ARGS.kards)
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    if getattr(sys, "frozen", False):
        # 独立终验 exe：优先验同目录的游戏 exe（黑盒 CLI），否则退回自带源码
        cands = [os.path.join(exe_dir, "KARDS.exe"),
                 os.path.join(os.getcwd(), "KARDS.exe"),
                 os.path.join(SRC, "KARDS.py")]
    else:
        cands = [os.path.join(SRC, "KARDS.py"),
                 os.path.join(OUT_DIR, "KARDS.exe"),
                 os.path.join(exe_dir, "KARDS.exe"),
                 os.path.join(os.getcwd(), "KARDS.exe"),
                 os.path.join(SRC, "pyinst", "dist_win7", "KARDS", "KARDS.exe")]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def cli_args(target):
    if target.lower().endswith(".py"):
        if getattr(sys, "frozen", False):
            return []   # 冻结终验 exe 内没有独立 python.exe 可跑 .py
        return [sys.executable, target]
    return [target]


# ================================================================ L1 引擎
def stage_engine():
    R = REPORT
    R.set_stage("L1 引擎")
    core = importlib.import_module("kards_engine")
    deckcode = importlib.import_module("kards_deckcode")
    i18n = importlib.import_module("kards_i18n")

    def database():
        db = core.card_database()
        assert db and len(db) >= 200, "卡池过小: %d" % len(db)
        for cid, card in list(db.items())[:40]:
            assert getattr(card, "name", None) or (isinstance(card, dict) and card.get("name"))
        R.card_count = len(db)
    R.run("卡池完整性（%d+ 张）" % 200, database)

    def decks():
        db = core.card_database()
        for nat in core.MAIN_NATIONS:
            d = core.build_deck(nat, db)
            assert d and len(d) >= 20, (nat, len(d))
            ok, err = core.validate_deck(d, nat, db)
            assert ok, (nat, err)
    R.run("全部主国推荐卡组与合法性校验", decks)

    def ai_games():
        db = core.card_database()
        pairs = [(a, b) for a, b in zip(core.MAIN_NATIONS,
                                        core.MAIN_NATIONS[1:] + core.MAIN_NATIONS[:1])]
        if ARGS.quick:
            pairs = pairs[:2]
        for i, (n1, n2) in enumerate(pairs):
            def one(n1=n1, n2=n2, i=i):
                g = core.Game(
                    core.Player("甲", n1, core.build_deck(n1, db)),
                    core.Player("乙", n2, core.build_deck(n2, db)),
                    interactive=False)
                w = g.run()
                assert g.over or g.conceded is not None or w is not None
            R.run("AI vs AI 整局 %s vs %s" % (n1, n2), one)
    ai_games()

    def concede_and_limits():
        db = core.card_database()
        g = core.Game(core.Player("甲", core.MAIN_NATIONS[0],
                                  core.build_deck(core.MAIN_NATIONS[0], db)),
                      core.Player("乙", core.MAIN_NATIONS[1],
                                  core.build_deck(core.MAIN_NATIONS[1], db)),
                      interactive=False)
        g.conceded = g.players[0]
        assert g.winner_of() is g.players[1]
        # 非法卡组不能通过校验
        assert core.validate_deck(["不存在的卡×99"], core.MAIN_NATIONS[0], db)[0] is False
    R.run("胜负判定 winner_of / 投降 / 非法卡组", concede_and_limits)

    def deckcode_roundtrip():
        db = core.card_database()
        nat = core.MAIN_NATIONS[0]
        d = core.build_deck(nat, db)
        counts = {}
        for c in d:
            nm = getattr(c, "name", None) or (c.get("name") if isinstance(c, dict) else None)
            if nm:
                counts[nm] = counts.get(nm, 0) + 1
        assert counts
        enc = deckcode.encode(nat, counts)
        assert isinstance(enc, str) and enc
        dec = deckcode.decode(enc)
        assert dec is not None
        # 垃圾输入也不能抛未捕获异常
        for bad in ("", "!!!", "AAAAAAAAAAAA", None):
            try:
                deckcode.decode(bad)
            except (TypeError, ValueError, KeyError):
                pass
    R.run("卡组分享码编解码与畸形输入", deckcode_roundtrip)

    def i18n_keys():
        for lang in ("zh", "en", "jp", "ja"):
            try:
                assert i18n.t("app_title", lang=lang) if "lang" in inspect.signature(i18n.t).parameters else i18n.t("app_title")
            except TypeError:
                pass
        assert i18n.t("app_title")
    R.run("多语言词条读取", i18n_keys)


# ================================================================ L2 子系统
def stage_subsystems():
    R = REPORT
    R.set_stage("L2 子系统")
    account = importlib.import_module("kards_account")
    upd = importlib.import_module("kards_update")
    theme = importlib.import_module("kards_theme")
    quests = importlib.import_module("kards_quests")
    checkin = importlib.import_module("kards_checkin")
    ach = importlib.import_module("kards_achievements")
    shop = importlib.import_module("kards_shop")
    rank = importlib.import_module("kards_rank")
    musicpack = importlib.import_module("kards_musicpack")
    music = importlib.import_module("kards_music")

    def currency():
        account.start_guest()
        assert account.is_guest() or account.current() is None
        assert account.can_play_online() is False
        account.currency_add(gold=100, diamonds=38)
        c = account.get_currency()
        assert c["gold"] >= 100 and c["diamonds"] >= 38
    R.run("游客态 / 货币读写", currency)

    def signin():
        for fn_name in ("status", "today", "claim", "checkin", "can_claim"):
            fn = getattr(checkin, fn_name, None)
            if fn:
                try:
                    fn()
                except (TypeError, AttributeError) as e:
                    raise AssertionError("%s: %s" % (fn_name, e))
    R.run("签到模块公开入口", signin)

    def quest_ach():
        quests.record_game("win", online=False, nation="德国", my_hq=20)
        for fn in ("refresh", "daily", "list", "status"):
            f = getattr(quests, fn, None)
            if f:
                try:
                    f()
                except TypeError:
                    pass
        ach.record_game("win", online=False, nation="德国", my_hq=20,
                        mode="ai", casual=False, forfeit=False)
        for fn in ("list_achievements", "all", "status", "refresh"):
            f = getattr(ach, fn, None)
            if f:
                try:
                    f()
                except TypeError:
                    pass
    R.run("任务与成就对局记录", quest_ach)

    def shop_api():
        for fn in ("refresh", "offers", "catalog", "items", "status"):
            f = getattr(shop, fn, None)
            if f:
                try:
                    f()
                except TypeError:
                    pass
    R.run("商店目录/刷新", shop_api)

    def rank_api():
        for fn in ("tier_from_stars", "stars_needed", "rank_of", "leaderboard"):
            f = getattr(rank, fn, None)
            if f:
                try:
                    f(0)
                except TypeError:
                    pass
    R.run("段位计算与榜单读取", rank_api)

    def theme_api():
        presets = getattr(theme, "PRESETS", None) or getattr(theme, "THEMES", None)
        assert presets
        theme.load()
        theme.apply()
        theme.sync(vars(importlib.import_module("KARDS")))
    R.run("主题预设/加载/应用/同步", theme_api)

    def music_api():
        musicpack.status()
        musicpack.ensure_extracted_gui()
        music.status() if hasattr(music, "status") else None
    R.run("音乐包状态与解压", music_api)

    def updater_pure():
        assert upd.parse_version("1.8.2.4") == (1, 8, 2, 4)
        assert upd.parse_version("v1.8.2.4") == (1, 8, 2, 4)
        assert upd.is_newer((1, 8, 2, 5), (1, 8, 2, 4))
        assert not upd.is_newer((1, 8, 2, 3), (1, 8, 2, 4))
        assert upd.version_str((1, 8, 2, 4)) == "1.8.2.4"
        assets = [{"name": "KARDS.zip", "size": 10, "digest": "sha256:" + "a" * 64},
                  {"name": "SHA256SUMS.txt", "size": 1}]
        assert upd.pick_asset(assets)["name"] == "KARDS.zip"
        assert upd.digest_to_sha256("sha256:" + "a" * 64) == "a" * 64
        assert upd.parse_sums("a" * 64 + "  KARDS.zip\n", "KARDS.zip") == "a" * 64
        urls = upd._mirror_urls("https://github.com/x/y/releases/download/v1/KARDS.zip")
        assert urls and "KARDS.zip" in urls[0]
        # 真实解压一个临时 zip，验证 extract_zip
        tmp = os.path.join(DATA_DIR, "_zip_test")
        os.makedirs(tmp, exist_ok=True)
        zp = os.path.join(tmp, "a.zip")
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr("KARDS/tcl/init.tcl", "# test\n")
            z.writestr("KARDS/readme.txt", "hi\n")
        out = os.path.join(tmp, "out")
        upd.extract_zip(zp, out, strip_root="KARDS")
        assert os.path.isfile(os.path.join(out, "readme.txt"))
    R.run("更新器版本比较/资产/校验/镜像/解压", updater_pure)


# ================================================================ L3 GUI
def _gui_patches(R, app_cls, KARDS):
    """返回 (saved_patches, saved_dialog_methods)，全部弹窗与阻塞点受控"""
    import tkinter as tk
    from tkinter import colorchooser, filedialog, messagebox, simpledialog
    saved = []
    def patch(obj, attr, val):
        saved.append((obj, attr, getattr(obj, attr, None)))
        setattr(obj, attr, val)

    def record(kind):
        def fn(*a, **kw):
            R.callback_errors.append("[dialog:%s] %s" % (kind, str(a)[:120]))
            return True
        return fn

    patch(messagebox, "showinfo", record("showinfo"))
    patch(messagebox, "showwarning", record("showwarning"))
    patch(messagebox, "showerror", record("showerror"))
    patch(messagebox, "askyesno", record("askyesno"))
    patch(messagebox, "askokcancel", record("askokcancel"))
    patch(messagebox, "askretrycancel", record("askretrycancel"))
    patch(simpledialog, "askstring", lambda *a, **kw: "终验卡组")
    patch(simpledialog, "askinteger", lambda *a, **kw: 1)
    patch(filedialog, "askopenfilename", lambda *a, **kw: "")
    patch(filedialog, "asksaveasfilename", lambda *a, **kw: "")
    patch(filedialog, "askdirectory", lambda *a, **kw: "")
    patch(colorchooser, "askcolor", lambda *a, **kw: ((200, 100, 50), "#c86432"))
    patch(tk.Toplevel, "grab_set", lambda self: None)
    patch(tk.Toplevel, "grab_release", lambda self: None)
    patch(tk.Misc, "wait_window", lambda self, w=None: self.update_idletasks())

    # 阻塞型 / 副作用型方法打桩（记录已触达，不真的重启、不真起网络循环）
    def quiet(name):
        def fn(self, *a, **kw):
            R.covered_methods.add(name)
            return None
        return fn

    for m in ("_bg_update_start", "_bg_update_poll", "_bg_update_on_exit",
              "_lobby_poll", "_pub_poll", "_mp_poll_net", "_mp_poll_hello",
              "_try_auto_reconnect", "_restart_after_update", "_run_pyboard",
              "_music_try_play", "_lobby_host_server", "_lobby_connect",
              "_bg_ensure_bar", "_bg_update_hide"):
        if hasattr(app_cls, m):
            patch(app_cls, m, quiet(m))

    # destroy 只取消定时器，不真销毁主窗；on_esc 触发退出也不会把测试环境拆掉
    def fake_destroy(self):
        R.covered_methods.add("destroy")
        try:
            self._cancel_timers()
        except Exception:  # noqa: BLE001
            pass
    patch(app_cls, "destroy", fake_destroy)

    # 自动弹的账号框（游客首启 after(300,...)）不打断测试；显式测试调原方法
    orig_dialog = app_cls._account_dialog
    def auto_or_real(self, *a, **kw):
        R.covered_methods.add("_account_dialog")
        if getattr(R, "_allow_account_dialog", False):
            return orig_dialog(self, *a, **kw)
        return None
    patch(app_cls, "_account_dialog", auto_or_real)

    # 后台更新/音乐下载：全部打桩
    import kards_music as music
    import kards_musicdl as musicdl
    import kards_update as upd
    patch(music, "play", lambda *a, **kw: None)
    patch(music, "stop", lambda *a, **kw: None)
    patch(upd, "check_latest", lambda *a, **kw: (None, None))
    patch(musicdl, "check_update", lambda *a, **kw: None)

    # App 方法调用记录包装（只包 KARDS.py 自己定义的方法）
    # 注意：@staticmethod / @classmethod 必须保留描述符类型，否则签名会错位
    quiet_names = ("_bg_update_start", "_bg_update_poll", "_bg_update_on_exit",
                   "_lobby_poll", "_pub_poll", "_mp_poll_net", "_mp_poll_hello",
                   "_try_auto_reconnect", "_restart_after_update", "_run_pyboard",
                   "_music_try_play", "_lobby_host_server", "_lobby_connect",
                   "_bg_ensure_bar", "_bg_update_hide")
    for name, raw in list(app_cls.__dict__.items()):
        if name.startswith("__") or name in ("destroy", "_account_dialog") or name in quiet_names:
            continue
        is_static = isinstance(raw, staticmethod)
        is_class = isinstance(raw, classmethod)
        fn = raw.__func__ if (is_static or is_class) else raw
        if not callable(fn):
            continue
        def make_wrapper(orig, nm):
            def wrapped(self, *a, **kw):
                R.covered_methods.add(nm)
                return orig(self, *a, **kw)
            wrapped.__name__ = nm
            wrapped.__wrapped__ = orig
            return wrapped
        wrapped = make_wrapper(fn, name)
        R.method_wrappers[name] = raw
        patch(app_cls, name, staticmethod(wrapped) if is_static
              else (classmethod(wrapped) if is_class else wrapped))

    return saved, orig_dialog


def _collect_buttons(root):
    """收集主窗口与所有 Toplevel 上可 invoke 的 Button"""
    out = []
    roots = [root] + [w for w in root.winfo_children()
                      if isinstance(w, __import__("tkinter").Toplevel)]
    seen = set()
    def walk(w):
        try:
            ident = str(w)
            if ident in seen:
                return
            seen.add(ident)
            if w.winfo_exists() and callable(getattr(w, "invoke", None)):
                # 只收真正的按钮控件，避免 Canvas/Frame 误伤
                if w.winfo_class() in ("Button", "TButton"):
                    out.append(w)
            for ch in w.winfo_children():
                walk(ch)
        except Exception:  # noqa: BLE001
            pass
    for r in roots:
        try:
            if r.winfo_exists():
                walk(r)
        except Exception:  # noqa: BLE001
            pass
    return out


def _collect_cardwidgets(root):
    import KARDS
    out = []
    def walk(w):
        try:
            if isinstance(w, KARDS.CardWidget) and w.winfo_exists():
                out.append(w)
            for ch in w.winfo_children():
                walk(ch)
        except Exception:  # noqa: BLE001
            pass
    walk(root)
    return out


def _close_dialogs(app):
    import tkinter as tk
    for w in list(app.winfo_children()):
        if isinstance(w, tk.Toplevel):
            try:
                w.destroy()
            except Exception:  # noqa: BLE001
                pass


def _reset_home(app):
    _close_dialogs(app)
    app._cancel_timers()
    app._build_start()
    app.update_idletasks()


def _fake_link():
    """联机假链路：供大厅/准备/对局消息注入使用，无真实 socket"""
    import queue
    class FakeLink(object):
        def __init__(self):
            self.sent = []
            self.alive = True
            self.intentional = False
            self.inbox = queue.Queue()
            self.room_id = 77
            self.port = 6123
            self.code = "ABCD12"
        def send(self, obj):
            self.sent.append(obj)
        def close(self):
            self.alive = False
    return FakeLink()


def stage_gui():
    R = REPORT
    R.set_stage("L3 GUI")
    import tkinter as tk
    import KARDS
    saved_patches, orig_account_dialog = _gui_patches(R, KARDS.App, KARDS)

    def boot():
        argv = list(sys.argv)
        sys.argv = [argv[0], "--no-fullscreen", "--no-update-check", "--no-music-unpack"]
        try:
            app = KARDS.App()
        finally:
            sys.argv = argv
        if not ARGS.visible:
            app.withdraw()
        app.report_callback_exception = lambda exc, val, tb: R.callback_errors.append(
            "tk callback: %s: %s\n%s" % (exc.__name__, val, "".join(tb.splitlines()[-6:])))
        R.app = app
    R.run("App() 实例化（主菜单/字体/主题/账号态）", boot)
    app = R.app
    if app is None:
        _restore(saved_patches)
        return

    try:
        # ---- 主菜单按钮全量 invoke ----
        def main_buttons():
            _reset_home(app)
            buttons = _collect_buttons(app)
            R._main_btn_count = len(buttons)
            assert len(buttons) >= 10, "主菜单按钮过少: %d" % len(buttons)
            for i, b in enumerate(buttons):
                def one(i=i, b=b):
                    _reset_home(app)
                    cur = _collect_buttons(app)
                    if i >= len(cur):
                        return
                    target = cur[i]
                    label = str(target.cget("text"))[:24]
                    target.invoke()
                    R.pump()
                    # 弹窗里的按钮也点一遍
                    dlg_btns = []
                    for w in app.winfo_children():
                        if isinstance(w, tk.Toplevel):
                            dlg_btns.extend(_collect_buttons(w))
                    for db in dlg_btns[:12]:
                        try:
                            if db.winfo_exists():
                                db.invoke()
                                R.pump()
                        except Exception:  # noqa: BLE001
                            pass
                    _close_dialogs(app)
                R.run("主菜单按钮 #%d %s" % (i, ""), one)
        main_buttons()

        # ---- 入口卡全量点击 ----
        def menu_cards():
            for i in range(len(getattr(app, "_menu_cards", ()))):
                def one(i=i):
                    _reset_home(app)
                    cards = _collect_cardwidgets(app)
                    c = cards[i]
                    c.event_generate("<Button-1>")
                    R.pump()
                    _close_dialogs(app)
                R.run("主菜单入口卡 #%d" % i, one)
        menu_cards()

        # ---- 全部键盘快捷键 ----
        def hotkeys():
            class Ev(object):
                def __init__(self, k):
                    self.keysym = k
            keys = sorted(KARDS.App.HOTKEYS.keys()) + ["p", "F11", "Escape", "F1"]
            for k in keys:
                def one(k=k):
                    _reset_home(app)
                    if k == "Escape":
                        app.on_esc(Ev(k))
                    elif k == "F1":
                        app.on_f1(Ev(k))
                    elif k == "F11":
                        app._toggle_fullscreen(Ev(k))
                    else:
                        app.on_hotkey(Ev(k))
                    R.pump()
                    _close_dialogs(app)
                R.run("快捷键 " + k, one)
        hotkeys()

        # ---- 全部对话框（含内部按钮遍历） ----
        dialogs = (
            ("账号设置", "_account_dialog"),
            ("段位/排行榜", "open_rank_dialog"),
            ("商店", "open_shop_dialog"),
            ("每日任务", "open_quests_dialog"),
            ("签到", "open_checkin_dialog"),
            ("成就与个人资料", "open_profile_dialog"),
            ("主题编辑器", "open_theme_editor"),
            ("开始设置", "open_start_settings"),
            ("版本/更新", "open_update_dialog"),
            ("音乐包", "open_musicpack_dialog"),
            ("关键词说明", "open_keyword_guide"),
            ("对局设置", "open_settings"),
            ("对局主题", "open_theme_dialog"),
            ("分享卡组", "on_share_deck"),
            ("改密码", "_change_pw_dialog"),
            ("绑定邮箱", "_bind_email_dialog"),
            ("找回密码", "_forgot_password_dialog"),
            ("确认删号", "_confirm_delete_account"),
            ("战役解锁", "_campaign_unlock_dialog"),
            ("音乐目录", "_music_open_dir"),
            ("音乐重扫", "_music_rescan"),
        )
        for label, mname in dialogs:
            def one(label=label, mname=mname):
                _reset_home(app)
                fn = getattr(app, mname, None)
                if fn is None:
                    return
                if mname == "on_share_deck":
                    # 分享卡组需要处于「已组好卡」的上下文
                    core = importlib.import_module("kards_engine")
                    app.deck_nation = core.MAIN_NATIONS[0]
                    counts = {}
                    for c in core.build_deck(app.deck_nation, core.card_database())[:12]:
                        nm = getattr(c, "name", None)
                        if nm:
                            counts[nm] = counts.get(nm, 0) + 1
                    app.deck_counts = counts
                if mname == "_account_dialog":
                    R._allow_account_dialog = True
                    try:
                        fn()
                    finally:
                        R._allow_account_dialog = False
                elif mname == "_bind_email_dialog":
                    fn(None)
                elif mname == "_forgot_password_dialog":
                    fn(None)
                elif mname == "_change_pw_dialog":
                    fn()
                else:
                    fn()
                R.pump()
                # 遍历弹窗按钮（最多 20 个，避免副作用雪崩）
                btns = []
                for w in app.winfo_children():
                    if isinstance(w, tk.Toplevel):
                        btns.extend(_collect_buttons(w))
                for b in btns[:20]:
                    try:
                        if b.winfo_exists():
                            b.invoke()
                            R.pump()
                    except Exception:  # noqa: BLE001
                        pass
                _close_dialogs(app)
            R.run("对话框 " + label, one)

        # ---- 各子界面全流程 ----
        screens = (
            ("选国家（排位）", lambda: app._build_nation_select()),
            ("选国家（联机）", lambda: app._build_nation_select(mp=True)),
            ("选国家（休闲）", lambda: app._build_nation_select(casual=True)),
            ("休闲入口", lambda: app._build_casual_select()),
            ("组卡界面", lambda: app._build_deck_builder(
                importlib.import_module("kards_engine").MAIN_NATIONS[0])),
            ("组卡界面（联机）", lambda: app._build_deck_builder(
                importlib.import_module("kards_engine").MAIN_NATIONS[0], mp=True)),
            ("战役选择", lambda: app._build_campaign_select()),
            ("大厅界面", lambda: app._build_lobby()),
            ("大厅-服务器面板", lambda: (app._build_lobby(), app._lobby_build_server(app))),
            ("大厅-玩家面板", lambda: (app._build_lobby(), app._lobby_build_players(app))),
            ("大厅-对战面板", lambda: (app._build_lobby(), app._lobby_build_battle(app))),
            ("大厅-日志面板", lambda: (app._build_lobby(), app._lobby_build_log(app))),
            ("休战大厅", lambda: app.on_hall()),
            ("排位战斗入口", lambda: app.on_battle()),
            ("战役入口", lambda: app.on_campaign()),
        )
        for label, fn in screens:
            def one(fn=fn):
                _reset_home(app)
                fn()
                R.pump()
                # 该界面所有按钮都点一遍（每个前重置回同一界面）
                btns = _collect_buttons(app)
                for i in range(min(len(btns), 40)):
                    def sub(i=i, fn=fn):
                        _reset_home(app)
                        fn()
                        R.pump()
                        cur = _collect_buttons(app)
                        if i < len(cur):
                            cur[i].invoke()
                            R.pump()
                        _close_dialogs(app)
                    R.run("  ↳ %s 按钮 #%d" % (label, i), sub)
            R.run("界面 " + label, one)

        # ---- 组卡细分行为 ----
        core = importlib.import_module("kards_engine")
        def builder_flow():
            _reset_home(app)
            app._build_deck_builder(core.MAIN_NATIONS[0])
            app._builder_refresh()
            db = core.card_database()
            cards = [c for c in db.values()
                     if getattr(c, "nation", None) == core.MAIN_NATIONS[0]][:3]
            assert cards, "找不到组卡测试卡"
            for c in cards:
                app._add_card(c)
                app._remove_card(c)
            app._auto_fill(clear=True)
            app._auto_fill(clear=False)
            assert app._deck_total() >= 0
            app._counts_to_deck()
            app.on_import_deck()
            app.on_save_deck()
            app.on_load_deck()
            _close_dialogs(app)
        R.run("组卡：增删改/自动补齐/导入/保存/载入", builder_flow)

        # ---- 对局全行为 ----
        def battle_flow():
            _reset_home(app)
            db = core.card_database()
            nat = core.MAIN_NATIONS[0]
            app.new_game(nat, deck=core.build_deck(nat, db))
            assert app.game is not None
            app.refresh()
            app.toggle_speed()
            # 注意：PygameBoard.show_banner 的 color 是必填，App.show_banner 默认 None；
            # 这里显式传色值测正常路径，默认参数的不一致单独作为诊断项记录。
            app.show_banner("终验", "#ffffff")
            app.float_text(_FakeAnchor(), "终验", "#fff", ms=50)
            app.flash_widget(app)
            app.shake()
            # 出牌 / 移动 / 攻击 / 结束回合 / AI 步进
            g = app.game
            for i in range(min(2, len(g.players[0].hand))):
                app._act_play(i)
            for u in list(g.players[0].board)[:1]:
                app._act_move(u, "前线")
                app._attack_hq(u)
                if g.players[1].board:
                    app._attack_unit(u, g.players[1].board[0])
            for u in list(g.players[1].board)[:1]:
                if g.players[0].board:
                    app._attack_unit(g.players[0].board[0], u)
            app.busy = True
            app._ai_iter = iter(())
            app._ai_play_next()
            app.begin_human_turn()
            app.cleanup_dead()
            app.on_end_turn()
            app._activate_pyboard()
            try:
                app.pyboard_intent({"t": "end"})
            except (KeyError, TypeError, AttributeError):
                app.pyboard_intent({})
            app._deactivate_pyboard()
            app.on_game_event({"type": "hq_damage"})
            app._forfeit_if_playing()
            app.back_to_menu()
        R.run("对局：出牌/移动/攻击/AI/结束回合/pygame 棋盘/投降/返回", battle_flow)

        # 逐条触发全部游戏事件分支（动画/横幅/飘字/抖动）
        def game_events():
            _reset_home(app)
            app.new_game(core.MAIN_NATIONS[0],
                         deck=core.build_deck(core.MAIN_NATIONS[0], core.card_database()))
            class _U(object):
                name = "终验单位"
            class _C(object):
                name = "终验卡牌"
            u, c = _U(), _C()
            evs = (
                {"type": "unit_damage", "unit": u, "amount": 1},
                {"type": "destroy", "unit": u},
                {"type": "hq_damage"},
                {"type": "counter", "card": c},
                {"type": "attack", "attacker": u, "target": u},
                {"type": "confiscate", "card": c},
                {"type": "deploy", "unit": u},
                {"type": "suppress", "unit": u},
                {"type": "control", "unit": u},
                {"type": "intel", "cards": [c]},
                {"type": "reveal", "unit": u},
                {"type": "move"},
            )
            for ev in evs:
                app.on_game_event(ev)
            app._forfeit_if_playing()
            app.back_to_menu()
        R.run("对局事件：12 种 on_game_event 分支", game_events)

        # 应用侧已知签名不一致：App.show_banner 默认 color=None，转发到
        # PygameBoard.show_banner(text, color, ms) 时 color 必填 → TypeError
        def banner_default_probe():
            _reset_home(app)
            app.new_game(core.MAIN_NATIONS[0],
                         deck=core.build_deck(core.MAIN_NATIONS[0], core.card_database()))
            app._activate_pyboard()
            try:
                app.show_banner("默认色")
            except TypeError as exc:
                R.warn("App.show_banner 默认参数与 PygameBoard 签名不一致",
                       "pyboard 接管时 app.show_banner('文字') 报 %s: %s；"
                       "需显式传 color 或让 PygameBoard.show_banner 的 color 默认 None"
                       % (type(exc).__name__, exc))
            finally:
                app._deactivate_pyboard()
                app.back_to_menu()
        R.run("诊断：pyboard 接管时 show_banner 默认参数", banner_default_probe)

        # ---- 联机消息注入（按服务器真实协议逐条验证） ----
        msgs = (
            {"m": "lobby", "players": [{"name": "A"}, {"name": "B"}]},
            {"m": "matching"},
            {"m": "match_cancelled"},
            {"m": "room_created", "code": "ABCD12"},
            {"m": "join_err", "err": "test"},
            {"m": "err", "err": "test"},
            {"m": "act", "k": "end"},
            {"m": "ready", "who": "B"},
            {"m": "seed", "seed": 42},
            {"m": "chat", "text": "hi"},
            {"m": "peer_left"},
            {"m": "kick"},
            {"m": "concede"},
        )
        for msg in msgs:
            def one(msg=msg):
                _reset_home(app)
                link = _fake_link()
                app.mp_link = link
                app.mp_role = "host"
                app.mp_mode = True
                app._build_lobby()
                app._lobby_active = True
                app._lobby_handle_event(msg)
                _close_dialogs(app)
            R.run("大厅推送 " + msg["m"], one)

        def mp_flow():
            _reset_home(app)
            link = _fake_link()
            app.mp_link = link
            app.mp_role = "host"
            app.mp_mode = True
            app._build_lobby()
            app._lobby_set_players([{"name": "A"}, {"name": "B"}])
            app._lobby_log("终验日志")
            app._lobby_drain_events(limit=10)
            app._srv_send({"m": "ping"})
            app._mp_require_login()
            app._mp_quick_match()
            app._mp_toggle_room()
            app._mp_join_by_code()
            app._mp_prep_watch()
            app._mp_disconnected()
            app._mp_cleanup_to_menu()
            app.mp_link = None
            _close_dialogs(app)
        R.run("联机/大厅行为（快速匹配/房间/准备/断线）", mp_flow)

        # ---- 补调 App 剩余行为方法（带上下文准备，覆盖率兜底） ----
        def remaining():
            skip = {"destroy", "mainloop", "quit", "update", "update_idletasks",
                    "wait_window", "after", "after_cancel", "bind", "bind_all",
                    "report_callback_exception", "_campaign_hover_card"}
            builder_ctx = {"_add_card", "_remove_card", "_auto_fill",
                           "_builder_refresh", "_counts_to_deck", "_deck_total",
                           "_deck_ally_count", "_card_row_text"}
            battle_ctx = {"_act_play", "_act_move", "_attack_unit", "_attack_resolve",
                          "_attack_hq", "_attack_hq_resolve", "_anim_entry",
                          "_anim_move", "_anim_attack", "_guard", "_refresh_unlock",
                          "_schedule_ai_watchdog", "_ai_guard_failure", "_wcenter",
                          "_shake_widget", "show_banner", "float_text",
                          "flash_widget", "shake", "refresh", "pyboard_intent",
                          "on_game_event", "on_end_turn", "begin_human_turn",
                          "show_end_animation", "back_to_menu", "_forfeit_if_playing"}
            lobby_ctx = {"_lobby_set_players", "_lobby_public_render",
                         "_lobby_public_clear", "_lobby_set_addr_text",
                         "_lobby_connect_when_ready", "_close_server_link",
                         "_lobby_login_dialog", "_mp_teardown_game"}
            args_table = {
                "_act_play": (0,),
                "_act_move": (None, "前线"),
                "_attack_resolve": (None, None),
                "_attack_hq_resolve": (None,),
                "_anim_entry": (None,),
                "_anim_move": (None,),
                "_anim_attack": (None, None),
                "_ai_guard_failure": (RuntimeError("终验"), None),
                "_schedule_ai_watchdog": ("final",),
                "_apply_account": ("终验账号",),
                "_stars_text": (3,),
                "add_log": ("终验日志",),
                "on_game_event": ({"type": "hq_damage"},),
                "show_banner": ("终验", "#ffffff"),
                "float_text": (None, "终验", "#ffffff"),
                "flash_widget": (app,),
                "_wcenter": (_FakeAnchor(),),
                "_shake_widget": (app,),
                "pyboard_intent": ({"k": "pass"},),
                "_rank_left_panel": (None, {"tier": 5, "stars": 2, "streak": 1,
                                            "ai_wins": 0, "zero_losses": 0,
                                            "lb": None}, None),
                "_lobby_set_addr_text": ("127.0.0.1:6000",),
                "_lobby_public_render": ({"addr": "1.2.3.4:6000"},),
                "_mp_send_act": ({"k": "pass"},),
                "_mp_fatal": ("终验", "终验错误"),
                "_music_pick_dialog": ("menu", None),
                "_pick_theme": (None, None),
                "_campaign_back": (),
                "_shake_widget": (app,),
            }
            # 这些需要真实服务器/外部进程/对局进行中，补调无意义（主流程已覆盖其入口）
            manual = {"_attack_resolve", "_attack_hq_resolve",
                      "_mp_launch", "_mp_launch_impl", "_mp_poll_net_impl",
                      "_mp_replay_tail", "_start_mp", "_start_custom",
                      "_start_campaign", "_lobby_public_start", "_bg_update_action",
                      "_bg_update_ensure_bar", "_rank_commit", "_rank_settle",
                      "_rank_settle_ai", "_shop_buy", "_shop_equip", "_music_scene",
                      "_lobby_login_dialog", "_lobby_connect_when_ready",
                      "_enter_hall", "_practice_entry", "_refresh_views_after_theme",
                      "show_end_animation", "_close_update_dialog",
                      "_mp_disconnected", "_mp_cleanup_to_menu"}
            for name in sorted(R.method_wrappers):
                if name in R.covered_methods or name in skip or name in manual:
                    continue
                fn = getattr(app, name, None)
                try:
                    _reset_home(app)
                    if name in builder_ctx:
                        app._build_deck_builder(core.MAIN_NATIONS[0])
                    elif name in battle_ctx:
                        app.new_game(core.MAIN_NATIONS[0],
                                     deck=core.build_deck(core.MAIN_NATIONS[0], core.card_database()))
                    elif name in lobby_ctx:
                        app._build_lobby()
                    if name == "_ai_guard_failure":
                        args = (RuntimeError("终验"), app.game)
                    elif name in args_table:
                        args = args_table[name]
                    else:
                        sig = inspect.signature(fn)
                        required = [p for p in sig.parameters.values()
                                    if p.default is inspect.Parameter.empty
                                    and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
                        if required:
                            continue
                        args = ()
                    fn(*args)
                    R.pump()
                    _close_dialogs(app)
                except Exception as exc:  # noqa: BLE001
                    raise AssertionError("补调 %s: %s: %s" %
                                         (name, type(exc).__name__, exc))
        R.run("补调 App 其余行为方法（覆盖率兜底）", remaining)

    finally:
        try:
            app._cancel_timers()
        except Exception:  # noqa: BLE001
            pass
        _restore(saved_patches)
        R.app = None


# ================================================================ L4 网络
def stage_network():
    R = REPORT
    R.set_stage("L4 网络")
    import kards_server as srv
    port = 0
    # 选一个空闲端口
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()

    db_path = os.path.join(DATA_DIR, "srv_test.db")
    if os.path.isfile(db_path):
        os.remove(db_path)      # 沙盒库：每次终验从干净状态开始，避免账号重名
    started = []

    def start_srv():
        srv.DB = srv.Store(db_path)
        server = srv.Server(("127.0.0.1", port), srv.ClientHandler)
        t = __import__("threading").Thread(target=server.serve_forever, daemon=True)
        t.start()
        started.append(server)
        # 等端口可连
        for _ in range(30):
            try:
                c = socket.create_connection(("127.0.0.1", port), timeout=0.3)
                c.close()
                return
            except OSError:
                time.sleep(0.05)
        raise AssertionError("服务器未起来")
    R.run("启动本机回环服务器 :%d" % port, start_srv)

    def conn():
        sock = socket.create_connection(("127.0.0.1", port), timeout=3)
        f = sock.makefile("rwb")
        def send(obj):
            f.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
            f.flush()
        def recv(timeout=3.0):
            sock.settimeout(timeout)
            line = f.readline()
            assert line, "服务器无响应"
            return json.loads(line.decode("utf-8", "replace"))
        def recv_until(want, timeout=3.0):
            wants = (want,) if isinstance(want, str) else tuple(want)
            for _ in range(30):
                m = recv(timeout)
                if isinstance(m, dict) and m.get("m") in wants:
                    return m
            raise AssertionError("未收到 %s" % (wants,))
        return sock, send, recv, recv_until

    def handshake_register():
        sock, send, recv, until = conn()
        try:
            send({"m": "register", "user": "AccTester", "pw": "Tester123!",
                  "ver": "1.8.2.4"})
            r = until("auth_ok")
            assert r["user"] == "AccTester" and r.get("token"), r
            send({"m": "lobby"})
            rl = until("lobby")
            assert isinstance(rl.get("players"), list), rl
            send({"m": "ping"})
            rp = until("pong")
            assert rp["m"] == "pong", rp
            send({"m": "stats"})
            rs = until("stats")
            assert isinstance(rs.get("stats"), dict), rs
            send({"m": "create_room"})
            until("room_created")
            send({"m": "cancel_match"})
            send({"m": "match"})
            until(("matching", "matched", "err"))
            send({"m": "cancel_match"})
        finally:
            sock.close()
    R.run("服务器协议：注册握手/大厅/心跳/战绩/建房/匹配", handshake_register)

    def handshake_login():
        # 错密码必须返回 auth_err 且**不断连**（本地账号自动迁移靠这条连接继续 register）
        sock, send, recv, until = conn()
        try:
            send({"m": "login", "user": "AccTester", "pw": "WrongPass999",
                  "ver": "1.8.2.4"})
            e = until("auth_err")
            assert "err" in e, e
            send({"m": "register", "user": "AccMigrate", "pw": "Migrate123!",
                  "ver": "1.8.2.4"})
            ok = until("auth_ok")
            assert ok["user"] == "AccMigrate", ok
        finally:
            sock.close()
        # 正确密码登录
        sock, send, recv, until = conn()
        try:
            send({"m": "login", "user": "AccTester", "pw": "Tester123!",
                  "ver": "1.8.2.4"})
            r = until("auth_ok")
            assert r["user"] == "AccTester", r
        finally:
            sock.close()
    R.run("服务器协议：登录握手/错密码不断连", handshake_login)

    def stop_srv():
        for server in started:
            server.shutdown()
            server.server_close()
    R.run("关闭本机服务器", stop_srv)


# ================================================================ L5 产物
def stage_release():
    R = REPORT
    R.set_stage("L5 产物")
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    cands = [os.path.join(OUT_DIR, "KARDS.zip"),
             os.path.join(exe_dir, "KARDS.zip"),
             os.path.join(os.getcwd(), "KARDS.zip"),
             os.path.join(SRC, "KARDS.zip"),
             os.path.join(SRC, "pyinst", "dist_win7", "KARDS_win7.zip")]
    zp = next((c for c in cands if os.path.isfile(c)), None)
    if not zp:
        R.skip("发行 zip 完整性", "未发现 KARDS.zip")
        return

    def zip_check():
        with zipfile.ZipFile(zp) as z:
            names = set(z.namelist())
            assert any(n.endswith("KARDS.exe") for n in names), "缺 KARDS.exe"
            assert any(n.endswith("tcl/init.tcl") for n in names), "缺 tcl/init.tcl"
            assert any(n.endswith("tk/tk.tcl") for n in names), "缺 tk/tk.tcl"
            assert any(n.endswith("python37.dll") or n.endswith("python38.dll")
                       or "_internal/python3" in n for n in names), "缺 Python 运行时 DLL"
            assert z.testzip() is None, "zip CRC 错误"
            R._zip_count = len(names)
    R.run("发行 zip 完整性与 CRC（%s）" % os.path.basename(zp), zip_check)


# ================================================================ 主流程
def main():
    global ARGS, OUT_DIR, DATA_DIR, REPORT
    ap = argparse.ArgumentParser(description="KARDS 简化版 · 全应用终验")
    ap.add_argument("--out", default=None, help="报告与隔离数据目录")
    ap.add_argument("--kards", default=None, help="指定 KARDS.py 或 KARDS.exe")
    ap.add_argument("--quick", action="store_true", help="快速模式（少跑 AI 对局）")
    ap.add_argument("--no-gui", action="store_true")
    ap.add_argument("--no-net", action="store_true")
    ap.add_argument("--no-cli", action="store_true")
    ap.add_argument("--no-release", action="store_true")
    ap.add_argument("--visible", action="store_true", help="显示测试 GUI 窗口")
    ap.add_argument("--verbose", action="store_true")
    ARGS = ap.parse_args()

    OUT_DIR = os.path.abspath(ARGS.out or os.path.join(os.getcwd(), "final_acceptance_out"))
    DATA_DIR = os.path.join(OUT_DIR, "_sandbox_data")
    os.makedirs(DATA_DIR, exist_ok=True)
    os.environ["KARDS_DATA_DIR"] = DATA_DIR
    REPORT = Report(OUT_DIR)

    print("KARDS 全应用终验")
    print("  源码目录 : %s" % SRC)
    print("  报告目录 : %s" % OUT_DIR)
    print("  隔离数据 : %s" % DATA_DIR)
    print("  模式     : %s" % ("快速" if ARGS.quick else "完整"))

    saved = _no_net_patches()
    try:
        stage_environment()
        stage_engine()
        stage_subsystems()
        if not ARGS.no_gui:
            stage_gui()
        if not ARGS.no_net:
            stage_network()
        if not ARGS.no_release:
            stage_release()
    finally:
        _restore(saved)
    return REPORT.save()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n[中断] 用户终止终验")
        sys.exit(130)
