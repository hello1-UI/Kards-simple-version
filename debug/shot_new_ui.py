# -*- coding: utf-8 -*-
"""新增功能界面截图（签到 / 成就与记录 / 分享码）——人眼验收用。

用法：python debug/shot_new_ui.py
输出：debug/shots/ui_v1830/
"""
import ctypes
import os
import sys
import tempfile
import time
import tkinter as tk
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.environ["KARDS_DATA_DIR"] = tempfile.mkdtemp(prefix="kards_shotnew_")
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
for _f in ("--no-fullscreen", "--no-update-check"):
    if _f not in sys.argv:
        sys.argv.append(_f)

from PIL import Image

OUT = os.path.join(ROOT, "debug", "shots", "ui_v1830")
os.makedirs(OUT, exist_ok=True)

import kards_i18n as i18n
import KARDS as gui

gui.messagebox.showinfo = lambda *a, **k: None
gui.messagebox.showwarning = lambda *a, **k: None
gui.App._account_dialog = lambda self, for_server=False: None
gui.App.open_update_dialog = lambda self, auto=False: None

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
    ok = u.PrintWindow(hwnd, mdc, 2)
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


def main():
    i18n.set_lang("zh")
    app = gui.App()
    app.geometry("1100x760+30+20")
    app.deiconify()
    app.lift()
    pump(app, 16)
    for w in list(app.winfo_children()):
        if isinstance(w, tk.Toplevel):
            w.destroy()
    pump(app, 4)
    capture(app, "01_menu")

    # 造一些数据让成就/记录页更真实
    ach = gui.achievements
    for nat, res, on, mh in (("德国", "win", False, 16), ("苏联", "win", False, 14),
                             ("美国", "lose", False, 0), ("英国", "win", True, 12),
                             ("日本", "win", False, 10), ("德国", "win", True, 8)):
        ach.record_game(res, online=on, nation=nat, my_hq=mh,
                        opp_nation="苏联" if nat != "德国" else "美国",
                        opponent="对手%d" % (len(ach.history(None)) + 1),
                        mode=("online" if on else "ai"), ts=int(time.time()) - 3600 * len(ach.history(None)))
    ach.record_checkin(3)
    ach.record_quest()
    app._refresh_checkin_btn()
    app._refresh_profile_btn()

    win = app.open_checkin_dialog()
    win.geometry("780x520+160+90")
    app.lift()
    pump(app, 10)
    capture(win, "02_checkin")
    # 领取后
    def find_btn(w, txt):
        for c in walk(w):
            try:
                if isinstance(c, tk.Button) and str(c.cget("text")) == txt:
                    return c
            except tk.TclError:
                pass
        return None
    b = find_btn(win, i18n.t("checkin_claim"))
    if b is not None:
        b.invoke()
    pump(app, 12)
    capture(win, "03_checkin_done")
    win.destroy()
    pump(app, 4)

    pw = app.open_profile_dialog()
    pw.geometry("930x750+120+30")
    app.lift()
    pump(app, 10)
    capture(pw, "04_profile_ach")
    hb = find_btn(pw, i18n.t("ach_tab_history"))
    if hb is not None:
        hb.invoke()
    pump(app, 10)
    capture(pw, "05_profile_history")
    pw.destroy()
    pump(app, 4)

    app._build_deck_builder("德国", mp=False, casual=False)
    pump(app, 8)
    app._auto_fill()
    pump(app, 4)
    capture(app, "06_builder")
    sw = app.on_share_deck()
    sw.geometry("620x420+240+160")
    app.lift()
    pump(app, 10)
    capture(sw, "07_share")
    sw.destroy()
    pump(app, 2)
    app.destroy()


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


if __name__ == "__main__":
    main()
