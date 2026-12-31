# -*- coding: utf-8 -*-
"""make_release_videos —— 为 v1.7.1.4 之后的每个版本生成一支更新短片（纯本地渲染）。

风格沿用 v1.7.1.3 那支（debug/make_update_video.py）：1920x1080@30fps，
片头 -> 1~3 个要点（左侧大标题 + 右侧示意图 / 截图）-> 如何更新 -> 片尾，
原创配乐来自 debug/promo_audio.py。

每支约 18~22 秒，输出：
    promo/KARDS_update_<ver>.mp4          （ver 形如 1714）
    promo/KARDS_update_<ver>_cover.png

用法
    python debug/make_release_videos.py                     # 渲染全部版本
    python debug/make_release_videos.py --only 1714,1811    # 只渲染指定版本
    python debug/make_release_videos.py --fast --stills      # 快速预览 + 导出验收帧
    python debug/make_release_videos.py --only 1714 --stills # 只出验收帧（不编码全片）
"""
import math
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, "debug"))
sys.path.insert(0, ROOT)
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

import promo_audio as PA

ARGS = sys.argv[1:]
FAST = "--fast" in ARGS
STILLS = "--stills" in ARGS
ONLY = None
if "--only" in ARGS:
    ONLY = [x.strip() for x in ARGS[ARGS.index("--only") + 1].split(",") if x.strip()]

W, H, FPS = 1920, 1080, 30
FONT_PATH = os.path.join(ROOT, "assets", "fonts", "NotoSansCJKsc-Regular.otf")
BUILD = os.path.join(ROOT, "promo", "build")
PREVIEW_DIR = os.path.join(BUILD, "release_preview")
QA_ROOT = os.path.join(BUILD, "release_qa")
FFMPEG = os.path.join(ROOT, "debug", "_tools", "ffmpeg.exe")

# 调色板（与游戏 frontline 主题同一色系）
GOLD = (224, 180, 92)
GOLD_HI = (246, 208, 130)
TEXT = (234, 237, 242)
SUB = (172, 180, 192)
MUTE = (118, 127, 140)
GREEN = (116, 196, 122)
RED = (220, 102, 96)
PANEL = (22, 26, 34)
PANEL_HI = (30, 35, 46)
ROW = (31, 37, 48)
ROW_LINE = (54, 63, 78)

OVERLAP = 0.5
RIGHT_CX = 1415          # 右栏图形中心 x

