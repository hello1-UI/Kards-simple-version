# -*- coding: utf-8 -*-
"""界面人眼验收截图（PrintWindow 版，窗口被遮挡也能拍）。

用法：python debug/shot_ui.py [输出目录]
默认输出到 debug/shots/ui_v1820/。
"""
import ctypes
import os
import sys
import time
import tkinter as tk
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
for _f in ("--no-fullscreen", "--no-update-check"):
    if _f not in sys.argv:
        sys.argv.append(_f)

from PIL import Image

OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") \
    else os.path.join(ROOT, "debug", "shots", "ui_v1820")
os.makedirs(OUT, exist_ok=True)

import kards_i18n as i18n
import KARDS as gui

u = ctypes.windll.user32
g = ctypes.windll.gdi32


class _BMI(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


def capture(win, name):
    """用 PrintWindow 把窗口内容抓成图片（不受其他窗口遮挡影响）。"""
    win.update_idletasks()
    win.update()
    hwnd = u.GetAncestor(win.winfo_id(), 2) or win.winfo_id()
    rect = wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    hdc = u.GetWindowDC(hwnd)
    mdc = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, w, h)
    g.SelectObject(mdc, bmp)
    ok = u.PrintWindow(hwnd, mdc, 2)          # PW_RENDERFULLCONTENT
    bi = _BMI()
    bi.biSize = ctypes.sizeof(_BMI)
    bi.biWidth = w
    bi.biHeight = -h
    bi.biPlanes = 1
    bi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    g.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
    p = os.path.join(OUT, name + ".png")
    img.save(p)
    g.DeleteObject(bmp)
    g.DeleteDC(mdc)
    u.ReleaseDC(hwnd, hdc)
    print("saved", p, img.size, "ok" if ok else "PW_FAIL")
    return p


def pump(app, n=10):
    for _ in range(n):
        app.update_idletasks()
        app.update()
        time.sleep(0.04)


def close_tops(app):
    for w in list(app.winfo_children()):
        if isinstance(w, tk.Toplevel):
            try:
                w.destroy()
            except tk.TclError:
                pass
    pump(app, 3)


def main():
    gui.App._account_dialog = lambda self, for_server=False: None
    gui.App.open_update_dialog = lambda self, auto=False: None
    i18n.set_lang("zh")
    app = gui.App()
    app.geometry("1100x760+40+20")
    app.deiconify(); app.lift(); app.focus_force()
    pump(app, 16)
    close_tops(app)
    pump(app, 6)

    # 1. 主菜单
    capture(app, "01_menu")

    # 2. 关键词说明（默认 + 搜索态）
    kw = app.open_keyword_guide()
    kw.geometry("660x700+80+40")
    pump(app, 12)
    capture(kw, "02_keyword")

    def find_entry(w):
        for c in w.winfo_children():
            if isinstance(c, tk.Entry):
                return c
            r = find_entry(c)
            if r is not None:
                return r
        return None
    ent = find_entry(kw)
    if ent is not None:
        ent.insert(0, "轰炸机")
        pump(app, 10)
        capture(kw, "03_keyword_search")
        ent.delete(0, "end")
        pump(app, 4)
    kw.destroy()
    pump(app, 4)

    # 3. 战役选择
    app._build_campaign_select()
    pump(app, 14)
    capture(app, "04_campaign")
    app._build_start()
    pump(app, 10)

    # 4. 设置窗（外观页）
    try:
        app.open_start_settings(tab="appearance")
        pump(app, 12)
        tops = [w for w in app.winfo_children()
                if isinstance(w, tk.Toplevel) and getattr(w, "role", "") == "start_settings"]
        if tops:
            capture(tops[0], "05_settings")
            tops[0].destroy()
    except Exception as e:                      # noqa: BLE001
        print("settings shot skipped:", e)
    pump(app, 4)

    # 5. 离线练习：选国家 / 组卡
    try:
        app._build_nation_select()
        pump(app, 14)
        capture(app, "06_nation")
    except Exception as e:                      # noqa: BLE001
        print("nation shot skipped:", e)

    app.destroy()
    print("done ->", OUT)


if __name__ == "__main__":
    main()
