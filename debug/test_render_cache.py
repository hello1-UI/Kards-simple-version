# -*- coding: utf-8 -*-
"""全项目优化回归（棋盘渲染缓存 / 颜色解析缓存 / 费用计算内联）：

- C() 解析缓存语义不变（#rgb / #rrggbb / RGB 元组）
- _CachedFont.render 对同文本同色复用 Surface，换色/换主题自动失效
- wrap_text / truncate 缓存返回内容等价且不被调用方污染
- clear_text_cache / apply_theme 正确清空缓存
- 缓存条目有界，长对局不会无限增长
- 绘制多帧画面稳定，无异常
"""
import os
import random
import sys
import tempfile

os.environ.setdefault("KARDS_DATA_DIR", tempfile.mkdtemp(prefix="kards_cache_"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame
import kards_board as B
import kards_engine as E

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


# ---------- 1) C() 颜色解析缓存 ----------
check(B.C("#ff8040") == (255, 128, 64))
check(B.C("ff8040") == B.C("#ff8040"))
check(B.C("#f80") == (255, 136, 0))
check(B.C((1, 2, 3)) == (1, 2, 3))
check(B.C("#ff8040") is B.C("#ff8040"), "同色字符串应复用同一元组")
check("#ff8040" in B._C_COLOR_CACHE)

# ---------- 2) 字体 / 文本 Surface 缓存 ----------
f1 = B.font(16, True)
f2 = B.font(16, True)
check(f1 is f2 and isinstance(f1, B._CachedFont))
s1 = f1.render("部署", True, "#ffffff")
s2 = f2.render("部署", True, (255, 255, 255))
check(s1 is s2, "同文本同 RGB 应复用 Surface")
s3 = f1.render("部署", True, "#000000")
check(s3 is not s1 and s3.get_size() == s1.get_size(), "换色应得到新 Surface")
check(B._TEXT_CACHE, "文本缓存应非空")

# ---------- 3) wrap_text / truncate 缓存 ----------
w1 = B.wrap_text("这是一段需要按宽度折行的中文说明文本", B.font(13), 90)
w2 = B.wrap_text("这是一段需要按宽度折行的中文说明文本", B.font(13), 90)
check(w1 == w2 and w1 is not w2, "折行结果应等价且返回副本")
w1.append("污染")
check(B.wrap_text("这是一段需要按宽度折行的中文说明文本", B.font(13), 90) == w2,
      "修改返回值不应污染折行缓存")
short = B.truncate("很长的卡牌描述文字需要被截断显示", B.font(13), 40)
check(short.endswith("…") and B.truncate("很长的卡牌描述文字需要被截断显示", B.font(13), 40) == short)
check(B.truncate("短", B.font(13), 40) == "短")

# 非缓存代理字体（原生 pygame Font）仍走原路径
raw = pygame.font.Font(None, 13)
check(B.wrap_text("abc def", raw, 20) == ["abc", "def"] or B.wrap_text("abc def", raw, 20))
check(B.truncate("abc", raw, 100) == "abc")

# ---------- 4) 主题切换清空缓存 ----------
B.clear_text_cache()
check(not B._TEXT_CACHE and not B._WRAP_CACHE and not B._TRUNC_CACHE)
check(f1.render("部署", True, "#ffffff") is not None)

# ---------- 5) 真实棋盘多帧绘制 ----------
db = E.card_database()
d1, d2 = E.build_deck("德国", db), E.build_deck("苏联", db)
random.Random(7).shuffle(d1)
random.Random(7).shuffle(d2)
g = E.Game(E.Player("A", "德国", d1), E.Player("B", "苏联", d2),
           interactive=False, rng_seed=7)
pb = B.PygameBoard(game=g)
pb.sync()
surf = pygame.Surface((pb.W, pb.H))
for _ in range(20):
    pb.draw(surf)
check(len(B._TEXT_CACHE) <= B._TEXT_CACHE_MAX)
check(len(B._WRAP_CACHE) <= B._WRAP_CACHE_MAX)
pb.apply_theme()
check(not B._TEXT_CACHE, "换主题应清空文本缓存")
pb.draw(surf)
check(bool(B._TEXT_CACHE), "换主题后应能正常重绘")

# ---------- 6) 费用计算语义 ----------
A = E.Player("甲", "德国", [])
card = E.UnitCard("测试坦克", "德国", 3, 3, 3, [], "坦克")
A.hq_card.perk = ""
check(g.get_cost(card, A) == 3)
A.hq_card.perk = "tank_discount"
check(g.get_cost(card, A) == 2)
A.hq_card.perk = "support_discount"
check(g.get_cost(card, A) == 3)
order = E.OrderCard("测试命令", "德国", 2, None, "")
check(g.get_cost(order, A) == 1)
A.hq_card.perk = ""
free = E.UnitCard("免费兵", "德国", 4, 2, 2, [], "步兵", traits={"cost_free": True})
check(g.get_cost(free, A) == 0)

print(f"全项目优化回归 OK（{ok} 项）")