# ====================================================================== 版本数据
RELEASES = [
    {
        "ver": "1.7.1.4", "prev": "1.7.1.3", "title": "更新节奏声明",
        "sub": "正常情况下只在周六 / 周日更新（北京时间 UTC+8）",
        "points": [
            {"tag": "更新节奏", "head": "只在周末更新",
             "desc": "正常情况下只在周六 / 周日更新\n北京时间 UTC+8",
             "kind": "week"},
            {"tag": "写在明处", "head": "三处同步声明",
             "desc": "游戏内更新窗口 · README 置顶\n全部宣传片片尾",
             "kind": "list",
             "items": [("游戏内更新窗口", "常驻金色说明行"),
                       ("README", "置顶引用块"),
                       ("全部宣传片", "片尾声明行")]},
        ],
    },
    {
        "ver": "1.7.1.5", "prev": "1.7.1.4", "title": "拦截规则对齐",
        "sub": "轰炸机必须优先攻击战斗机",
        "points": [
            {"tag": "拦截", "head": "先打战斗机",
             "desc": "敌方场上有存活战斗机时\n轰炸机只能攻击战斗机",
             "kind": "duel", "variant": "intercept",
             "note": "敌方有存活战斗机时"},
            {"tag": "提示", "head": "专属拦截提示",
             "desc": "不再误报「警卫保护」\n三语文案同步更新",
             "kind": "list",
             "items": [("规则校验", "attack_targets 唯一入口"),
                       ("非法目标提示", "拦截专属三语文案"),
                       ("规则说明", "关键词与提示同步")]},
        ],
    },
    {
        "ver": "1.7.1.6", "prev": "1.7.1.5", "title": "远程单位免反击",
        "sub": "轰炸机 / 炮兵攻击不吃反击",
        "points": [
            {"tag": "反击", "head": "远程不吃反击",
             "desc": "轰炸机与炮兵发起攻击时\n不再受到目标的反击伤害",
             "kind": "duel", "variant": "noretail",
             "note": "轰炸机 / 炮兵 发起攻击时"},
            {"tag": "边界", "head": "近战规则不变",
             "desc": "免反击只看进攻方\n近战与 [冲击] 规则保持不变",
             "kind": "list",
             "items": [("近战攻击", "仍会受到目标反击"),
                       ("步兵打轰炸机", "反击照常生效"),
                       ("[冲击]", "同样免疫反击")]},
        ],
    },
    {
        "ver": "1.7.1.7", "prev": "1.7.1.6", "title": "后台下载与更新",
        "sub": "启动即后台下载 · 关窗继续 · 退出自动安装",
        "how": "background",
        "points": [
            {"tag": "后台下载", "head": "静默下载新版",
             "desc": "启动后自动检查并下载\n关掉更新窗口也不会中断",
             "kind": "progress"},
            {"tag": "自动安装", "head": "退出时自动安装",
             "desc": "退出游戏即写入更新脚本\n下次启动已是新版本",
             "kind": "list",
             "items": [("自动下载", "启动后在后台进行"),
                       ("关窗继续", "不打断正常游戏"),
                       ("退出安装", "不自动重启游戏")]},
        ],
    },
    {
        "ver": "1.8.0.0", "prev": "1.7.1.7", "title": "引擎全面升级",
        "sub": "智能 AI · 新关键词 · 内核重构 · 性能优化",
        "points": [
            {"tag": "AI", "head": "更聪明的 AI",
             "desc": "评分式决策取代启发式\n200 局实测胜率约 67%",
             "kind": "bars", "note": "200 局对战实测胜率",
             "items": [("旧版 AI", 33), ("新版 AI", 67)]},
            {"tag": "关键词", "head": "五个新关键词",
             "desc": "隐蔽 · 抑制 · 控制 · 情报X · 流亡\n棋盘与提示同步表现",
             "kind": "chips",
             "items": ["隐蔽", "抑制", "控制", "情报X", "流亡"]},
            {"tag": "内核", "head": "重构与提速",
             "desc": "部署 / 出牌 / AI 全面拆分\n卡池 257 → 262 张",
             "kind": "list",
             "items": [("部署逻辑", "29 个效果独立成方法"),
                       ("出牌路径", "单位 / 指令 / 反制分流"),
                       ("性能", "卡库缓存 · 日志异步落盘")]},
        ],
    },
    {
        "ver": "1.8.1.0", "prev": "1.8.0.0", "title": "特殊词条与关键词搜索",
        "sub": "原版关键词全部实装 · 34 条可搜索",
        "points": [
            {"tag": "关键词", "head": "[特殊词条] 实装",
             "desc": "在场持续生效的被动能力\n被 [抑制] 后立即失效",
             "kind": "cards",
             "items": [("九七式坦克", "友方步兵部署时 +1 攻击"),
                       ("统帅堂装甲掷弹兵师", "部署攻击力 ≥4 时 +2 指挥点")],
             "foot": "被 [抑制] 后立即失效"},
            {"tag": "界面", "head": "关键词说明窗可搜索",
             "desc": "按名称或说明实时过滤\n34 条关键词一目了然",
             "kind": "shot", "img": "debug/shots/ui_v1820/03_keyword_search.png",
             "caption": "关键词说明 · 实时搜索 · 显示匹配条数"},
        ],
    },
    {
        "ver": "1.8.1.1", "prev": "1.8.1.0", "title": "界面质感打磨",
        "sub": "主菜单柔光 · 说明窗新视觉 · 滚动条重绘",
        "points": [
            {"tag": "主菜单", "head": "标题柔光与细节",
             "desc": "标题加入主色柔光\n入口卡新增分隔线与悬停点亮",
             "kind": "compare",
             "before": "debug/shots/ui_v1820/00_menu_before.png",
             "after": "debug/shots/ui_v1820/01_menu.png"},
            {"tag": "说明窗", "head": "全新视觉",
             "desc": "放大镜搜索框 · 分组饰条\n行悬停高亮 · 说明自动换行",
             "kind": "shot", "img": "debug/shots/ui_v1820/02_keyword.png",
             "caption": "关键词说明窗 · 新视觉"},
            {"tag": "滚动条", "head": "自绘细长滑块",
             "desc": "8px 暗色滑块 · 悬停变亮\n替换全部原生灰白滚动条",
             "kind": "list",
             "items": [("设置 / 战役", "自带主题配色"),
                       ("组卡 / 大厅", "可拖动、点轨道翻页"),
                       ("关键词说明", "内容不满时自动隐藏")]},
        ],
    },
    {
        "ver": "1.8.2.0", "prev": "1.8.1.1", "title": "签到 · 成就 · 卡组分享码",
        "sub": "每日有礼 · 19 个成就 · 一行短码分享卡组",
        "points": [
            {"tag": "每日签到", "head": "7 天签到\n奖励逐日递增",
             "desc": "60 → 300 金币 · 第 7 天 +10 钻\n断签重置 · 今日高亮 · 游客同享",
             "kind": "shot", "img": "debug/shots/ui_v1830/02_checkin.png",
             "caption": "每日签到 · 7 张日卡 · 今日高亮"},
            {"tag": "成就系统", "head": "19 个成就\n与最近对局",
             "desc": "对战 / 联机 / 战役 / 日常四组\n进度条实时计算 · 一键领奖\n结算提示新解锁成就",
             "kind": "shot", "img": "debug/shots/ui_v1830/04_profile_ach.png",
             "caption": "成就与对局记录 · 进度与领取"},
            {"tag": "卡组分享码", "head": "一行短码\n分享卡组",
             "desc": "KARDS1- 约 140 字符 · 一键复制\n粘贴整段聊天文字也能识别导入",
             "kind": "list",
             "items": [("生成", "组卡页右栏「分享」→ 一键复制"),
                       ("导入", "粘贴整段文字自动抠出分享码"),
                       ("自动切换", "按卡组国家重建组卡页并填牌")]},
        ],
    },
    {
        "ver": "1.8.2.1", "prev": "1.8.2.0", "title": "引擎处理优化",
        "sub": "规则与随机结果不变 · 对局速度约 1.9 倍",
        "points": [
            {"tag": "实测提速", "head": "AI 对局提速\n约 1.9 倍",
             "desc": "200 局基准 3.32 → 1.76 ms/局\n规则 · 数值 · 随机结果完全不变",
             "kind": "list",
             "items": [("AI vs AI 200 局", "3.32 → 1.76 ms/局（约 1.9×）"),
                       ("cProfile 400 局", "2.374s → 1.922s"),
                       ("一致性", "同种子牌序逐张对照通过")]},
            {"tag": "日志与组卡", "head": "日志攒批\n抽样直取",
             "desc": "时间戳按秒缓存 · 64 行落盘\n权重累加表复用 · bisect 抽样\n与旧版共用同一个随机数流",
             "kind": "list",
             "items": [("对局日志", "按秒缓存时间戳 · 64 行攒批落盘"),
                       ("随机组卡", "bisect 直取 · 同种子牌序逐张一致"),
                       ("可用卡池", "按国家缓存排序结果，返回副本")]},
            {"tag": "热路径", "head": "AI 与战斗判定\n循环内联",
             "desc": "目标筛选 / 费用 / 可出牌列表\n去掉生成器与重复属性查询",
             "kind": "list",
             "items": [("目标筛选", "烟幕 · 被守护 · 警卫 · 拦截"),
                       ("出牌判定", "费用与可出牌列表减少遍历"),
                       ("AI 评分", "攻击评分内联关键词查询")]},
        ],
    },
    {
        "ver": "1.8.2.5", "prev": "1.8.2.4", "title": "性能提速 · Win7 加固",
        "sub": "棋盘渲染 -57% · 引擎 -21% · 建窗多级回退",
        "points": [
            {"tag": "棋盘渲染", "head": "单帧提速\n约 57%",
             "desc": "文字 / 折行 / 颜色三级缓存\n1280×880 实测 5.45 → 2.35 ms\n规则与画面完全不变",
             "kind": "list",
             "items": [("优化前", "5.45 ms/帧"),
                       ("优化后", "2.35 ms/帧（-57%）"),
                       ("一致性", "规则与画面完全不变")]},
            {"tag": "引擎与服务器", "head": "AI -21%\n大厅只读",
             "desc": "费用热路径内联 · 同种子结果不变\n大厅段位查询不再抢 SQLite 写锁\n三语「建立服务器失败」文案修复",
             "kind": "list",
             "items": [("AI vs AI", "1.73 → 1.36 ms/局（-21%）"),
                       ("大厅快照", "rank_get(roll=False) 纯只读"),
                       ("三语文案", "消除 host_fail 键覆盖")]},
            {"tag": "Win7 加固", "head": "建窗多级回退\n自带诊断工具",
             "desc": "pygame 窗口 5 档逐级降级\n全失败弹中文诊断，不再静默闪退\n随包附 KARDS_pygame诊断.exe",
             "kind": "list",
             "items": [("标准 → 去 RESIZABLE", "禁 D3D11 软件渲染"),
                       ("Win32 960×660 / 800×600", "低分辨率兜底"),
                       ("诊断 exe", "系统/桌面堆/SDL2/5 档建窗")]},
        ],
    },
    {
        "ver": "1.8.2.6", "prev": "1.8.2.5", "title": "货币云端同步",
        "sub": "金币钻石跨设备一致 · 老账号余额自动导入",
        "points": [
            {"tag": "云端货币", "head": "金币 / 钻石\n云端权威保存",
             "desc": "服务器账号余额写入云端数据库\n登录 / 结算 / 商店 / 战役实时同步\n换设备登录，钱包不丢",
             "kind": "list",
             "items": [("权威存储", "云端数据库"),
                       ("同步时机", "登录 · 结算 · 商店 · 扣钻"),
                       ("多端一致", "换设备余额照旧")]},
            {"tag": "平滑迁移", "head": "老账号余额\n自动导入",
             "desc": "云端首次同步读取本机已有余额\n不重置成 300 金 / 10 钻见面礼\n老玩家升级无感",
             "kind": "list",
             "items": [("首次同步", "导入本地 currency.json"),
                       ("新账号", "300 金 + 10 钻见面礼"),
                       ("本地缓存", "断线时继续可读")]},
            {"tag": "兼容稳定", "head": "断线可回退\n旧服不受影响",
             "desc": "游客 / 本地账号仍存本机\n旧版服务器自动回退本地钱包\n全应用终验 418 项全通过",
             "kind": "list",
             "items": [("离线兜底", "自动回退本地文件"),
                       ("协议兼容", "旧服不识别则回退"),
                       ("终验", "418 PASS / 0 FAIL")]},
        ],
    },
]


# ====================================================================== 基础工具
def clamp(x, a=0.0, b=1.0):
    return a if x < a else (b if x > b else x)


def ease_out(x):
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def ease_io(x):
    x = clamp(x)
    return x * x * (3.0 - 2.0 * x)


def lerp(a, b, u):
    return a + (b - a) * u


def A(c, a=1.0, alpha0=255):
    """把 RGB / RGBA 颜色按透明度 a 转成 RGBA 元组。"""
    return (c[0], c[1], c[2], int(round((c[3] if len(c) > 3 else alpha0) * clamp(a))))


