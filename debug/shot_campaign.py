# -*- coding: utf-8 -*-
"""战役界面截图（人眼验收）：主菜单新卡 + 战役列表 + 详情。

用法：python debug/shot_campaign.py
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import tkinter as tk
from PIL import ImageGrab

import kards_i18n as i18n
LANG = "zh"
if "--lang" in sys.argv:
    LANG = sys.argv[sys.argv.index("--lang") + 1]
_TMP = os.path.join(tempfile.gettempdir(), "kards_shot_campaign_settings.json")
with open(_TMP, "w", encoding="utf-8") as fh:
    json.dump({"language": LANG}, fh)
i18n._SETTINGS_PATH = _TMP
if LANG != "zh":
    i18n.set_lang(LANG)

import KARDS as gui
import kards_account as account

OUT = os.path.join(ROOT, "debug", "shots")
os.makedirs(OUT, exist_ok=True)


def _dpi(win):
    # 与 shot_theme.py 一致：优先读显示器缩放（不受进程 DPI 感知虚拟化影响）
    try:
        import ctypes
        try:
            return ctypes.windll.shcore.GetScaleFactorForDevice(0) / 100.0
        except Exception:
            pass
        GA_ROOT = 2
        hwnd = win.winfo_id()
        root = ctypes.windll.user32.GetAncestor(hwnd, GA_ROOT) or hwnd
        return (ctypes.windll.user32.GetDpiForWindow(root) or 96) / 96.0
    except Exception:
        return 1.0


def grab(win, name):
    try:
        win.attributes("-topmost", True)
    except tk.TclError:
        pass
    win.lift(); win.focus_force()
    for _ in range(6):
        win.update_idletasks(); win.update()
    s = _dpi(win)
    x, y = win.winfo_rootx(), win.winfo_rooty()
    w, h = win.winfo_width(), win.winfo_height()
    img = ImageGrab.grab(bbox=(round(x*s), round(y*s),
                               round((x+w)*s), round((y+h)*s)))
    p = os.path.join(OUT, "campaign_" + ("" if LANG == "zh" else LANG + "_") + name + ".png")
    img.save(p)
    print("saved", p, img.size)
    return p


def main():
    if "--no-fullscreen" not in sys.argv:
        sys.argv.append("--no-fullscreen")     # 截图要能指定窗口尺寸
    gui.App._account_dialog = lambda self, for_server=False: None
    gui.App.open_update_dialog = lambda self, auto=False: None
    # 视作已登录且已解锁
    account.is_campaign_unlocked = lambda name=None: True

    app = gui.App()
    app.geometry("1200x800+30+30")
    app.account = "截图玩家"
    app.update()

    grab(app, "01_menu")

    app._build_campaign_select()
    app.update()
    print("窗口宽:", app.winfo_width(), "body:", app._campaign_detail_area.master.winfo_width(),
          "right:", app._campaign_detail_area.winfo_width(),
          "right_x:", app._campaign_detail_area.winfo_rootx() - app.winfo_rootx(),
          "screen_x:", app._campaign_detail_area.winfo_rootx())
    grab(app, "02_list")

    # 选中一场信息量大的战役看详情（走真实点击路径，保证卡片高亮同步）
    app._campaign_pick("stalingrad")
    app.update()
    grab(app, "03_detail")

    # 未解锁形态
    real_unlocked = account.is_campaign_unlocked
    account.is_campaign_unlocked = lambda name=None: False
    app._build_campaign_select()
    app.update()
    grab(app, "04_locked")
    account.is_campaign_unlocked = real_unlocked

    # 解锁对话框（模态：用 after 回调截图并关闭）
    def _shot_dialog():
        for w in app.winfo_children():
            if isinstance(w, tk.Toplevel) and getattr(w, "role", "") == "campaign_unlock":
                grab(w, "05_unlock_dialog")
                w.destroy()
                return
        print("未找到解锁对话框")

    account.is_campaign_unlocked = lambda name=None: False
    app._rank_state = lambda force=False: {"tier": 18, "stars": 2}   # 不联网
    app.after(700, _shot_dialog)
    app._campaign_unlock_dialog()
    account.is_campaign_unlocked = real_unlocked

    # 小屏适配（1024×680）：窗口默认是最大化(zoomed)，先还原再缩窗口
    app.minsize(1, 1)
    try:
        app.state("normal")
    except tk.TclError:
        pass
    app.geometry("1024x680+20+20")
    app.update()
    app._build_campaign_select()
    app._campaign_pick("stalingrad")
    app.update()
    d = app._campaign_detail_area
    print("小屏 right_x:", d.winfo_rootx() - app.winfo_rootx(),
          "right:", d.winfo_width(), "w:", app.winfo_width(),
          "h:", app.winfo_height())
    grab(app, "06_small")

    app.destroy()
    print("done")


if __name__ == "__main__":
    main()
