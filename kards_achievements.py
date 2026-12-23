# -*- coding: utf-8 -*-
"""成就系统 + 对局记录（纯逻辑 + 本地存档，无 GUI）。

设计
--------------------------------------------------------------------------
· 存档 `profile.json`，按 `account.wallet_key(name)` 归户（游客 = guest 池），
  与货币 / 任务 / 商店 / 战役同一套隔离口径；删号时由 `purge()` 清掉。
· 统计 `stats` 是原始计数器（场次/胜场/连胜/联机/战役/签到/任务…），
  成就的进度从计数器实时算出来 —— 定义改数值不用迁移存档。
· 成就一旦达成即写进 `unlocked`（带时间戳），之后不会因为连胜归零等原因
  「退回未完成」；`claimed` 记录已领奖的成就 id。
· 对局记录 `history` 保留最近 50 场（新→旧），结算与中途退出判负都会记。
· 奖励发放走 `kards_account.currency_add`（金币 / 钻石）。

数据字段（单账号）：
  {"stats": {...}, "unlocked": {id: ts}, "claimed": [id...], "history": [...]}
"""
import json
import os
import time

import kards_account as account

_FILE = os.path.join(account.DATA_DIR, "profile.json")
MAX_HISTORY = 50
FULL_HP = 15                       # 「满血获胜」门槛，与每日任务口径一致

