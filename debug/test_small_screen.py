# -*- coding: utf-8 -*-
"""小屏适配 + 朋友隐身可见性回归（用户报 2026-11-28/29）。

覆盖：
  1. fit_geometry / fit_minsize 在 1280×720 屏幕上收紧窗口；
  2. 走动大厅固定 1280×800 → 小屏等比缩放 + 鼠标坐标反向映射；
  3. hall_state.outside 解析（在线但未进场的人画在门口）；
  4. 登录上报版本号，服务器在线列表带 ver / in_hall；
  5. 邀请「在线但没进大厅」的人给出明确提示；
  6. 三语言新增键齐全。

用法：python debug/test_small_screen.py
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("KARDS_DATA_DIR", os.path.join(ROOT, ".tmp_small_screen"))
os.makedirs(os.environ["KARDS_DATA_DIR"], exist_ok=True)

import pygame
import kards_account
import kards_hall
import kards_i18n

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  [OK] " if cond else "  [!!] ") + name + (f"  {extra}" if extra else ""))


class FakeWin:
    def __init__(self, sw, sh):
        self.sw, self.sh = sw, sh
        self.spec = None
        self.min = None

    def winfo_screenwidth(self):
        return self.sw

    def winfo_screenheight(self):
        return self.sh

    def geometry(self, spec):
        self.spec = spec

    def minsize(self, w, h):
        self.min = (w, h)


class Cli:
    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.s.settimeout(None)
        self.dead = False
        self.q = []
        self.cv = threading.Condition()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        buf = b""
        while not self.dead:
            try:
                d = self.s.recv(4096)
            except OSError:
                break
            if not d:
                break
            buf += d
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    m = json.loads(line.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                with self.cv:
                    self.q.append(m)
                    self.cv.notify_all()
        with self.cv:
            self.dead = True

    def send(self, obj):
        self.s.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))

    def wait(self, kind, timeout=6):
        end = time.time() + timeout
        with self.cv:
            while True:
                for i, m in enumerate(self.q):
                    if m.get("m") == kind:
                        return self.q.pop(i)
                left = end - time.time()
                if left <= 0:
                    return None
                self.cv.wait(left)

    def wait_any(self, kinds, timeout=6):
        end = time.time() + timeout
        with self.cv:
            while True:
                for i, m in enumerate(self.q):
                    if m.get("m") in kinds:
                        return self.q.pop(i)
                left = end - time.time()
                if left <= 0:
                    return None
                self.cv.wait(left)

    def close(self):
        self.dead = True
        try:
            self.s.close()
        except OSError:
            pass


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def main():
    print("== 1. tkinter 窗口几何自适应 ==")
    import KARDS
    small = FakeWin(1280, 720)
    KARDS.fit_geometry(small, "1200x800")
    KARDS.fit_minsize(small, 1024, 680)
    check("小屏高度收紧到 620", small.spec == "1200x620", small.spec)
    check("小屏 minsize 同步收紧", small.min == (1024, 620), str(small.min))
    big = FakeWin(1920, 1080)
    KARDS.fit_geometry(big, "1200x800")
    check("大屏保持原尺寸", big.spec == "1200x800", big.spec)
    check("登录上报版本号",
          kards_account.CLIENT_VER == ".".join(map(str, KARDS.VERSION)),
          kards_account.CLIENT_VER)

    print("== 2. 大厅窗口按屏幕缩放 ==")
    info_orig = pygame.display.Info
    try:
        pygame.display.Info = lambda: types.SimpleNamespace(current_w=1280,
                                                            current_h=720)
        h = kards_hall.HallView(types.SimpleNamespace(mp_user="甲", mp_link=None),
                                name="甲")
        w, hh = h._fit_window()
        check("小屏窗口缩小", w < 1280 and hh < 800, f"{w}x{hh}")
        check("离屏缓冲已建立", h._buffer is not None and h._scale < 1)
        ev = types.SimpleNamespace(type=pygame.MOUSEBUTTONDOWN,
                                   pos=(w / 2, hh / 2))
        h._scale_event(ev)
        check("鼠标坐标反向映射",
              abs(ev.pos[0] - 640) < 2 and abs(ev.pos[1] - 400) < 2,
              str(ev.pos))
    finally:
        pygame.display.Info = info_orig

    print("== 3. hall_state.outside 解析 ==")
    h._handle_msg({"m": "hall_state", "players": [],
                   "outside": [{"name": "xly", "ver": "1.6.3.1"},
                               {"name": "甲", "ver": "1.7.0.0"}]})
    check("过滤自己并保留未进场玩家",
          len(h.outside) == 1 and h.outside[0]["name"] == "xly",
          str(h.outside))
    h._handle_msg({"m": "hall_state", "players": []})
    check("旧服务器不带 outside 时清空", h.outside == [])

    print("== 4. 服务器实弹（版本 + 门口名单 + 邀请提示）==")
    port = free_port()
    tmp = tempfile.mkdtemp(prefix="kards_small_")
    srv = subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "kards_server.py"),
         "--port", str(port), "--host", "127.0.0.1",
         "--db", os.path.join(tmp, "t.db")],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
                break
            except OSError:
                time.sleep(0.1)
        a, b = Cli(port), Cli(port)
        a.send({"m": "register", "user": "小屏甲", "pw": "pw123456",
                "ver": "1.7.0.0"})
        b.send({"m": "register", "user": "小屏乙", "pw": "pw123456",
                "ver": "1.6.3.1"})
        ra, rb = a.wait_any(("auth_ok", "auth_err")), b.wait_any(("auth_ok", "auth_err"))
        check("双方登录成功",
              bool(ra and rb and ra.get("m") == "auth_ok"
                   and rb.get("m") == "auth_ok"))
        # 登录会 broadcast_lobby()：不清掉旧快照，下面会拿到进场前的那份
        for c in (a, b):
            with c.cv:
                c.q.clear()
        a.send({"m": "hall_join", "x": 200, "y": 560})
        st = a.wait("hall_state")
        check("大厅快照含未进场玩家",
              st is not None and any(p.get("name") == "小屏乙"
                                     for p in st.get("outside", [])),
              str(st))
        # B 登录广播的 lobby 可能晚于清队到达：等到「甲已进场」那份新快照
        lb = None
        deadline = time.time() + 4
        a.send({"m": "lobby"})
        while time.time() < deadline:
            m = a.wait("lobby", 0.5)
            if m is None:
                continue
            rows_tmp = {p["name"]: p for p in m.get("players", [])}
            if rows_tmp.get("小屏甲", {}).get("in_hall"):
                lb = m
                break
        rows = {p["name"]: p for p in (lb or {}).get("players", [])}
        check("在线列表带 ver",
              rows.get("小屏乙", {}).get("ver") == "1.6.3.1", str(rows))
        check("在线列表带 in_hall",
              rows.get("小屏甲", {}).get("in_hall") is True
              and rows.get("小屏乙", {}).get("in_hall") is False)
        a.send({"m": "hall_invite", "to": "小屏乙"})
        err = a.wait("err")
        check("邀请未进场者有明确提示",
              err is not None and "还没进入休战大厅" in str(err.get("err")),
              str(err))
        b.send({"m": "hall_join", "x": 300, "y": 560})
        time.sleep(0.4)
        a.send({"m": "hall_invite", "to": "小屏乙"})
        check("进场后可正常邀请", b.wait("hall_invite", 3) is not None)
        a.close(); b.close()
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except subprocess.TimeoutExpired:
            srv.kill()

    print("== 5. 三语言键 ==")
    keys = ("player_in_hall", "hall_outside_hint",
            "mp_wait_timeout", "mp_wait_timeout_body")
    for lang in ("zh", "en", "ja"):
        pack = kards_i18n.LANGS[lang]
        check(f"{lang} 四个新键齐全", all(k in pack for k in keys))

    print()
    print(f"=== {len(PASS)} PASS / {len(FAIL)} FAIL ===")
    if FAIL:
        print("FAIL:", FAIL)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
