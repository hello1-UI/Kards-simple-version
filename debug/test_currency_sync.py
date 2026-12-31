# -*- coding: utf-8 -*-
"""客户端在线货币同步回归：本地钱包 ↔ 服务器 ↔ 管理员改值。

验证 currency_get / currency_add 协议、老账号本地余额导入、
管理员改值后客户端即时生效、离线回退。
"""
import importlib.util
import os
import socket
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import kards_account as A                                     # noqa: E402
import kards_net as net                                       # noqa: E402

N = 0
FAILED = []


def check(label, cond, extra=""):
    global N
    N += 1
    if cond:
        print("  [OK]   %s" % label)
    else:
        FAILED.append(label)
        print("  [FAIL] %s %s" % (label, extra))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def wait_port(port, timeout=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=0.5)
            s.close()
            return True
        except OSError:
            time.sleep(0.1)
    return False


def main():
    data = tempfile.mkdtemp(prefix="kards_cur_sync_")
    port = free_port()
    env = dict(os.environ, KARDS_DATA_DIR=data)
    srv = subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "kards_server.py"),
         "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    link = None
    try:
        check("本地服务器启动", wait_port(port))
        sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        link = net.ServerLink(sock, ("127.0.0.1", port))
        rep = link.request({"m": "register", "user": "同步甲", "pw": "pass1234",
                            "ver": "test-sync"}, key="register")
        check("账号注册", rep and rep.get("m") == "auth_ok", rep)
        A._accept_token(rep, "同步甲")
        A.set_remote(link, "127.0.0.1:%d" % port)

        # 预置本地钱包，模拟老玩家升级前已攒下的金币/钻石
        A._save_currency({"server:同步甲": {"gold": 1234, "diamonds": 56}})
        A._CURRENCY_CACHE.clear()
        c = A.get_currency("同步甲")
        check("首次登录导入本地余额到云端",
              c == {"gold": 1234, "diamonds": 56}, c)

        c = A.currency_add(gold=100, diamonds=-6, name="同步甲")
        check("客户端加减走云端", c == {"gold": 1334, "diamonds": 50}, c)

        # 模拟管理员通过 /admin 直接改云端货币
        spec = importlib.util.spec_from_file_location(
            "kards_srv_under_test", os.path.join(ROOT, "kards_server.py"))
        ks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ks)
        ks.DB = ks.Store(os.path.join(data, "kards_server.db"))
        check("管理员直接改云端值",
              ks.DB.currency_set("同步甲", 9999, 888) == {"gold": 9999, "diamonds": 888})
        A._CURRENCY_CACHE.clear()
        c = A.get_currency("同步甲")
        check("客户端读到管理员改后的货币",
              c == {"gold": 9999, "diamonds": 888}, c)
        local = A._load_currency().get("server:同步甲")
        check("本地缓存同步更新", local == c, local)

        # 断线后仍走 server: 键，回退到本地缓存
        A.set_remote(None, "127.0.0.1:%d" % port)
        c = A.get_currency("同步甲")
        check("断线回退本地缓存", c == {"gold": 9999, "diamonds": 888}, c)
        c = A.currency_add(gold=1, name="同步甲")
        check("断线加减本地生效", c == {"gold": 10000, "diamonds": 888}, c)
    finally:
        A.set_remote(None, None)
        A._drop_session()
        if link is not None:
            link.close()
        srv.terminate()
        try:
            srv.wait(timeout=10)
        except subprocess.TimeoutExpired:
            srv.kill()

    print("\n%d 项：%d 通过，%d 失败" % (N, N - len(FAILED), len(FAILED)))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