# ---------------------------------------------------------------- 成就定义
# stat 对应 stats 里的计数器（列表型取长度；nations 只记主国）。
# name/desc 内置三语：当前语言取不到时回退中文。
ACHIEVEMENTS = [
    # ---- 对战 ----
    {"id": "first_win", "group": "battle", "stat": "wins", "target": 1,
     "gold": 100, "diamonds": 0,
     "name": "首战告捷", "name_en": "First Victory", "name_ja": "初勝利",
     "desc": "赢下 1 场对局", "desc_en": "Win 1 match", "desc_ja": "1 勝する"},
    {"id": "wins_10", "group": "battle", "stat": "wins", "target": 10,
     "gold": 200, "diamonds": 0,
     "name": "小试锋芒", "name_en": "Rising Talent", "name_ja": "頭角を現す",
     "desc": "累计赢下 10 场对局", "desc_en": "Win 10 matches in total",
     "desc_ja": "通算 10 勝"},
    {"id": "wins_50", "group": "battle", "stat": "wins", "target": 50,
     "gold": 500, "diamonds": 5,
     "name": "百战之师", "name_en": "Veteran Commander", "name_ja": "百戦錬磨",
     "desc": "累计赢下 50 场对局", "desc_en": "Win 50 matches in total",
     "desc_ja": "通算 50 勝"},
    {"id": "wins_100", "group": "battle", "stat": "wins", "target": 100,
     "gold": 1000, "diamonds": 20,
     "name": "传奇指挥官", "name_en": "Legendary Commander",
     "name_ja": "伝説の指揮官",
     "desc": "累计赢下 100 场对局", "desc_en": "Win 100 matches in total",
     "desc_ja": "通算 100 勝"},
    {"id": "games_20", "group": "battle", "stat": "games", "target": 20,
     "gold": 120, "diamonds": 0,
     "name": "久经沙场", "name_en": "Battle-Hardened", "name_ja": "百戦の士",
     "desc": "完成 20 场对局", "desc_en": "Play 20 matches",
     "desc_ja": "20 戦プレイ"},
    {"id": "streak_3", "group": "battle", "stat": "best_streak", "target": 3,
     "gold": 150, "diamonds": 0,
     "name": "三连胜", "name_en": "Hat Trick", "name_ja": "3 連勝",
     "desc": "取得 3 连胜", "desc_en": "Win 3 matches in a row",
     "desc_ja": "3 連勝を達成"},
    {"id": "streak_5", "group": "battle", "stat": "best_streak", "target": 5,
     "gold": 300, "diamonds": 5,
     "name": "五连胜", "name_en": "Five in a Row", "name_ja": "5 連勝",
     "desc": "取得 5 连胜", "desc_en": "Win 5 matches in a row",
     "desc_ja": "5 連勝を達成"},
    {"id": "full_win", "group": "battle", "stat": "full_wins", "target": 1,
     "gold": 120, "diamonds": 0,
     "name": "毫发无伤", "name_en": "Untouched", "name_ja": "無傷の勝利",
     "desc": "总部 15 血以上赢下 1 场", "desc_en": "Win a match with HQ at 15+",
     "desc_ja": "HQ 15 以上で 1 勝"},
    {"id": "nations_5", "group": "battle", "stat": "nations", "target": 5,
     "gold": 500, "diamonds": 10,
     "name": "五国统帅", "name_en": "Five Nations", "name_ja": "五か国の指揮官",
     "desc": "用 5 个主国各赢下 1 场", "desc_en": "Win with each of the 5 main nations",
     "desc_ja": "5 つの主要国でそれぞれ 1 勝"},
    # ---- 联机 ----
    {"id": "online_first", "group": "online", "stat": "online_games", "target": 1,
     "gold": 100, "diamonds": 0,
     "name": "初次交锋", "name_en": "First Contact", "name_ja": "初の対人戦",
     "desc": "完成 1 场联机对局", "desc_en": "Play 1 online match",
     "desc_ja": "オンライン対戦を 1 回行う"},
    {"id": "online_win", "group": "online", "stat": "online_wins", "target": 1,
     "gold": 150, "diamonds": 0,
     "name": "联机首胜", "name_en": "Online Victor", "name_ja": "オンライン初勝利",
     "desc": "赢下 1 场联机对局", "desc_en": "Win 1 online match",
     "desc_ja": "オンラインで 1 勝"},
    {"id": "online_wins_10", "group": "online", "stat": "online_wins", "target": 10,
     "gold": 400, "diamonds": 10,
     "name": "联机老将", "name_en": "Online Veteran", "name_ja": "オンラインの古株",
     "desc": "累计赢下 10 场联机对局", "desc_en": "Win 10 online matches",
     "desc_ja": "オンラインで通算 10 勝"},
    # ---- 战役 ----
    {"id": "campaign_first", "group": "campaign", "stat": "campaign_clears", "target": 1,
     "gold": 150, "diamonds": 0,
     "name": "战役启程", "name_en": "Campaign Begins", "name_ja": "戦役の幕開け",
     "desc": "通关 1 场战役", "desc_en": "Clear 1 campaign battle",
     "desc_ja": "戦役を 1 つクリア"},
    {"id": "campaign_6", "group": "campaign", "stat": "campaign_clears", "target": 6,
     "gold": 400, "diamonds": 10,
     "name": "战役专家", "name_en": "Campaign Expert", "name_ja": "戦役の熟練者",
     "desc": "通关 6 场战役", "desc_en": "Clear 6 campaign battles",
     "desc_ja": "戦役を 6 つクリア"},
    {"id": "campaign_12", "group": "campaign", "stat": "campaign_clears", "target": 12,
     "gold": 900, "diamonds": 30,
     "name": "战役全通", "name_en": "Campaign Master", "name_ja": "全戦役制覇",
     "desc": "通关全部 12 场战役", "desc_en": "Clear all 12 campaign battles",
     "desc_ja": "全 12 戦役をクリア"},
    # ---- 日常 ----
    {"id": "checkin_first", "group": "daily", "stat": "checkins", "target": 1,
     "gold": 50, "diamonds": 0,
     "name": "初次签到", "name_en": "First Check-in", "name_ja": "初チェックイン",
     "desc": "完成 1 次每日签到", "desc_en": "Check in once",
     "desc_ja": "デイリーチェックインを 1 回行う"},
    {"id": "checkin_7", "group": "daily", "stat": "best_checkin_streak", "target": 7,
     "gold": 200, "diamonds": 5,
     "name": "七日不辍", "name_en": "Seven-Day Streak", "name_ja": "7 日連続",
     "desc": "连续签到 7 天", "desc_en": "Check in 7 days in a row",
     "desc_ja": "7 日連続でチェックイン"},
    {"id": "checkin_30", "group": "daily", "stat": "checkins", "target": 30,
     "gold": 500, "diamonds": 10,
     "name": "月度坚持", "name_en": "Monthly Devotion", "name_ja": "30 日達成",
     "desc": "累计签到 30 天", "desc_en": "Check in 30 times in total",
     "desc_ja": "通算 30 日チェックイン"},
    {"id": "quests_20", "group": "daily", "stat": "quests", "target": 20,
     "gold": 300, "diamonds": 0,
     "name": "任务达人", "name_en": "Quest Hunter", "name_ja": "クエスト達人",
     "desc": "累计领取 20 个每日任务奖励", "desc_en": "Claim 20 daily quest rewards",
     "desc_ja": "デイリークエスト報酬を通算 20 回受け取る"},
]
_BY_ID = {a["id"]: a for a in ACHIEVEMENTS}
GROUPS = ("battle", "online", "campaign", "daily")
GROUP_KEYS = {"battle": "ach_grp_battle", "online": "ach_grp_online",
              "campaign": "ach_grp_campaign", "daily": "ach_grp_daily"}