_FONTS = {}


def font(size):
    f = _FONTS.get(size)
    if f is None:
        f = _FONTS[size] = ImageFont.truetype(FONT_PATH, size)
    return f


def T(d, xy, text, size, fill, anchor="la", track=0.0, sw=0, alpha=1.0):
    """在 RGBA 图层上写字。track>0 时逐字加字距。"""
    if alpha <= 0.0 or not text:
        return
    f = font(size)
    col = (fill[0], fill[1], fill[2], int(255 * alpha))
    if track <= 0:
        d.text(xy, text, font=f, fill=col, anchor=anchor,
               stroke_width=sw, stroke_fill=col)
        return
    widths = [f.getlength(ch) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x, y = xy
    if anchor[0] == "m":
        x -= total / 2.0
    elif anchor[0] == "r":
        x -= total
    va = "l" + anchor[1]
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=f, fill=col, anchor=va,
               stroke_width=sw, stroke_fill=col)
        x += w + track


def text_w(text, size, track=0.0):
    return font(size).getlength(text) + track * max(0, len(text) - 1)


def wrap_text(text, size, max_w):
    """按像素宽度逐字折行（中文为主，够用）。"""
    f = font(size)
    out, cur = [], ""
    for ch in text:
        if cur and f.getlength(cur + ch) > max_w:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def pill(d, cx, cy, text, size, fg, bg=None, outline=None, pad_x=24, pad_y=11,
         track=0.0, sw=0, alpha=1.0, radius=None):
    tw = text_w(text, size, track)
    w = int(round(tw + pad_x * 2))
    h = size + pad_y * 2
    x0, y0, x1, y1 = cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2
    fill = A(bg, alpha) if bg is not None else None
    ol = A(outline, alpha) if outline is not None else None
    d.rounded_rectangle((x0, y0, x1, y1), radius=h // 2 if radius is None else radius,
                        fill=fill, outline=ol, width=2 if outline is not None else 0)
    T(d, (cx, cy), text, size, fg, anchor="mm", track=track, sw=sw, alpha=alpha)
    return w, h


def icon_cross(d, cx, cy, r, color, width=5, alpha=1.0):
    c = A(color, alpha)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=A(color, alpha, 40), outline=c, width=width)
    k = r * 0.36
    d.line((cx - k, cy - k, cx + k, cy + k), fill=c, width=width)
    d.line((cx - k, cy + k, cx + k, cy - k), fill=c, width=width)


def icon_check(d, cx, cy, r, color, width=5, alpha=1.0):
    c = A(color, alpha)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=A(color, alpha, 40), outline=c, width=width)
    pts = [(cx - r * 0.44, cy + r * 0.02), (cx - r * 0.10, cy + r * 0.36),
           (cx + r * 0.48, cy - r * 0.32)]
    d.line(pts, fill=c, width=width, joint="curve")


def new_layer():
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return lay, ImageDraw.Draw(lay)


def stamp(base, lay, alpha=1.0, box=None):
    if alpha <= 0.0:
        return
    x0, y0, x1, y1 = box if box else (0, 0, W, H)
    x0, y0 = max(0, int(x0)), max(0, int(y0))
    x1, y1 = min(W, int(x1)), min(H, int(y1))
    if x1 <= x0 or y1 <= y0:
        return
    crop = lay.crop((x0, y0, x1, y1))
    if alpha < 0.999:
        r, g, b, a = crop.split()
        a = a.point(lambda v: int(v * alpha))
        crop = Image.merge("RGBA", (r, g, b, a))
    base.alpha_composite(crop, (x0, y0))


def stamp_img(base, im, x, y, alpha=1.0):
    if alpha <= 0.0:
        return
    if alpha < 0.999:
        r, g, b, a = im.split()
        a = a.point(lambda v: int(v * alpha))
        im = Image.merge("RGBA", (r, g, b, a))
    base.alpha_composite(im, (int(round(x)), int(round(y))))


def draw_arrow(d, x0, y0, x1, y1, color, width=5, head=20, dashed=False, alpha=1.0):
    """直线箭头（可虚线）。"""
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy)
    if ln < 4:
        return
    c = A(color, alpha)
    if dashed:
        seg, gap = 16.0, 12.0
        pos = 0.0
        while pos < ln - head * 0.8:
            e = min(pos + seg, ln - head * 0.8)
            d.line((x0 + dx * pos / ln, y0 + dy * pos / ln,
                    x0 + dx * e / ln, y0 + dy * e / ln), fill=c, width=width)
            pos += seg + gap
    else:
        d.line((x0, y0, x1, y1), fill=c, width=width)
    ang = math.atan2(dy, dx)
    for s in (-1, 1):
        a = ang + math.pi + s * 0.46
        d.line((x1, y1, x1 + head * math.cos(a), y1 + head * math.sin(a)),
               fill=c, width=width)


# ------------------------------------------------------------------ 背景与缓存
_GLOW = {}


def glow_img(w, h, color, power=2.2):
    key = (w, h, color, power)
    im = _GLOW.get(key)
    if im is not None:
        return im
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xx - w / 2.0) / (w / 2.0)
    dy = (yy - h / 2.0) / (h / 2.0)
    r = np.sqrt(dx * dx + dy * dy)
    a = np.clip(1.0 - r, 0.0, 1.0) ** power
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = color[0], color[1], color[2]
    arr[..., 3] = (a * 255).astype(np.uint8)
    im = _GLOW[key] = Image.fromarray(arr, "RGBA")
    return im


