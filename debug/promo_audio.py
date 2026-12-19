# -*- coding: utf-8 -*-
"""promo_audio —— 宣传片原创配乐合成（纯 numpy，无第三方素材）。

设计
    100 BPM，D 小调，4/4；和声进行 Dm – Bb – F – C。
    音色全部用加法合成 / 噪声包络搭出来：
      pad（弦乐铺底）· pluck（拨弦断奏）· kick / taiko / snare / hat（打击）
      braam（铜管重音）· riser（上升气流）· whoosh（转场风）· boom（落点冲击）
    最后过一遍卷积混响（噪声衰减 IR）并整体限幅。

用法
    from promo_audio import build_score, write_wav
    mix = build_score(total_sec, start_groove=4.65, end_groove=52.65, cues={...})
    write_wav(mix, "promo/build/soundtrack.wav")
"""
import wave

import numpy as np

SR = 44100


def m2f(m):
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


# ------------------------------------------------------------------ 基础工具
def _t(dur):
    return np.arange(int(dur * SR), dtype=np.float64) / SR


def _add(buf, start, x, gain=1.0, pan=0.0):
    """把单声道 x 以 equal-power pan 叠加到立体声 buf。"""
    i0 = int(round(start * SR))
    if i0 >= buf.shape[0] or i0 + len(x) <= 0:
        return
    if i0 < 0:
        x = x[-i0:]
        i0 = 0
    n = min(len(x), buf.shape[0] - i0)
    if n <= 0:
        return
    x = x[:n] * gain
    th = (pan + 1.0) * 0.25 * np.pi
    buf[i0:i0 + n, 0] += x * np.cos(th)
    buf[i0:i0 + n, 1] += x * np.sin(th)


def _saw_add(f, dur, harmonics=7, bright_decay=0.0, detune=0.004, phase_rng=None):
    """带限锯齿（加法合成），可选亮度随时间的衰减（bright_decay 越大衰减越快）。"""
    t = _t(dur)
    out = np.zeros_like(t)
    for d in (-detune, detune):
        fv = f * (1.0 + d)
        for k in range(1, harmonics + 1):
            if fv * k > SR * 0.45:
                break
            ph = (phase_rng.uniform(0, 2 * np.pi) if phase_rng is not None else 0.0)
            amp = 1.0 / k
            if bright_decay > 0:
                amp = amp * np.exp(-t * bright_decay * (k - 1))
            out += amp * np.sin(2 * np.pi * fv * k * t + ph)
    return out * 0.5


def _env(t, a=0.01, d=0.2, s=0.0, r=0.2, sustain_level=0.6, hold=None):
    """ADSR 简化包络（hold 为 sustain 段时长，None=自动填满）。"""
    n = len(t)
    e = np.zeros(n)
    ia, id_, ir = int(a * SR), int(d * SR), int(r * SR)
    ia = min(ia, n)
    e[:ia] = np.linspace(0, 1, ia) if ia else 1
    if hold is None:
        hold = max(0.0, (n - ia - id_ - ir) / SR)
    ih = int(hold * SR)
    i1 = min(n, ia + id_)
    if i1 > ia:
        e[ia:i1] = np.linspace(1, sustain_level, i1 - ia)
    i2 = min(n, i1 + ih)
    if i2 > i1:
        e[i1:i2] = sustain_level
    if n > i2 and ir > 0:
        e[i2:n] = np.linspace(sustain_level, 0, n - i2)
    return e


# ------------------------------------------------------------------ 乐器
def kick(amp=1.0):
    t = _t(0.42)
    f = 46 + 120 * np.exp(-t * 34)
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t * 10.5)
    click = np.random.default_rng(1).normal(0, 1, len(t)) * np.exp(-t * 380) * 0.25
    return (body + click) * amp


def taiko(amp=1.0, seed=0):
    t = _t(0.55)
    f = 54 + 46 * np.exp(-t * 22)
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t * 7.5)
    rng = np.random.default_rng(seed + 7)
    n = rng.normal(0, 1, len(t))
    # 简单低通噪声：移动平均
    w = 24
    thump = np.convolve(n, np.ones(w) / w, mode="same") * np.exp(-t * 26) * 1.6
    return (body + thump) * amp


def snare(amp=1.0, seed=0):
    t = _t(0.26)
    rng = np.random.default_rng(seed + 11)
    n = rng.normal(0, 1, len(t))
    noise = (n - np.convolve(n, np.ones(4) / 4, mode="same")) * np.exp(-t * 26)
    tone = np.sin(2 * np.pi * 185 * t) * np.exp(-t * 32) * 0.55
    return (noise * 0.8 + tone) * amp


