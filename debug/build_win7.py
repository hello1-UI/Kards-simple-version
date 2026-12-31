# -*- coding: utf-8 -*-
"""Win7 兼容构建：KARDS.exe + 安装器 + 卸载器（Python 3.7 + PyInstaller 5.13）

为什么单独一条构建线：
  · Windows 7 最高只能跑 Python 3.8（3.9+ 要求 Win8.1+）；但 **3.8 的扩展模块加载
    强依赖 Windows 7 补丁 KB2533623**（LOAD_LIBRARY_SEARCH_* 标志），未打该补丁的
    Win7 SP1 上 import 任何 .pyd（pyexpat 等）都会报「DLL load failed ... 参数错误」。
    所以 Win7 构建改用 **Python 3.7.9**（最后一个自带官方安装器、且不依赖该补丁的版本）。
  · PyInstaller 6.x 不再支持 Win7（最后一个支持 Win7 的是 5.13.2）
  · PyInstaller 5 的 onedir 是**扁平布局**（没有 _internal/），且会把本机
    System32 的 UCRT 拷进产物 —— spec_compat.py 会换成 SDK 可再发行版本

用法:
  python debug/build_win7.py                # 构建游戏 + 安装器 + 卸载器
  python debug/build_win7.py --game-only    # 只构建 KARDS.exe
  python debug/build_win7.py --pack         # 额外压出 Win7 分发包 zip
  python debug/build_win7.py --no-verify    # 跳过构建后的冒烟自检

产物:
  pyinst/dist_win7/KARDS/KARDS.exe              （绿色版目录）
  pyinst/dist_tools_win7/KARDS安装器.exe
  pyinst/dist_tools_win7/KARDS卸载器.exe
  --pack 时:
    pyinst/dist_win7/KARDS_win7.zip
    pyinst/dist_win7/KARDS_SimpleVersion-Setup_win7.zip

构建解释器（Python 3.7 + tkinter + PyInstaller 5.13 + pygame）的查找顺序：
  1. 环境变量 KARDS_PY37（兼容旧名 KARDS_PY38）
  2. 常见安装路径 / venv 管理的 Python 3.7（带 tkinter 的优先）
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PYINST = os.path.join(ROOT, "pyinst")
DIST_GAME = os.path.join(PYINST, "dist_win7")
WORK_GAME = os.path.join(PYINST, "build_win7")
DIST_TOOLS = os.path.join(PYINST, "dist_tools_win7")
WORK_TOOLS = os.path.join(PYINST, "build_tools_win7")
WORK_DIAG = os.path.join(PYINST, "build_diag_win7")

PROBE_CODE = (
    "import sys, tkinter, pygame, PyInstaller\n"
    "print('%d.%d|%s' % (sys.version_info[0], sys.version_info[1], PyInstaller.__version__))\n"
)


def _python_candidates():
    out = []
    for env_name in ("KARDS_PY37", "KARDS_PY38"):
        env = os.environ.get(env_name)
        if env:
            out.append(env)
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        out.append(os.path.join(local, "Programs", "Python", "Python37", "python.exe"))
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
        if base:
            out.append(os.path.join(base, "Python37", "python.exe"))
    out.append(r"C:\Python37\python.exe")
    for pat in (
        os.path.join(os.environ.get("USERPROFILE", ""), ".workbuddy", "venvs",
                     "kards-win7-py37", "Scripts", "python.exe"),
        os.path.join(os.environ.get("USERPROFILE", ""), ".workbuddy", "venvs",
                     "kards-win7*", "Scripts", "python.exe"),
        os.path.join(os.environ.get("USERPROFILE", ""), ".workbuddy", "binaries",
                     "python", "versions", "3.7*", "python.exe"),
        os.path.join(os.environ.get("USERPROFILE", ""), ".workbuddy", "binaries",
                     "python", "versions", "3.8*", "python.exe"),
        os.path.join(os.environ.get("APPDATA", ""), "uv", "python", "cpython-3.7*", "python.exe"),
        os.path.join(os.environ.get("USERPROFILE", ""), ".local", "bin", "python3.7.exe"),
    ):
        out.extend(sorted(glob.glob(pat), reverse=True))
    seen, uniq = set(), []
    for p in out:
        if not p:
            continue
        key = os.path.normcase(os.path.abspath(p))
        if key in seen or not os.path.isfile(p):
            continue
        seen.add(key)
        uniq.append(p)
    return uniq


def pick_python():
    """找一个 Python 3.7 + tkinter + pygame + PyInstaller 5.x 的解释器

    ⚠ 3.8 在未打 KB2533623 的 Win7 上加载 .pyd 会报「参数错误」，故要求 3.7。
    """
    tried = []
    probe_env = dict(os.environ)
    probe_env["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"      # 别让 pygame 横幅污染探测输出
    for p in _python_candidates():
        try:
            r = subprocess.run([p, "-c", PROBE_CODE], capture_output=True,
                               text=True, timeout=60, env=probe_env)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode != 0:
            tried.append((p, (r.stderr or "").strip().splitlines()[-1:] or ["导入失败"]))
            continue
        info = None
        for ln in reversed((r.stdout or "").strip().splitlines()):
            if "|" in ln:
                info = ln.strip().split("|")
                break
        if not info or len(info) != 2:
            continue
        ver, pyi = info
        if ver != "3.7":
            tried.append((p, [f"Python {ver}（需要 3.7：3.8 依赖 KB2533623，未打补丁的 Win7 加载 .pyd 会报参数错误）"]))
            continue
        if not pyi.startswith("5."):
            tried.append((p, [f"PyInstaller {pyi}（需要 5.x，Win7 只支持到 5.13.2）"]))
            continue
        return p, pyi
    msg = ["找不到可用的 Win7 构建解释器（Python 3.7 + tkinter + pygame + PyInstaller 5.x）。"]
    if tried:
        msg.append("已检查：")
        for p, why in tried[:6]:
            msg.append(f"  · {p} → {why[0] if why else ''}")
    msg += [
        "",
        "准备方法（任选其一）：",
        "  1) 用带 tkinter 的官方 Python 3.7.9（最后一个自带安装器的 3.7），然后：",
        "       <python3.7> -m pip install pyinstaller==5.13.2 pygame",
        "  2) 已有环境时用环境变量指定：",
        "       set KARDS_PY37=D:\\path\\to\\python37\\python.exe",
        "  3) 安装 Windows 10/11 SDK（提供 Win7 可用的 UCRT 可再发行 DLL；",
        "     也可用 KARDS_UCRT_DIR 指向 ucrtbase.dll 所在目录）",
    ]
    raise SystemExit("\n".join(msg))


def run(cmd, cwd=ROOT, timeout=900):
    print(">>> " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    lines = [ln for ln in (r.stdout or "").splitlines() if ln.strip()]
    for ln in lines[-4:]:
        print("    " + ln)
    if r.returncode != 0:
        print(r.stderr or "")
        raise SystemExit(f"命令失败（rc={r.returncode}）: {cmd[0]}")
    return r


def build_spec(py, spec, dist, work):
    # PyInstaller 5 在 workpath 不存在时不会自己建子目录（会报 base_library.zip 找不到）
    os.makedirs(work, exist_ok=True)
    os.makedirs(dist, exist_ok=True)
    run([py, "-m", "PyInstaller", spec, "--distpath", dist,
         "--workpath", work, "--noconfirm"])


def verify_game(py):
    """快速自检：exe 冒烟 + 扁平布局检查"""
    game_dir = os.path.join(DIST_GAME, "KARDS")
    exe = os.path.join(game_dir, "KARDS.exe")
    if not os.path.isfile(exe):
        raise SystemExit(f"缺少产物: {exe}")
    if not os.path.isfile(os.path.join(game_dir, "python37.dll")):
        raise SystemExit("产物里没有 python37.dll —— 不是预期的 Python 3.7 构建")
    if os.path.isdir(os.path.join(game_dir, "_internal")):
        raise SystemExit("PyInstaller 5 不应生成 _internal/（请检查是否误用了 PyInstaller 6）")
    if not os.path.isfile(os.path.join(game_dir, "KARDS_pygame诊断.exe")):
        raise SystemExit("缺少 KARDS_pygame诊断.exe（Win7 pygame 排障工具）")
    env = dict(os.environ)
    env["KARDS_DATA_DIR"] = tempfile.mkdtemp(prefix="kards_win7_verify_")
    r = subprocess.run([exe, "--smoke"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120, env=env)
    tail = [ln for ln in (r.stdout or "").splitlines() if ln.strip()][-1:] or [""]
    print("    自检:", tail[0][:100])
    if r.returncode != 0:
        print(r.stderr or "")
        raise SystemExit(f"KARDS.exe --smoke 失败（rc={r.returncode}）")
    print("    布局/自检 OK（扁平 onedir + python37.dll）")


def main():
    args = set(sys.argv[1:])
    game_only = "--game-only" in args
    do_pack = "--pack" in args
    do_verify = "--no-verify" not in args

    py, pyi = pick_python()
    print(f"Win7 构建解释器: {py}  (PyInstaller {pyi})")
    print(f"产物目录: {DIST_GAME}")

    build_spec(py, os.path.join(PYINST, "kards_gui.spec"), DIST_GAME, WORK_GAME)
    # Win7 pygame 排障工具：放进游戏目录，随 KARDS.zip 一起分发
    build_spec(py, os.path.join(PYINST, "win7_pygame_diag.spec"),
               os.path.join(DIST_GAME, "KARDS"), WORK_DIAG)
    if do_verify:
        verify_game(py)

    if not game_only:
        build_spec(py, os.path.join(PYINST, "installer.spec"), DIST_TOOLS, WORK_TOOLS)
        build_spec(py, os.path.join(PYINST, "uninstaller.spec"), DIST_TOOLS, WORK_TOOLS)
        for name in ("KARDS安装器.exe", "KARDS卸载器.exe"):
            if not os.path.isfile(os.path.join(DIST_TOOLS, name)):
                raise SystemExit(f"缺少产物: {os.path.join(DIST_TOOLS, name)}")
        print(f"安装器/卸载器: {DIST_TOOLS}")

    if do_pack:
        game_zip = os.path.join(DIST_GAME, "KARDS_win7.zip")
        setup_zip = os.path.join(DIST_GAME, "KARDS_SimpleVersion-Setup_win7.zip")
        run([py, os.path.join(HERE, "pack_game.py"),
             os.path.join(DIST_GAME, "KARDS"), game_zip])
        if not game_only:
            run([py, os.path.join(HERE, "pack_installer.py"), DIST_TOOLS, setup_zip])
        print(f"分发包: {game_zip}")
        if not game_only:
            print(f"        {setup_zip}")

    print("\nWin7 构建完成。")


if __name__ == "__main__":
    main()
