# -*- coding: utf-8 -*-
"""Win7 pygame 窗口诊断工具（可单独打包为 KARDS_pygame诊断.exe）

用途：
  在 Win7 现场一键定位「点了开局，pygame 对战窗口弹不出来」的根因。
  诊断结果写到同目录 KARDS_pygame诊断.txt，并弹窗显示摘要。

检查内容：
  1. 系统版本 / SP / 桌面堆 SharedSection / SetProp 桌面堆探针
  2. DirectX 运行库（d3d9 / d3d11 / dxgi / d3dcompiler_43）
  3. 包内 SDL2.dll 与 pygame 版本
  4. 5 档 pygame.display.set_mode 方案（逐个子进程试，互不污染 SDL 状态）
  5. 游戏 logs/error.log 末尾异常记录

用法：
  python debug/win7_pygame_diag.py            # 完整诊断
  python debug/win7_pygame_diag.py --case 0   # 只跑第 N 档（内部调用）
"""
import ctypes
import os
import re
import subprocess
import sys
import traceback

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

CASES = [
    ("标准窗口 1280x880 RESIZABLE", {}, (1280, 880), "RESIZABLE"),
    ("无缩放 1280x880", {}, (1280, 880), "0"),
    ("软件渲染 + 禁用 D3D11",
     {"SDL_HINT_VIDEO_WIN_D3D11": "0", "SDL_HINT_RENDER_DRIVER": "software"},
     (1280, 880), "0"),
    ("Win32 驱动 960x660",
     {"SDL_VIDEODRIVER": "windows", "SDL_HINT_VIDEO_WIN_D3D11": "0",
      "SDL_HINT_RENDER_DRIVER": "software"},
     (960, 660), "0"),
    ("dummy 基线（仅验证 DLL / import）",
     {"SDL_VIDEODRIVER": "dummy"}, (1280, 880), "RESIZABLE"),
]


def win_ver():
    try:
        v = sys.getwindowsversion()
        return ("Windows %d.%d build %d, %s, product_type=%d"
                % (v.major, v.minor, v.build, v.service_pack or "无 SP", v.product_type))
    except Exception as exc:                               # noqa: BLE001
        return "无法读取: %s" % exc


def desktop_heap():
    """读 HKLM 的 SharedSection（Win7 默认交互桌面堆 20MB，最多约 64k 窗口句柄）"""
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                           r"SYSTEM\CurrentControlSet\Control\Session Manager\SubSystems")
        val, _ = winreg.QueryValueEx(k, "Windows")
        winreg.CloseKey(k)
        m = re.search(r"SharedSection\s*=\s*([0-9,]+)", val)
        sec = m.group(1) if m else "(未找到)"
        parts = [int(x) for x in sec.split(",")] if m else []
        extra = ""
        if len(parts) >= 2:
            extra = "  → 交互桌面堆约 %.1f MB" % (parts[1] / 1024.0)
        return "SharedSection=%s%s" % (sec, extra)
    except Exception as exc:                               # noqa: BLE001
        return "无法读取: %s" % exc


_WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_void_p,
                              ctypes.c_uint, ctypes.c_void_p, ctypes.c_ssize_t)


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", ctypes.c_uint),
        ("lpfnWndProc", _WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", ctypes.c_void_p),
        ("hIcon", ctypes.c_void_p),
        ("hCursor", ctypes.c_void_p),
        ("hbrBackground", ctypes.c_void_p),
        ("lpszMenuName", ctypes.c_wchar_p),
        ("lpszClassName", ctypes.c_wchar_p),
    ]


def setprop_probe():
    """SDL2 建窗后必须调 SetPropW；桌面堆耗尽时它会返回 FALSE / err=8"""
    u32 = ctypes.windll.user32
    k32 = ctypes.windll.kernel32
    u32.CreateWindowExW.restype = ctypes.c_void_p
    u32.CreateWindowExW.argtypes = [
        ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    u32.RegisterClassW.restype = ctypes.c_ushort
    u32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
    u32.UnregisterClassW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p]
    u32.SetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p]
    u32.DestroyWindow.argtypes = [ctypes.c_void_p]
    u32.DefWindowProcW.restype = ctypes.c_ssize_t
    u32.DefWindowProcW.argtypes = [
        ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_ssize_t]
    k32.SetLastError(0)
    cls = _WNDCLASSW()
    cls.lpfnWndProc = _WNDPROC(lambda h, m, w, l: u32.DefWindowProcW(h, m, w, l))
    cls.lpszClassName = "KardsDiagProbe"
    atom = u32.RegisterClassW(ctypes.byref(cls))
    if not atom:
        return "RegisterClassW 失败 err=%d" % k32.GetLastError()
    k32.SetLastError(0)
    hwnd = u32.CreateWindowExW(0, "KardsDiagProbe", None, 0, 0, 0, 0, 0,
                               None, None, None, None)
    if not hwnd:
        err = k32.GetLastError()
        u32.UnregisterClassW("KardsDiagProbe", None)
        return "CreateWindowExW 失败 err=%d" % err
    k32.SetLastError(0)
    ok = u32.SetPropW(hwnd, ctypes.c_wchar_p("KardsProbe"), ctypes.c_void_p(1))
    err = k32.GetLastError()
    u32.DestroyWindow(hwnd)
    u32.UnregisterClassW("KardsDiagProbe", None)
    if ok:
        return "SetPropW 正常（桌面堆有余量）"
    return "SetPropW 失败 err=%d（8=ERROR_NOT_ENOUGH_MEMORY，桌面堆耗尽）" % err