def make_bg():
    yy = np.linspace(0.0, 1.0, H)[:, None]
    xx = np.linspace(0.0, 1.0, W)[None, :]
    top = np.array([24.0, 29.0, 39.0])
    bot = np.array([10.0, 12.0, 17.0])
    base = top[None, None, :] * (1.0 - yy[..., None]) + bot[None, None, :] * yy[..., None]
    g1 = np.exp(-(((xx - 0.16) ** 2) / 0.085 + ((yy - 0.06) ** 2) / 0.15))
    base = base + np.array([38.0, 28.0, 11.0]) * g1[..., None]
    g2 = np.exp(-(((xx - 0.90) ** 2) / 0.09 + ((yy - 0.96) ** 2) / 0.17))
    base = base + np.array([8.0, 15.0, 28.0]) * g2[..., None]
    for gx in range(80, W, 80):
        base[:, gx, :] += 2.0
    for gy in range(80, H, 80):
        base[gy, :, :] += 2.0
    r = np.sqrt(((xx - 0.5) / 0.64) ** 2 + ((yy - 0.5) / 0.64) ** 2)
    vig = np.clip(1.0 - 0.42 * np.clip(r - 0.52, 0.0, 2.0) ** 1.6, 0.5, 1.0)
    base = base * vig[..., None]
    arr = np.clip(base, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


BG_RGB = make_bg()
BG_RGBA = BG_RGB.convert("RGBA")

_SHADOWS = {}


def shadow_img(w, h, radius=20, blur=28, alpha=160, dy=16):
    key = (w, h, radius, blur, alpha, dy)
    sh = _SHADOWS.get(key)
    if sh is not None:
        return sh
    pad = blur * 2
    im = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((pad, pad + dy, pad + w, pad + h + dy),
                                         radius=radius, fill=(0, 0, 0, alpha))
    im = im.filter(ImageFilter.GaussianBlur(blur))
    _SHADOWS[key] = (im, pad)
    return _SHADOWS[key]


def put_shadow(base, x, y, w, h, **kw):
    sh, pad = shadow_img(w, h, **kw)
    base.alpha_composite(sh, (int(x - pad), int(y - pad)))


_FIT_CACHE = {}


def load_fit(path, max_w, max_h, radius=18, gain=1.0):
    """把截图等比缩放放进 max_w x max_h，裁圆角（不裁剪画面），带缓存。"""
    key = (path, max_w, max_h, radius, gain)
    if key in _FIT_CACHE:
        return _FIT_CACHE[key]
    im = Image.open(os.path.join(ROOT, path)).convert("RGB")
    s = min(max_w / float(im.width), max_h / float(im.height))
    w, h = max(1, int(round(im.width * s))), max(1, int(round(im.height * s)))
    im = im.resize((w, h), Image.LANCZOS)
    if gain != 1.0:
        im = ImageEnhance.Brightness(im).enhance(gain)
    im = im.convert("RGBA")
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    im.putalpha(mask)
    _FIT_CACHE[key] = (im, (w, h))
    return _FIT_CACHE[key]


# ====================================================================== 右侧图形
def _unit_box(d, x, y, w, h, name, sub, name_col, edge, a, name_size=34):
    """单位/目标示意框：圆角卡片 + 居中名称 + 下方小字。"""
    d.rounded_rectangle((x, y, x + w, y + h), radius=18, fill=A(PANEL_HI, a, 240),
                        outline=A(edge, a, 220), width=3)
    T(d, (x + w / 2.0, y + h * 0.40), name, name_size, name_col, anchor="mm", alpha=a, sw=1)
    if sub:
        T(d, (x + w / 2.0, y + h * 0.74), sub, 22, SUB, anchor="mm", alpha=a)


def visual_week(base, cfg, pt, t, dur, go):
    names = ["一", "二", "三", "四", "五", "六", "日"]
    cw, ch, gap = 86, 126, 14
    total_w = 7 * cw + 6 * gap
    x0 = RIGHT_CX - total_w // 2
    y0 = 452
    lay, d = new_layer()
    a_t = ease_out(clamp((t - 0.25) / 0.45))
    T(d, (RIGHT_CX, 344), "一周更新日历", 30, SUB, anchor="mm", track=6, alpha=a_t)
    for i, nm in enumerate(names):
        a = ease_out(clamp((t - 0.40 - i * 0.06) / 0.40))
        if a <= 0:
            continue
        x = x0 + i * (cw + gap)
        y = y0 + (1 - a) * 14
        wk = i >= 5
        if wk:
            pulse = 0.5 + 0.5 * math.sin((t - 0.9) * 3.2 - (i - 5) * 0.8)
            fill = A(GOLD, a, 40 + 34 * pulse)
            out = A(GOLD, a, 255)
            fr = GOLD_HI
        else:
            fill = A(ROW, a, 230)
            out = A(ROW_LINE, a, 255)
            fr = MUTE
        d.rounded_rectangle((x + 2, y, x + cw - 2, y + ch), radius=16, fill=fill,
                            outline=out, width=3 if wk else 2)
        T(d, (x + cw / 2.0, y + ch / 2.0 + 2), nm, 46, fr, anchor="mm", alpha=a)
    ab = ease_out(clamp((t - 0.92) / 0.45))
    T(d, (RIGHT_CX, y0 + ch + 74), "周六 · 周日更新 · 北京时间 UTC+8", 32, GOLD_HI,
      anchor="mm", track=2, alpha=ab)
    T(d, (RIGHT_CX, y0 + ch + 128), "其余时间只修紧急问题，不打扰你", 24, MUTE,
      anchor="mm", alpha=ab)
    stamp(base, lay, go)


def visual_list(base, cfg, pt, t, dur, go):
    items = pt["items"]
    w, h, gap = 760, 96, 22
    x = RIGHT_CX - w // 2
    y0 = 520 - (len(items) * h + (len(items) - 1) * gap) // 2
    lay, d = new_layer()
    for i, (title, sub) in enumerate(items):
        a = ease_out(clamp((t - 0.36 - i * 0.17) / 0.42))
        if a <= 0:
            continue
        y = y0 + i * (h + gap) + (1 - a) * 14
        if i < len(items) - 1:
            d.line((x + 36, y + h + 4, x + 36, y + h + gap - 4),
                   fill=A((78, 88, 104), a, 180), width=3)
        d.rounded_rectangle((x, y, x + w, y + h), radius=16, fill=A(PANEL_HI, a, 240),
                            outline=A(GOLD, a, 84), width=2)
        cx, cy = x + 36, y + h // 2
        d.ellipse((cx - 20, cy - 20, cx + 20, cy + 20), fill=A(GOLD, a, 32),
                  outline=A(GOLD, a, 255), width=2)
        T(d, (cx, cy - 1), str(i + 1), 22, GOLD_HI, anchor="mm", sw=1, alpha=a)
        T(d, (x + 78, y + 31), title, 30, TEXT, anchor="lm", alpha=a)
        T(d, (x + 78, y + 66), sub, 22, SUB, anchor="lm", alpha=a)
    stamp(base, lay, go)


def visual_chips(base, cfg, pt, t, dur, go):
    items = pt["items"]
    size = 42
    max_w = 640
    rows, cur, curw = [], [], 0
    for kw in items:
        w = int(round(text_w(kw, size, 2) + 64))
        if cur and curw + w > max_w:
            rows.append(cur)
            cur, curw = [], 0
        cur.append((kw, w))
        curw += w + 18
    if cur:
        rows.append(cur)
    row_h = 88
    y0 = 520 - (len(rows) - 1) * (row_h + 26) // 2 - row_h // 2
    lay, d = new_layer()
    a_t = ease_out(clamp((t - 0.25) / 0.45))
    T(d, (RIGHT_CX, 330), "新实装关键词", 30, SUB, anchor="mm", track=6, alpha=a_t)
    k = 0
    for ri, row in enumerate(rows):
        row_w = sum(w for _, w in row) + 18 * (len(row) - 1)
        x = RIGHT_CX - row_w // 2
        yy0 = y0 + ri * (row_h + 26)
        for kw, w in row:
            a = ease_out(clamp((t - 0.42 - k * 0.11) / 0.40))
            k += 1
            if a <= 0:
                x += w + 18
                continue
            yy = yy0 + (1 - a) * 12
            d.rounded_rectangle((x, yy, x + w, yy + row_h), radius=row_h // 2,
                                fill=A(GOLD, a, 28), outline=A(GOLD, a, 210), width=3)
            T(d, (x + w / 2.0, yy + row_h / 2.0 - 2), kw, size, GOLD_HI,
              anchor="mm", track=2, alpha=a)
            x += w + 18
    stamp(base, lay, go)


def visual_bars(base, cfg, pt, t, dur, go):
    items = pt["items"]
    lay, d = new_layer()
    a0 = ease_out(clamp((t - 0.28) / 0.45))
    T(d, (RIGHT_CX, 342), pt.get("note", "实测胜率"), 30, SUB, anchor="mm", track=4, alpha=a0)
    bw = 540
    x0 = RIGHT_CX - bw // 2 - 40
    for i, (label, val) in enumerate(items):
        y = 452 + i * 160
        a = ease_out(clamp((t - 0.42 - i * 0.22) / 0.45))
        if a <= 0:
            continue
        hi = i == len(items) - 1
        T(d, (x0, y - 32), label, 30, TEXT if hi else MUTE, anchor="lm", alpha=a)
        d.rounded_rectangle((x0, y, x0 + bw, y + 36), radius=18, fill=A(ROW, a, 235),
                            outline=A(ROW_LINE, a, 255), width=2)
        grow = ease_io(clamp((t - 0.55 - i * 0.22) / 0.9))
        fw = max(36.0, bw * val / 100.0 * grow)
        d.rounded_rectangle((x0, y, x0 + fw, y + 36), radius=18,
                            fill=A(GOLD if hi else (110, 120, 136), a, 245))
        T(d, (x0 + bw + 26, y + 18), "{}%".format(int(round(val))), 38,
          GOLD_HI if hi else MUTE, anchor="lm", alpha=a)
    stamp(base, lay, go)


def visual_cards(base, cfg, pt, t, dur, go):
    items = pt["items"]
    n = len(items)
    cw, ch, gap = 404, 310, 30
    total_w = n * cw + (n - 1) * gap
    x0 = RIGHT_CX - total_w // 2
    lay, d = new_layer()
    a0 = ease_out(clamp((t - 0.28) / 0.42))
    T(d, (RIGHT_CX, 292), "在场持续生效 · 被 [抑制] 即失效", 28, GOLD, anchor="mm",
      track=3, alpha=a0)
    for i, (name, effect) in enumerate(items):
        a = ease_out(clamp((t - 0.42 - i * 0.20) / 0.45))
        if a <= 0:
            continue
        yy = 352 + (1 - a) * 16
        x = x0 + i * (cw + gap)
        d.rounded_rectangle((x, yy, x + cw, yy + ch), radius=20, fill=A(PANEL_HI, a, 245),
                            outline=A(GOLD, a, 132), width=2)
        d.rounded_rectangle((x + 28, yy + 28, x + 146, yy + 70), radius=21,
                            fill=A(GOLD, a, 30), outline=A(GOLD, a, 205), width=2)
        T(d, (x + 87, yy + 48), "特殊词条", 23, GOLD_HI, anchor="mm", alpha=a)
        ty = yy + 104
        for ln in wrap_text(name, 36, cw - 56):
            T(d, (x + 28, ty), ln, 36, TEXT, anchor="la", alpha=a, sw=1)
            ty += 48
        ty += 20
        for ln in wrap_text(effect, 25, cw - 56):
            T(d, (x + 28, ty), ln, 25, SUB, anchor="la", alpha=a)
            ty += 38
    if pt.get("foot"):
        af = ease_out(clamp((t - 1.05) / 0.45))
        T(d, (RIGHT_CX, 352 + ch + 70), pt["foot"], 28, GOLD_HI, anchor="mm", alpha=af)
    stamp(base, lay, go)


def visual_shot(base, cfg, pt, t, dur, go):
    a = ease_out(clamp((t - 0.30) / 0.55))
    if a <= 0:
        return
    im, (w, h) = load_fit(pt["img"], 780, 660)
    cx = RIGHT_CX
    x = cx - w // 2
    cy = 490
    y = cy - h // 2 + (1 - a) * 24 + math.sin(t * 1.2) * 4
    g = glow_img(1100, 760, GOLD)
    stamp_img(base, g, cx - 550, cy - 380, 0.13 * a * go)
    put_shadow(base, x, y, w, h, radius=18, blur=30, alpha=180, dy=18)
    stamp_img(base, im, x, y, a * go)
    lay, d = new_layer()
    d.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius=18,
                        outline=A(GOLD, a, 130), width=2)
    stamp(base, lay, go)
    if pt.get("caption"):
        lay, d = new_layer()
        ac = ease_out(clamp((t - 0.78) / 0.45))
        if ac > 0:
            pill(d, cx, y + h + 48 + (1 - ac) * 8, pt["caption"], 25, TEXT,
                 bg=(22, 26, 34, 235), outline=(*GOLD, 150), pad_x=26, pad_y=10,
                 alpha=ac)
        stamp(base, lay, go)


