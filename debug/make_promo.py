# -*- coding: utf-8 -*-
"""make_promo —— 用现有游戏截图合成宣传片（不消耗 AI 额度，纯本地渲染）。

流程
    debug/promo_audio.py 合成原创配乐 → 本脚本逐帧渲染 1920×1080@30fps
    → 管道喂给 ffmpeg（libx264 + aac）→ promo/KARDS_promo.mp4

用法
    python debug/make_promo.py                 # 完整渲染（约 2~3 分钟）
    python debug/make_promo.py --stills        # 额外导出各场景验收帧到 promo/build/qa/
    python debug/make_promo.py --fast          # 半分辨率快速预览 promo/build/preview.mp4
"""
import math
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, "debug"))
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

import promo_audio as PA

FAST = "--fast" in sys.argv
STILLS = "--stills" in sys.argv

W, H, FPS = 1920, 1080, 30
if FAST:
    W, H = 960, 540
FONT_PATH = os.path.join(ROOT, "assets", "fonts", "NotoSansCJKsc-Regular.otf")
OUT_MP4 = os.path.join(ROOT, "promo", "KARDS_promo.mp4" if not FAST else os.path.join("build", "preview.mp4"))
WAV = os.path.join(ROOT, "promo", "build", "soundtrack.wav")
QA_DIR = os.path.join(ROOT, "promo", "build", "qa")
FFMPEG = os.path.join(ROOT, "debug", "_tools", "ffmpeg.exe")

# 与游戏 frontline 主题同源的色板
C_BG = (18, 21, 26)
C_GOLD = (224, 180, 92)
C_GREEN = (111, 191, 115)
C_ACCENT = (100, 160, 226)
C_TEXT = (232, 234, 238)
C_SUB = (168, 176, 186)
C_MUTE = (128, 136, 148)

# ------------------------------------------------------------------ 时间轴
OVERLAP = 0.55          # 场景交叉淡化时长
S = {}


def _scene(key, dur, **kw):
    kw.update(key=key, dur=dur)
    S[key] = kw
    return key


ORDER = []


def add(key, dur, **kw):
    ORDER.append(_scene(key, dur, **kw))


add("title", 5.2)
add("menu", 5.6, img="debug/shots/theme_menu_frontline.png",
    rect=(560, 80, 1290, 897), cap=("left", "01 · 主菜单", "五种玩法\n一个入口",
      "联机对战 · 人机练习 · 休闲\n休战大厅 · 战役"))
add("campaign", 7.6, img="promo/build/campaign_zh_fixed.png",
    rect=(606, 188, 1232, 693), zoom_to=0.028,
    cap=("left", "02 · 战役模式", "12 场\n二战经典战役",
         "任选进攻或防守 · 固定卡组\n对手是 AI"))
add("battle", 6.4, img="debug/shots/v3/01_常规.png",
    rect=(560, 86, 1290, 887), zoom_to=0.014, cap=("left", "03 · 对战棋盘", "还原原版战场",
      "指挥点、前线争夺、五类兵种\n逐卡对齐 KARDS 原版机制"))
add("attack", 4.6, img="debug/shots/v3/13_指向_攻击.png",
    rect=(560, 86, 1290, 887), zoom_to=0.014, cap=("left", "03 · 指令与指向", "拖出卡牌\n锁定目标",
      "步兵 · 坦克 · 炮兵 · 轰炸机\n闪击、警卫、协力、士气"))
add("vs", 3.6, img="debug/shots/v3/11_开场_VS.png",
    rect=(560, 86, 1290, 887), zoom_to=0.02, pan=(0.5, 0.5, 0.5, 0.5), cap=("left", "03 · 开场对决", "钢铁洪流\n正面碰撞",
      "德国 VS 苏联 —— 开场即高潮"))
add("victory", 3.6, img="debug/shots/v3/06_结算胜利.png",
    rect=(560, 86, 1290, 887), zoom_to=0.014, cap=("left", "03 · 战果结算", "击溃敌方总部",
      "20 点总部血量\n攻防转换只在瞬息之间"))