def dll_probe():
    out = []
    for name in ("d3d9.dll", "d3d11.dll", "dxgi.dll",
                 "d3dcompiler_43.dll", "d3dcompiler_46.dll"):
        try:
            ctypes.WinDLL(name)
            out.append(name + "=可加载")
        except Exception as exc:                           # noqa: BLE001
            out.append("%s=不可用(%s)" % (name, str(exc).splitlines()[0][:50]))
    return "; ".join(out)


def sdl_files():
    base = os.path.dirname(os.path.abspath(sys.executable))
    out = []
    for rel in ("SDL2.dll", "pygame/SDL2.dll", "zlib1.dll",
                "freetype.dll", "libpng16-16.dll"):
        p = os.path.join(base, *rel.split("/"))
        out.append("%s=%s" % (rel, os.path.getsize(p) if os.path.isfile(p) else "缺失"))
    return "; ".join(out)


def error_log_tail():
    data_dir = os.environ.get("KARDS_DATA_DIR")
    if not data_dir:
        data_dir = os.path.dirname(os.path.abspath(sys.executable))
    p = os.path.join(data_dir, "logs", "error.log")
    if not os.path.isfile(p):
        return "无 error.log（%s）" % p
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        return "\n    ".join(lines[-20:])
    except Exception as exc:                               # noqa: BLE001
        return "读取失败: %s" % exc


def run_case(idx):
    label, hints, size, flag_expr = CASES[idx]
    for k, v in hints.items():
        os.environ[k] = v
    try:
        import pygame
        flags = getattr(pygame, flag_expr, 0) if flag_expr == "RESIZABLE" else 0
        pygame.display.init()
        surf = pygame.display.set_mode(size, flags)
        pygame.display.set_caption("KARDS pygame 诊断")
        pygame.display.flip()
        driver = pygame.display.get_driver()
        ver = pygame.version.SDL
        print("CASE|%d|%s|OK|driver=%s SDL=%d.%d.%d"
              % (idx, label, driver, ver.major, ver.minor, ver.patch))
        pygame.display.quit()
    except Exception as exc:                               # noqa: BLE001
        print("CASE|%d|%s|ERR|%s: %s"
              % (idx, label, type(exc).__name__,
                 "; ".join(str(exc).splitlines()[:3])[:300]))
    except BaseException as exc:                           # noqa: BLE001
        print("CASE|%d|%s|CRASH|%s: %s"
              % (idx, label, type(exc).__name__, str(exc)[:300]))


def messagebox(text):
    try:
        ctypes.windll.user32.MessageBoxW(None, text, "KARDS · Win7 pygame 诊断", 0x40)
    except Exception:                                      # noqa: BLE001
        pass


def main():
    if "--case" in sys.argv:
        i = sys.argv.index("--case")
        run_case(int(sys.argv[i + 1]))
        return 0

    lines = [
        "KARDS Win7 pygame 窗口诊断",
        "=" * 56,
        "系统: " + win_ver(),
        "桌面堆: " + desktop_heap(),
        "探针: " + setprop_probe(),
        "DirectX: " + dll_probe(),
        "SDL 文件: " + sdl_files(),
        "可执行: " + sys.executable,
        "",
        "[逐档尝试 set_mode]",
    ]
    ok_cases = []
    # ⚠ 单文件 exe 下 sys.executable 是 exe 自身，不能再把 __file__ 当脚本参数
    #   （否则 argv[1] 不是 --case，子进程会重新跑完整诊断并无限分裂）
    cmd = ([sys.executable] if getattr(sys, "frozen", False)
           else [sys.executable, os.path.abspath(__file__)])
    for idx in range(len(CASES)):
        try:
            r = subprocess.run(cmd + ["--case", str(idx)],
                               capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60)
            hit = [ln for ln in (r.stdout or "").splitlines() if ln.startswith("CASE|")]
            result = hit[-1] if hit else ("CASE|%d|%s|NO_OUTPUT|rc=%s %s"
                                          % (idx, CASES[idx][0], r.returncode,
                                             (r.stderr or "").strip().splitlines()[-1:]))
        except Exception as exc:                           # noqa: BLE001
            result = "CASE|%d|%s|SUBPROC_ERR|%s" % (idx, CASES[idx][0], exc)
        lines.append("  " + result)
        if "|OK|" in result:
            ok_cases.append(CASES[idx][0])
    lines += [
        "",
        "[游戏 logs/error.log 末尾]",
        "    " + error_log_tail(),
        "",
        "[结论]",
        ("  有可用方案：" + "、".join(ok_cases)) if ok_cases
        else "  全部方案失败 —— 见上方错误原文（重点看 SetProp / err=8 / DLL）",
    ]
    report = "\n".join(lines)
    out_path = os.path.join(os.path.dirname(os.path.abspath(sys.executable)),
                            "KARDS_pygame诊断.txt")
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(report)
    except Exception:                                      # noqa: BLE001
        out_path = os.path.join(os.environ.get("TEMP", "."), "KARDS_pygame诊断.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(report)
    print(report)
    print("\n报告已保存: " + out_path)
    summary = lines[-1] + "\n\n完整结果已写入:\n" + out_path
    if "--no-popup" not in sys.argv:
        messagebox(summary)
    return 0 if ok_cases else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:                                      # noqa: BLE001
        traceback.print_exc()
        if "--no-popup" not in sys.argv:
            messagebox("诊断脚本自身异常：\n" + traceback.format_exc()[-1500:])
        sys.exit(2)