def visual_compare(base, cfg, pt, t, dur, go):
    a = ease_out(clamp((t - 0.30) / 0.55))
    if a <= 0:
        return
    bw, bh, gap = 410, 296, 30
    total = bw * 2 + gap
    x0 = RIGHT_CX - total // 2
    y = 420
    labels = ("改版前", "改版后")
    for i, key in enumerate(("before", "after")):
        im, (w, h) = load_fit(pt[key], bw, bh, radius=16,
                              gain=0.66 if i == 0 else 1.0)
        xx = x0 + i * (bw + gap) + (bw - w) // 2
        yy = y + (1 - a) * 20 + (bh - h) // 2
        if i == 1:
            g = glow_img(900, 620, GOLD)
            stamp_img(base, g, RIGHT_CX - 450, 250, 0.10 * a * go)
        put_shadow(base, xx, yy, w, h, radius=16, blur=24, alpha=150, dy=14)
        stamp_img(base, im, xx, yy, a * go)
        lay, d = new_layer()
        d.rounded_rectangle((xx, yy, xx + w - 1, yy + h - 1), radius=16,
                            outline=A(GOLD if i == 1 else (70, 80, 96), a, 200 if i == 1 else 180),
                            width=3 if i == 1 else 2)
        T(d, (xx + w / 2.0, y - 44), labels[i], 30,
          GOLD_HI if i == 1 else MUTE, anchor="mm", track=4, alpha=a)
        stamp(base, lay, go)
    lay, d = new_layer()
    T(d, (RIGHT_CX, y + bh + 86), pt.get("foot", "主菜单 · 标题柔光 · 入口卡细节"),
      26, SUB, anchor="mm", alpha=ease_out(clamp((t - 0.95) / 0.45)))
    stamp(base, lay, go)


def visual_progress(base, cfg, pt, t, dur, go):
    cx = RIGHT_CX
    w, h = 800, 340
    x = cx - w // 2
    yy = 340
    lay, d = new_layer()
    a = ease_out(clamp((t - 0.28) / 0.45))
    if a > 0:
        d.rounded_rectangle((x, yy, x + w, yy + h), radius=22, fill=A(PANEL_HI, a, 245),
                            outline=A(ROW_LINE, a, 255), width=2)
        T(d, (x + 40, yy + 52), "KARDS 简化版  v" + cfg["ver"], 30, TEXT, anchor="lm", alpha=a)
        pill(d, x + w - 96, yy + 50, "下载中", 23, GOLD_HI, bg=(224, 180, 92, 30),
             outline=(224, 180, 92, 190), pad_x=22, pad_y=8, alpha=a)
        # 进度条
        bx0, bx1 = x + 40, x + w - 40
        by = yy + 132
        prog = ease_io(clamp((t - 0.75) / 2.15))
        d.rounded_rectangle((bx0, by, bx1, by + 18), radius=9, fill=A(ROW, a, 235),
                            outline=A(ROW_LINE, a, 255), width=1)
        fw = max(18.0, (bx1 - bx0) * prog)
        d.rounded_rectangle((bx0, by, bx0 + fw, by + 18), radius=9, fill=A(GOLD, a, 245))
        T(d, (bx1, by + 62), "{}%".format(int(round(prog * 100))), 40, GOLD_HI,
          anchor="rm", alpha=a)
        T(d, (bx0, by + 62), "后台下载中 · 可继续游戏", 27, TEXT, anchor="lm", alpha=a)
        T(d, (bx0, by + 112), "关闭更新窗口也会继续下载", 24, MUTE, anchor="lm", alpha=a)
    stamp(base, lay, go)