def hat(amp=1.0, open_=False, seed=0):
    t = _t(0.16 if open_ else 0.06)
    rng = np.random.default_rng(seed + 3)
    n = rng.normal(0, 1, len(t))
    hp = n - np.convolve(n, np.ones(3) / 3, mode="same")
    return hp * np.exp(-t * (16 if open_ else 85)) * amp


def pluck(freq, dur=0.42, amp=1.0, harmonics=6, decay=11.0, seed=0):
    t = _t(dur)
    rng = np.random.default_rng(seed)
    out = np.zeros_like(t)
    for k in range(1, harmonics + 1):
        if freq * k > SR * 0.42:
            break
        out += (1.0 / k) * np.sin(2 * np.pi * freq * k * t + rng.uniform(0, 0.6)) * np.exp(-t * decay * (0.7 + 0.22 * k))
    atk = np.minimum(1.0, t / 0.004)
    return out * atk * amp


def pad_chord(notes, dur, amp=1.0, harmonics=7, seed=0):
    rng = np.random.default_rng(seed)
    t = _t(dur)
    out = np.zeros_like(t)
    for m in notes:
        f = m2f(m)
        for det in (-0.006, 0.0, 0.006):
            fv = f * (1 + det)
            for k in range(1, harmonics + 1):
                if fv * k > SR * 0.40:
                    break
                out += (1.0 / (k ** 1.15)) * np.sin(
                    2 * np.pi * fv * k * t + rng.uniform(0, 2 * np.pi))
    # 缓慢起伏 + 首尾淡入淡出
    lfo = 0.86 + 0.14 * np.sin(2 * np.pi * 0.21 * t + rng.uniform(0, 6.28))
    a = int(min(0.9, dur * 0.25) * SR)
    r = int(min(0.9, dur * 0.25) * SR)
    e = np.ones_like(t)
    if a:
        e[:a] = np.linspace(0, 1, a) ** 1.4
    if r:
        e[-r:] = np.linspace(1, 0, r) ** 1.4
    return out * lfo * e * amp / max(1, len(notes))


def braam(root_midi, dur=3.2, amp=1.0, seed=0):
    """铜管重音：根音+低八度，锯齿叠加 + tanh 饱和，亮度随时间衰减。"""
    rng = np.random.default_rng(seed)
    t = _t(dur)
    f = m2f(root_midi)
    out = np.zeros_like(t)
    for mult, g in ((1.0, 1.0), (0.5, 0.7), (1.004, 0.6), (1.5, 0.35)):
        fv = f * mult
        for k in range(1, 14):
            if fv * k > SR * 0.42:
                break
            out += g * (1.0 / k) * np.sin(2 * np.pi * fv * k * t + rng.uniform(0, 6.28)) * np.exp(-t * 0.55 * (k - 1))
    env = np.minimum(1.0, t / 0.05) * np.exp(-t * 1.05)
    return np.tanh(out * env * 1.6) * amp * 0.55


def boom(amp=1.0, dur=1.8):
    t = _t(dur)
    f = 38 + 42 * np.exp(-t * 9)
    ph = 2 * np.pi * np.cumsum(f) / SR
    sub = np.sin(ph) * np.exp(-t * 3.2)
    rng = np.random.default_rng(5)
    n = rng.normal(0, 1, len(t))
    burst = np.convolve(n, np.ones(10) / 10, mode="same") * np.exp(-t * 14) * 0.8
    return (sub * 1.0 + burst * 0.5) * amp


