# -*- coding: utf-8 -*-
"""每日签到模块回归（纯逻辑，无 GUI）。

用法：python debug/test_checkin.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["KARDS_DATA_DIR"] = tempfile.mkdtemp(prefix="kards_checkin_")

import kards_account as account      # noqa: E402
import kards_checkin as checkin      # noqa: E402
import kards_achievements as ach     # noqa: E402

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  [OK] " if cond else "  [!!] ") + name + (f"  {extra}" if extra else ""))


def main():
    print("1. 初始状态 / 第 1 天签到")
    s = checkin.status("签到甲", today="2026-03-01")
    check("新账号今天未签", s["done"] is False)
    check("第 1 天位置", s["day"] == 1, s["day"])
    check("连续天数为 0", s["streak"] == 0, s["streak"])
    check("7 格全部存在且第 1 格是 today",
          len(s["rows"]) == 7 and s["rows"][0]["state"] == "today"
          and all(r["state"] == "future" for r in s["rows"][1:]),
          [r["state"] for r in s["rows"]])
    check("今日奖励 = 第 1 天（60 金）",
          s["today_reward"] == {"gold": 60, "diamonds": 0}, s["today_reward"])
    check("available() 为真", checkin.available("签到甲", today="2026-03-01"))

    g0 = account.get_currency("签到甲")["gold"]
    info, err = checkin.claim("签到甲", today="2026-03-01")
    check("签到成功", err is None and info is not None, err)
    check("奖励 60 金 / 0 钻 / 第 1 天",
          info == {"gold": 60, "diamonds": 0, "day": 1, "streak": 1}, info)
    g1 = account.get_currency("签到甲")["gold"]
    check("金币到账 +60", g1 - g0 == 60, (g0, g1))
    s = checkin.status("签到甲", today="2026-03-01")
    check("已签状态", s["done"] is True and s["streak"] == 1 and s["day"] == 1, s)
    check("第 1 格 today（本轮已领）", s["rows"][0]["state"] == "today")
    check("available() 为假", not checkin.available("签到甲", today="2026-03-01"))

    info2, err2 = checkin.claim("签到甲", today="2026-03-01")
    check("同一天重复签到被拒", info2 is None and err2 == "checkin_err_done", err2)
    check("余额没变", account.get_currency("签到甲")["gold"] == g1)

    print("2. 连续签到 7 天：奖励逐日递增，第 7 天含钻石")
    account.currency_add(gold=0, diamonds=0, name="连签乙")
    d0 = account.get_currency("连签乙")["diamonds"]
    days = ["2026-04-%02d" % i for i in range(1, 8)]
    got = []
    for i, d in enumerate(days):
        st = checkin.status("连签乙", today=d)
        check(f"{d} 待签位置 {i + 1}", st["day"] == i + 1 and not st["done"],
              (st["day"], st["done"]))
        inf, e = checkin.claim("连签乙", today=d)
        check(f"{d} 领取成功", e is None and inf["day"] == i + 1, e)
        got.append((inf["gold"], inf["diamonds"]))
    check("7 天奖励与 REWARDS 一致", got == checkin.REWARDS, got)
    check("第 7 天发 300 金 + 10 钻", got[-1] == (300, 10), got[-1])
    check("钻石到账 +10", account.get_currency("连签乙")["diamonds"] - d0 == 10)
    st7 = checkin.status("连签乙", today=days[6])
    check("第 7 天整轮已领满（1..6 claimed，第 7 格 today）",
          [r["state"] for r in st7["rows"]] == ["claimed"] * 6 + ["today"],
          [r["state"] for r in st7["rows"]])
    check("第 7 天 streak=7", st7["streak"] == 7)
    check("下一天提示回到第 1 天奖励", st7["next_reward"] == {"gold": 60, "diamonds": 0},
          st7["next_reward"])

    print("3. 第 8 天：进入下一轮（位置回 1，连续天数继续累计）")
    st8 = checkin.status("连签乙", today="2026-04-08")
    check("第 8 天位置 = 1", st8["day"] == 1 and not st8["done"], st8["day"])
    check("7 格全新（第二格起 future）",
          st8["rows"][0]["state"] == "today"
          and all(r["state"] == "future" for r in st8["rows"][1:]),
          [r["state"] for r in st8["rows"]])
    inf8, e8 = checkin.claim("连签乙", today="2026-04-08")
    check("第 8 天领到第 1 格奖励", e8 is None and inf8["day"] == 1
          and inf8["gold"] == 60 and inf8["streak"] == 8, inf8)

    print("4. 断签：从第 1 天重新开始")
    st = checkin.status("连签乙", today="2026-04-10")   # 4-08 签过，4-09 漏签
    check("漏签后 day 回到 1、streak=0", st["day"] == 1 and st["streak"] == 0, st)
    check("漏签后 7 格只有第 1 格高亮", [r["state"] for r in st["rows"]]
          == ["today"] + ["future"] * 6, [r["state"] for r in st["rows"]])
    inf10, e10 = checkin.claim("连签乙", today="2026-04-10")
    check("断签后领取：第 1 天奖励 + streak=1",
          e10 is None and inf10["day"] == 1 and inf10["streak"] == 1
          and inf10["gold"] == 60, inf10)
    check("累计签到天数保留（8 次 + 1 = 9）",
          checkin.status("连签乙", today="2026-04-10")["claimed_total"] == 9,
          checkin.status("连签乙", today="2026-04-10")["claimed_total"])

    print("5. 账号隔离 / 游客池 / 清理")
    check("另一个账号没签过",
          checkin.status("签到丙", today="2026-04-01")["done"] is False)
    info_g, err_g = checkin.claim(None, today="2026-04-01")
    check("游客（name=None）也能签到", err_g is None and info_g["day"] == 1, err_g)
    check("游客签到不污染正式账号",
          checkin.status("签到丙", today="2026-04-01")["done"] is False)
    check("游客状态在 guest 池", checkin.status(None, today="2026-04-01")["done"] is True)
    checkin.purge("签到丙")
    check("purge 清掉指定账号档",
          checkin.get_state("签到丙")["last"] == ""

          and checkin.get_state(None)["last"] == "2026-04-01")

    print("6. 坏档兜底 / 成就联动")
    import json
    with open(checkin._FILE, "w", encoding="utf-8") as fh:
        json.dump({"local:坏档": {"last": None, "streak": "x",
                                  "claimed_total": -5}}, fh)
    st_bad = checkin.get_state("坏档")
    check("坏档 normalized", st_bad == {"last": "", "streak": 0, "claimed_total": 0},
          st_bad)
    check("签到推进了成就（初次签到已达成）",
          next(r for r in ach.list_achievements("签到甲")
               if r["id"] == "checkin_first")["done"] is True)

    print(f"==== 每日签到回归: {len(PASS)} 通过 / {len(FAIL)} 失败 ====")
    if FAIL:
        print("失败项:", FAIL)
        sys.exit(1)


if __name__ == "__main__":
    main()