def visual_duel(base, cfg, pt, t, dur, go):
    lay, d = new_layer()
    cx = RIGHT_CX
    a0 = ease_out(clamp((t - 0.26) / 0.45))
    T(d, (cx, 262), pt.get("note", ""), 29, SUB, anchor="mm", track=3, alpha=a0)
    if pt["variant"] == "intercept":
        # A: 轰炸机
        a1 = ease_out(clamp((t - 0.36) / 0.45))
        ax, ay, aw, ah = 996, 430, 214, 170
        _unit_box(d, ax, ay, aw, ah, "轰炸机", "攻击方", GOLD_HI, GOLD, a1)
        # B: 战斗机（可攻击）
        a2 = ease_out(clamp((t - 0.56) / 0.45))
        bx, by, bw, bh = 1410, 300, 356, 144
        _unit_box(d, bx, by, bw, bh, "战斗机", "必须优先攻击", GOLD_HI, GOLD, a2)
        # C: 其它目标（不可选）
        a3 = ease_out(clamp((t - 0.74) / 0.45))
        qx, qy, qw, qh = 1410, 612, 356, 144
        _unit_box(d, qx, qy, qw, qh, "总部 / 其它单位", "不可选择", MUTE, (72, 82, 98), a3)
        # 箭头 A→B（金色）
        grow = ease_out(clamp((t - 0.78) / 0.5))
        if grow > 0:
            x1, y1 = ax + aw + 8, ay + ah * 0.34
            x2, y2 = bx - 16, by + bh * 0.50
            draw_arrow(d, x1, y1, lerp(x1, x2, grow), lerp(y1, y2, grow), GOLD_HI, 6, 22)
            icon_check(d, bx + bw - 30, by + 28, 16, GREEN, 4, alpha=a2)
        # 箭头 A→C（灰色虚线 + 红叉）
        ag = ease_out(clamp((t - 0.98) / 0.5))
        if ag > 0:
            x1, y1 = ax + aw + 8, ay + ah * 0.68
            x2, y2 = qx - 16, qy + qh * 0.50
            ex, ey = lerp(x1, x2, ag), lerp(y1, y2, ag)
            draw_arrow(d, x1, y1, ex, ey, (112, 122, 138), 4, 18, dashed=True)
            if ag > 0.9:
                icon_cross(d, (x1 + x2) / 2 + 4, (y1 + y2) / 2, 26, RED, 5, alpha=1.0)
        af = ease_out(clamp((t - 1.32) / 0.45))
        T(d, (cx, 856), "轰炸机只能选择战斗机作为目标", 30, GOLD_HI, anchor="mm", alpha=af)
    else:
        # A: 轰炸机 / 炮兵
        a1 = ease_out(clamp((t - 0.36) / 0.45))
        ax, ay, aw, ah = 986, 420, 246, 174
        _unit_box(d, ax, ay, aw, ah, "轰炸机 / 炮兵", "攻击方", GOLD_HI, GOLD, a1, name_size=32)
        # B: 目标
        a2 = ease_out(clamp((t - 0.54) / 0.45))
        bx, by, bw, bh = 1528, 420, 268, 174
        _unit_box(d, bx, by, bw, bh, "目标单位", "防御方", TEXT, (110, 120, 136), a2)
        # 正向箭头（金色）
        grow = ease_out(clamp((t - 0.72) / 0.5))
        if grow > 0:
            x1, y1 = ax + aw + 10, ay + ah * 0.34
            x2, y2 = bx - 16, ay + ah * 0.34
            draw_arrow(d, x1, y1, lerp(x1, x2, grow), y1, GOLD_HI, 6, 22)
            if grow > 0.7:
                T(d, ((x1 + x2) / 2, y1 - 34), "攻击", 26, GOLD_HI, anchor="mm", alpha=grow)
        # 反向箭头（红色虚线 + 红叉 + 不反击）
        ag = ease_out(clamp((t - 0.96) / 0.5))
        if ag > 0:
            x1, y1 = bx - 16, ay + ah * 0.70
            x2, y2 = ax + aw + 10, ay + ah * 0.70
            ex = lerp(x1, x2, ag)
            draw_arrow(d, x1, y1, ex, y2, RED, 4, 18, dashed=True)
            if ag > 0.9:
                icon_cross(d, (x1 + x2) / 2, y1 + 2, 27, RED, 5, alpha=1.0)
                T(d, ((x1 + x2) / 2, y1 + 58), "不反击", 28, RED, anchor="mm", alpha=1.0)
        af = ease_out(clamp((t - 1.30) / 0.45))
        T(d, (cx, 856), "远程攻击方免疫目标的反击伤害", 30, GOLD_HI, anchor="mm", alpha=af)
    stamp(base, lay, go)


VISUALS = {"week": visual_week, "list": visual_list, "chips": visual_chips,
           "bars": visual_bars, "cards": visual_cards, "shot": visual_shot,
           "compare": visual_compare, "progress": visual_progress, "duel": visual_duel}