add("hall_roam", 3.8, img="debug/shots/hall_v2/hall_01_roam.png",
    rect=(560, 126, 1290, 806), cap=("left", "04 · 休战大厅", "走动式大厅",
      "走进房间，与在线玩家面对面\n打个招呼，约一场对战"))
add("hall_invite", 3.8, img="debug/shots/hall_v2/hall_03_invite.png",
    rect=(560, 126, 1290, 806), cap=("left", "04 · 实时联机", "实时约战\n即刻开局",
      "邀请好友，一对一较量\n聊天表情，边打边聊"))
add("theme", 4.2, img="debug/shots/theme_menu_paper.png",
    rect=(560, 80, 1290, 897), cap=("left", "05 · 主题与个性化", "七套主题\n一键换装",
      "钢蓝 · 冷钢 · 沙场 · 军绿\n极地 · 深夜 · 日间"))
add("shop", 2.4, img="promo/shots/02_shop.png",
    rect=(630, 78, 1155, 910), cap=("left", "06 · 商店", "商店与研发",
      "卡包 · 战地研发\n金币钻石，按自己的节奏变强"))
add("quests", 2.4, img="promo/shots/03_quests.png",
    rect=(690, 86, 1050, 890), cap=("left", "06 · 每日任务", "每日任务",
      "打几局就有奖励\n攒金币，开卡包"))
add("rank", 2.4, img="promo/shots/04_rank.png",
    rect=(680, 86, 1070, 900), cap=("left", "06 · 段位天梯", "段位与天梯",
      "赛季段位，实力说话\n向更高的段位进发"))
add("lang_en", 3.0, img="debug/shots/campaign_en_02_list.png",
    rect=(560, 100, 1290, 860), cap=("left", "07 · 多语言", "中文 · English",
      "一键切换界面语言\n牌名与说明全量翻译"))
add("lang_ja", 3.0, img="debug/shots/campaign_ja_03_detail.png",
    rect=(560, 100, 1290, 860), cap=("left", "07 · 多语言", "日本語にも対応",
      "三语界面 · 同一套游戏体验"))
add("outro", 6.5)

# 场景起始时间
T_START = {}
_cursor = 0.0
for i, k in enumerate(ORDER):
    if i == 0:
        T_START[k] = 0.0
        _cursor = S[k]["dur"]
    else:
        T_START[k] = _cursor - OVERLAP
        _cursor = T_START[k] + S[k]["dur"]
TOTAL = _cursor

MUSIC_START = T_START["menu"]
MUSIC_END = T_START["outro"]

# ------------------------------------------------------------------ 工具
_FONTS = {}