_STAT_FIELDS = ("games", "wins", "losses", "draws", "streak", "best_streak",
                "online_games", "online_wins", "campaign_wins", "full_wins",
                "checkins", "best_checkin_streak", "quests")
_LIST_FIELDS = ("nations", "campaign_clears")


# ---------------------------------------------------------------- 文案
def _pick(d, base, lang):
    if lang == "en":
        return d.get(base + "_en") or d.get(base) or ""
    if lang == "ja":
        return d.get(base + "_ja") or d.get(base) or ""
    return d.get(base) or ""


def name_of(a, lang="zh"):
    return _pick(a, "name", lang)


def desc_of(a, lang="zh"):
    return _pick(a, "desc", lang)


# ---------------------------------------------------------------- 存档
def _key(name=None):
    return account.wallet_key(name)


def _blank():
    st = {f: 0 for f in _STAT_FIELDS}
    st.update({f: [] for f in _LIST_FIELDS})
    return {"stats": st, "unlocked": {}, "claimed": [], "history": []}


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


def _int(v):
    try:
        return max(0, int(v or 0))
    except (TypeError, ValueError):
        return 0


def normalize(raw):
    """修坏档：缺字段补齐、计数非负、未知成就 id 丢掉。"""
    out = _blank()
    if not isinstance(raw, dict):
        return out
    st = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
    for f in _STAT_FIELDS:
        out["stats"][f] = _int(st.get(f))
    # 连胜不可能超过总胜场（粗修坏档）
    out["stats"]["best_streak"] = min(out["stats"]["best_streak"],
                                      out["stats"]["wins"])
    out["stats"]["streak"] = min(out["stats"]["streak"],
                                 out["stats"]["best_streak"])
    for f in _LIST_FIELDS:
        v = st.get(f)
        if isinstance(v, list):
            out["stats"][f] = [str(x) for x in v if isinstance(x, str)][:32]
    un = raw.get("unlocked") if isinstance(raw.get("unlocked"), dict) else {}
    out["unlocked"] = {k: _int(v) or 1 for k, v in un.items() if k in _BY_ID}
    cl = raw.get("claimed") if isinstance(raw.get("claimed"), list) else []
    out["claimed"] = sorted({k for k in cl if k in _BY_ID})
    hs = raw.get("history") if isinstance(raw.get("history"), list) else []
    out["history"] = [h for h in hs if isinstance(h, dict)][:MAX_HISTORY]
    return out


def get_state(name=None):
    return normalize(_load().get(_key(name)))


def purge(name):
    """删除账号时清掉该玩家的成就 / 对局记录（本地/服务器两个钱包键都清）。"""
    d = _load()
    hit = False
    for k in account.wallet_keys(name):
        if k in d:
            d.pop(k, None)
            hit = True
    if hit:
        _save(d)


# ---------------------------------------------------------------- 进度
def _progress(a, stats):
    v = stats.get(a["stat"])
    if isinstance(v, list):
        return len(v)
    return _int(v)


def _done_ids(stats):
    return {a["id"] for a in ACHIEVEMENTS
            if _progress(a, stats) >= int(a["target"])}


def list_achievements(name=None, lang="zh"):
    """全部成就（按分组顺序）。每项带进度 / 是否达成 / 是否已领 / 奖励。"""
    st = get_state(name)
    stats = st["stats"]
    done_ids = _done_ids(stats) | set(st["unlocked"])
    rows = []
    for a in ACHIEVEMENTS:
        done = a["id"] in done_ids
        prog = _progress(a, stats)
        target = int(a["target"])
        rows.append({
            "id": a["id"], "group": a["group"],
            "group_key": GROUP_KEYS.get(a["group"], "ach_grp_battle"),
            "name": name_of(a, lang), "desc": desc_of(a, lang),
            "progress": min(prog, target), "raw": prog, "target": target,
            "done": done, "claimed": a["id"] in st["claimed"],
            "gold": int(a["gold"]), "diamonds": int(a["diamonds"]),
            "ts": int(st["unlocked"].get(a["id"], 0)),
        })
    return rows


def stats(name=None):
    """汇总统计（界面顶栏用）：原始计数器 + 胜率（四舍五入百分比）。"""
    st = get_state(name)["stats"]
    out = dict(st)
    out["nations"] = list(st["nations"])
    out["campaign_clears"] = list(st["campaign_clears"])
    decided = st["wins"] + st["losses"]
    out["win_rate"] = int(round(100.0 * st["wins"] / decided)) if decided else 0
    return out


def claimable(name=None):
    """可领取的成就数量（按钮红点用）。"""
    return sum(1 for r in list_achievements(name) if r["done"] and not r["claimed"])