# ====================================================================== 场景渲染
def render_title(cfg, t, dur):
    base = BG_RGBA.copy()
    go = clamp((dur - 0.42 - t) / 0.34)
    ga = clamp(t / 0.45)

    g = glow_img(1250, 860, GOLD)
    stamp_img(base, g, W // 2 - 625, 60, 0.26 * ease_out(clamp(t / 0.9)) * go)

    # 幽灵大数字（背景装饰，极淡）
    lay, d = new_layer()
    T(d, (W // 2, 760), cfg["ver"], 330, (255, 255, 255), anchor="mm", track=10, sw=2)
    r, gg, b, a = lay.split()
    a = a.point(lambda v: int(v * 0.030))
    base.alpha_composite(Image.merge("RGBA", (r, gg, b, a)))

    # 顶部小标签
    lay, d = new_layer()
    a0 = ease_out(clamp((t - 0.22) / 0.45))
    pill(d, W // 2, 268 - (1 - a0) * 14, "KARDS 简化版 · 版本更新", 27, GOLD,
         bg=(224, 180, 92, 24), outline=(224, 180, 92, 150), pad_x=30, pad_y=12,
         track=4, alpha=a0)
    stamp(base, lay, ga * go)

    # 主标题 v1.x.x.x
    lay, d = new_layer()
    a1 = ease_out(clamp((t - 0.32) / 0.55))
    y1 = 432 + (1 - a1) * 26
    T(d, (W // 2, y1 + 4), "v" + cfg["ver"], 172, (0, 0, 0), anchor="mm", track=4, sw=2,
      alpha=0.45 * a1)
    T(d, (W // 2, y1), "v" + cfg["ver"], 172, GOLD_HI, anchor="mm", track=4, sw=2, alpha=a1)
    stamp(base, lay, ga * go)

    # 版本主题
    lay, d = new_layer()
    a2 = ease_out(clamp((t - 0.56) / 0.5))
    T(d, (W // 2, 600 + (1 - a2) * 18), cfg["title"], 68, TEXT, anchor="mm", track=10,
      sw=1, alpha=a2)
    stamp(base, lay, ga * go)

    # 金线
    lay, d = new_layer()
    lw = 460 * ease_out(clamp((t - 0.62) / 0.65))
    if lw > 2:
        d.rounded_rectangle((W // 2 - lw / 2, 676, W // 2 + lw / 2, 681), radius=2,
                            fill=(*GOLD, 235))
    stamp(base, lay, ga * go)

    # 副标题
    lay, d = new_layer()
    a3 = ease_out(clamp((t - 0.78) / 0.5))
    T(d, (W // 2, 722 + (1 - a3) * 12), cfg["sub"], 31, SUB, anchor="mm", track=2, alpha=a3)
    stamp(base, lay, ga * go)

    # 版本过渡
    lay, d = new_layer()
    a4 = ease_out(clamp((t - 1.05) / 0.5))
    y = 828 + (1 - a4) * 10
    w1 = text_w(cfg["prev"], 27)
    T(d, (W // 2 - 70 - w1 / 2, y), "v" + cfg["prev"], 27, MUTE, anchor="mm", alpha=a4)
    T(d, (W // 2, y - 1), "→", 30, GOLD, anchor="mm", alpha=a4)
    T(d, (W // 2 + 70 + w1 / 2, y), "v" + cfg["ver"], 27, GOLD_HI, anchor="mm", alpha=a4)
    stamp(base, lay, ga * go)
    return base.convert("RGB")


def render_point(cfg, i, pt, t, dur):
    base = BG_RGBA.copy()
    go = clamp((dur - 0.42 - t) / 0.34)
    n = len(cfg["points"])

    # 左栏：更新编号 + 标签
    lay, d = new_layer()
    a0 = ease_out(clamp((t - 0.10) / 0.40))
    yy = 252 + (1 - a0) * 12
    d.rounded_rectangle((110, yy + 2, 116, yy + 34), radius=3, fill=(*GOLD, 255))
    T(d, (130, yy), "更新 {:02d} / {:02d} · {}".format(i + 1, n, pt["tag"]), 28, GOLD,
      anchor="la", track=4)
    stamp(base, lay, a0 * go)

    # 左栏：大标题
    head_lines = pt["head"].split("\n")
    lay, d = new_layer()
    a1 = ease_out(clamp((t - 0.20) / 0.45))
    y = 312 + (1 - a1) * 14
    for ln in head_lines:
        T(d, (110, y), ln, 60, TEXT, anchor="la", sw=1)
        y += 76
    stamp(base, lay, a1 * go)

    # 金线
    y_line = 312 + 76 * len(head_lines) + 14
    lay, d = new_layer()
    lw = 120 * ease_out(clamp((t - 0.34) / 0.5))
    if lw > 2:
        d.rounded_rectangle((110, y_line, 110 + lw, y_line + 5), radius=2, fill=(*GOLD, 235))
    stamp(base, lay, ease_out(clamp((t - 0.34) / 0.5)) * go)

    # 左栏：说明
    lay, d = new_layer()
    a2 = ease_out(clamp((t - 0.44) / 0.45))
    y = y_line + 36 + (1 - a2) * 10
    for ln in pt["desc"].split("\n"):
        T(d, (110, y), ln, 30, SUB, anchor="la")
        y += 44
    stamp(base, lay, a2 * go)

    # 页脚
    lay, d = new_layer()
    T(d, (110, 992), "v{} · {}".format(cfg["ver"], cfg["title"]), 24, MUTE,
      anchor="la", track=2)
    stamp(base, lay, go)

    # 右侧图形
    fn = VISUALS.get(pt["kind"])
    if fn:
        fn(base, cfg, pt, t, dur, go)
    return base.convert("RGB")


def render_how(cfg, t, dur):
    base = BG_RGBA.copy()
    go = clamp((dur - 0.42 - t) / 0.34)
    ver = cfg["ver"]

    lay, d = new_layer()
    a0 = ease_out(clamp((t - 0.12) / 0.42))
    yy = 168 + (1 - a0) * 12
    d.rounded_rectangle((110, yy + 2, 116, yy + 34), radius=3, fill=(*GOLD, 255))
    T(d, (130, yy), "升级方式", 28, GOLD, anchor="la", track=5)
    T(d, (110, yy + 52), "如何更新到 v" + ver, 58, TEXT, anchor="la", sw=1, alpha=a0)
    stamp(base, lay, a0 * go)

    if cfg.get("how") == "background":
        steps = [
            ("启动即自动检查并下载", "后台静默进行，不打断游戏"),
            ("关闭窗口也会继续", "进度条常驻主菜单右上角"),
            ("退出时自动安装", "下次启动已是新版本 · 不自动重启"),
        ]
    else:
        steps = [
            ("主菜单点击「检查更新」", "旧版本也会收到更新提示"),
            ("自动下载新版 · 约 45 MB", "优先走加速镜像，几秒完成"),
            ("重启游戏即生效", "版本显示 v{} · 账号与进度保留".format(ver)),
        ]
    for i, (title, sub) in enumerate(steps):
        lay, d = new_layer()
        a = ease_out(clamp((t - 0.42 - i * 0.38) / 0.45))
        if a > 0:
            cy = 330 + i * 150 + (1 - a) * 12
            x = 140 - (1 - a) * 16
            if i < len(steps) - 1:
                d.line((x, cy + 30, x, cy + 150 - 30), fill=(78, 88, 104, 180), width=3)
            d.ellipse((x - 27, cy - 27, x + 27, cy + 27), fill=(224, 180, 92, 30),
                      outline=(*GOLD, 255), width=3)
            T(d, (x, cy - 1), str(i + 1), 27, GOLD_HI, anchor="mm", sw=1)
            T(d, (x + 54, cy - 24), title, 34, TEXT, anchor="la", alpha=a)
            T(d, (x + 54, cy + 22), sub, 24, SUB, anchor="la", alpha=a)
        stamp(base, lay, a * go)

    # 版本过渡 chip
    lay, d = new_layer()
    av = ease_out(clamp((t - 1.62) / 0.5))
    if av > 0:
        y = 892 + (1 - av) * 10
        d.rounded_rectangle((110, y - 32, 302, y + 32), radius=32, fill=(30, 34, 44, 230),
                            outline=(70, 80, 96, 255), width=2)
        T(d, (206, y - 1), "v" + cfg["prev"], 28, MUTE, anchor="mm")
        T(d, (346, y - 2), "→", 34, GOLD, anchor="mm", alpha=av)
        d.rounded_rectangle((390, y - 32, 582, y + 32), radius=32, fill=(224, 180, 92, 26),
                            outline=(*GOLD, 255), width=3)
        T(d, (486, y - 1), "v" + ver, 28, GOLD_HI, anchor="mm")
    stamp(base, lay, av * go)

    lay, d = new_layer()
    ar = ease_out(clamp((t - 2.05) / 0.5))
    if ar > 0:
        T(d, (110, 966), "也可到 GitHub Release 手动下载：github.com/hello1-UI/Kards-simple-version",
          22, MUTE, anchor="la", alpha=ar)
    stamp(base, lay, ar * go)

    # 右栏：主菜单截图卡片
    aS = ease_out(clamp((t - 0.55) / 0.6))
    if aS > 0:
        cw, ch = 760, 428
        cx = 1036
        cy = 250 + (1 - aS) * 26 + math.sin(t * 1.3) * 4
        g = glow_img(1100, 760, GOLD)
        stamp_img(base, g, cx + cw // 2 - 550, cy + ch // 2 - 380, 0.14 * aS * go)
        put_shadow(base, cx, cy, cw, ch, radius=20, blur=32, alpha=185, dy=20)
        im, (w, h) = load_fit("debug/shots/ui_v1820/01_menu.png", cw, ch, radius=20)
        stamp_img(base, im, cx + (cw - w) // 2, cy + (ch - h) // 2, aS * go)
        lay, d = new_layer()
        d.rounded_rectangle((cx, cy, cx + cw - 1, cy + ch - 1), radius=20,
                            outline=A(GOLD, 1.0, 140), width=2)
        ac = ease_out(clamp((t - 1.0) / 0.5))
        if ac > 0:
            pill(d, cx + cw // 2, cy + ch + 58 + (1 - ac) * 8,
                 "v{} · {}".format(ver, cfg["title"]), 26, TEXT,
                 bg=(22, 26, 34, 235), outline=(*GOLD, 160), pad_x=30, pad_y=12, alpha=ac)
        stamp(base, lay, go)
    return base.convert("RGB")


def render_outro(cfg, t, dur):
    base = BG_RGBA.copy()
    go = clamp((dur - 0.78 - t) / 0.5)
    ga = clamp(t / 0.35)

    g = glow_img(1300, 900, GOLD)
    stamp_img(base, g, W // 2 - 650, 40, 0.22 * ease_out(clamp(t / 0.8)) * go)

    lay, d = new_layer()
    a0 = ease_out(clamp((t - 0.10) / 0.45))
    T(d, (W // 2, 380 + (1 - a0) * 16), "KARDS 简化版", 88, TEXT, anchor="mm", track=8,
      sw=1, alpha=a0)
    stamp(base, lay, ga * go)

    lay, d = new_layer()
    lw = 380 * ease_out(clamp((t - 0.28) / 0.6))
    if lw > 2:
        d.rounded_rectangle((W // 2 - lw / 2, 458, W // 2 + lw / 2, 463), radius=2,
                            fill=(*GOLD, 235))
    stamp(base, lay, ga * go)

    lay, d = new_layer()
    a1 = ease_out(clamp((t - 0.42) / 0.45))
    T(d, (W // 2, 520 + (1 - a1) * 12), "v{} · {}".format(cfg["ver"], cfg["title"]),
      36, GOLD_HI, anchor="mm", track=3, alpha=a1)
    stamp(base, lay, ga * go)

    lay, d = new_layer()
    a2 = ease_out(clamp((t - 0.60) / 0.45))
    if a2 > 0:
        pill(d, W // 2, 646 + (1 - a2) * 10, "github.com/hello1-UI/Kards-simple-version",
             28, TEXT, bg=(26, 31, 40, 240), outline=(92, 104, 122, 255),
             pad_x=34, pad_y=13, alpha=a2)
        T(d, (W // 2, 730 + (1 - a2) * 10), "游戏内「检查更新」即可升级", 27, SUB,
          anchor="mm", alpha=a2)
    stamp(base, lay, ga * go)

    lay, d = new_layer()
    a3 = ease_out(clamp((t - 0.84) / 0.45))
    if a3 > 0:
        T(d, (W // 2, 796 + (1 - a3) * 8), "正常情况下只在周六 / 周日更新（北京时间）", 27,
          GOLD_HI, anchor="mm", track=2, alpha=a3)
    stamp(base, lay, ga * go)
    return base.convert("RGB")


# ====================================================================== 时间轴 & 合成
def short_ver(ver):
    return ver.replace(".", "")


def build_timeline(cfg):
    """场景表：title / point×N / how / outro，相邻重叠 OVERLAP 秒。"""
    scenes = [{"kind": "title", "dur": 3.4},
              *[{"kind": "point", "dur": 4.5, "pt": pt, "idx": i}
                for i, pt in enumerate(cfg["points"])],
              {"kind": "how", "dur": 4.2},
              {"kind": "outro", "dur": 3.4}]
    t_start, cur = [], 0.0
    for i, sc in enumerate(scenes):
        if i == 0:
            t_start.append(0.0)
            cur = sc["dur"]
        else:
            t_start.append(cur - OVERLAP)
            cur = t_start[-1] + sc["dur"]
        sc["start"] = t_start[-1]
    return scenes, round(cur, 3)


def render_scene(cfg, sc, t):
    k = sc["kind"]
    if k == "title":
        return render_title(cfg, t, sc["dur"])
    if k == "point":
        return render_point(cfg, sc["idx"], sc["pt"], t, sc["dur"])
    if k == "how":
        return render_how(cfg, t, sc["dur"])
    return render_outro(cfg, t, sc["dur"])


def frame_at(cfg, scenes, total, t):
    active = [sc for sc in scenes if sc["start"] - 1e-6 <= t < sc["start"] + sc["dur"] - 1e-6]
    if not active:
        active = [scenes[-1]]
    if len(active) == 1:
        sc = active[0]
        img = render_scene(cfg, sc, t - sc["start"])
    else:
        sc1, sc2 = active[0], active[1]
        w = ease_io((t - sc2["start"]) / OVERLAP)
        a = render_scene(cfg, sc1, t - sc1["start"])
        b = render_scene(cfg, sc2, t - sc2["start"])
        img = Image.blend(a, b, w)
    if t < 0.5:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, ease_io(t / 0.5))
    if t > total - 0.8:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img,
                          ease_io((total - t) / 0.8))
    return img


def build_audio(cfg, scenes, total, wav_path):
    cues = {
        "booms": [0.25] + [sc["start"] + 0.05 for sc in scenes[1:]],
        "braams": [0.15, scenes[-1]["start"] - 0.05],
        "whooshes": [max(0.0, sc["start"] - 0.05) for sc in scenes[1:]],
        "risers": [(max(0.0, sc["start"] - 1.4), 1.4) for sc in scenes[1:]],
    }
    buf = PA.build_score(total, scenes[1]["start"] + 0.1,
                         scenes[-1]["start"] - 0.15, cues)
    os.makedirs(os.path.dirname(wav_path), exist_ok=True)
    PA.write_wav(buf, wav_path)


def render_one(cfg, fast=False, stills=False, video=True):
    vs = short_ver(cfg["ver"])
    scenes, total = build_timeline(cfg)
    print("\n========== v{} · {}  ({} 场景, {:.2f}s) ==========".format(
        cfg["ver"], cfg["title"], len(scenes), total))
    for sc in scenes:
        label = sc["kind"] + (" · " + sc["pt"]["tag"] if sc["kind"] == "point" else "")
        print("  {:6.2f} - {:6.2f}  {}".format(sc["start"], sc["start"] + sc["dur"], label))

    wav = os.path.join(BUILD, "release_audio_{}.wav".format(vs))
    t0 = time.time()
    build_audio(cfg, scenes, total, wav)
    print("[audio] {:.2f}s 配乐合成完成（{:.1f}s）".format(total, time.time() - t0))

    qa_dir = os.path.join(QA_ROOT, vs)
    cover_path = os.path.join(ROOT, "promo", "KARDS_update_{}_cover.png".format(vs))
    if stills:
        os.makedirs(qa_dir, exist_ok=True)
        for sc in scenes:
            if sc["kind"] == "title":
                tt, nm = sc["start"] + 2.3, "title"
            elif sc["kind"] == "point":
                tt = sc["start"] + 3.3
                nm = "point{}".format(sc["idx"] + 1)
            elif sc["kind"] == "how":
                tt, nm = sc["start"] + 3.0, "how"
            else:
                tt, nm = sc["start"] + 2.1, "outro"
            img = frame_at(cfg, scenes, total, tt)
            img.save(os.path.join(qa_dir, nm + ".png"))
            if sc["kind"] == "title" and not fast:
                img.save(cover_path)
        print("[stills] 验收帧 ->", qa_dir)

    if not video:
        return

    if fast:
        os.makedirs(PREVIEW_DIR, exist_ok=True)
        out_mp4 = os.path.join(PREVIEW_DIR, "KARDS_update_{}_fast.mp4".format(vs))
        preset, crf = "veryfast", "22"
    else:
        out_mp4 = os.path.join(ROOT, "promo", "KARDS_update_{}.mp4".format(vs))
        preset, crf = "slow", "17"

    n_frames = int(round(total * FPS))
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "{}x{}".format(W, H), "-r", str(FPS), "-i", "-", "-i", wav,
           "-c:v", "libx264", "-preset", preset, "-crf", crf,
           "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "192k", "-shortest", out_mp4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    for i in range(n_frames):
        img = frame_at(cfg, scenes, total, i / FPS)
        proc.stdin.write(img.tobytes())
        if i % 120 == 0 or i == n_frames - 1:
            el = time.time() - t0
            print("  帧 {}/{}  ({:.0f}s, {:.0f}ms/帧)".format(
                i + 1, n_frames, el, 1000 * el / max(1, i + 1)), flush=True)
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise SystemExit("ffmpeg 失败 rc={}".format(rc))
    print("[done] {}  {:.1f} MB  用时 {:.0f}s".format(
        out_mp4, os.path.getsize(out_mp4) / 1e6, time.time() - t0))


def main():
    todo = [c for c in RELEASES
            if ONLY is None or short_ver(c["ver"]) in ONLY or c["ver"] in ONLY]
    if not todo:
        raise SystemExit("没有匹配的版本：{}".format(ONLY))
    print("本次渲染 {} 支：{}".format(len(todo), ", ".join("v" + c["ver"] for c in todo)))
    t0 = time.time()
    for cfg in todo:
        # 只出验收帧时不编码视频
        render_one(cfg, fast=FAST, stills=STILLS, video=not (STILLS and not FAST))
    print("\n[ALL DONE] {} 支，总用时 {:.0f}s".format(len(todo), time.time() - t0))


if __name__ == "__main__":
    main()
