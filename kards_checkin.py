# -*- coding: utf-8 -*-
"""每日签到：7 天一轮，连续签到奖励递增，断签从第 1 天重新开始。

设计
--------------------------------------------------------------------------
· 按自然日（本地时间）判定：每天只能签一次，`last == 今天` 就是已签。
· 连续签到（`last == 昨天`）→ 轮次位置 +1；断签 → 回到第 1 天。
· 奖励按轮次位置发放（金币 / 钻石），走 `kards_account.currency_add`，
  与商店、对局奖励、任务同一个钱包；游客记在 guest 键（同货币口径）。
· 存档 `checkin.json`，按 `account.wallet_key(name)` 归户；删号时由
  `kards_account._purge_local` 调 `purge()` 一并清掉。
· 状态读取一律返回「今天」的视图，不依赖调用方自己算；
  日期参数可注入（测试用），默认取本机当天。

纯逻辑 + 本地存档，无 GUI。
"""
import datetime
import json
import os

import kards_account as account

_FILE = os.path.join(account.DATA_DIR, "checkin.json")

# 7 天一轮：(金币, 钻石)
REWARDS = [
    (60, 0),    # 第 1 天
    (80, 0),    # 第 2 天
    (100, 0),   # 第 3 天
    (120, 0),   # 第 4 天
    (160, 0),   # 第 5 天
    (200, 0),   # 第 6 天
    (300, 10),  # 第 7 天
]
CYCLE = len(REWARDS)


# ---------------------------------------------------------------- 存档
def _key(name=None):
    return account.wallet_key(name)


def _today(today=None):
    if today:
        return today
    return datetime.date.today().isoformat()


def _prev_day(day):
    """day 的前一天（YYYY-MM-DD）；格式不对返回空串。"""
    try:
        return (datetime.date.fromisoformat(day)
                - datetime.timedelta(days=1)).isoformat()
    except (TypeError, ValueError):
        return ""


def _blank():
    return {"last": "", "streak": 0, "claimed_total": 0}


def _load():
    try:
        with open(_FILE, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _save(d):
    try:
        os.makedirs(account.DATA_DIR, exist_ok=True)
        with open(_FILE, "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
    except OSError:
        pass


def normalize(raw):
    """修坏档：缺字段补齐、计数夹到非负。"""
    out = _blank()
    if not isinstance(raw, dict):
        return out
    last = raw.get("last")
    out["last"] = last if isinstance(last, str) else ""
    try:
        out["streak"] = max(0, int(raw.get("streak") or 0))
    except (TypeError, ValueError):
        out["streak"] = 0
    try:
        out["claimed_total"] = max(0, int(raw.get("claimed_total") or 0))
    except (TypeError, ValueError):
        out["claimed_total"] = 0
    # streak 与 last 必须一致：从没签过 streak 不该 > 0
    if not out["last"]:
        out["streak"] = 0
    return out


def get_state(name=None):
    """原始存档（修过坏档）。"""
    return normalize(_load().get(_key(name)))


def reset(name=None):
    """清空该玩家的签到档（测试 / 调试用，删号走 purge）。"""
    d = _load()
    if d.pop(_key(name), None) is not None:
        _save(d)


def purge(name):
    """删除账号时清掉该玩家的签到档（本地/服务器两个钱包键都清）。"""
    d = _load()
    hit = False
    for k in account.wallet_keys(name):
        if k in d:
            d.pop(k, None)
            hit = True
    if hit:
        _save(d)


# ---------------------------------------------------------------- 状态
def status(name=None, today=None):
    """今天的签到视图。

    返回 dict：
      done          今天是否已签
      day           今天对应的轮次位置（1..7）；已签时就是刚领的那一格
      streak        当前有效连续天数（断签后为 0）
      claimed_total 累计签到天数
      today_reward  {"gold", "diamonds"} 今天（或今天已领）的奖励
      next_reward   明天可领的奖励（跨轮时回到第 1 天）
      rows          7 格：[{day, gold, diamonds, state}]，state ∈ claimed/today/future
    """
    today = _today(today)
    st = get_state(name)
    yesterday = _prev_day(today)
    last = st["last"]
    done = (last == today)

    if done:
        streak = st["streak"]
        pos = ((max(1, streak) - 1) % CYCLE) + 1      # 今天领的是第几格
        claimed_pos = pos
    elif last and last == yesterday:
        streak = st["streak"]                          # 连续未断
        pos = (streak % CYCLE)                         # 今天要签的格子（0 基）
        pos += 1
        claimed_pos = pos - 1
    else:
        streak = 0                                     # 断签 / 从没签过
        pos = 1
        claimed_pos = 0
    if pos < 1:
        pos = 1

    rows = []
    for i, (g, dm) in enumerate(REWARDS):
        d = i + 1
        # 本轮已领的格子 → claimed；今天这一格 → today；其余 → future。
        # 今天是否「已领」看 status["done"]（同一个 pos 既可能是待签也可能是刚领）。
        state = "claimed" if d < pos else ("today" if d == pos else "future")
        rows.append({"day": d, "gold": g, "diamonds": dm, "state": state})

    cur = REWARDS[pos - 1]
    nxt_pos = ((pos) % CYCLE) + 1        # 明天的那一格
    ng, nd = REWARDS[nxt_pos - 1]
    return {
        "done": done,
        "day": pos,
        "streak": streak,
        "claimed_total": st["claimed_total"],
        "today_reward": {"gold": cur[0], "diamonds": cur[1]},
        "next_reward": {"gold": ng, "diamonds": nd},
        "rows": rows,
    }


def available(name=None, today=None):
    """今天还没签 → True（主菜单按钮红点用）。"""
    return not status(name, today=today)["done"]


# ---------------------------------------------------------------- 领取
def claim(name=None, today=None):
    """签到并领取今天的奖励。

    返回 (info, err_key)：
      info = {"gold", "diamonds", "day", "streak"}；失败时为 None
      err_key ∈ {"checkin_err_done"}；成功时 None
    """
    today = _today(today)
    d = _load()
    k = _key(name)
    st = normalize(d.get(k))
    if st["last"] == today:
        return None, "checkin_err_done"

    ok, reward, err = _apply_claim(name, today)
    if err:
        return None, err
    return reward, None


def _apply_claim(name, today):
    """真正落盘 + 发钱。"""
    d = _load()
    k = _key(name)
    st = normalize(d.get(k))
    yesterday = _prev_day(today)
    if st["last"] and st["last"] == yesterday:
        streak = st["streak"] + 1
    else:
        streak = 1
    pos = ((streak - 1) % CYCLE) + 1
    gold, diamonds = REWARDS[pos - 1]
    st["last"] = today
    st["streak"] = streak
    st["claimed_total"] = st["claimed_total"] + 1
    d[k] = st
    _save(d)
    account.currency_add(gold=gold, diamonds=diamonds, name=name)
    # 顺带推进「签到类」成就（延迟导入避免模块级循环）
    try:
        import kards_achievements as ach
        ach.record_checkin(streak, name=name)
    except Exception:                              # noqa: BLE001
        pass
    return True, {"gold": gold, "diamonds": diamonds,
                  "day": pos, "streak": streak}, None
