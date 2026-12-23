# -*- coding: utf-8 -*-
"""make_promo_long —— 3 分钟完整版宣传片（纯本地渲染，不消耗 AI 额度）。

在 60s 宣传片（debug/make_promo.py）的基础上扩成 180s 长版：
    新增「幕间标题卡」「主题四宫格」「数字一览」三种场景，
    其余场景沿用同一套字幕 / 卡片版面，只换更长的时间轴与更慢的镜头。

用法
    python debug/make_promo_long.py            # 完整渲染 1920×1080@30fps → promo/KARDS_promo_3min.mp4
    python debug/make_promo_long.py --stills   # 额外导出验收帧到 promo/build/qa_long/ 与封面
    python debug/make_promo_long.py --stills-only  # 只导验收帧与封面，不编码视频
    python debug/make_promo_long.py --fast     # 半分辨率快速预览 promo/build/preview_long.mp4
配乐：debug/promo_audio.py 合成 → promo/build/soundtrack_3min.wav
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
STILLS_ONLY = "--stills-only" in sys.argv
STILLS = STILLS or STILLS_ONLY

W, H, FPS = 1920, 1080, 30
if FAST:
    W, H = 960, 540
U = W / 1920.0
FONT_PATH = os.path.join(ROOT, "assets", "fonts", "NotoSansCJKsc-Regular.otf")
BUILD = os.path.join(ROOT, "promo", "build")
OUT_MP4 = os.path.join(ROOT, "promo", "KARDS_promo_3min.mp4" if not FAST else os.path.join(BUILD, "preview_long.mp4"))
WAV = os.path.join(BUILD, "soundtrack_3min.wav")
QA_DIR = os.path.join(BUILD, "qa_long")
FFMPEG = os.path.join(ROOT, "debug", "_tools", "ffmpeg.exe")
TARGET_TOTAL = 180.0

# 与游戏 frontline 主题同源的色板
C_BG = (18, 21, 26)
C_GOLD = (224, 180, 92)
C_GREEN = (111, 191, 115)
C_ACCENT = (100, 160, 226)
C_TEXT = (232, 234, 238)
C_SUB = (168, 176, 186)
C_MUTE = (128, 136, 148)

# ------------------------------------------------------------------ 时间轴
OVERLAP = 0.55
S = {}
ORDER = []


def add(key, dur, **kw):
    kw.update(key=key, dur=dur)
    S[key] = kw
    ORDER.append(key)


# ============================== 序 ==============================
add("title", 6.4)
add("menu", 5.4, img="debug/shots/theme_menu_frontline.png",
    rect=(560, 80, 1290, 897), cap=("left", "序 · 主菜单", "五种玩法\n一个入口",
                                     "联机对战 · 人机练习 · 休闲\n休战大厅 · 战役"))

# ============================== 第一幕 · 走进战场 ==============================
add("ch1", 4.0, kind="chapter", act="第一幕", num="01", title="走进战场",
    sub="262 张卡牌 · 一套原版规则", bg="debug/shots/v3/01_常规.png")
add("battle", 6.2, img="debug/shots/v3/01_常规.png",
    rect=(560, 86, 1290, 887), zoom_to=0.014,
    cap=("left", "01 · 对战棋盘", "还原原版战场",
         "指挥点、前线争夺、五类兵种\n逐卡对齐 KARDS 原版机制"))
add("deploy", 5.0, img="debug/shots/v3/12_部署飞行中.png",
    rect=(560, 86, 1290, 887), zoom_to=0.02,
    cap=("left", "01 · 拖拽部署", "拖出卡牌\n落位即部署",
         "部署令牌飞入落点\n落地冲击环与音效反馈"))
add("illegal", 5.2, img="debug/shots/v3/15_指向_非法.png",
    rect=(560, 86, 1290, 887), zoom_to=0.04, pan=(0.40, 0.40, 0.34, 0.36),
    cap=("left", "01 · 规则校验", "非法目标\n即时拦下",
         "红色箭头标出非法目标\n不合规则的指令不会生效"))
add("attack", 5.2, img="debug/shots/v3/13_指向_攻击.png",
    rect=(560, 86, 1290, 887), zoom_to=0.022, pan=(0.56, 0.54, 0.62, 0.58),
    cap=("left", "01 · 指令与指向", "拖出卡牌\n锁定目标",
         "步兵 · 坦克 · 炮兵 · 轰炸机\n闪击、警卫、协力、士气"))
add("move", 4.8, img="debug/shots/v3/14_指向_机动.png",
    rect=(560, 86, 1290, 887), zoom_to=0.022,
    cap=("left", "01 · 移动与攻击", "步兵二选一\n坦克打完能走",
         "绿色箭头标出合法落点\n非法目标即时提示"))
add("vs", 4.0, img="debug/shots/v3/11_开场_VS.png",
    rect=(560, 86, 1290, 887), zoom_to=0.02, pan=(0.5, 0.5, 0.5, 0.5),
    cap=("left", "01 · 开场对决", "钢铁洪流\n正面碰撞",
         "德国 VS 苏联 —— 开场即高潮"))
add("explode", 4.0, img="debug/shots/v3/05_结算爆炸.png",
    rect=(560, 86, 1290, 887), zoom_to=0.03, pan=(0.42, 0.40, 0.58, 0.58),
    cap=("left", "01 · 结算瞬间", "总部爆炸\n胜负已分",
         "总部血量归零的瞬间\n全场爆破，一锤定音"))
add("victory", 5.0, img="debug/shots/v3/06_结算胜利.png",
    rect=(560, 86, 1290, 887), zoom_to=0.22, pan=(0.5, 0.43, 0.5, 0.40),
    cap=("left", "01 · 战果结算", "击溃敌方总部",
         "两段式结算演出\n先爆破，再弹出战果面板"))

# ============================== 第二幕 · 十二场战役 ==============================
add("ch2", 4.0, kind="chapter", act="第二幕", num="02", title="十二场战役",
    sub="从波兰战役到冲绳战役", bg="promo/build/campaign_zh_fixed.png")
CAM = "promo/build/campaign_zh_fixed.png"
add("campaign", 6.4, img=CAM, rect=(606, 188, 1232, 693), zoom_to=0.026,
    cap=("left", "02 · 战役模式", "12 场\n二战经典战役",
         "任选进攻或防守 · 固定卡组\n对手是 AI"))
add("camp_detail", 4.8, img=CAM, rect=(606, 188, 1232, 693),
    zoom_to=0.34, pan=(0.80, 0.57, 0.885, 0.535),
    cap=("left", "02 · 战役详情", "三块情报\n一目了然",
         "参战国家 · 历史背景 · 历史意义\n以及双方的固定阵容"))
add("camp_fair", 5.2, img=CAM, rect=(606, 188, 1232, 693),
    zoom_to=0.55, pan=(0.50, 0.50, 0.72, 0.88),
    cap=("left", "02 · 公平开局", "固定构成\n每局重洗",
         "双方卡组构成锁定历史配置\n每一局开打前重新洗牌"))

# ============================== 第三幕 · 联机与大厅 ==============================
add("ch3", 4.0, kind="chapter", act="第三幕", num="03", title="联机与大厅",
    sub="从快速匹配到走动式大厅", bg="debug/shots/lobby_pub_double.png")
add("lobby", 5.2, img="debug/shots/lobby_pub_double.png",
    rect=(600, 140, 1210, 898), zoom_to=0.02,
    cap=("left", "03 · 联机对战", "快速匹配\n或邀请码进房",
         "可自建服务器或连主机地址\n快速匹配、建房、邀请码加入"))
HALL = (560, 126, 1290, 806)
add("hall_roam", 5.2, img="debug/shots/hall_v2/hall_01_roam.png",
    rect=HALL, zoom_to=0.022,
    cap=("left", "03 · 休战大厅", "走动式大厅\n像走进房间",
         "移动自己的头像\n与在线玩家面对面"))
add("hall_menu", 4.8, img="debug/shots/hall_v2/hall_02_menu.png",
    rect=HALL, zoom_to=0.03, pan=(0.62, 0.45, 0.68, 0.50),
    cap=("left", "03 · 玩家互动", "点开头像\n就能互动",
         "查看资料 · 私聊 · 邀请对战"))
add("hall_invite", 4.8, img="debug/shots/hall_v2/hall_03_invite.png",
    rect=HALL, zoom_to=0.03, pan=(0.50, 0.42, 0.54, 0.48),
    cap=("left", "03 · 实时约战", "发出邀请\n即刻开局",
         "对方接受后直接进入对战\n无需交换房间号"))
add("hall_chat", 4.6, img="debug/shots/hall_v2/hall_04_chat.png",
    rect=HALL, zoom_to=0.024,
    cap=("left", "03 · 边打边聊", "实时聊天\n边打边聊",
         "大厅里打个招呼\n约好再开一局"))
add("hall_wait", 4.6, img="debug/shots/hall_v2/hall_05_wait.png",
    rect=HALL, zoom_to=0.024,
    cap=("left", "03 · 好友房", "开个房间\n等朋友来",
         "房间内等待与准备\n人齐即开局"))

# ============================== 第四幕 · 个性与成长 ==============================
add("ch4", 4.0, kind="chapter", act="第四幕", num="04", title="个性与成长",
    sub="主题 · 卡面 · 任务 · 段位", bg="debug/shots/theme_menu_frontline.png")
add("gallery", 6.0, kind="gallery",
    cap=("left", "04 · 主题外观", "七套主题\n一键换装",
         "军绿 · 极地 · 沙场 · 日间\n还有钢蓝、冷钢、深夜"),
    items=[("debug/shots/theme_menu_frontline.png", "军绿", (126, 176, 122)),
           ("debug/shots/theme_menu_arctic.png", "极地", (112, 166, 224)),
           ("debug/shots/theme_menu_desert.png", "沙场", (214, 168, 100)),
           ("debug/shots/theme_menu_paper.png", "日间", (206, 202, 190))])
add("theme_cfg", 4.8, img="debug/shots/theme_settings_frontline.png",
    rect=(590, 120, 1240, 886), zoom_to=0.02,
    cap=("left", "04 · 主题切换", "内置主题\n随点随换",
         "主题列表带缩略预览\n点一下立即生效"))
add("uitpl_list", 4.8, img="debug/shots/19_models_list.png",
    rect=(590, 120, 1240, 886), zoom_to=0.022,
    cap=("left", "04 · 自定义模板", "配色模板\n复制就能改",
         "以现有配色为起点\n逐项调色，还能导入导出"))
add("uitpl_edit", 4.8, img="debug/shots/20_model_copy_editor.png",
    rect=(660, 86, 990, 889), zoom_to=0.02,
    cap=("left", "04 · 模板编辑", "二十余项配色\n逐条可调",
         "主色、面板、文字、按钮\n实时预览，一键保存并应用"))
add("shop", 4.6, img="promo/shots/02_shop.png",
    rect=(630, 78, 1155, 910), zoom_to=0.02,
    cap=("left", "04 · 商店与研发", "开卡包\n做战地研发",
         "金币与钻石两种货币\n按自己的节奏收集卡牌"))
add("quests", 4.6, img="promo/shots/03_quests.png",
    rect=(690, 86, 1050, 890), zoom_to=0.02,
    cap=("left", "04 · 每日任务", "每日任务\n打几局就有奖",
         "完成任务领取金币\n攒够了就开一包"))
add("rank", 4.5, img="promo/shots/04_rank.png",
    rect=(680, 86, 1070, 900), zoom_to=0.02,
    cap=("left", "04 · 段位天梯", "段位与天梯\n实力说话",
         "赛季段位与排行榜\n向更高的段位进发"))

# ============================== 第五幕 · 持续进化 ==============================
add("ch5", 4.0, kind="chapter", act="第五幕", num="05", title="持续进化",
    sub="引擎 · 关键词 · 每日内容，一直在更新", bg="debug/shots/ui_v1830/01_menu.png")
add("engine", 5.0, kind="features", bg="debug/shots/ui_v1830/01_menu.png",
    cap=("left", "05 · 引擎升级", "更聪明的 AI\n更快的对局",
         "评分式决策 · 胜率约 67%\n1.9× 提速 · 缓存 · 日志攒批"),
    items=[("智能 AI", "评分式决策取代启发式 · 胜率约 67%"),
           ("五个新关键词", "隐蔽 · 抑制 · 控制 · 情报X · 流亡"),
           ("内核与性能", "卡池 262 张 · bisect 抽样 · 1.9× 提速")])
add("kw_search", 4.6, kind="fitimg", img="debug/shots/ui_v1820/03_keyword_search.png",
    box=(690, 86, 920, 900),
    cap=("left", "05 · 关键词", "34 条关键词\n随时可查",
         "关键词说明窗支持实时搜索\n原版关键词全部落地"))
add("checkin", 4.0, kind="fitimg", img="debug/shots/ui_v1830/02_checkin.png",
    box=(690, 86, 1080, 820),
    cap=("left", "05 · 每日签到", "7 天签到\n奖励逐日递增",
         "60 → 300 金币\n第 7 天额外 +10 钻"))
add("profile", 4.0, kind="fitimg", img="debug/shots/ui_v1830/04_profile_ach.png",
    box=(690, 86, 1080, 820),
    cap=("left", "05 · 成就与记录", "19 个成就\n战绩一目了然",
         "四组成就实时算进度\n最近 30 场自动留档"))
add("deckcode", 4.0, kind="fitimg", img="debug/shots/ui_v1830/07_share.png",
    box=(690, 86, 1080, 820),
    cap=("left", "05 · 卡组分享码", "一行短码\n分享卡组",
         "约 140 字符一键复制\n粘贴整段文字也能导入"))

# ============================== 尾声 · 三语与开源 ==============================
add("ch6", 4.0, kind="chapter", act="尾声", num="06", title="三语与开源",
    sub="中文 · English · 日本語", bg="debug/shots/campaign_en_02_list.png")
add("lang_en", 5.0, img="debug/shots/campaign_en_02_list.png",
    rect=(566, 100, 1280, 853), zoom_to=0.02,
    cap=("left", "05 · 多语言", "中文 · English",
         "一键切换界面语言\n牌名与说明全量翻译"))
add("lang_ja", 5.0, img="debug/shots/campaign_ja_03_detail.png",
    rect=(566, 100, 1280, 853), zoom_to=0.02,
    cap=("left", "05 · 多语言", "日本語にも対応",
         "三语界面\n同一套游戏体验"))
add("numbers", 5.2, kind="numbers",
    tag="06 · 内容一览", head="一个免费开源的桌面卡牌游戏",
    items=[("262", "张卡牌"), ("12", "场战役"), ("34", "条关键词"), ("7", "套主题"), ("3", "种语言")])
add("outro", 9.2)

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

# 让片尾自动补齐到整 180.0s（多出来的时长给片尾定格，观感更稳）
_extra = TARGET_TOTAL - TOTAL
if _extra > -0.01:
    S["outro"]["dur"] += _extra
    TOTAL = T_START["outro"] + S["outro"]["dur"]
else:
    print(f"[warn] 时间轴超出目标 {abs(_extra):.2f}s，请缩短场景")
TOTAL = round(TOTAL, 3)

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


def draw_tracked(draw, cx, cy, text, font, fill, tracking=0.0, stroke=0, anchor="mm"):
    """按字符逐个绘制带字距的文本；anchor 支持 mm / lm（左中）。"""
    widths = [font.getlength(ch) for ch in text]
    tw = sum(widths) + tracking * max(0, len(text) - 1)
    x = cx - tw / 2.0 if anchor == "mm" else cx
    for ch, wd in zip(text, widths):
        draw.text((x, cy), ch, font=font, fill=fill, anchor="lm",
                  stroke_width=stroke, stroke_fill=fill)
        x += wd + tracking


# ------------------------------------------------------------------ 素材预处理
def prepare_assets():
    """中文战役截图来自 v1.7.1.2 修复前的界面（防守按钮错显「扮演 德国」），
    按正式版重绘成「扮演 英国」，另存 promo/build/ 不覆盖原图。"""
    src = os.path.join(ROOT, "promo", "src", "campaign_zh.png")
    dst = os.path.join(ROOT, "promo", "build", "campaign_zh_fixed.png")
    if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
        return dst
    im = Image.open(src).convert("RGB")
    d = ImageDraw.Draw(im)
    d.rectangle([1780, 873, 1826, 903], fill=(65, 77, 88))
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
        rx, ry, rw, rh = [int(round(v * U)) for v in (rx, ry, rw, rh)]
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
    return a * o, (1 - o)


def draw_caption_left(draw, sc, t, dur, x, ymid, maxw, delay=0.0, go=1.0):
    style, tag, title, sub = sc["cap"]
    ft, fttl, fsub = F(26), F(58), F(30)
    ttl_lines = wrap(title, fttl, maxw)
    sub_lines = wrap(sub, fsub, maxw - 6)
    LH_T, LH_S = int(fsub.size * 1.62), int(fsub.size * 1.62)
    LH_TTL = int(fttl.size * 1.28)
    h_tag, g1, g2, g3, line_h = int(ft.size * 1.4), 26, 30, 26, 5
    total = h_tag + g1 + LH_TTL * len(ttl_lines) + g2 + line_h + g3 + LH_S * len(sub_lines)
    y = ymid - total / 2.0
    tt = t - delay

    a, out = _alpha(tt, dur - delay, CAP_IN["tag"])
    a *= go
    if a > 0.003:
        draw.text((x, y + 12 * out), tag, font=ft, fill=rgba(C_GOLD, a))
    y += h_tag + g1

    a, out = _alpha(tt, dur - delay, CAP_IN["title"])
    a *= go
    for ln in ttl_lines:
        if a > 0.003:
            draw.text((x - 2, y + (1 - ease_out((tt - CAP_IN["title"]) / 0.42)) * 26 + 10 * out),
                      ln, font=fttl, fill=rgba(C_TEXT, a), stroke_width=1, stroke_fill=rgba(C_TEXT, a))
        y += LH_TTL
    y += g2 - 12
    a, out = _alpha(tt, dur - delay, CAP_IN["line"])
    a *= go
    if a > 0.003:
        lw = int(maxw * 0.24 * ease_out((tt - CAP_IN["line"]) / 0.55))
        draw.rectangle([x, y, x + lw, y + line_h - 1], fill=rgba(C_GOLD, a))
    y += line_h + g3 - 8
    a, out = _alpha(tt, dur - delay, CAP_IN["sub"])
    a *= go
    for ln in sub_lines:
        if a > 0.003:
            draw.text((x, y + (1 - ease_out((tt - CAP_IN["sub"]) / 0.42)) * 14 + 8 * out),
                      ln, font=fsub, fill=rgba(C_SUB, a))
        y += LH_S


# ------------------------------------------------------------------ 卡片场景
def render_card_scene(key, t):
    sc = S[key]
    dur = sc["dur"]
    p = prep_scene(key)
    src = sc["_src"]
    x0, y0, w, h = sc["_rect"]
    prog = clamp(t / dur)
    # 背景慢速平移
    bg = p["bg"]
    bw, bh = bg.size
    ox = int((bw - W) / 2 + (prog - 0.5) * 70)
    oy = int((bh - H) / 2 + (prog - 0.5) * 44)
    frame = bg.crop((ox, oy, ox + W, oy + H))
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    e = ease_io(prog)
    z = 1.0 + sc.get("zoom_to", 0.075) * e
    scale = max(w / src.width, h / src.height) * z
    rw, rh = w / scale, h / scale
    px = sc.get("pan", (0.5, 0.5, 0.5, 0.5))
    cx = (px[0] + (px[2] - px[0]) * e) * src.width
    cy = (px[1] + (px[3] - px[1]) * e) * src.height
    left = min(max(0.0, cx - rw / 2), src.width - rw)
    top = min(max(0.0, cy - rh / 2), src.height - rh)
    region = src.crop((int(round(left)), int(round(top)),
                       int(round(left + rw)), int(round(top + rh)))).resize((w, h), Image.Resampling.LANCZOS)
    smask, pad = p["shadow"]
    frame.paste((0, 0, 0), (x0 - pad, y0 - pad + int(round(20 * U))), smask)
    frame.paste(region, (x0, y0), p["mask"])
    d = ImageDraw.Draw(overlay)
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=20, outline=(255, 255, 255, 40), width=2)
    d.rounded_rectangle([x0 + 1, y0 + 1, x0 + w - 2, y0 + h - 2], radius=19, outline=(0, 0, 0, 60), width=1)

    go = clamp((dur - 0.42 - t) / 0.32)
    draw_caption_left(d, sc, t, dur, x=int(88 * U), ymid=H * 0.5, maxw=int(436 * U), go=go)
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


# ------------------------------------------------------------------ 标题 / 片尾 / 幕间
_TITLE_BG = {}


def title_bg(img_path, brightness=0.34, tint=0.34):
    key = (img_path, brightness, tint)
    if key not in _TITLE_BG:
        src = Image.open(img_path).convert("RGB")
        _TITLE_BG[key] = make_bg(src, brightness=brightness, tint=tint, blur_small=14)
    return _TITLE_BG[key]


def zoom_bg_frame(bg, prog, zmax=0.05):
    bw, bh = bg.size
    z = 1.0 + zmax * ease_io(prog)
    cw, ch = W / z, H / z
    l, tp = (bw - cw) / 2, (bh - ch) / 2
    return bg.crop((int(l), int(tp), int(l + cw), int(tp + ch))).resize((W, H), Image.Resampling.BICUBIC)


def render_title(t):
    dur = S["title"]["dur"]
    go = clamp((dur - 0.50 - t) / 0.45)
    bg = title_bg("debug/shots/v3/01_常规.png", brightness=0.40, tint=0.38)
    frame = zoom_bg_frame(bg, clamp(t / dur), 0.05)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx = W / 2.0

    def GA(c, a):
        return rgba(c, a * go)

    a_line = ease_out((t - 0.25) / 0.9)
    if a_line > 0.01:
        half = 340 * U * a_line
        d.rectangle([cx - half, 286 * U, cx + half, 289 * U], fill=GA(C_GOLD, 0.85))
    a = ease_out((t - 0.45) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 252 * U, "二战题材 · 策略卡牌对战", F(34), GA(C_GOLD, a), tracking=10 * U)
    a = ease_out((t - 0.15) / 0.8)
    if a > 0.01:
        dy = (1 - a) * 20 * U
        draw_tracked(d, cx, 468 * U + dy, "KARDS 简化版", F(148), GA(C_TEXT, a), tracking=8 * U, stroke=2)
    a_ul = ease_out((t - 0.65) / 0.9)
    if a_ul > 0.01:
        half = 270 * U * a_ul
        yb = 580 * U
        d.rectangle([cx - half, yb, cx + half, yb + 4 * U], fill=GA(C_GOLD, 0.95))
        s = 9 * U
        d.polygon([(cx, yb - s + 2 * U), (cx + s, yb + 2 * U), (cx, yb + s + 2 * U), (cx - s, yb + 2 * U)],
                  fill=GA(C_GOLD, a_ul))
    a = ease_out((t - 1.05) / 0.7)
    if a > 0.01:
        dy = (1 - a) * 14 * U
        draw_tracked(d, cx, 660 * U + dy, "262 张卡牌 · 五大战区 · 人机与联机对战", F(36), GA(C_TEXT, a), tracking=2 * U)
    a = ease_out((t - 1.40) / 0.7)
    if a > 0.01:
        dy = (1 - a) * 12 * U
        draw_tracked(d, cx, 724 * U + dy, "12 场战役 · 休战大厅 · 七套主题 · 三语界面", F(30), GA(C_SUB, a), tracking=2 * U)
    # 长版徽标药丸
    a = ease_out((t - 1.85) / 0.6)
    if a > 0.01:
        pw, ph = 400 * U, 62 * U
        py = 800 * U
        d.rounded_rectangle([cx - pw / 2, py, cx + pw / 2, py + ph], radius=int(ph / 2),
                            fill=rgba(C_GOLD, 0.10 * a * go), outline=rgba(C_GOLD, 0.70 * a * go), width=2)
        draw_tracked(d, cx, py + ph / 2, "3 分钟完整版", F(30), GA(C_GOLD, a), tracking=6 * U)
    a = ease_out((t - 2.25) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 968 * U, "v1.8.2.1  ·  Windows 桌面端  ·  完整介绍", F(24), GA(C_MUTE, a), tracking=3 * U)
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


def render_chapter(key, t):
    sc = S[key]
    dur = sc["dur"]
    bg = title_bg(sc["bg"], brightness=0.30, tint=0.52)
    frame = zoom_bg_frame(bg, clamp(t / dur), 0.055)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx = W / 2.0
    go = clamp((dur - 0.50 - t) / 0.45)     # 交叉淡化前先把文字淡完

    # 右侧巨大场次号（金色幽灵字）
    a_g = ease_out((t - 0.15) / 1.1) * go
    if a_g > 0.01:
        gx = cx + 430 * U + (1 - ease_out((t - 0.15) / 1.2)) * 40 * U
        d.text((gx, H * 0.515), sc["num"], font=F(470), fill=rgba(C_GOLD, 0.085 * a_g), anchor="mm")
        # 细金圈环绕
        rr = 250 * U
        d.ellipse([gx - rr, H * 0.515 - rr, gx + rr, H * 0.515 + rr],
                  outline=rgba(C_GOLD, 0.16 * a_g), width=2)

    # 左侧文字组（左对齐，留白版式）
    x = 150 * U
    a = ease_out((t - 0.20) / 0.55) * go
    if a > 0.01:
        draw_tracked(d, x, 372 * U, sc["act"], F(36), rgba(C_GOLD, a), tracking=16 * U, anchor="lm")
        lw = 96 * U * ease_out((t - 0.32) / 0.6)
        d.rectangle([x, 410 * U, x + lw, 414 * U], fill=rgba(C_GOLD, 0.9 * a))
    a = ease_out((t - 0.34) / 0.70) * go
    if a > 0.01:
        dy = (1 - ease_out((t - 0.34) / 0.70)) * 30 * U
        draw_tracked(d, x - 3, 512 * U + dy, sc["title"], F(112), rgba(C_TEXT, a), tracking=10 * U, stroke=2, anchor="lm")
    a = ease_out((t - 0.60) / 0.65) * go
    if a > 0.01:
        dy = (1 - ease_out((t - 0.60) / 0.65)) * 16 * U
        draw_tracked(d, x, 632 * U + dy, sc["sub"], F(38), rgba(C_SUB, a), tracking=4 * U, anchor="lm")
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


def render_gallery(key, t):
    sc = S[key]
    dur = sc["dur"]
    x0, y0, rw, rh, gap = 556 * U, 88 * U, 1310 * U, 904 * U, 26 * U
    cw, ch = int((rw - gap) / 2), int((rh - gap) / 2)
    prog = clamp(t / dur)
    bg = title_bg(sc["items"][0][0], brightness=0.30, tint=0.46)
    frame = zoom_bg_frame(bg, prog, 0.05)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    mask_full = rounded_mask(cw, ch, 18)
    sh, pad = card_shadow(cw, ch, radius=18)
    go = clamp((dur - 0.42 - t) / 0.32)

    for i, (img, label, accent) in enumerate(sc["items"]):
        delay = 0.16 + 0.13 * i
        p = ease_out((t - delay) / 0.62)
        if p <= 0.004:
            continue
        a = p * go
        dx = (i % 2) * (cw + gap)
        dy = (i // 2) * (ch + gap) + (1 - p) * 40 * U
        x, y = int(round(x0 + dx)), int(round(y0 + dy))
        # 阴影
        sm = sh if a > 0.85 else sh.point(lambda v, a=a: int(v * a))
        frame.paste((0, 0, 0), (x - pad, y - pad + int(round(18 * U))), sm)
        # 画面（入场后极缓慢推近）
        src = Image.open(img).convert("RGB")
        big = fit_cover(src, int(cw * 1.04), int(ch * 1.04))
        z = 1.0 + 0.032 * ease_io(clamp((t - delay) / max(0.1, dur - delay)))
        zw, zh = int(round(cw * 1.04 / z)), int(round(ch * 1.04 / z))
        l, tp = (big.width - zw) // 2, (big.height - zh) // 2
        tile = big.crop((l, tp, l + zw, tp + zh)).resize((cw, ch), Image.Resampling.BILINEAR).convert("RGBA")
        if a < 0.995:
            tile.putalpha(mask_full.point(lambda v, a=a: int(v * a)))
            overlay.alpha_composite(tile, (x, y))
        else:
            overlay.paste(tile, (x, y), mask_full)
        # 描边 + 左下角标签胶囊
        d.rounded_rectangle([x, y, x + cw - 1, y + ch - 1], radius=18,
                            outline=rgba(accent, 0.62 * a), width=2)
        f = F(28)
        tw = f.getlength(label)
        pw, ph = int(tw + 62 * U), int(46 * U)
        px, py = x + 16 * U, y + ch - 16 * U - ph
        d.rounded_rectangle([px, py, px + pw, py + ph], radius=int(ph / 2),
                            fill=(10, 12, 16, int(205 * a)), outline=rgba(accent, 0.75 * a), width=2)
        r = 7 * U
        d.ellipse([px + 16 * U, py + ph / 2 - r, px + 16 * U + 2 * r, py + ph / 2 + r], fill=rgba(accent, a))
        d.text((px + 16 * U + 2 * r + 12 * U, py + ph / 2), label, font=f, fill=rgba(C_TEXT, a), anchor="lm")

    draw_caption_left(d, sc, t, dur, x=int(88 * U), ymid=H * 0.5, maxw=int(420 * U), go=go)
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


def render_numbers(key, t):
    sc = S[key]
    dur = sc["dur"]
    bg = title_bg("debug/shots/theme_menu_frontline.png", brightness=0.26, tint=0.56)
    frame = zoom_bg_frame(bg, clamp(t / dur), 0.05)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx = W / 2.0
    go = clamp((dur - 0.50 - t) / 0.45)

    a = ease_out((t - 0.15) / 0.55) * go
    if a > 0.01:
        draw_tracked(d, cx, 250 * U, sc["tag"], F(30), rgba(C_GOLD, a), tracking=10 * U)
    a = ease_out((t - 0.30) / 0.65) * go
    if a > 0.01:
        dy = (1 - ease_out((t - 0.30) / 0.65)) * 22 * U
        draw_tracked(d, cx, 344 * U + dy, sc["head"], F(64), rgba(C_TEXT, a), tracking=6 * U, stroke=1)
    a = ease_out((t - 0.52) / 0.8) * go
    if a > 0.01:
        half = 300 * U * ease_out((t - 0.52) / 0.8)
        d.rectangle([cx - half, 424 * U, cx + half, 427 * U], fill=rgba(C_GOLD, 0.9 * a))

    items = sc["items"]
    n = len(items)
    colw = 316 * U
    x_start = cx - colw * (n - 1) / 2.0
    y_val, y_lab = 590 * U, 704 * U
    for i, (val, lab) in enumerate(items):
        t0 = 0.62 + 0.13 * i
        a = ease_out((t - t0) / 0.6) * go
        if a <= 0.01:
            continue
        dy = (1 - ease_out((t - t0) / 0.6)) * 26 * U
        x = x_start + i * colw
        d.text((x, y_val + dy), val, font=F(132), fill=rgba(C_GOLD, a), anchor="mm",
               stroke_width=1, stroke_fill=rgba(C_GOLD, a))
        d.text((x, y_lab + dy * 0.5), lab, font=F(32), fill=rgba(C_SUB, a), anchor="mm")
        if i > 0:
            xd = x - colw / 2.0
            al = ease_out((t - t0 + 0.05) / 0.5) * go
            yh = 110 * U * al
            d.rectangle([xd - 1 * U, y_val - yh, xd + 1 * U, y_val + yh], fill=rgba(C_MUTE, 0.45 * al))

    a = ease_out((t - 1.45) / 0.7) * go
    if a > 0.01:
        pw, ph = 760 * U, 70 * U
        py = 820 * U
        d.rounded_rectangle([cx - pw / 2, py, cx + pw / 2, py + ph], radius=int(ph / 2),
                            fill=rgba(C_GOLD, 0.09 * a), outline=rgba(C_GOLD, 0.65 * a), width=2)
        draw_tracked(d, cx, py + ph / 2, "免费 · 开源 · Windows 桌面端 · 三语界面", F(32), rgba(C_GOLD, a), tracking=3 * U)
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


def render_features(key, t):
    """功能要点：左侧字幕 + 右侧三条要点卡片（依次入场）。"""
    sc = S[key]
    dur = sc["dur"]
    bg = title_bg(sc.get("bg", "debug/shots/v3/01_常规.png"), brightness=0.28, tint=0.50)
    frame = zoom_bg_frame(bg, clamp(t / dur), 0.05)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    go = clamp((dur - 0.42 - t) / 0.32)

    items = sc["items"]
    n = len(items)
    x0, w = 690 * U, 1060 * U
    h, gap = 150 * U, 36 * U
    total = n * h + (n - 1) * gap
    y0 = (H - total) / 2
    for i, (title, sub) in enumerate(items):
        p = ease_out((t - 0.52 - i * 0.24) / 0.55)
        if p <= 0.004:
            continue
        a = p * go
        x = x0 + (1 - p) * 46 * U
        y = y0 + i * (h + gap)
        d.rounded_rectangle([x, y, x + w, y + h], radius=int(18 * U),
                            fill=(22, 26, 34, int(228 * a)),
                            outline=rgba(C_GOLD, 0.42 * a), width=2)
        cx, cy, r = x + 74 * U, y + h / 2, 34 * U
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=rgba(C_GOLD, 0.14 * a),
                  outline=rgba(C_GOLD, 0.9 * a), width=2)
        d.text((cx, cy - 2 * U), str(i + 1), font=F(30), fill=rgba(C_GOLD, a), anchor="mm")
        d.text((x + 134 * U, y + 46 * U), title, font=F(42), fill=rgba(C_TEXT, a), anchor="lm")
        d.text((x + 134 * U, y + 104 * U), sub, font=F(28), fill=rgba(C_SUB, a), anchor="lm")

    draw_caption_left(d, sc, t, dur, x=int(88 * U), ymid=H * 0.5, maxw=int(436 * U), go=go)
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


def render_fitimg(key, t):
    """完整显示截图（不裁切）：等比缩放居中于 box + 圆角 + 阴影，左侧字幕。"""
    sc = S[key]
    dur = sc["dur"]
    src = Image.open(sc["img"]).convert("RGB")
    bg = make_bg(src, brightness=0.34, tint=0.40)
    prog = clamp(t / dur)
    bw, bh = bg.size
    ox = int((bw - W) / 2 + (prog - 0.5) * 60)
    oy = int((bh - H) / 2 + (prog - 0.5) * 40)
    frame = bg.crop((ox, oy, ox + W, oy + H))
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    bx, by, bwid, bhei = [int(round(v * U)) for v in sc["box"]]
    e = ease_io(prog)
    z = 1.0 + sc.get("zoom_to", 0.03) * e
    scale = min(bwid / src.width, bhei / src.height) * z
    tw_, th_ = int(round(src.width * scale)), int(round(src.height * scale))
    x0 = bx + (bwid - tw_) // 2
    y0 = by + (bhei - th_) // 2
    region = src.resize((tw_, th_), Image.Resampling.LANCZOS)
    m = rounded_mask(tw_, th_, 20)
    sh, pad = card_shadow(tw_, th_, radius=20)
    frame.paste((0, 0, 0), (x0 - pad, y0 - pad + int(round(18 * U))), sh)
    frame.paste(region, (x0, y0), m)
    d = ImageDraw.Draw(overlay)
    d.rounded_rectangle([x0, y0, x0 + tw_ - 1, y0 + th_ - 1], radius=20,
                        outline=rgba(C_GOLD, 0.26), width=2)
    go = clamp((dur - 0.42 - t) / 0.32)
    draw_caption_left(d, sc, t, dur, x=int(88 * U), ymid=H * 0.5, maxw=int(436 * U), go=go)
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


def render_outro(t):
    dur = S["outro"]["dur"]
    bg = title_bg("debug/shots/hall_v2/hall_04_chat.png", brightness=0.30, tint=0.45)
    frame = zoom_bg_frame(bg, clamp(t / dur), 0.04)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx = W / 2.0

    a = ease_out((t - 0.25) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 330 * U, "KARDS 简化版", F(104), rgba(C_TEXT, a), tracking=6 * U, stroke=2)
    a_ul = ease_out((t - 0.55) / 0.8)
    if a_ul > 0.01:
        half = 170 * U * a_ul
        d.rectangle([cx - half, 416 * U, cx + half, 419 * U], fill=rgba(C_GOLD, 0.95))
    a = ease_out((t - 0.8) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 492 * U, "免费 · 开源 · Windows 桌面端", F(40), rgba(C_TEXT, a), tracking=4 * U)
    a = ease_out((t - 1.05) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 560 * U, "262 张卡牌 · 12 场战役 · 34 条关键词 · 3 种语言", F(30), rgba(C_SUB, a), tracking=2 * U)
    a = ease_out((t - 1.35) / 0.6)
    if a > 0.01:
        pw, ph = 820 * U, 88 * U
        py = 640 * U
        d.rounded_rectangle([cx - pw / 2, py, cx + pw / 2, py + ph], radius=int(ph / 2),
                            fill=rgba(C_GOLD, 0.12 * a), outline=rgba(C_GOLD, 0.75 * a), width=2)
        draw_tracked(d, cx, py + ph / 2, "github.com/hello1-UI/Kards-simple-version", F(33),
                     rgba(C_GOLD, a), tracking=1 * U)
    a = ease_out((t - 1.75) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 808 * U, "v1.8.2.1  ·  2026-12  ·  3 分钟完整版", F(26), rgba(C_MUTE, a), tracking=3 * U)
    # 更新节奏声明（金色，位于版本号下方）
    a = ease_out((t - 2.05) / 0.6)
    if a > 0.01:
        draw_tracked(d, cx, 874 * U, "正常情况下只在周六 / 周日更新（北京时间）", F(30),
                     rgba(C_GOLD, 0.94 * a), tracking=2 * U)

    fade = clamp((dur - t) / 1.3)
    if fade < 1.0:
        d.rectangle([0, 0, W, H], fill=(0, 0, 0, int(255 * (1 - fade))))
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


# ------------------------------------------------------------------ 帧合成
RENDERERS = {
    "title": render_title,
    "outro": render_outro,
    "gallery": render_gallery,
    "numbers": render_numbers,
    "features": render_features,
    "fitimg": render_fitimg,
}
RENDERERS_BY_KEY = ("title", "outro")


def render_scene(key, t):
    kind = S[key].get("kind")
    if kind == "chapter":
        return render_chapter(key, t)
    if kind in ("gallery", "numbers", "features", "fitimg"):
        return RENDERERS[kind](key, t)
    if key in RENDERERS_BY_KEY:
        return RENDERERS[key](t)
    return render_card_scene(key, t)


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
        img = Image.blend(render_scene(k1, t - s1), render_scene(k2, t - s2), w)
    if t < 0.55:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, ease_io(t / 0.55))
    return img


# ------------------------------------------------------------------ 音频
def build_audio():
    chapters = [k for k in ORDER if S[k].get("kind") == "chapter"]
    booms = [0.3, T_START["menu"] + 0.05, T_START["battle"] + 0.05, T_START["campaign"] + 0.05,
             T_START["numbers"] + 0.05, T_START["outro"] + 0.10]
    for k in chapters:
        booms.append(T_START[k] + 0.05)
    braams = [0.2, T_START["ch1"] + 0.05, T_START["ch4"] + 0.05, T_START["outro"] + 0.05]
    risers = [(max(0.0, T_START["menu"] - 1.55), 1.6),
              (T_START["battle"] - 1.6, 1.6),
              (T_START["outro"] - 1.8, 1.8)]
    for k in chapters:
        risers.append((max(0.0, T_START[k] - 1.5), 1.5))
    risers.append((max(0.0, T_START["numbers"] - 1.5), 1.5))
    cues = {
        "booms": booms,
        "braams": braams,
        "whooshes": [max(0.0, T_START[k] - 0.05) for k in ORDER[1:]],
        "risers": risers,
    }
    t0 = time.time()
    buf = PA.build_score(TOTAL, MUSIC_START, MUSIC_END, cues)
    os.makedirs(os.path.dirname(WAV), exist_ok=True)
    PA.write_wav(buf, WAV)
    PA.rms_report(buf, step=10.0)
    print(f"[audio] {TOTAL:.2f}s 配乐合成完成（{time.time() - t0:.1f}s）-> {WAV}", flush=True)


# ------------------------------------------------------------------ 主流程
def main():
    print("场景时间轴：")
    for k in ORDER:
        tag = S[k].get("kind", "card")
        print(f"  {T_START[k]:7.2f} - {T_START[k] + S[k]['dur']:7.2f}  {k:12s} [{tag}]")
    n_frames = int(round(TOTAL * FPS))
    print(f"  总时长 {TOTAL:.2f}s  ({n_frames} 帧 @ {FPS}fps, {W}x{H})", flush=True)
    prepare_assets()
    if not STILLS_ONLY:
        build_audio()

    qa_times = []
    if STILLS:
        os.makedirs(QA_DIR, exist_ok=True)
        for k in ORDER:
            d = S[k]["dur"]
            if S[k].get("kind") == "gallery":
                qa_times.append((k, T_START[k] + d - 0.75))
            elif S[k].get("kind") == "numbers":
                qa_times.append((k, T_START[k] + d - 0.75))
            else:
                qa_times.append((k, T_START[k] + min(d * 0.56, d - 0.6)))
        qa_times.append(("_title_early", 1.1))
        qa_times.append(("_poster", 2.8))
        qa_times.append(("_chapterA", T_START["ch1"] + 2.0))

    if STILLS_ONLY:
        os.makedirs(QA_DIR, exist_ok=True)
        for name, tt in qa_times:
            img = frame_at(tt)
            p = os.path.join(QA_DIR, name + ".png")
            img.save(p)
            if name == "_poster":
                img.save(os.path.join(ROOT, "promo", "KARDS_promo_3min_cover.png"))
        print(f"[stills-only] 验收帧 {len(qa_times)} 张 -> {QA_DIR}")
        return

    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", WAV,
           "-c:v", "libx264", "-preset", "veryfast" if FAST else "slow", "-crf", "23" if FAST else "17",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "192k", "-shortest", OUT_MP4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    qa_idx = {}
    for name, tt in qa_times:
        idx = min(n_frames - 1, int(round(tt * FPS)))
        qa_idx[idx] = name
    for i in range(n_frames):
        t = i / FPS
        img = frame_at(t)
        if STILLS and i in qa_idx:
            p = os.path.join(QA_DIR, qa_idx[i] + ".png")
            img.save(p)
            if qa_idx[i] == "_poster":
                img.save(os.path.join(ROOT, "promo", "KARDS_promo_3min_cover.png"))
        proc.stdin.write(img.tobytes())
        if i % 300 == 0 or i == n_frames - 1:
            el = time.time() - t0
            print(f"  帧 {i + 1}/{n_frames}  ({el:.0f}s, {1000 * el / max(1, i + 1):.0f}ms/帧)", flush=True)
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise SystemExit(f"ffmpeg 失败 rc={rc}")
    print(f"[done] {OUT_MP4}  {os.path.getsize(OUT_MP4) / 1e6:.1f} MB  用时 {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
