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
_TMP = os.path.join(tempfile.gettempdir(), "kards_shot_campaign_settings.json")
with open(_TMP, "w", encoding="utf-8") as fh:
    json.dump({"language": "zh"}, fh)
i18n._SETTINGS_PATH = _TMP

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
    p = os.path.join(OUT, "campaign_" + name + ".png")
    img.save(p)
    print("saved", p, img.size)
    return p


def main():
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

    # 选一场信息量大的战役看详情
    app._campaign_detail("stalingrad", app._campaign_detail_area)
    app.update()
    grab(app, "03_detail")

    app.destroy()
    print("done")


if __name__ == "__main__":
    main()
