# -*- coding: utf-8 -*-
"""成就系统 + 对局记录回归（纯逻辑，无 GUI）。

用法：python debug/test_achievements.py
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["KARDS_DATA_DIR"] = tempfile.mkdtemp(prefix="kards_ach_")

import kards_account as account        # noqa: E402
import kards_achievements as ach       # noqa: E402

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  [OK] " if cond else "  [!!] ") + name + (f"  {extra}" if extra else ""))


def main():
    print("1. 定义表完整性")
    ids = [a["id"] for a in ach.ACHIEVEMENTS]
    check("成就 id 唯一", len(ids) == len(set(ids)), len(ids) - len(set(ids)))
    check("成就数量 >= 18", len(ids) >= 18, len(ids))
    check("分组都合法", all(a["group"] in ach.GROUPS for a in ach.ACHIEVEMENTS))
    check("每个分组都有条目",
          all(any(a["group"] == g for a in ach.ACHIEVEMENTS) for g in ach.GROUPS))
    check("计数型 stat 都存在于 stats",
          all(a["stat"] in ach._STAT_FIELDS or a["stat"] in ach._LIST_FIELDS
              for a in ach.ACHIEVEMENTS),
          [a["id"] for a in ach.ACHIEVEMENTS
           if a["stat"] not in ach._STAT_FIELDS + ach._LIST_FIELDS])
    check("三语名称 / 说明齐全",
          all(ach.name_of(a, "zh") and ach.name_of(a, "en") and ach.name_of(a, "ja")
              and ach.desc_of(a, "zh") and ach.desc_of(a, "en")
              and ach.desc_of(a, "ja") for a in ach.ACHIEVEMENTS))

    print("2. 初始状态")
    rows = ach.list_achievements("成就甲", lang="zh")
    check("初始全部未完成、未领取", all(not r["done"] and not r["claimed"] for r in rows))
    check("初始可领取 0", ach.claimable("成就甲") == 0)
    check("初始统计全 0", ach.stats("成就甲")["games"] == 0)

    print("3. 对局记账：首胜 / 连胜 / 国家")
    new = ach.record_game("win", nation="德国", my_hq=10,
                          opp_nation="苏联", opponent="AI", name="成就甲",
                          ts=1000)
    check("首胜解锁 first_win", new == ["first_win"], new)
    st = ach.stats("成就甲")
    check("统计 games=1 wins=1 streak=1 best_streak=1",
          (st["games"], st["wins"], st["streak"], st["best_streak"]) == (1, 1, 1, 1), st)
    check("胜率 100%", st["win_rate"] == 100, st["win_rate"])

    new = ach.record_game("win", nation="德国", my_hq=10, name="成就甲", ts=1001)
    check("第 2 胜不重复解锁", new == [], new)
    new = ach.record_game("win", nation="苏联", my_hq=10, name="成就甲", ts=1002)
    check("第 3 连胜解锁 streak_3", "streak_3" in new, new)

    new = ach.record_game("lose", nation="苏联", my_hq=0, opp_hq=12, name="成就甲", ts=1003)
    st = ach.stats("成就甲")
    check("失败后当前连胜归零、最高连胜保留",
          st["streak"] == 0 and st["best_streak"] == 3, st)
    check("成就不回退（streak_3 仍已完成）",
          next(r for r in ach.list_achievements("成就甲")
               if r["id"] == "streak_3")["done"] is True)

    print("4. 累计成就：满血 / 五国 / 十胜")
    new = ach.record_game("win", nation="美国", my_hq=18, name="成就甲", ts=1004)
    check("满血（HQ≥15）解锁 full_win", "full_win" in new, new)
    for nat in ("英国", "日本", "德国", "德国", "德国", "德国"):
        ach.record_game("win", nation=nat, my_hq=10, name="成就甲")
    st = ach.stats("成就甲")
    check("五个主国各赢 1 场解锁 nations_5",
          next(r for r in ach.list_achievements("成就甲")
               if r["id"] == "nations_5")["done"] is True, st["nations"])
    check("nations 去重", sorted(st["nations"]) == sorted(["德国", "苏联", "美国", "英国", "日本"]),
          st["nations"])
    check("10 胜后 wins_10 完成、wins_50 未完成",
          next(r for r in ach.list_achievements("成就甲") if r["id"] == "wins_10")["done"]
          and not next(r for r in ach.list_achievements("成就甲")
                       if r["id"] == "wins_50")["done"])
    r10 = next(r for r in ach.list_achievements("成就甲") if r["id"] == "wins_10")
    check("wins_10 进度 10/10", (r10["progress"], r10["target"]) == (10, 10), r10)

    print("5. 联机 / 战役 / 日常")
    new = ach.record_game("lose", online=True, nation="德国", my_hq=0,
                          opponent="对手X", name="成就乙")
    check("联机首场解锁 online_first", new == ["online_first"], new)
    new = ach.record_game("win", online=True, nation="德国", my_hq=10,
                          opponent="对手Y", name="成就乙")
    check("联机首胜解锁 online_win", "online_win" in new, new)
    for i in range(9):
        ach.record_game("win", online=True, nation="德国", my_hq=10, name="成就乙")
    check("联机 10 胜解锁 online_wins_10",
          next(r for r in ach.list_achievements("成就乙")
               if r["id"] == "online_wins_10")["done"] is True)
    check("联机统计", ach.stats("成就乙")["online_games"] == 11
          and ach.stats("成就乙")["online_wins"] == 10, ach.stats("成就乙"))

    got = set()
    for i in range(1, 13):
        got |= set(ach.record_game("win", nation="德国", my_hq=10,
                                   campaign="c%02d" % i, name="成就丙"))
    check("战役 1/6/12 全解锁",
          {"campaign_first", "campaign_6", "campaign_12"} <= got, sorted(got))
    check("战役通关列表 12 个", len(ach.stats("成就丙")["campaign_clears"]) == 12,
          len(ach.stats("成就丙")["campaign_clears"]))
    check("重复通关同一战役不重复计数",
          len((ach.record_game("win", nation="德国", my_hq=10, campaign="c01",
                               name="成就丙"), ach.stats("成就丙")["campaign_clears"])[1]) == 12)

    new = ach.record_checkin(1, name="成就丁")
    check("首次签到解锁 checkin_first", new == ["checkin_first"], new)
    for d in range(2, 8):
        ach.record_checkin(d, name="成就丁")
    check("连续 7 天解锁 checkin_7",
          next(r for r in ach.list_achievements("成就丁")
               if r["id"] == "checkin_7")["done"] is True)
    for _ in range(23):
        ach.record_checkin(7, name="成就丁")
    check("累计签到 30 天解锁 checkin_30",
          next(r for r in ach.list_achievements("成就丁")
               if r["id"] == "checkin_30")["done"] is True)
    check("签到统计 checkins=30 best=7",
          (ach.stats("成就丁")["checkins"], ach.stats("成就丁")["best_checkin_streak"])
          == (30, 7), ach.stats("成就丁"))
    for _ in range(20):
        ach.record_quest(name="成就丁")
    check("领取 20 个任务解锁 quests_20",
          next(r for r in ach.list_achievements("成就丁")
               if r["id"] == "quests_20")["done"] is True)

    print("6. 领取奖励")
    g0 = account.get_currency("成就甲")["gold"]
    d0 = account.get_currency("成就甲")["diamonds"]
    got, err = ach.claim("成就甲", "first_win")
    check("领取 first_win → 100 金", err is None and got == {"gold": 100, "diamonds": 0},
          (got, err))
    check("金币到账 +100", account.get_currency("成就甲")["gold"] - g0 == 100)
    got2, err2 = ach.claim("成就甲", "first_win")
    check("重复领取被拒", got2 is None and err2 == "ach_err_claimed", err2)
    got3, err3 = ach.claim("成就甲", "wins_100")
    check("未完成不能领", got3 is None and err3 == "ach_err_locked", err3)
    got4, err4 = ach.claim("成就甲", "no_such")
    check("未知成就报错", got4 is None and err4 == "ach_err_unknown", err4)
    got5, err5 = ach.claim("成就乙", "online_wins_10")
    check("带钻石成就发放 400 金 + 10 钻",
          err5 is None and got5 == {"gold": 400, "diamonds": 10}, (got5, err5))
    check("钻石到账 +10", account.get_currency("成就乙")["diamonds"] - 0 >= 10)
    rows = ach.list_achievements("成就甲")
    check("已领取项标记 claimed",
          next(r for r in rows if r["id"] == "first_win")["claimed"] is True)
    check("claimable 只数已完成未领",
          ach.claimable("成就甲") == sum(1 for r in rows if r["done"] and not r["claimed"]))
    cg, cd = ach.claimable_reward("成就甲")
    check("claimable_reward 合计与明细一致",
          cg == sum(r["gold"] for r in rows if r["done"] and not r["claimed"])
          and cd == sum(r["diamonds"] for r in rows if r["done"] and not r["claimed"]),
          (cg, cd))

    print("7. 对局记录：字段 / 顺序 / 上限")
    hs = ach.history("成就甲", limit=5)
    check("历史按新→旧", len(hs) == 5 and hs[0]["ts"] >= hs[-1]["ts"], [h["ts"] for h in hs])
    h = hs[-1]
    check("记录字段齐全",
          {"ts", "result", "mode", "online", "casual", "campaign", "nation",
           "opp_nation", "opponent", "my_hq", "opp_hq", "forfeit"} <= set(h), list(h))
    first = ach.history("成就甲", limit=50)[-1]
    check("首局字段内容正确",
          first["result"] == "win" and first["mode"] == "ai"
          and first["nation"] == "德国" and first["opp_nation"] == "苏联"
          and first["opponent"] == "AI" and first["my_hq"] == 10, first)
    h_online = ach.history("成就乙", limit=1)[0]
    check("联机局 mode=online", h_online["mode"] == "online" and h_online["online"] is True,
          h_online)
    h_camp = ach.history("成就丙", limit=1)[0]   # 最新一条 = 上面重复通关的 c01
    check("战役局 mode=campaign 且带 campaign id",
          h_camp["mode"] == "campaign" and h_camp["campaign"] == "c01", h_camp)
    for i in range(60):
        ach.record_game("lose", name="记录上限", ts=2000 + i)
    check("历史最多保留 50 条", len(ach.history("记录上限", limit=100)) == 50,
          len(ach.history("记录上限", limit=100)))
    check("超出上限保留最新", ach.history("记录上限", limit=1)[0]["ts"] == 2059,
          ach.history("记录上限", limit=1)[0]["ts"])
    forfeit = ach.record_game("lose", mode="ai", forfeit=True, name="记录上限", ts=3000)
    check("判负记录带 forfeit", ach.history("记录上限", limit=1)[0]["forfeit"] is True)

    print("8. 坏档 / 清理")
    with open(ach._FILE, "w", encoding="utf-8") as fh:
        json.dump({"local:坏档": {"stats": {"wins": "x", "best_streak": 99},
                                  "unlocked": {"bogus": 1, "first_win": 5},
                                  "claimed": ["bogus", "first_win"],
                                  "history": "oops"}}, fh)
    st_bad = ach.get_state("坏档")
    check("坏档修好：计数非负且类型正确",
          st_bad["stats"]["wins"] == 0 and st_bad["stats"]["best_streak"] == 0,
          st_bad["stats"])
    check("坏档修好：未知成就丢弃、已知保留",
          list(st_bad["unlocked"]) == ["first_win"]
          and st_bad["claimed"] == ["first_win"], (st_bad["unlocked"], st_bad["claimed"]))
    check("坏档修好：history 非列表 → 空", st_bad["history"] == [])
    ach.purge("成就甲")
    check("purge 清掉存档", ach.stats("成就甲")["games"] == 0
          and ach.history("成就甲") == [])

    print(f"==== 成就系统回归: {len(PASS)} 通过 / {len(FAIL)} 失败 ====")
    if FAIL:
        print("失败项:", FAIL)
        sys.exit(1)


if __name__ == "__main__":
    main()
