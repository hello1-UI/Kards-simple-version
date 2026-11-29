#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""probe_cloud_live —— 直连云端默认服务器的双客户端实测。

覆盖玩家真实路径：
  1. 两条连接分别 register/login（探针账号）
  2. 查 lobby 快照（看当前真实在线玩家 / 是否有人 in_hall）
  3. 双方 hall_join → 等 hall_state → 互见？
  4. A 邀请 B → B 接受 → 双方收 matched？
  5. 房间内 ready/seed 中转（39 张卡组名）→ 双方拿到对手 ready？

用法:
    python debug/probe_cloud_live.py            # 全流程
"""
import os
import sys
import time
import queue

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import kards_net as net


def make_link():
    holder = {}
    net.connect_server_async("vitural:6000", holder)
    dl = time.time() + 15
    while time.time() < dl:
        if holder.get("result"):
            return holder["result"][0]
        if holder.get("error"):
            raise SystemExit(f"连接失败: {holder['error']}")
        time.sleep(0.1)
    raise SystemExit("连接云端超时")


def wait_reply(link, key, timeout=8.0):
    """等一条命令映射式应答（login/hall 等都走 _m_is 之外的裸 inbox）。"""
    dl = time.time() + timeout
    got = []
    while time.time() < dl:
        try:
            m = link.inbox.get(timeout=0.3)
        except queue.Empty:
            continue
        got.append(m)
        if m.get("m") in key:
            return m
    raise AssertionError(f"超时未等到 {key}，期间收到: {got[:10]}")


def wait_hall(link, expect, timeout=6.0):
    """大厅会先推一条「自己进场」的旧快照；要等到包含 expect 的最新快照。"""
    dl = time.time() + timeout
    last = None
    while time.time() < dl:
        try:
            m = link.inbox.get(timeout=0.3)
        except queue.Empty:
            continue
        if m.get("m") == "hall_state":
            last = m
            names = [p.get("name") for p in m.get("players", [])]
            if expect in names:
                return m
    return last


def drain(link, secs):
    out = []
    dl = time.time() + secs
    while time.time() < dl:
        try:
            out.append(link.inbox.get(timeout=0.2))
        except queue.Empty:
            pass
    return out


def main():
    tag = str(int(time.time()))[-6:]
    name_a, name_b = f"探针A{tag}", f"探针B{tag}"
    pw = "probe_pw_123"

    print("== 1. 建立两条云端连接 ==")
    a = make_link()
    b = make_link()
    print("   A/B 连接 OK:", getattr(a, "alive", False), getattr(b, "alive", False))

    print("== 2. 注册/登录 ==")
    for link, nm in ((a, name_a), (b, name_b)):
        link.send({"m": "register", "user": nm, "pw": pw})
        r = wait_reply(link, {"auth_ok", "auth_err"})
        if r.get("m") == "auth_err" and "已存在" in str(r.get("err", "")):
            link.send({"m": "login", "user": nm, "pw": pw})
            r = wait_reply(link, {"auth_ok", "auth_err"})
        assert r.get("m") == "auth_ok", f"{nm} 登录失败: {r}"
        print(f"   {nm} -> auth_ok")

    print("== 3. 当前在线玩家（lobby 快照）==")
    a.send({"m": "lobby"})
    r = wait_reply(a, {"lobby"})
    players = r.get("players") or []
    print(f"   在线 {len(players)} 人:")
    for p in players[:20]:
        print(f"     - {p}")

    print("== 4. 双方 hall_join → 互见 ==")
    drain(a, 0.3); drain(b, 0.3)
    a.send({"m": "hall_join", "x": 200, "y": 560})
    time.sleep(0.6)
    b.send({"m": "hall_join", "x": 400, "y": 500})
    sa = wait_hall(a, name_b)
    sb = wait_hall(b, name_a)
    # 双方各自的「自己进场」旧快照不含对方；把后续最新快照也收一遍
    for link in (a, b):
        try:
            while True:
                m = link.inbox.get_nowait()
                if m.get("m") == "hall_state":
                    if link is a:
                        sa = m
                    else:
                        sb = m
        except queue.Empty:
            pass
    names_a = [p.get("name") for p in sa.get("players", [])]
    names_b = [p.get("name") for p in sb.get("players", [])]
    print(f"   A 看到: {names_a}")
    print(f"   B 看到: {names_b}")
    seen_a = name_b in names_a
    seen_b = name_a in names_b
    print(f"   A 看到 B: {seen_a} | B 看到 A: {seen_b}")

    print("== 5. 邀请 → 接受 → matched ==")
    a.send({"m": "hall_invite", "to": name_b})
    inv = wait_reply(b, {"hall_invite"}, 5)
    print(f"   B 收到邀请: from={inv.get('from')}")
    b.send({"m": "hall_accept", "to": inv.get("from")})
    ma = wait_reply(a, {"matched"}, 8)
    mb = wait_reply(b, {"matched"}, 8)
    print(f"   A matched: role={ma.get('role')} room={ma.get('room')} opp={ma.get('opp')}")
    print(f"   B matched: role={mb.get('role')} room={mb.get('room')} opp={mb.get('opp')}")
    ok_match = ma.get("m") == "matched" and mb.get("m") == "matched" \
        and ma.get("room") == mb.get("room")

    print("== 6. 房间 ready/seed 中转（39 张卡组名）==")
    # 真实卡组大小：39 个卡名（服务器只中转，不校验内容）
    deck = [f"测试卡{i:02d}" for i in range(39)]
    role_a = ma.get("role")
    deck_a = [{"nation": "英国", "deck": deck},
              {"nation": "德国", "deck": deck}][0]
    a.send({"m": "ready", "nation": "英国", "deck": deck})
    b.send({"m": "ready", "nation": "德国", "deck": deck})
    rra = wait_reply(a, {"ready"}, 8)
    rrb = wait_reply(b, {"ready"}, 8)
    n_a = len(rra.get("deck") or [])
    n_b = len(rrb.get("deck") or [])
    print(f"   A 收到对手 ready: nation={rra.get('nation')} deck={n_a} 张")
    print(f"   B 收到对手 ready: nation={rrb.get('nation')} deck={n_b} 张")
    host = a if role_a == "host" else b
    client = b if role_a == "host" else a
    host.send({"m": "seed", "seed": 123456789})
    rs = wait_reply(client, {"seed"}, 8)
    print(f"   客户端收到 seed: {rs.get('seed')}")

    print()
    ok = seen_a and seen_b and ok_match and n_a == 39 and n_b == 39 \
        and rs.get("seed") == 123456789
    print("=== CLOUD PROBE", "PASS" if ok else "FAIL", "===")
    try:
        a.close(); b.close()
    except Exception:
        pass
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