def claimable_reward(name=None):
    """可领取奖励合计 (gold, diamonds)。"""
    g = dm = 0
    for r in list_achievements(name):
        if r["done"] and not r["claimed"]:
            g += r["gold"]
            dm += r["diamonds"]
    return g, dm


def claim(name, aid):
    """领取一个成就奖励。返回 ({"gold","diamonds"}, err_key)。"""
    row = next((r for r in list_achievements(name) if r["id"] == aid), None)
    if row is None:
        return None, "ach_err_unknown"
    if row["claimed"]:
        return None, "ach_err_claimed"
    if not row["done"]:
        return None, "ach_err_locked"
    d = _load()
    k = _key(name)
    st = normalize(d.get(k))
    if aid in st["claimed"]:
        return None, "ach_err_claimed"
    st["claimed"].append(aid)
    st["claimed"] = sorted(set(st["claimed"]))
    d[k] = st
    _save(d)
    gold, dia = int(row["gold"]), int(row["diamonds"])
    account.currency_add(gold=gold, diamonds=dia, name=name)
    return {"gold": gold, "diamonds": dia}, None


# ---------------------------------------------------------------- 记账
def _record(name, mutate, ts=None):
    """通用记账：读档 → mutate(stats, state) → 保存 → 返回新解锁的成就 id 列表。

    mutate 返回的字段会写回 stats（由调用方直接改 stats 即可）。
    """
    d = _load()
    k = _key(name)
    st = normalize(d.get(k))
    before = _done_ids(st["stats"]) | set(st["unlocked"])
    mutate(st["stats"], st)
    after = _done_ids(st["stats"])
    new_ids = []
    now = int(ts if ts is not None else time.time())
    for aid in sorted(after - before):
        st["unlocked"][aid] = now
        new_ids.append(aid)
    d[k] = st
    _save(d)
    return new_ids


def record_game(result, online=False, nation="", my_hq=0, opp_nation="",
                opponent="", mode="", campaign="", casual=False, forfeit=False,
                opp_hq=0, name=None, ts=None):
    """一局结束记账（含中途退出判负）。返回新解锁的成就 id 列表。

    result: "win" / "lose" / "draw"
    mode:   "online" / "ai" / "casual" / "campaign"（不传时按参数推断）
    """
    if result not in ("win", "lose", "draw"):
        result = "lose"
    if not mode:
        mode = ("campaign" if campaign else
                ("casual" if casual else ("online" if online else "ai")))

    def mutate(stats, st):
        stats["games"] += 1
        if online:
            stats["online_games"] += 1
        if result == "win":
            stats["wins"] += 1
            stats["streak"] += 1
            stats["best_streak"] = max(stats["best_streak"], stats["streak"])
            if online:
                stats["online_wins"] += 1
            if nation and nation not in stats["nations"]:
                stats["nations"] = (stats["nations"] + [nation])[:32]
            if _int(my_hq) >= FULL_HP:
                stats["full_wins"] += 1
            if campaign:
                stats["campaign_wins"] += 1
                if campaign not in stats["campaign_clears"]:
                    stats["campaign_clears"] = (stats["campaign_clears"]
                                                + [campaign])[:64]
        elif result == "lose":
            stats["losses"] += 1
            stats["streak"] = 0
        else:
            stats["draws"] += 1
        item = {
            "ts": int(ts if ts is not None else time.time()),
            "result": result, "mode": mode, "online": bool(online),
            "casual": bool(casual), "campaign": campaign or "",
            "nation": nation or "", "opp_nation": opp_nation or "",
            "opponent": opponent or "", "my_hq": _int(my_hq),
            "opp_hq": _int(opp_hq), "forfeit": bool(forfeit),
        }
        st["history"] = ([item] + list(st["history"]))[:MAX_HISTORY]

    return _record(name, mutate, ts=ts)


def record_checkin(streak, name=None, ts=None):
    """签到记账：累计签到 +1、连续天数取最大值。返回新解锁的成就 id 列表。"""
    def mutate(stats, _st):
        stats["checkins"] += 1
        stats["best_checkin_streak"] = max(stats["best_checkin_streak"],
                                           _int(streak))
    return _record(name, mutate, ts=ts)


def record_quest(name=None, count=1, ts=None):
    """领取每日任务奖励记账。返回新解锁的成就 id 列表。"""
    def mutate(stats, _st):
        stats["quests"] += max(1, _int(count))
    return _record(name, mutate, ts=ts)


def history(name=None, limit=30):
    """最近的对局记录（新→旧）。"""
    hs = get_state(name)["history"]
    return hs[:max(1, int(limit))]
