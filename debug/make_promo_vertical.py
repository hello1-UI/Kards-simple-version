# -*- coding: utf-8 -*-
"""make_promo_vertical —— 60 秒宣传片的 9:16 竖屏版（1080×1920@30fps）。

复用 make_promo 的场景表与时间轴（16 场 / 59.85s）以及已合成的配乐
promo/build/soundtrack.wav，只把画面重新排成竖屏：
    顶部字幕区（标签 / 大标题 / 金线 / 副标题）
    中部偏下 940×580 截图卡片（缓慢推近 + 平移）
    底部品牌条；画面避开上下各 ~200px 的平台 UI 安全区

用法
    python debug/make_promo_vertical.py            # 完整渲染（约 4~6 分钟）
    python debug/make_promo_vertical.py --stills   # 另外导出验收帧与联系表
    python debug/make_promo_vertical.py --fast     # 540×960 快速预览
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, "debug"))
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

import make_promo as HZ          # 场景表 / 时间轴 / 工具函数（import 不会触发渲染）

FAST = "--fast" in sys.argv
STILLS = "--stills" in sys.argv

W, H, FPS = 1080, 1920, 30
if FAST:
    W, H = 540, 960
FONT_PATH = os.path.join(ROOT, "assets", "fonts", "NotoSansCJKsc-Regular.otf")
FFFMPEG = os.path.join(ROOT, "debug", "_tools", "ffmpeg.exe")
WAV = os.path.join(ROOT, "promo", "build", "soundtrack.wav")
OUT_MP4 = os.path.join(ROOT, "promo", "KARDS_promo_vertical.mp4"
                       if not FAST else os.path.join("build", "preview_vertical.mp4"))
QA_DIR = os.path.join(ROOT, "promo", "build", "qa_vertical")

C_BG = HZ.C_BG
C_GOLD = HZ.C_GOLD
C_TEXT = HZ.C_TEXT
C_SUB = HZ.C_SUB
C_MUTE = HZ.C_MUTE

ORDER = HZ.ORDER
S = HZ.S
T_START = HZ.T_START
TOTAL = HZ.TOTAL
OVERLAP = HZ.OVERLAP

# 竖屏版式（1080×1920 基准）
CARD_X, CARD_Y, CARD_W, CARD_H = 70, 890, 940, 580
SAFE_TOP = 230


def F(size):
    return ImageFont.truetype(FONT_PATH, max(8, int(round(size * W / 1080.0))))


def U(v):
    return v * W / 1080.0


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
        cur = ""
        for ch in para:
            if not cur or font.getlength(cur + ch) <= maxw:
                cur += ch
            else:
                lines.append(cur.rstrip())
                cur = ch.lstrip()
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


# ------------------------------------------------------------------ 背景
def make_bg(src, brightness=0.34, tint=0.34):
    """竖屏背景：先按 9:16 裁切再模糊放大 + 压暗 + 着色 + 暗角。"""
    small = HZ.fit_cover(src, 135, 240).filter(ImageFilter.GaussianBlur(8))
    big = small.resize((W + 160, H + 200), Image.Resampling.BICUBIC)
    big = ImageEnhance.Brightness(big).enhance(brightness)
    big = ImageEnhance.Color(big).enhance(0.85)
    big = Image.blend(big, Image.new("RGB", big.size, C_BG), tint)
    v = Image.new("L", big.size, 0)
    dv = ImageDraw.Draw(v)
    vw, vh = big.size
    dv.ellipse([-vw * 0.30, -vh * 0.18, vw * 1.30, vh * 1.18], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(140))
    dark = Image.new("RGB", big.size, (0, 0, 0))
    return Image.composite(big, Image.blend(big, dark, 0.6), v)


_PREP = {}


def prep_scene(key):
    if key in _PREP:
        return _PREP[key]
    sc = S[key]
    out = {}
    if sc.get("img"):
        src = Image.open(sc["img"]).convert("RGB")
        sc["_src"] = src
        out["bg"] = make_bg(src)
        x, y, w, h = [int(round(U(v))) for v in (CARD_X, CARD_Y, CARD_W, CARD_H)]
        sc["_rect"] = (x, y, w, h)
        out["mask"] = HZ.rounded_mask(w, h, int(U(26)))
        out["shadow"] = HZ.card_shadow(w, h, radius=int(U(26)))
    _PREP[key] = out
    return out


def scene_base(key, t, dur, drift=True):
    p = prep_scene(key)
    prog = clamp(t / dur)
    bg = p["bg"]
    bw, bh = bg.size
    ox = int((bw - W) / 2 + (prog - 0.5) * 60) if drift else (bw - W) // 2
    oy = int((bh - H) / 2 + (prog - 0.5) * 90) if drift else (bh - H) // 2
    frame = bg.crop((ox, oy, ox + W, oy + H))
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return frame, overlay


def card_layer(frame, overlay, key, t, dur):
    """与横屏版同一套推近 / 平移参数，只是目标矩形换成竖屏版式。"""
    sc = S[key]
    p = prep_scene(key)
    src = sc["_src"]
    x0, y0, w, h = sc["_rect"]
    prog = clamp(t / dur)
    e = ease_io(prog)
    z = 1.0 + (sc.get("zoom_to", 0.075) * 0.62) * e      # 竖屏卡片更小，推近幅度收一点
    scale = max(w / src.width, h / src.height) * z
    rw, rh = w / scale, h / scale
    px = sc.get("pan", (0.5, 0.5, 0.5, 0.5))
    cx = (px[0] + (px[2] - px[0]) * e) * src.width
    cy = (px[1] + (px[3] - px[1]) * e) * src.height
    left = min(max(0.0, cx - rw / 2), src.width - rw)
    top = min(max(0.0, cy - rh / 2), src.height - rh)
    region = src.crop((int(round(left)), int(round(top)),
                       int(round(left + rw)), int(round(top + rh)))).resize(
        (w, h), Image.Resampling.LANCZOS)
    smask, pad = p["shadow"]
    frame.paste((0, 0, 0), (x0 - pad, y0 - pad + int(round(22 * U(1)))), smask)
    frame.paste(region, (x0, y0), p["mask"])
    d = ImageDraw.Draw(overlay)
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=int(U(26)),
                        outline=(255, 255, 255, 44), width=2)
    d.rounded_rectangle([x0 + 1, y0 + 1, x0 + w - 2, y0 + h - 2], radius=int(U(25)),
                        outline=(0, 0, 0, 70), width=1)


# ------------------------------------------------------------------ 字幕（顶部居中）
CAP_IN = {"tag": 0.22, "title": 0.30, "line": 0.52, "sub": 0.58}
CAP_OUT = 0.42


def _alpha(t, dur, t0, fade=0.42):
    a = ease_out((t - t0) / fade)
    o = clamp((dur - CAP_OUT - t) / 0.30)
    return a * o, (1 - o)


def draw_caption_top(draw, sc, t, dur):
    _style, tag, title, sub = sc["cap"]
    ft, fttl, fsub = F(36), F(88), F(42)
    maxw = U(960)
    ttl_lines = wrap(title, fttl, maxw)
    sub_lines = wrap(sub, fsub, maxw)
    LH_T = int(fttl.size * 1.22)
    LH_S = int(fsub.size * 1.56)
    cx = W / 2.0
    y = U(SAFE_TOP)

    a, out = _alpha(t, dur, CAP_IN["tag"])
    if a > 0.003:
        draw_tracked(draw, cx, y + out * 12 + ft.size * 0.7, tag, ft, rgba(C_GOLD, a), tracking=U(4))
    y += int(ft.size * 1.55)

    a, out = _alpha(t, dur, CAP_IN["title"])
    for ln in ttl_lines:
        if a > 0.003:
            dy = (1 - ease_out((t - CAP_IN["title"]) / 0.42)) * 30 + 10 * out
            draw_tracked(draw, cx, y + LH_T / 2 + dy, ln, fttl, rgba(C_TEXT, a),
                         tracking=U(3), stroke=1)
        y += LH_T
    y += U(26)

    a, out = _alpha(t, dur, CAP_IN["line"])
    if a > 0.003:
        half = U(90) * ease_out((t - CAP_IN["line"]) / 0.55)
        draw.rectangle([cx - half, y, cx + half, y + U(5)], fill=rgba(C_GOLD, a))
    y += U(5) + U(34)

    a, out = _alpha(t, dur, CAP_IN["sub"])
    for ln in sub_lines:
        if a > 0.003:
            dy = (1 - ease_out((t - CAP_IN["sub"]) / 0.42)) * 16 + 8 * out
            draw_tracked(draw, cx, y + LH_S / 2 + dy, ln, fsub, rgba(C_SUB, a), tracking=U(1))
        y += LH_S


def draw_footer(draw, t, dur):
    """底部品牌条：主标题 + 一句话卖点（淡入淡出）。"""
    a = ease_out((t - 0.45) / 0.5) * clamp((dur - CAP_OUT - t) / 0.30)
    if a <= 0.003:
        return
    cx = W / 2.0
    draw_tracked(draw, cx, U(1580), "KARDS 简化版", F(38), rgba(C_GOLD, 0.95 * a), tracking=U(10))
    draw_tracked(draw, cx, U(1634), "二战策略卡牌 · 免费开源 · Windows 桌面端", F(28),
                 rgba(C_MUTE, a), tracking=U(2))


def render_card_scene(key, t):
    sc = S[key]
    dur = sc["dur"]
    frame, overlay = scene_base(key, t, dur)
    card_layer(frame, overlay, key, t, dur)
    d = ImageDraw.Draw(overlay)
    draw_caption_top(d, sc, t, dur)
    draw_footer(d, t, dur)
    return frame, overlay


# ------------------------------------------------------------------ 标题 / 片尾
_BG_CACHE = {}


def bg_of(img_path, brightness=0.38, tint=0.38):
    key = (img_path, brightness, tint)
    if key not in _BG_CACHE:
        _BG_CACHE[key] = make_bg(Image.open(img_path).convert("RGB"), brightness, tint)
    return _BG_CACHE[key]


def render_title(t):
    dur = S["title"]["dur"]
    go = clamp((dur - 0.50 - t) / 0.45)
    bg = bg_of("debug/shots/v3/01_常规.png", 0.40, 0.40)
    bw, bh = bg.size
    prog = clamp(t / dur)
    z = 1.0 + 0.05 * ease_io(prog)
    cw, ch = W / z, H / z
    l, tp = (bw - cw) / 2, (bh - ch) / 2
    frame = bg.crop((int(l), int(tp), int(l + cw), int(tp + ch))).resize((W, H), Image.Resampling.BICUBIC)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx = W / 2.0

    def GA(c, a):
        return rgba(c, a * go)

    a_line = ease_out((t - 0.25) / 0.9)
    if a_line > 0.01:
        half = U(300) * a_line
        d.rectangle([cx - half, U(700), cx + half, U(700) + U(4)], fill=GA(C_GOLD, 0.85))
    a = ease_out((t - 0.45) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, U(650), "二战题材 · 策略卡牌对战", F(38), GA(C_GOLD, a), tracking=U(10))
    a = ease_out((t - 0.15) / 0.8)
    if a > 0.01:
        dy = (1 - a) * 20
        draw_tracked(d, cx, U(868) + dy, "KARDS 简化版", F(124), GA(C_TEXT, a), tracking=U(6), stroke=1)
    a_ul = ease_out((t - 0.65) / 0.9)
    if a_ul > 0.01:
        half = U(250) * a_ul
        yb = U(988)
        d.rectangle([cx - half, yb, cx + half, yb + U(4)], fill=GA(C_GOLD, 0.95))
        s = U(10)
        d.polygon([(cx, yb - s + U(2)), (cx + s, yb + U(2)), (cx, yb + s + U(2)), (cx - s, yb + U(2))],
                  fill=GA(C_GOLD, a_ul))
    a = ease_out((t - 1.05) / 0.7)
    if a > 0.01:
        dy = (1 - a) * 14
        draw_tracked(d, cx, U(1086) + dy, "262 张卡牌 · 五大战区", F(42), GA(C_TEXT, a), tracking=U(3))
    a = ease_out((t - 1.28) / 0.7)
    if a > 0.01:
        dy = (1 - a) * 14
        draw_tracked(d, cx, U(1160) + dy, "人机与联机对战", F(42), GA(C_TEXT, a), tracking=U(3))
    a = ease_out((t - 1.52) / 0.7)
    if a > 0.01:
        dy = (1 - a) * 12
        draw_tracked(d, cx, U(1240) + dy, "12 场战役 · 休战大厅 · 七套主题 · 三语界面", F(32),
                     GA(C_SUB, a), tracking=U(2))
    a = ease_out((t - 1.85) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, U(1620), "v1.8.1.0  ·  Windows 桌面端", F(28), GA(C_MUTE, a), tracking=U(3))
    return frame, overlay


def render_outro(t):
    dur = S["outro"]["dur"]
    bg = bg_of("debug/shots/hall_v2/hall_04_chat.png", 0.30, 0.46)
    bw, bh = bg.size
    prog = clamp(t / dur)
    z = 1.0 + 0.04 * ease_io(prog)
    cw, ch = W / z, H / z
    l, tp = (bw - cw) / 2, (bh - ch) / 2
    frame = bg.crop((int(l), int(tp), int(l + cw), int(tp + ch))).resize((W, H), Image.Resampling.BICUBIC)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx = W / 2.0

    a = ease_out((t - 0.25) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, U(740), "KARDS 简化版", F(104), rgba(C_TEXT, a), tracking=U(6), stroke=1)
    a_ul = ease_out((t - 0.55) / 0.8)
    if a_ul > 0.01:
        half = U(170) * a_ul
        d.rectangle([cx - half, U(842), cx + half, U(842) + U(4)], fill=rgba(C_GOLD, 0.95))
    a = ease_out((t - 0.8) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, U(922), "免费 · 开源 · Windows 桌面端", F(42), rgba(C_TEXT, a), tracking=U(4))
    a = ease_out((t - 1.1) / 0.6)
    if a > 0.01:
        pw, ph = U(960), U(92)
        py = U(1010)
        d.rounded_rectangle([cx - pw / 2, py, cx + pw / 2, py + ph], radius=int(ph / 2),
                            fill=rgba(C_GOLD, 0.12 * a), outline=rgba(C_GOLD, 0.75 * a), width=2)
        draw_tracked(d, cx, py + ph / 2, "github.com/hello1-UI/Kards-simple-version", F(35),
                     rgba(C_GOLD, a), tracking=U(1))
    a = ease_out((t - 1.5) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, U(1176), "v1.8.1.0  ·  2026-12", F(28), rgba(C_MUTE, a), tracking=U(3))
    # 更新节奏声明（金色）
    a = ease_out((t - 1.8) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, U(1248), "正常情况下只在周六 / 周日更新（北京时间）", F(36),
                     rgba(C_GOLD, 0.94 * a), tracking=U(2))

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
    if t < 0.55:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, ease_io(t / 0.55))
    return img


def make_sheet(paths, out, cols=4, tw=270):
    """把验收帧拼成联系表（竖屏 270×480/格）。"""
    th = int(round(tw * H / W))
    rows = (len(paths) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (10, 12, 15))
    for i, p in enumerate(paths):
        im = Image.open(p).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save(out)


def main():
    if not os.path.exists(WAV):
        raise SystemExit(f"缺少配乐 {WAV}（先跑 debug/make_promo.py 合成）")
    print(f"竖屏 {W}x{H}@{FPS}fps  时长 {TOTAL:.2f}s  （{int(round(TOTAL * FPS))} 帧）")
    qa_times = []
    if STILLS:
        os.makedirs(QA_DIR, exist_ok=True)
        for k in ORDER:
            qa_times.append((k, T_START[k] + min(S[k]["dur"] * 0.56, S[k]["dur"] - 0.6)))
        qa_times.append(("_title_early", 2.2))
        qa_times.append(("_poster", 2.8))

    n_frames = int(round(TOTAL * FPS))
    cmd = [FFFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", WAV,
           "-c:v", "libx264", "-preset", "medium" if FAST else "slow", "-crf", "23" if FAST else "17",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "192k", "-shortest", OUT_MP4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    qa_idx = {int(round(tt * FPS)): name for name, tt in qa_times}
    saved = []
    for i in range(n_frames):
        t = i / FPS
        img = frame_at(t)
        if STILLS and i in qa_idx:
            p = os.path.join(QA_DIR, qa_idx[i] + ".png")
            img.save(p)
            saved.append(p)
            if qa_idx[i] == "_poster":
                img.save(os.path.join(ROOT, "promo", "KARDS_promo_vertical_cover.png"))
        proc.stdin.write(img.tobytes())
        if i % 150 == 0 or i == n_frames - 1:
            el = time.time() - t0
            print(f"  帧 {i + 1}/{n_frames}  ({el:.0f}s, {1000 * el / max(1, i + 1):.0f}ms/帧)", flush=True)
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise SystemExit(f"ffmpeg 失败 rc={rc}")
    print(f"[done] {OUT_MP4}  {os.path.getsize(OUT_MP4) / 1e6:.1f} MB  用时 {time.time() - t0:.0f}s")
    if STILLS and saved:
        sheet = os.path.join(QA_DIR, "_sheet.png")
        make_sheet(saved, sheet)
        print(f"[sheet] {sheet}")


if __name__ == "__main__":
    main()