def F(size):
    size = int(round(size * (H / 1080.0)))
    if size not in _FONTS:
        _FONTS[size] = ImageFont.truetype(FONT_PATH, size)
    return _FONTS[size]


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_io(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def rgba(c, a=1.0):
    return (c[0], c[1], c[2], int(round(255 * clamp(a))))


def wrap(text, font, maxw):
    lines = []
    for para in text.split("\n"):
        tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9.,'’_\-/:]*|\s+|.", para)
        cur = ""
        for tok in tokens:
            if not cur or font.getlength(cur + tok) <= maxw:
                cur += tok
            else:
                lines.append(cur.rstrip())
                cur = tok.lstrip()
        lines.append(cur.rstrip())
    return lines


def draw_tracked(draw, cx, cy, text, font, fill, tracking=0.0, stroke=0):
    widths = [font.getlength(ch) for ch in text]
    tw = sum(widths) + tracking * max(0, len(text) - 1)
    x = cx - tw / 2.0
    for ch, wd in zip(text, widths):
        draw.text((x, cy), ch, font=font, fill=fill, anchor="lm",
                  stroke_width=stroke, stroke_fill=fill)
        x += wd + tracking


# ------------------------------------------------------------------ 素材预处理
def prepare_assets():
    """中文战役截图来自 v1.7.1.2 修复前的界面（防守按钮错显「扮演 德国」）。

    正式版 v1.7.1.2 已修好为「扮演 英国」，宣传片里把这两个字按原字号/基线/
    颜色重绘覆盖，使素材与正式版一致；修补结果另存 promo/build/ 不覆盖原图。
    """
    src = os.path.join(ROOT, "promo", "src", "campaign_zh.png")
    dst = os.path.join(ROOT, "promo", "build", "campaign_zh_fixed.png")
    if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
        return dst
    im = Image.open(src).convert("RGB")
    d = ImageDraw.Draw(im)
    d.rectangle([1780, 873, 1826, 903], fill=(65, 77, 88))      # 抹掉原「德国」
    f = ImageFont.truetype(FONT_PATH, 21)
    tmp = Image.new("L", (120, 80), 0)
    ImageDraw.Draw(tmp).text((10, 10), "英国", font=f, fill=255)
    bb = tmp.getbbox()
    cx, cy = (bb[0] + bb[2]) / 2.0 - 10, (bb[1] + bb[3]) / 2.0 - 10
    d.text((int(round(1802.5 - cx)), int(round(888 - cy))), "英国", font=f, fill=(203, 212, 219))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    im.save(dst)
    return dst


def fit_cover(im, w, h):
    s = max(w / im.width, h / im.height)
    nw, nh = max(w, int(round(im.width * s))), max(h, int(round(im.height * s)))
    r = im.resize((nw, nh), Image.Resampling.LANCZOS)
    l = (nw - w) // 2
    t = (nh - h) // 2
    return r.crop((l, t, l + w, t + h))


_SHADOW_CACHE = {}
_MASK_CACHE = {}


def rounded_mask(w, h, radius=20):
    key = (w, h, radius)
    if key not in _MASK_CACHE:
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
        _MASK_CACHE[key] = m
    return _MASK_CACHE[key]


def card_shadow(w, h, pad=64, blur=30, alpha=170, dy=20, radius=20):
    key = (w, h, pad, blur, alpha, dy, radius)
    if key not in _SHADOW_CACHE:
        m = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
        ImageDraw.Draw(m).rounded_rectangle([pad, pad, pad + w - 1, pad + h - 1],
                                            radius=radius, fill=255)
        m = m.filter(ImageFilter.GaussianBlur(blur))
        _SHADOW_CACHE[key] = (m.point(lambda v: v * alpha // 255), pad)
    return _SHADOW_CACHE[key]


def make_bg(src, brightness=0.36, tint=0.32, blur_small=12):
    small = fit_cover(src, 480, 270).filter(ImageFilter.GaussianBlur(blur_small))
    big = small.resize((W + 140, H + 80), Image.Resampling.BICUBIC)
    big = ImageEnhance.Brightness(big).enhance(brightness)
    big = ImageEnhance.Color(big).enhance(0.85)
    big = Image.blend(big, Image.new("RGB", big.size, C_BG), tint)
    # 四角压暗（vignette）
    v = Image.new("L", big.size, 0)
    dv = ImageDraw.Draw(v)
    vw, vh = big.size
    dv.ellipse([-vw * 0.25, -vh * 0.35, vw * 1.25, vh * 1.35], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(120))
    dark = Image.new("RGB", big.size, (0, 0, 0))
    big = Image.composite(big, Image.blend(big, dark, 0.55), v)
    return big


_PREP = {}


def prep_scene(key):
    if key in _PREP:
        return _PREP[key]
    sc = S[key]
    out = {}
    if sc.get("img"):
        src = Image.open(sc["img"]).convert("RGB")
        if sc.get("crop"):
            l, t, r, b = sc["crop"]
            src = src.crop((int(src.width * l), int(src.height * t),
                            int(src.width * r), int(src.height * b)))
        sc["_src"] = src
        out["bg"] = make_bg(src)
        rx, ry, rw, rh = sc["rect"]
        rx, ry, rw, rh = [int(round(v * W / 1920.0)) for v in (rx, ry, rw, rh)]
        sc["_rect"] = (rx, ry, rw, rh)
        out["mask"] = rounded_mask(rw, rh, 20)
        out["shadow"] = card_shadow(rw, rh)
    _PREP[key] = out
    return out


# ------------------------------------------------------------------ 字幕
CAP_IN = {"tag": 0.22, "title": 0.30, "line": 0.52, "sub": 0.58}
CAP_OUT = 0.42


def _alpha(t, dur, t0, fade=0.42):
    a = ease_out((t - t0) / fade)
    o = clamp((dur - CAP_OUT - t) / 0.30)
    return a * o, (1 - o)  # 第二个返回值：淡出进度（用于轻微上移）


def draw_caption_left(draw, sc, t, dur, x, ymid, maxw):
    style, tag, title, sub = sc["cap"]
    ft, fttl, fsub = F(26), F(58), F(30)
    ttl_lines = wrap(title, fttl, maxw)
    sub_lines = wrap(sub, fsub, maxw - 6)
    LH_T, LH_S = int(fsub.size * 1.62), int(fsub.size * 1.62)
    LH_TTL = int(fttl.size * 1.28)
    h_tag, g1, g2, g3, line_h = int(ft.size * 1.4), 26, 30, 26, 5
    total = h_tag + g1 + LH_TTL * len(ttl_lines) + g2 + line_h + g3 + LH_S * len(sub_lines)
    y = ymid - total / 2.0

    a, out = _alpha(t, dur, CAP_IN["tag"])
    if a > 0.003:
        draw.text((x, y + 12 * out), tag, font=ft, fill=rgba(C_GOLD, a))
    y += h_tag + g1

    a, out = _alpha(t, dur, CAP_IN["title"])
    for ln in ttl_lines:
        if a > 0.003:
            draw.text((x - 2, y + (1 - ease_out((t - CAP_IN["title"]) / 0.42)) * 26 + 10 * out),
                      ln, font=fttl, fill=rgba(C_TEXT, a), stroke_width=1, stroke_fill=rgba(C_TEXT, a))
        y += LH_TTL
    y += g2 - 12
    a, out = _alpha(t, dur, CAP_IN["line"])
    if a > 0.003:
        lw = int(maxw * 0.24 * ease_out((t - CAP_IN["line"]) / 0.55))
        draw.rectangle([x, y, x + lw, y + line_h - 1], fill=rgba(C_GOLD, a))
    y += line_h + g3 - 8
    a, out = _alpha(t, dur, CAP_IN["sub"])
    for ln in sub_lines:
        if a > 0.003:
            draw.text((x, y + (1 - ease_out((t - CAP_IN["sub"]) / 0.42)) * 14 + 8 * out),
                      ln, font=fsub, fill=rgba(C_SUB, a))
        y += LH_S


def draw_caption_bottom(draw, sc, t, dur, x, y):
    style, tag, title, sub = sc["cap"]
    ft, fttl, fsub = F(26), F(60), F(31)
    a, out = _alpha(t, dur, CAP_IN["tag"])
    if a > 0.003:
        draw.text((x, y), tag, font=ft, fill=rgba(C_GOLD, a))
    a, out = _alpha(t, dur, CAP_IN["title"])
    if a > 0.003:
        dy = (1 - ease_out((t - CAP_IN["title"]) / 0.42)) * 26 + 10 * out
        draw.text((x - 2, y + 40 + dy), title, font=fttl, fill=rgba(C_TEXT, a),
                  stroke_width=1, stroke_fill=rgba(C_TEXT, a))
    a, out = _alpha(t, dur, CAP_IN["sub"])
    if a > 0.003:
        dy = (1 - ease_out((t - CAP_IN["sub"]) / 0.42)) * 16 + 8 * out
        draw.text((x, y + 132 + dy), sub, font=fsub, fill=rgba(C_SUB, a))


# ------------------------------------------------------------------ 各类场景
def scene_base(key, t, dur, drift=True):
    """返回 (frame RGB, bg_crop, overlay)。"""
    p = prep_scene(key)
    sc = S[key]
    prog = clamp(t / dur)
    bg = p["bg"]
    bw, bh = bg.size
    ox = int((bw - W) / 2 + (prog - 0.5) * 70) if drift else (bw - W) // 2
    oy = int((bh - H) / 2 + (prog - 0.5) * 44) if drift else (bh - H) // 2
    frame = bg.crop((ox, oy, ox + W, oy + H))
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return frame, overlay


def card_layer(frame, overlay, key, t, dur):
    sc = S[key]
    p = prep_scene(key)
    src = sc["_src"]
    x0, y0, w, h = sc["_rect"]
    prog = clamp(t / dur)
    e = ease_io(prog)
    z = 1.0 + sc.get("zoom_to", 0.075) * e
    scale = max(w / src.width, h / src.height) * z
    rw, rh = w / scale, h / scale
    # 轻微平移（默认向中心缓慢推近）
    px = sc.get("pan", (0.5, 0.5, 0.5, 0.5))
    cx = (px[0] + (px[2] - px[0]) * e) * src.width
    cy = (px[1] + (px[3] - px[1]) * e) * src.height
    left = min(max(0.0, cx - rw / 2), src.width - rw)
    top = min(max(0.0, cy - rh / 2), src.height - rh)
    region = src.crop((int(round(left)), int(round(top)),
                       int(round(left + rw)), int(round(top + rh)))).resize((w, h), Image.Resampling.LANCZOS)
    smask, pad = p["shadow"]
    frame.paste((0, 0, 0), (x0 - pad, y0 - pad + int(round(20 * H / 1080.0))), smask)
    frame.paste(region, (x0, y0), p["mask"])
    # 描边
    d = ImageDraw.Draw(overlay)
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=20,
                        outline=(255, 255, 255, 40), width=2)
    d.rounded_rectangle([x0 + 1, y0 + 1, x0 + w - 2, y0 + h - 2], radius=19,
                        outline=(0, 0, 0, 60), width=1)


def render_card_scene(key, t):
    sc = S[key]
    dur = sc["dur"]
    frame, overlay = scene_base(key, t, dur)
    card_layer(frame, overlay, key, t, dur)
    d = ImageDraw.Draw(overlay)
    style = sc["cap"][0]
    if style == "bottom":
        draw_caption_bottom(d, sc, t, dur, x=int(200 * W / 1920), y=int(784 * H / 1080))
    else:
        draw_caption_left(d, sc, t, dur, x=int(88 * W / 1920), ymid=H * 0.5,
                          maxw=int(436 * W / 1920))
    return frame, overlay


# ------------------------------------------------------------------ 标题 / 片尾
_TITLE_BG = {}


def title_bg(img_path, brightness=0.34, tint=0.34):
    key = (img_path, brightness, tint)
    if key not in _TITLE_BG:
        src = Image.open(img_path).convert("RGB")
        _TITLE_BG[key] = make_bg(src, brightness=brightness, tint=tint, blur_small=14)
    return _TITLE_BG[key]


def render_title(t):
    dur = S["title"]["dur"]
    go = clamp((dur - 0.50 - t) / 0.45)   # 交叉淡化开始前文字先淡完，避免大字重影
    bg = title_bg("debug/shots/v3/01_常规.png", brightness=0.40, tint=0.38)
    bw, bh = bg.size
    prog = clamp(t / dur)
    z = 1.0 + 0.05 * ease_io(prog)
    cw, ch = W / z, H / z
    l = (bw - cw) / 2
    tp = (bh - ch) / 2
    frame = bg.crop((int(l), int(tp), int(l + cw), int(tp + ch))).resize((W, H), Image.Resampling.BICUBIC)
    # 中心径向暗角，突出标题
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx, cy = W / 2.0, H / 2.0
    u = H / 1080.0

    def GA(c, a):
        return rgba(c, a * go)

    # 顶部细金线（横向展开）
    a_line = ease_out((t - 0.25) / 0.9)
    if a_line > 0.01:
        half = 340 * u * a_line
        d.rectangle([cx - half, 286 * u, cx + half, 289 * u], fill=GA(C_GOLD, 0.85))
    # 眉题
    a = ease_out((t - 0.45) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 252 * u, "二战题材 · 策略卡牌对战", F(34), GA(C_GOLD, a), tracking=10 * u)
    # 主标题
    a = ease_out((t - 0.15) / 0.8)
    if a > 0.01:
        dy = (1 - a) * 20 * u
        fill = GA(C_TEXT, a)
        draw_tracked(d, cx, (468 * u) + dy, "KARDS 简化版", F(148), fill, tracking=8 * u, stroke=2)
    # 标题下金线 + 菱形
    a_ul = ease_out((t - 0.65) / 0.9)
    if a_ul > 0.01:
        half = 270 * u * a_ul
        yb = 580 * u
        d.rectangle([cx - half, yb, cx + half, yb + 4 * u], fill=GA(C_GOLD, 0.95))
        s = 9 * u
        d.polygon([(cx, yb - s + 2 * u), (cx + s, yb + 2 * u), (cx, yb + s + 2 * u), (cx - s, yb + 2 * u)],
                  fill=GA(C_GOLD, a_ul))
    # 副标题两行
    a = ease_out((t - 1.05) / 0.7)
    if a > 0.01:
        dy = (1 - a) * 14 * u
        draw_tracked(d, cx, 660 * u + dy, "212 张卡牌 · 五大战区 · 人机与联机对战", F(36), GA(C_TEXT, a), tracking=2 * u)
    a = ease_out((t - 1.35) / 0.7)
    if a > 0.01:
        dy = (1 - a) * 12 * u
        draw_tracked(d, cx, 724 * u + dy, "12 场战役 · 休战大厅 · 七套主题 · 三语界面", F(30), GA(C_SUB, a), tracking=2 * u)
    # 底部版本号
    a = ease_out((t - 1.8) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 1012 * u, "v1.7.1.4  ·  Windows 桌面端", F(24), GA(C_MUTE, a), tracking=3 * u)
    return frame, overlay


def render_outro(t):
    dur = S["outro"]["dur"]
    bg = title_bg("debug/shots/hall_v2/hall_04_chat.png", brightness=0.30, tint=0.45)
    bw, bh = bg.size
    prog = clamp(t / dur)
    z = 1.0 + 0.04 * ease_io(prog)
    cw, ch = W / z, H / z
    l, tp = (bw - cw) / 2, (bh - ch) / 2
    frame = bg.crop((int(l), int(tp), int(l + cw), int(tp + ch))).resize((W, H), Image.Resampling.BICUBIC)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx, cy = W / 2.0, H / 2.0
    u = H / 1080.0

    a = ease_out((t - 0.25) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 356 * u, "KARDS 简化版", F(104), rgba(C_TEXT, a), tracking=6 * u, stroke=2)
    a_ul = ease_out((t - 0.55) / 0.8)
    if a_ul > 0.01:
        half = 170 * u * a_ul
        d.rectangle([cx - half, 442 * u, cx + half, 445 * u], fill=rgba(C_GOLD, 0.95))
    a = ease_out((t - 0.8) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 520 * u, "免费 · 开源 · Windows 桌面端", F(40), rgba(C_TEXT, a), tracking=4 * u)
    # GitHub 链接药丸
    a = ease_out((t - 1.1) / 0.6)
    if a > 0.01:
        pw, ph = 820 * u, 88 * u
        py = 604 * u
        d.rounded_rectangle([cx - pw / 2, py, cx + pw / 2, py + ph], radius=int(ph / 2),
                            fill=rgba(C_GOLD, 0.12 * a), outline=rgba(C_GOLD, 0.75 * a), width=2)
        draw_tracked(d, cx, py + ph / 2, "github.com/hello1-UI/Kards-simple-version", F(33),
                     rgba(C_GOLD, a), tracking=1 * u)
    a = ease_out((t - 1.5) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 768 * u, "v1.7.1.4  ·  2026-12", F(26), rgba(C_MUTE, a), tracking=3 * u)
    # 更新节奏声明（金色，位于版本号下方）
    a = ease_out((t - 1.8) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 834 * u, "正常情况下只在周六 / 周日更新（北京时间）", F(29),
                     rgba(C_GOLD, 0.94 * a), tracking=2 * u)

    # 结尾整体黑场淡出
    fade = clamp((dur - t) / 1.1)
    if fade < 1.0:
        d.rectangle([0, 0, W, H], fill=(0, 0, 0, int(255 * (1 - fade))))
    return frame, overlay


# ------------------------------------------------------------------ 帧合成
def render_scene(key, t):
    if key == "title":
        frame, overlay = render_title(t)
    elif key == "outro":
        frame, overlay = render_outro(t)
    else:
        frame, overlay = render_card_scene(key, t)
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


def frame_at(t):
    active = []
    for k in ORDER:
        st = T_START[k]
        en = st + S[k]["dur"]
        if st - 1e-6 <= t < en - 1e-6:
            active.append((k, st, en))
    if not active:
        active = [(ORDER[-1], T_START[ORDER[-1]], T_START[ORDER[-1]] + S[ORDER[-1]]["dur"])]
    if len(active) == 1:
        k, st, en = active[0]
        img = render_scene(k, t - st)
    else:
        (k1, s1, e1), (k2, s2, e2) = active[0], active[1]
        w = ease_io((t - s2) / OVERLAP)
        a = render_scene(k1, t - s1)
        b = render_scene(k2, t - s2)
        img = Image.blend(a, b, w)
    # 全片开头从黑场淡入
    if t < 0.55:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, ease_io(t / 0.55))
    return img


# ------------------------------------------------------------------ 主流程
def build_audio():
    cues = {
        "booms": [0.3, T_START["menu"] + 0.05, T_START["campaign"] + 0.05,
                  T_START["battle"] + 0.05, T_START["hall_roam"] + 0.05,
                  T_START["outro"] + 0.10],
        "braams": [0.2, T_START["outro"] + 0.05],
        "whooshes": [max(0.0, T_START[k] - 0.05) for k in ORDER[1:]],
        "risers": [(T_START["menu"] - 1.55, 1.6), (T_START["battle"] - 1.6, 1.6),
                   (T_START["outro"] - 1.7, 1.8)],
    }
    t0 = time.time()
    buf = PA.build_score(TOTAL, MUSIC_START, MUSIC_END, cues)
    os.makedirs(os.path.dirname(WAV), exist_ok=True)
    PA.write_wav(buf, WAV)
    print(f"[audio] {TOTAL:.2f}s 配乐合成完成（{time.time() - t0:.1f}s）-> {WAV}")


def main():
    print("场景时间轴：")
    for k in ORDER:
        print(f"  {T_START[k]:6.2f} - {T_START[k] + S[k]['dur']:6.2f}  {k}")
    print(f"  总时长 {TOTAL:.2f}s  ({int(round(TOTAL * FPS))} 帧 @ {FPS}fps, {W}x{H})")
    prepare_assets()
    build_audio()

    qa_times = []
    if STILLS:
        os.makedirs(QA_DIR, exist_ok=True)
        for k in ORDER:
            qa_times.append((k, T_START[k] + min(S[k]["dur"] * 0.56, S[k]["dur"] - 0.6)))
        qa_times.append(("_title_early", 1.1))
        qa_times.append(("_poster", 2.8))

    n_frames = int(round(TOTAL * FPS))
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", WAV,
           "-c:v", "libx264", "-preset", "medium" if FAST else "slow", "-crf", "23" if FAST else "17",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "192k", "-shortest", OUT_MP4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    qa_idx = {}
    for name, tt in qa_times:
        qa_idx[int(round(tt * FPS))] = name
    for i in range(n_frames):
        t = i / FPS
        img = frame_at(t)
        if STILLS and i in qa_idx:
            p = os.path.join(QA_DIR, qa_idx[i] + ".png")
            img.save(p)
            if qa_idx[i] == "_poster":
                img.save(os.path.join(ROOT, "promo", "KARDS_promo_cover.png"))
        proc.stdin.write(img.tobytes())
        if i % 150 == 0 or i == n_frames - 1:
            el = time.time() - t0
            print(f"  帧 {i + 1}/{n_frames}  ({el:.0f}s, {1000 * el / max(1, i + 1):.0f}ms/帧)", flush=True)
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise SystemExit(f"ffmpeg 失败 rc={rc}")
    print(f"[done] {OUT_MP4}  {os.path.getsize(OUT_MP4) / 1e6:.1f} MB  用时 {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