def riser(dur=1.8, amp=1.0, seed=0):
    """上升噪声：幅度线性爬升，同时用"越来越宽的移动平均相减"让高频成分变亮。"""
    rng = np.random.default_rng(seed + 21)
    n = int(dur * SR)
    x = rng.normal(0, 1, n)
    t = np.arange(n) / SR
    # 两段不同平滑窗口相减 → 带通噪声；窗宽随时间收窄 = 中心频率上升
    out = np.zeros(n)
    seg = max(1, n // 12)
    for i in range(12):
        a, b = i * seg, min(n, (i + 1) * seg)
        w = 40 - int(36 * (i / 11.0))          # 40 → 4 采样
        sm = np.convolve(x[max(0, a - w):b], np.ones(w) / w, mode="same")
        sm = sm[a - max(0, a - w): a - max(0, a - w) + (b - a)]
        out[a:b] = x[a:b] - sm
    env = (t / dur) ** 2.4
    return out * env * amp


def whoosh(dur=0.62, amp=1.0, seed=0):
    rng = np.random.default_rng(seed + 31)
    n = int(dur * SR)
    x = rng.normal(0, 1, n)
    t = np.arange(n) / SR
    w = 18
    sm = np.convolve(x, np.ones(w) / w, mode="same")
    hp = x - sm
    env = np.sin(np.pi * t / dur) ** 2.2
    # 轻微扫频感：左声道先起、右声道稍后（MS 化）
    a = hp * env * amp
    b = np.roll(a, int(0.012 * SR))
    return np.stack([a, b], axis=1)


# ------------------------------------------------------------------ 混响
def reverb(stereo, decay=1.9, wet=0.20, seed=0):
    rng = np.random.default_rng(seed + 41)
    n_ir = int(decay * SR)
    t = np.arange(n_ir) / SR
    out = np.zeros_like(stereo)
    n_fft = 1 << int(np.ceil(np.log2(stereo.shape[0] + n_ir)))
    for ch in range(2):
        ir = rng.normal(0, 1, n_ir) * np.exp(-t * (4.2 / decay))
        # 削减过高频，避免金属味
        ir = np.convolve(ir, np.ones(3) / 3, mode="same")
        ir[: int(0.008 * SR)] *= np.linspace(0, 1, int(0.008 * SR))
        ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
        src = stereo[:, ch]
        conv = np.fft.irfft(np.fft.rfft(src, n_fft) * np.fft.rfft(ir, n_fft), n_fft)[: stereo.shape[0]]
        out[:, ch] = src + conv * wet * 4.0
    return out


# ------------------------------------------------------------------ 总谱
CHORD_PROG = [
    [38, 50, 53, 57, 62],   # Dm  (D2 D3 F3 A3 D4)
    [34, 46, 50, 53, 58],   # Bb
    [41, 48, 53, 57, 60],   # F
    [36, 48, 52, 55, 60],   # C
]
ROOT = [38, 34, 41, 36]


def build_score(total, groove_start, groove_end, cues=None):
    """返回 (n,2) float64 立体声混音。cues: {"booms":[...], "whooshes":[...],
    "risers":[(start,dur),...], "braams":[...]}。"""
    cues = cues or {}
    n = int(round(total * SR))
    buf = np.zeros((n, 2), dtype=np.float64)
    rng = np.random.default_rng(2026)
    beat = 0.6          # 100 BPM
    bar = beat * 4      # 2.4 s

    # ---- 铺底 drone（全曲）
    drone_notes = [26, 38]           # D1, D2 极低音铺底
    dr = pad_chord(drone_notes, total, amp=0.50, harmonics=5, seed=1)
    _add(buf, 0.0, dr * 0.55, gain=0.9)
    # 第二章再叠一层五度，让后半段更厚
    dr2 = pad_chord([45, 50], total - groove_start, amp=0.35, harmonics=5, seed=2)
    _add(buf, groove_start, dr2 * 0.5, gain=0.8)

    # ---- 前奏 pad 轻柔长音（0 ~ groove_start+1.2）
    intro_pad = pad_chord([50, 57, 62, 65], groove_start + 1.6, amp=0.55, harmonics=6, seed=3)
    _add(buf, 0.05, intro_pad, gain=0.75)

    # ---- 主循环
    n_bars = int(round((groove_end - groove_start) / bar))
    for b in range(n_bars):
        t0 = groove_start + b * bar
        chord = CHORD_PROG[b % 4]
        root = ROOT[b % 4]
        # 强度曲线：前 4 小节轻 → 中段渐强 → 最后 2 小节收
        prog = b / max(1, n_bars - 1)
        if b < 2:
            lvl = 0.45
        elif b < 5:
            lvl = 0.72
        elif b >= n_bars - 2:
            lvl = 0.55
        else:
            lvl = 1.0
        # pad（每个和弦一小节，交叠 0.15s 平滑）
        p = pad_chord(chord, bar + 0.25, amp=0.80, harmonics=7, seed=100 + b)
        _add(buf, t0, p, gain=0.56 * lvl)
        # 高八度弦乐点缀（中后段）
        if b >= 4 and b < n_bars - 2:
            hi = pad_chord([m + 12 for m in chord[1:4]], bar, amp=0.5, harmonics=5, seed=200 + b)
            _add(buf, t0, hi, gain=0.22)
        # pluck 八分音符分解和弦
        if b >= 1 and b < n_bars - 1:
            arp = [chord[1], chord[2], chord[3], chord[2], chord[1], chord[3], chord[4], chord[2]]
            for i, m in enumerate(arp):
                tt = t0 + i * beat / 2.0
                pl = pluck(m2f(m + 12), dur=0.40, amp=0.55, harmonics=5, decay=12.0, seed=b * 10 + i)
                pan = -0.35 if i % 2 == 0 else 0.35
                _add(buf, tt, pl, gain=0.34 * lvl, pan=pan)
        # 打击：kick
        k = kick(1.0)
        if b < 2:
            # 心跳式：每小节 1、3 拍轻踩
            for i in (0, 2):
                _add(buf, t0 + i * beat, k, gain=0.30)
        elif b < n_bars - 2:
            for i in (0, 2):
                _add(buf, t0 + i * beat, k, gain=0.72 * lvl)
            if lvl >= 0.95:
                _add(buf, t0 + 2.5 * beat, k, gain=0.38)
            if b % 4 == 3:
                _add(buf, t0 + 3.5 * beat, k, gain=0.42)
        else:
            _add(buf, t0, k, gain=0.45)
        # taiko 太鼓
        if b >= 1 and b < n_bars - 1:
            pat = [(0.0, 0.75), (1.5, 0.42), (2.0, 0.62), (3.0, 0.5)]
            if lvl >= 0.95:
                pat += [(0.75, 0.30), (2.5, 0.34), (3.25, 0.30), (3.5, 0.42), (3.75, 0.34)]
            for off, g in pat:
                _add(buf, t0 + off * beat, taiko(1.0, seed=b * 7 + int(off * 4)),
                     gain=0.52 * g * lvl, pan=-0.2 + 0.4 * ((int(off * 4) % 3) / 2.0))
        # snare（满强度段）
        if lvl >= 0.95:
            for off in (1.0, 3.0):
                _add(buf, t0 + off * beat, snare(1.0, seed=b + int(off)), gain=0.40, pan=0.08)
            if b % 2 == 1:
                _add(buf, t0 + 3.75 * beat, snare(0.6, seed=b), gain=0.26)
        # hat
        if b >= 2 and b < n_bars - 1:
            for i in range(8):
                g = 0.34 if i % 2 == 0 else 0.20
                if lvl >= 0.95 and i == 7:
                    g = 0.3
                _add(buf, t0 + i * beat / 4.0, hat(1.0, open_=(i == 6 and b % 4 == 3),
                                                 seed=b * 3 + i), gain=g * 0.45 * lvl, pan=0.25)
        # 小节线铜管根音（每 4 小节一次，弱）
        if b % 4 == 0 and b > 0 and b < n_bars - 1:
            _add(buf, t0, braam(root + 12, dur=1.8, amp=1.0, seed=b), gain=0.30, pan=-0.1)

    # ---- 收尾：最后一小节拉长和弦 + 渐弱（groove_end ~ total）
    tail_dur = max(1.5, total - groove_end)
    tail = pad_chord([38, 50, 57, 62], tail_dur, amp=0.8, harmonics=7, seed=999)
    _add(buf, groove_end - 0.15, tail, gain=0.55)

    # ---- 提示音效
    for i, tt in enumerate(cues.get("booms", [])):
        _add(buf, tt, boom(1.0), gain=0.85)
    for i, tt in enumerate(cues.get("braams", [])):
        _add(buf, tt, braam(38 + 12, dur=3.0, amp=1.0, seed=300 + i), gain=0.5)
    for i, tt in enumerate(cues.get("whooshes", [])):
        wh = whoosh(0.62, amp=1.0, seed=400 + i)
        i0 = int(round(tt * SR))
        if 0 <= i0 < n:
            seg = wh[: max(0, min(len(wh), n - i0))]
            buf[i0:i0 + len(seg)] += seg * 0.36
    for i, (st, dd) in enumerate(cues.get("risers", [])):
        _add(buf, st, riser(dd, amp=1.0, seed=500 + i), gain=0.34, pan=0.0)

    # ---- 混响 + 母带
    buf = reverb(buf, decay=2.1, wet=0.20, seed=77)
    peak = np.max(np.abs(buf)) + 1e-9
    buf = buf / peak * 0.92
    buf = np.tanh(buf * 1.15) / np.tanh(1.15) * 0.93
    # 头尾淡入淡出
    fi = int(0.25 * SR)
    buf[:fi] *= np.linspace(0, 1, fi)[:, None]
    fo = int(1.6 * SR)
    buf[-fo:] *= (np.linspace(1, 0, fo) ** 1.5)[:, None]
    return buf


def write_wav(buf, path):
    x = np.clip(buf, -1.0, 1.0)
    pcm = (x * 32767.0).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def rms_report(buf, step=2.0):
    n = buf.shape[0]
    for s in range(0, int(n / SR), int(step)):
        a, b = s * SR, min(n, (s + int(step)) * SR)
        seg = buf[a:b]
        r = float(np.sqrt(np.mean(seg ** 2)))
        p = float(np.max(np.abs(seg)))
        print(f"  {s:>3}-{s + int(step):>3}s  rms={20 * np.log10(r + 1e-9):6.1f} dB  peak={20 * np.log10(p + 1e-9):5.1f} dB")
