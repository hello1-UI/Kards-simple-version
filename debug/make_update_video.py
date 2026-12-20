# -*- coding: utf-8 -*-
"""make_update_video —— v1.7.1.3 更新说明短片（纯本地渲染，不消耗 AI 额度）。

内容（约 24s，1920x1080@30fps）：
    title  片头：v1.7.1.3 更新说明 · 战役模式修复
    bug1   修复 01：每局重新洗牌（列表洗牌动效，两局顺序对比）
    bug2   修复 02：AI 也用己方固定卡组（以前随机组牌 → 现在固定卡组）
    how    如何更新：检查更新 → 自动下载 45MB → 重启生效
    outro  片尾：KARDS 简化版 · GitHub 链接

流程
    debug/promo_audio.py 合成原创配乐 → 逐帧 PIL 渲染 → 管道喂 ffmpeg
    → promo/KARDS_update_1713.mp4 + promo/KARDS_update_1713_cover.png

用法
    python debug/make_update_video.py                  # 完整渲染（较慢）
    python debug/make_update_video.py --fast --stills  # 快速预览 + 导出验收帧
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
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import promo_audio as PA

FAST = "--fast" in sys.argv
STILLS = "--stills" in sys.argv

W, H, FPS = 1920, 1080, 30
FONT_PATH = os.path.join(ROOT, "assets", "fonts", "NotoSansCJKsc-Regular.otf")
BUILD = os.path.join(ROOT, "promo", "build")
QA_DIR = os.path.join(BUILD, "update_qa")
WAV = os.path.join(BUILD, "update_soundtrack.wav")
OUT_MP4 = os.path.join(ROOT, "promo",
                       "KARDS_update_1713.mp4" if not FAST
                       else os.path.join("build", "update_preview.mp4"))
COVER = os.path.join(ROOT, "promo", "KARDS_update_1713_cover.png")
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
NATION_COL = {"德国": (104, 128, 158), "苏联": (190, 78, 70),
              "英国": (92, 134, 112), "美国": (96, 122, 168),
              "日本": (178, 96, 96)}

# 场景时间轴（相邻场景 0.5s 交叉淡化）
SCENES = [("title", 3.7), ("bug1", 6.8), ("bug2", 6.4),
          ("how", 5.2), ("outro", 3.9)]
OVERLAP = 0.5
T_START = {}
_cur = 0.0
for _k, _d in SCENES:
    T_START[_k] = _cur
    _cur += _d - OVERLAP
TOTAL = _cur + OVERLAP


# ------------------------------------------------------------------ 基础工具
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


def pill(d, cx, cy, text, size, fg, bg=None, outline=None, pad_x=24, pad_y=11,
         track=0.0, sw=0, alpha=1.0, radius=None):
    tw = text_w(text, size, track)
    w = int(round(tw + pad_x * 2))
    h = size + pad_y * 2
    x0, y0, x1, y1 = cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2
    if bg is not None:
        fill = (bg[0], bg[1], bg[2], int((bg[3] if len(bg) > 3 else 255) * alpha))
    else:
        fill = None
    if outline is not None:
        ol = (outline[0], outline[1], outline[2],
              int((outline[3] if len(outline) > 3 else 255) * alpha))
        ow = 2
    else:
        ol, ow = None, 0
    d.rounded_rectangle((x0, y0, x1, y1), radius=h // 2 if radius is None else radius,
                        fill=fill, outline=ol, width=ow)
    T(d, (cx, cy), text, size, fg, anchor="mm", track=track, sw=sw, alpha=alpha)
    return w, h


def icon_cross(d, cx, cy, r, color, width=5):
    c = (color[0], color[1], color[2], 255)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(color[0], color[1], color[2], 34),
              outline=c, width=width)
    k = r * 0.36
    d.line((cx - k, cy - k, cx + k, cy + k), fill=c, width=width)
    d.line((cx - k, cy + k, cx + k, cy - k), fill=c, width=width)


def icon_check(d, cx, cy, r, color, width=5):
    c = (color[0], color[1], color[2], 255)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(color[0], color[1], color[2], 34),
              outline=c, width=width)
    pts = [(cx - r * 0.44, cy + r * 0.02), (cx - r * 0.10, cy + r * 0.36),
           (cx + r * 0.48, cy - r * 0.32)]
    d.line(pts, fill=c, width=width, joint="curve")


def new_layer():
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return lay, ImageDraw.Draw(lay)


def stamp(base, lay, alpha=1.0, box=None):
    """把全尺寸透明图层按 alpha 叠到 base（RGBA）上。"""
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
    # 极淡的网格线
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


def rounded_image(path, w, h, radius=18, gain=1.0, lift=0.0):
    im = Image.open(path).convert("RGB")
    s = max(w / im.width, h / im.height)
    im = im.resize((int(math.ceil(im.width * s)), int(math.ceil(im.height * s))),
                   Image.LANCZOS)
    x0 = (im.width - w) // 2
    y0 = (im.height - h) // 2
    im = im.crop((x0, y0, x0 + w, y0 + h))
    if gain != 1.0 or lift != 0.0:
        arr = np.asarray(im).astype(np.float32) * gain + lift
        im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    im = im.convert("RGBA")
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    im.putalpha(mask)
    return im


# ------------------------------------------------------------------ 真实数据
def load_deck_preview():
    """敦刻尔克战役进攻方（德国）固定卡组：取前 8 个不同卡名 + 费用。"""
    import kards_campaign as C
    import kards_engine as core
    db = core.card_database()
    deck = C.build_campaign_deck("dunkirk", "attacker", db)
    seen, items = set(), []
    for c in deck:
        if c.name in seen:
            continue
        seen.add(c.name)
        items.append((c.name, int(getattr(c, "cost", 0))))
        if len(items) >= 8:
            break
    while len(items) < 8:              # 兜底（正常不会触发）
        items.append(("·", 0))
    return items, len(deck)


DECK_ITEMS, DECK_LEN = load_deck_preview()
# 洗牌后的顺序（固定置换，演示用）：与第 1 局明显不同
PERM = [5, 2, 7, 0, 4, 1, 6, 3]


# ------------------------------------------------------------------ 场景 1：片头
def render_title(t, dur):
    base = BG_RGBA.copy()
    go = clamp((dur - 0.42 - t) / 0.34)
    ga = clamp(t / 0.45)

    # 中心暖金光晕
    g = glow_img(1250, 860, GOLD)
    stamp_img(base, g, W // 2 - 625, 60, 0.26 * ease_out(clamp(t / 0.9)) * go)

    # 幽灵大数字（背景装饰，极淡）
    lay, d = new_layer()
    T(d, (W // 2, 760), "1.7.1.3", 330, (255, 255, 255), anchor="mm", track=10, sw=2)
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

    # 主标题 v1.7.1.3
    lay, d = new_layer()
    a1 = ease_out(clamp((t - 0.32) / 0.55))
    y1 = 432 + (1 - a1) * 26
    T(d, (W // 2, y1 + 4), "v1.7.1.3", 172, (0, 0, 0), anchor="mm", track=4, sw=2, alpha=0.45 * a1)
    T(d, (W // 2, y1), "v1.7.1.3", 172, GOLD_HI, anchor="mm",
      track=4, sw=2, alpha=a1)
    stamp(base, lay, ga * go)

    # 标题：战役模式修复
    lay, d = new_layer()
    a2 = ease_out(clamp((t - 0.56) / 0.5))
    T(d, (W // 2, 600 + (1 - a2) * 18), "战役模式修复", 68, TEXT, anchor="mm", track=10,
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
    T(d, (W // 2, 722 + (1 - a3) * 12), "固定卡组构成 · 每局重新洗牌 · AI 同规则",
      31, SUB, anchor="mm", track=2, alpha=a3)
    stamp(base, lay, ga * go)

    # 版本过渡
    lay, d = new_layer()
    a4 = ease_out(clamp((t - 1.05) / 0.5))
    y = 828 + (1 - a4) * 10
    w1 = text_w("v1.7.1.2", 27)
    T(d, (W // 2 - 70 - w1 / 2, y), "v1.7.1.2", 27, MUTE, anchor="mm", alpha=a4)
    T(d, (W // 2, y - 1), "→", 30, GOLD, anchor="mm", alpha=a4)
    T(d, (W // 2 + 70 + w1 / 2, y), "v1.7.1.3", 27, GOLD_HI, anchor="mm", alpha=a4)
    stamp(base, lay, ga * go)
    return base.convert("RGB")


# ------------------------------------------------------------------ 场景 2：修复 01 洗牌
def _deck_row(d, x, y, w, h, idx, name, cost, hi=0.0, dim=1.0):
    """单张卡组行。hi: 0..1 金色高亮；dim: 0..1 亮度。"""
    bg = (int(lerp(ROW[0], 48, hi * 0.5)), int(lerp(ROW[1], 52, hi * 0.5)),
          int(lerp(ROW[2], 64, hi * 0.5)), 255)
    line = (int(lerp(ROW_LINE[0], GOLD[0], hi)), int(lerp(ROW_LINE[1], GOLD[1], hi)),
            int(lerp(ROW_LINE[2], GOLD[2], hi)), 255)
    x, y = int(round(x)), int(round(y))
    d.rounded_rectangle((x, y, x + w, y + h), radius=12, fill=bg, outline=line, width=2)
    # 序号徽章
    d.rounded_rectangle((x + 14, y + (h - 32) // 2, x + 58, y + (h - 32) // 2 + 32),
                        radius=8, fill=(224, 180, 92, 32), outline=(224, 180, 92, 120),
                        width=1)
    T(d, (x + 36, y + h // 2), "{:02d}".format(idx), 20, GOLD, anchor="mm")
    # 卡名
    nc = tuple(int(lerp(255, c, 1.0)) for c in TEXT)
    T(d, (x + 76, y + h // 2 - 1), name, 27, nc, anchor="lm", alpha=dim)
    # 费用圆
    cx, cy = x + w - 44, y + h // 2
    d.ellipse((cx - 19, cy - 19, cx + 19, cy + 19), fill=(224, 180, 92, 235))
    T(d, (cx, cy - 1), str(cost), 23, (26, 20, 10), anchor="mm", sw=1)


def render_bug1(t, dur):
    base = BG_RGBA.copy()
    go = clamp((dur - 0.42 - t) / 0.34)

    # ---------------- 左栏信息
    lay, d = new_layer()
    a0 = ease_out(clamp((t - 0.12) / 0.42))
    yy = 178 + (1 - a0) * 12
    d.rounded_rectangle((110, yy + 2, 116, yy + 34), radius=3, fill=(*GOLD, 255))
    T(d, (130, yy), "修复 01", 28, GOLD, anchor="la", track=5)
    T(d, (110, yy + 54), "每局重新洗牌", 78, TEXT, anchor="la", sw=1, alpha=a0)
    stamp(base, lay, a0 * go)

    # 对比行 A（以前）
    lay, d = new_layer()
    aA = ease_out(clamp((t - 0.45) / 0.45))
    yA = 420 + (1 - aA) * 14
    d.rounded_rectangle((100, yA, 812, yA + 112), radius=16, fill=(34, 26, 28, 220),
                        outline=(120, 62, 60, 200), width=2)
    d.rounded_rectangle((100, yA + 16, 106, yA + 96), radius=3, fill=(*RED, 255))
    icon_cross(d, 160, yA + 56, 27, RED, 5)
    T(d, (210, yA + 22), "以前：每局顺序一模一样", 35, TEXT, anchor="la")
    T(d, (210, yA + 68), "起手和后续抽牌顺序完全固定", 25, SUB, anchor="la")
    stamp(base, lay, aA * go)

    # 对比行 B（现在）—— 洗牌开始时出现
    lay, d = new_layer()
    aB = ease_out(clamp((t - 2.55) / 0.45))
    if aB > 0:
        yB = 552 + (1 - aB) * 14
        pulse = 0.5 + 0.5 * math.sin((t - 2.6) * 3.2) if t < 4.6 else 0.0
        d.rounded_rectangle((100, yB, 812, yB + 112), radius=16, fill=(24, 36, 30, 230),
                            outline=(int(lerp(84, 150, pulse)), int(lerp(140, 210, pulse)),
                                     int(lerp(90, 150, pulse)), 255), width=2)
        d.rounded_rectangle((100, yB + 16, 106, yB + 96), radius=3, fill=(*GREEN, 255))
        icon_check(d, 160, yB + 56, 27, GREEN, 5)
        T(d, (210, yB + 22), "现在：每局开局重新洗牌", 35, TEXT, anchor="la")
        T(d, (210, yB + 68), "39 张构成不变，顺序把把不同", 25, SUB, anchor="la")
    stamp(base, lay, aB * go)

    # 底部提示
    lay, d = new_layer()
    aC = ease_out(clamp((t - 3.4) / 0.5))
    if aC > 0:
        pill(d, 456, 764 + (1 - aC) * 8, "卡组固定 = 39 张牌的构成固定", 28, GOLD_HI,
             bg=(224, 180, 92, 22), outline=(224, 180, 92, 150), pad_x=28, pad_y=12,
             alpha=aC)
        T(d, (456, 824 + (1 - aC) * 8), "不是出牌顺序固定", 26, SUB, anchor="mm", alpha=aC)
    stamp(base, lay, aC * go)

    # ---------------- 右栏：卡组列表洗牌面板
    PX, PY, PW, PH = 870, 150, 960, 780
    lay, d = new_layer()
    aP = ease_out(clamp((t - 0.22) / 0.5))
    # 面板底
    d.rounded_rectangle((PX, PY + (1 - aP) * 16, PX + PW, PY + PH + (1 - aP) * 16),
                        radius=24, fill=(*PANEL, 245), outline=(62, 72, 88, 255), width=2)
    # 顶部标题
    T(d, (PX + 34, PY + 34), "同一副固定卡组 · 连续两局", 28, SUB, anchor="la")
    # 状态胶囊（第 1 局 / 洗牌中 / 第 2 局）
    if t < 2.62:
        tab, tcol, tbg, tol = "第 1 局", GOLD_HI, (224, 180, 92, 30), (224, 180, 92, 170)
    elif t < 3.86:
        tab, tcol, tbg, tol = "洗牌中…", TEXT, (70, 80, 96, 90), (130, 142, 160, 190)
    else:
        tab, tcol, tbg, tol = "第 2 局", GREEN, (116, 196, 122, 30), (116, 196, 122, 190)
    pill(d, PX + PW - 118, PY + 48, tab, 24, tcol, bg=tbg, outline=tol, pad_x=24, pad_y=9)
    stamp(base, lay, aP * go)

    # 列表行：第 1 局静止 → 依次向右滑出 → 第 2 局从左滑入（裁剪在面板内容区内）
    rows_top = PY + 90
    slot = 78
    rh = 62
    rx, rw = PX + 28, PW - 56
    clip = (PX + 6, PY + 74, PX + PW - 6, PY + PH - 54)

    def row_y(pos):
        return rows_top + pos * slot + (slot - rh) / 2.0

    lay, d = new_layer()
    if t < 3.5:
        # 旧顺序：初始静止，2.62s 起逐张向右滑出
        for k in range(8):
            uk = ease_io(clamp((t - 2.62 - k * 0.035) / 0.42)) if t > 2.62 else 0.0
            if uk >= 1.0:
                continue
            name, cost = DECK_ITEMS[k]
            inx = (1.0 - ease_out(clamp((t - 0.35 - k * 0.045) / 0.4))) * 24.0
            _deck_row(d, rx + uk * 175.0 - inx, row_y(k), rw, rh, k + 1, name, cost,
                      hi=0.55 * uk)
    if t >= 2.98:
        # 新顺序：从左侧逐张滑入到洗牌后的位置
        for k in range(8):
            vk = ease_out(clamp((t - 2.98 - k * 0.03) / 0.5))
            if vk <= 0.0:
                continue
            pos_b = PERM.index(k) if k in PERM else k
            if vk < 1.0:
                hi = 0.45
            elif t < 5.0:
                hi = clamp(1.0 - (t - 3.6) / 1.2) * 0.55
            else:
                hi = 0.0
            name, cost = DECK_ITEMS[k]
            _deck_row(d, rx - (1.0 - vk) * 190.0, row_y(pos_b), rw, rh, k + 1, name,
                      cost, hi=hi)
    stamp(base, lay, aP * go, clip)

    # 面板底部说明
    lay, d = new_layer()
    aN = ease_out(clamp((t - 3.95) / 0.5))
    if aN > 0:
        T(d, (PX + PW // 2, PY + PH - 33), "第 2 局顺序与第 1 局完全不同（示意：敦刻尔克 · 进攻方固定卡组节选）",
          22, MUTE, anchor="mm", alpha=aN)
    stamp(base, lay, aN * go)

    return base.convert("RGB")


# ------------------------------------------------------------------ 场景 3：修复 02 AI 固定卡组
_PANEL_CACHE = {}


def _status_row(d, x, y, w, h, nation, role_label, status, ok, dim=False):
    col = NATION_COL.get(nation, GOLD)
    d.rounded_rectangle((x, y, x + w, y + h), radius=14, fill=(*ROW, 255),
                        outline=(*ROW_LINE, 255), width=2)
    d.rounded_rectangle((x + 12, y + 12, x + 19, y + h - 12), radius=3, fill=(*col, 255))
    T(d, (x + 40, y + h // 2 - 1), role_label, 29, TEXT, anchor="lm")
    # 右侧：状态文字 + 图标
    icx = x + w - 44
    icy = y + h // 2
    tw = text_w(status, 26)
    tx = icx - 38 - tw
    color = GREEN if ok else RED
    T(d, (tx, y + h // 2 - 1), status, 26, TEXT if ok else (230, 170, 166), anchor="lm")
    if ok:
        icon_check(d, icx, icy, 19, color, 4)
    else:
        icon_cross(d, icx, icy, 19, color, 4)


def _make_compare_panel(now):
    w, h = 980, 384
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    border = GOLD if now else (120, 76, 74)
    fill = (24, 28, 37, 248) if now else (21, 23, 29, 240)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=24, fill=fill, outline=(*border, 255),
                        width=3 if now else 2)
    if now:
        # 顶部金线
        d.rounded_rectangle((28, 0, w - 28, 4), radius=2, fill=(*GOLD, 230))
    # 头部
    if now:
        pill(d, 76, 46, "现在", 25, (26, 20, 10), bg=(*GOLD, 255), pad_x=22, pad_y=8)
        T(d, (140, 44), "双方都使用各自的固定卡组", 29, TEXT, anchor="lm")
    else:
        pill(d, 76, 46, "以前", 25, (240, 180, 176), bg=(70, 36, 34, 255),
             outline=(150, 80, 76, 255), pad_x=22, pad_y=8)
        T(d, (140, 44), "AI 随机组牌，和战役设定不符", 29, SUB, anchor="lm")
    # 两行
    _status_row(d, 28, 92, w - 56, 118, "德国", "玩家 · 德国", "固定卡组 · 39 张", True)
    _status_row(d, 28, 228, w - 56, 118, "苏联", "AI · 苏联",
                "随机组牌" if not now else "固定卡组 · 39 张", bool(now))
    return im


def render_bug2(t, dur):
    base = BG_RGBA.copy()
    go = clamp((dur - 0.42 - t) / 0.34)

    # ---------------- 左栏
    lay, d = new_layer()
    a0 = ease_out(clamp((t - 0.12) / 0.42))
    yy = 178 + (1 - a0) * 12
    d.rounded_rectangle((110, yy + 2, 116, yy + 34), radius=3, fill=(*GOLD, 255))
    T(d, (130, yy), "修复 02", 28, GOLD, anchor="la", track=5)
    T(d, (110, yy + 54), "AI 也用固定卡组", 72, TEXT, anchor="la", sw=1, alpha=a0)
    stamp(base, lay, a0 * go)

    lay, d = new_layer()
    aA = ease_out(clamp((t - 0.45) / 0.45))
    yA = 420 + (1 - aA) * 14
    d.rounded_rectangle((100, yA, 800, yA + 112), radius=16, fill=(34, 26, 28, 220),
                        outline=(120, 62, 60, 200), width=2)
    d.rounded_rectangle((100, yA + 16, 106, yA + 96), radius=3, fill=(*RED, 255))
    icon_cross(d, 160, yA + 56, 27, RED, 5)
    T(d, (210, yA + 22), "以前：AI 随机组牌", 35, TEXT, anchor="la")
    T(d, (210, yA + 68), "和「双方固定卡组」的规则不符", 25, SUB, anchor="la")
    stamp(base, lay, aA * go)

    lay, d = new_layer()
    aB = ease_out(clamp((t - 2.35) / 0.45))
    if aB > 0:
        yB = 552 + (1 - aB) * 14
        pulse = 0.5 + 0.5 * math.sin((t - 2.6) * 3.2) if t < 4.6 else 0.0
        d.rounded_rectangle((100, yB, 800, yB + 112), radius=16, fill=(24, 36, 30, 230),
                            outline=(int(lerp(84, 150, pulse)), int(lerp(140, 210, pulse)),
                                     int(lerp(90, 150, pulse)), 255), width=2)
        d.rounded_rectangle((100, yB + 16, 106, yB + 96), radius=3, fill=(*GREEN, 255))
        icon_check(d, 160, yB + 56, 27, GREEN, 5)
        T(d, (210, yB + 22), "现在：AI 严格用己方固定卡组", 35, TEXT, anchor="la")
        T(d, (210, yB + 68), "不再随机组牌，与玩家同一套规则", 25, SUB, anchor="la")
    stamp(base, lay, aB * go)

    lay, d = new_layer()
    aC = ease_out(clamp((t - 3.2) / 0.5))
    if aC > 0:
        pill(d, 450, 764 + (1 - aC) * 8, "玩家固定卡组  ×  AI 固定卡组", 28, GOLD_HI,
             bg=(224, 180, 92, 22), outline=(224, 180, 92, 150), pad_x=28, pad_y=12,
             alpha=aC)
        T(d, (450, 824 + (1 - aC) * 8), "双方各 39 张 · 每局各自洗牌", 26, SUB,
          anchor="mm", alpha=aC)
    stamp(base, lay, aC * go)

    # ---------------- 右栏：以前 / 现在 两个面板
    PX = 848
    if "before" not in _PANEL_CACHE:
        _PANEL_CACHE["before"] = _make_compare_panel(False)
        _PANEL_CACHE["now"] = _make_compare_panel(True)
    pb, pn = _PANEL_CACHE["before"], _PANEL_CACHE["now"]

    # 以前（洗牌/更新后变暗，退居二线）
    a1 = ease_out(clamp((t - 0.28) / 0.5))
    dimmed = ease_io(clamp((t - 2.1) / 0.5))
    y1 = 158 + (1 - a1) * 18 - dimmed * 6
    put_shadow(base, PX, y1, 980, 384, radius=24, blur=26, alpha=150, dy=14)
    stamp_img(base, pb, PX, y1, a1 * (1.0 - 0.50 * dimmed) * go)

    # 中间箭头
    lay, d = new_layer()
    aa = ease_out(clamp((t - 2.25) / 0.4))
    if aa > 0:
        cy = 590
        k = 0.5 + 0.5 * math.sin((t - 2.3) * 4.0)
        col = (int(lerp(180, 240, k)), int(lerp(140, 196, k)), int(lerp(70, 120, k)), 255)
        d.polygon([(PX + 490 - 20, cy - 10), (PX + 490 + 20, cy - 10), (PX + 490, cy + 14)],
                  fill=col)
        stamp(base, lay, aa * go)

    # 现在（金边 + 暖光）
    a2 = ease_out(clamp((t - 2.32) / 0.5))
    if a2 > 0:
        y2 = 600 + (1 - a2) * 28
        # 背后暖光
        g = glow_img(1180, 640, GOLD)
        stamp_img(base, g, PX - 100, y2 - 128, 0.20 * a2 * go)
        put_shadow(base, PX, y2, 980, 384, radius=24, blur=30, alpha=190, dy=18)
        stamp_img(base, pn, PX, y2, a2 * go)

    return base.convert("RGB")


# ------------------------------------------------------------------ 场景 4：如何更新
def render_how(t, dur):
    base = BG_RGBA.copy()
    go = clamp((dur - 0.42 - t) / 0.34)

    # 左栏
    lay, d = new_layer()
    a0 = ease_out(clamp((t - 0.12) / 0.42))
    yy = 168 + (1 - a0) * 12
    d.rounded_rectangle((110, yy + 2, 116, yy + 34), radius=3, fill=(*GOLD, 255))
    T(d, (130, yy), "升级方式", 28, GOLD, anchor="la", track=5)
    T(d, (110, yy + 52), "如何更新到 v1.7.1.3", 58, TEXT, anchor="la", sw=1, alpha=a0)
    stamp(base, lay, a0 * go)

    steps = [
        ("主菜单点击「检查更新」", "旧版本也会收到更新提示"),
        ("自动下载新版 · 约 45 MB", "优先走加速镜像，几秒完成"),
        ("重启游戏即生效", "版本显示 v1.7.1.3 · 账号与进度保留"),
    ]
    for i, (title, sub) in enumerate(steps):
        lay, d = new_layer()
        a = ease_out(clamp((t - 0.42 - i * 0.38) / 0.45))
        if a > 0:
            cy = 330 + i * 150 + (1 - a) * 12
            x = 140 - (1 - a) * 16
            # 序号圆 + 连接线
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
        # 左：旧版本
        d.rounded_rectangle((110, y - 32, 302, y + 32), radius=32, fill=(30, 34, 44, 230),
                            outline=(70, 80, 96, 255), width=2)
        T(d, (206, y - 1), "v1.7.1.2", 28, MUTE, anchor="mm")
        T(d, (346, y - 2), "→", 34, GOLD, anchor="mm", alpha=av)
        # 右：新版本（金边发光）
        d.rounded_rectangle((390, y - 32, 582, y + 32), radius=32, fill=(224, 180, 92, 26),
                            outline=(*GOLD, 255), width=3)
        T(d, (486, y - 1), "v1.7.1.3", 28, GOLD_HI, anchor="mm")
    stamp(base, lay, av * go)

    # 底部：Release 地址
    lay, d = new_layer()
    ar = ease_out(clamp((t - 2.05) / 0.5))
    if ar > 0:
        T(d, (110, 966), "也可到 GitHub Release 手动下载：github.com/hello1-UI/Kards-simple-version",
          22, MUTE, anchor="la", alpha=ar)
    stamp(base, lay, ar * go)

    # 右栏：战役截图卡片
    aS = ease_out(clamp((t - 0.55) / 0.6))
    if aS > 0:
        cw, ch = 760, 428
        cx = 1036
        # 轻微漂浮
        cy = 250 + (1 - aS) * 26 + math.sin(t * 1.3) * 4
        g = glow_img(1100, 760, GOLD)
        stamp_img(base, g, cx + cw // 2 - 550, cy + ch // 2 - 380, 0.14 * aS * go)
        put_shadow(base, cx, cy, cw, ch, radius=20, blur=32, alpha=185, dy=20)
        if "shot" not in _PANEL_CACHE:
            _PANEL_CACHE["shot"] = rounded_image(
                os.path.join(ROOT, "promo", "build", "campaign_zh_fixed.png"),
                cw, ch, radius=20, gain=1.07, lift=4.0)
        shot = _PANEL_CACHE["shot"]
        # 细金边
        frame = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        fd = ImageDraw.Draw(frame)
        fd.rounded_rectangle((0, 0, cw - 1, ch - 1), radius=20, outline=(224, 180, 92, 140),
                             width=2)
        stamp_img(base, shot, cx, cy, aS * go)
        stamp_img(base, frame, cx, cy, aS * go)

        # 卡片下标签
        lay, d = new_layer()
        ac = ease_out(clamp((t - 1.0) / 0.5))
        if ac > 0:
            pill(d, cx + cw // 2, cy + ch + 58 + (1 - ac) * 8,
                 "战役模式 · 12 场经典战役 · 每局重新洗牌", 26, TEXT,
                 bg=(22, 26, 34, 235), outline=(*GOLD, 160), pad_x=30, pad_y=12, alpha=ac)
        stamp(base, lay, ac * go)

    return base.convert("RGB")


# ------------------------------------------------------------------ 场景 5：片尾
def render_outro(t, dur):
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
    T(d, (W // 2, 520 + (1 - a1) * 12), "v1.7.1.3 · 战役模式修复", 36, GOLD_HI,
      anchor="mm", track=3, alpha=a1)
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
        T(d, (W // 2, 796 + (1 - a3) * 8), "正常情况下只在周六 / 周日更新（北京时间）", 27, GOLD_HI,
          anchor="mm", track=2, alpha=a3)
    stamp(base, lay, ga * go)

    return base.convert("RGB")


RENDERERS = {"title": render_title, "bug1": render_bug1, "bug2": render_bug2,
             "how": render_how, "outro": render_outro}


# ------------------------------------------------------------------ 时间轴 & 合成
def frame_at(t):
    active = []
    for k, dur in SCENES:
        st = T_START[k]
        if st - 1e-6 <= t < st + dur - 1e-6:
            active.append((k, st, st + dur))
    if not active:
        k, dur = SCENES[-1]
        active = [(k, T_START[k], T_START[k] + dur)]
    if len(active) == 1:
        k, st, _en = active[0]
        img = RENDERERS[k](t - st, dict(SCENES)[k])
    else:
        (k1, s1, _e1), (k2, s2, _e2) = active[0], active[1]
        w = ease_io((t - s2) / OVERLAP)
        a = RENDERERS[k1](t - s1, dict(SCENES)[k1])
        b = RENDERERS[k2](t - s2, dict(SCENES)[k2])
        img = Image.blend(a, b, w)
    # 全片开头淡入 / 结尾淡出
    if t < 0.5:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, ease_io(t / 0.5))
    if t > TOTAL - 0.8:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img,
                          ease_io((TOTAL - t) / 0.8))
    return img


# ------------------------------------------------------------------ 配乐
def build_audio():
    cues = {
        "booms": [0.25, T_START["bug1"] + 0.05, T_START["bug2"] + 0.05,
                  T_START["how"] + 0.05, T_START["outro"] + 0.05],
        "braams": [0.15, T_START["outro"] - 0.05],
        "whooshes": [max(0.0, T_START[k] - 0.05) for k, _d in SCENES[1:]],
        "risers": [(T_START["bug1"] - 1.5, 1.5), (T_START["bug2"] - 1.4, 1.4),
                   (T_START["how"] - 1.4, 1.4), (T_START["outro"] - 1.5, 1.5)],
    }
    t0 = time.time()
    buf = PA.build_score(TOTAL, T_START["bug1"] + 0.1, T_START["outro"] - 0.15, cues)
    os.makedirs(BUILD, exist_ok=True)
    PA.write_wav(buf, WAV)
    print("[audio] {:.2f}s 配乐合成完成（{:.1f}s） -> {}".format(TOTAL, time.time() - t0, WAV))


# ------------------------------------------------------------------ 主流程
def main():
    print("场景时间轴：")
    for k, dur in SCENES:
        print("  {:6.2f} - {:6.2f}  {}".format(T_START[k], T_START[k] + dur, k))
    print("  总时长 {:.2f}s  ({} 帧 @ {}fps, {}x{})".format(
        TOTAL, int(round(TOTAL * FPS)), FPS, W, H))
    build_audio()

    # 验收帧（每个场景挑关键时间点）
    qa = [("title", 2.3), ("bug1_before", T_START["bug1"] + 1.9),
          ("bug1_shuffle", T_START["bug1"] + 0.35 + 3.35),
          ("bug1_after", T_START["bug1"] + 5.6),
          ("bug2_before", T_START["bug2"] + 1.4),
          ("bug2_after", T_START["bug2"] + 4.4),
          ("how", T_START["how"] + 3.4), ("outro", T_START["outro"] + 2.1)]
    if STILLS:
        os.makedirs(QA_DIR, exist_ok=True)
        for name, tt in qa:
            img = frame_at(tt)
            img.save(os.path.join(QA_DIR, name + ".png"))
            if name == "title":
                img.save(COVER)
        print("[stills] 验收帧 ->", QA_DIR)

    n_frames = int(round(TOTAL * FPS))
    if FAST:
        preset, crf = "veryfast", "22"
    else:
        preset, crf = "slow", "17"
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "{}x{}".format(W, H), "-r", str(FPS), "-i", "-", "-i", WAV,
           "-c:v", "libx264", "-preset", preset, "-crf", crf,
           "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "192k", "-shortest", OUT_MP4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    for i in range(n_frames):
        img = frame_at(i / FPS)
        proc.stdin.write(img.tobytes())
        if i % 60 == 0 or i == n_frames - 1:
            el = time.time() - t0
            print("  帧 {}/{}  ({:.0f}s, {:.0f}ms/帧)".format(
                i + 1, n_frames, el, 1000 * el / max(1, i + 1)), flush=True)
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise SystemExit("ffmpeg 失败 rc={}".format(rc))
    print("[done] {}  {:.1f} MB  用时 {:.0f}s".format(
        OUT_MP4, os.path.getsize(OUT_MP4) / 1e6, time.time() - t0))


if __name__ == "__main__":
    main()
