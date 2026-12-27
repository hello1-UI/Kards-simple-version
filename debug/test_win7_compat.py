# -*- coding: utf-8 -*-
"""Win7 兼容产物静态自检（不运行 exe，纯 PE / 文件内容检查）

检查对象（默认）：
  · pyinst/dist_win7/KARDS/        游戏绿色包（Python 3.7 + PyInstaller 5，扁平布局）
  · pyinst/dist_tools_win7/*.exe   安装器 / 卸载器（单文件）

检查项：
  A. 布局与运行时：有 python37.dll、没有 _internal/、没有其它 python3x.dll
     （为什么不是 3.8：3.8 加载 .pyd 依赖 Win7 补丁 KB2533623，未打补丁会报「参数错误」；
       3.7 用 LOAD_WITH_ALTERED_SEARCH_PATH，Win7 SP1 原生可跑）
  B. PE 头：所有 exe/dll/pyd 为 x64，OS / 子系统版本 ≤ 6.1（Windows 7）
  C. UCRT app-local：ucrtbase.dll 与 api-ms-win-* 全部与 Windows SDK 可再发行目录
     逐字节一致（PyInstaller 5 会把本机 System32 的 Win10/11 版拷进来，Win7 上会加载失败）
  D. 静态导入：每个 PE 导入的 DLL 要么在包内自带（app-local），要么是 Win7 自带系统 DLL；
     不允许出现包外未解析的 api-ms-win-* / ucrtbase（Win7 没有这些或版本不匹配）

用法:
    python debug/test_win7_compat.py
    python debug/test_win7_compat.py <KARDS 目录> <工具目录>
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pyinst"))

GAME_DIR = os.path.join(ROOT, "pyinst", "dist_win7", "KARDS")
TOOLS_DIR = os.path.join(ROOT, "pyinst", "dist_tools_win7")
if len(sys.argv) >= 2:
    GAME_DIR = sys.argv[1]
if len(sys.argv) >= 3:
    TOOLS_DIR = sys.argv[2]

# Windows 7 SP1 x64 自带的系统目录 DLL（导入这些不算外部依赖）
WIN7_SYSTEM_DLLS = {
    "kernel32.dll", "kernelbase.dll", "ntdll.dll", "user32.dll", "gdi32.dll",
    "advapi32.dll", "shell32.dll", "ole32.dll", "oleaut32.dll", "ws2_32.dll",
    "winmm.dll", "rpcrt4.dll", "shlwapi.dll", "comdlg32.dll", "comctl32.dll",
    "version.dll", "imm32.dll", "msimg32.dll", "uxtheme.dll", "dwmapi.dll",
    "winhttp.dll", "crypt32.dll", "bcrypt.dll", "iphlpapi.dll", "netapi32.dll",
    "secur32.dll", "userenv.dll", "wintrust.dll", "psapi.dll", "dbghelp.dll",
    "wtsapi32.dll", "setupapi.dll", "mpr.dll", "msvcrt.dll", "oleacc.dll",
    "powrprof.dll", "propsys.dll", "sspicli.dll", "winnsi.dll", "dnsapi.dll",
    "mswsock.dll", "normaliz.dll", "cryptbase.dll", "wldap32.dll", "sechost.dll",
    "gdiplus.dll", "glu32.dll", "opengl32.dll", "usp10.dll", "cfgmgr32.dll",
}

try:
    import pefile
except ImportError:                                        # noqa: BLE001
    raise SystemExit("缺少 pefile：pip install pefile")

_pass = 0
_fail = 0
_fails = []


def ok(name, cond, extra=""):
    global _pass, _fail
    if cond:
        _pass += 1
        print(f"  [OK] {name}")
    else:
        _fail += 1
        _fails.append(name)
        print(f"  [FAIL] {name}" + (f"  → {extra}" if extra else ""))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pe_files(dirs):
    out = []
    for d in dirs:
        if os.path.isfile(d) and d.lower().endswith((".exe", ".dll", ".pyd")):
            out.append(d)
            continue
        for base, _sub, files in os.walk(d):
            for fn in files:
                if fn.lower().endswith((".exe", ".dll", ".pyd")):
                    out.append(os.path.join(base, fn))
    return sorted(out)


def pe_info(path):
    """返回 dict(pe, machine, os_ver, subsys_ver, imports)"""
    pe = pefile.PE(path, fast_load=True)
    oh = pe.OPTIONAL_HEADER
    pe.parse_data_directories(
        directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
    imports = []
    for ent in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []) or []:
        try:
            imports.append(ent.dll.decode("ascii", "replace").lower())
        except Exception:                                   # noqa: BLE001
            pass
    info = {
        "machine": pe.FILE_HEADER.Machine,
        "os": (oh.MajorOperatingSystemVersion, oh.MinorOperatingSystemVersion),
        "subsys": (oh.MajorSubsystemVersion, oh.MinorSubsystemVersion),
        "imports": imports,
    }
    pe.close()
    return info


def main():
    print(f"检查游戏目录: {GAME_DIR}")
    print(f"检查工具目录: {TOOLS_DIR}")

    # ---------- A. 布局与运行时 ----------
    print("\n[A] 布局与运行时")
    ok("游戏目录存在", os.path.isdir(GAME_DIR), GAME_DIR)
    if not os.path.isdir(GAME_DIR):
        return finish()
    names = {n.lower() for n in os.listdir(GAME_DIR)}
    ok("含 python37.dll（Python 3.7 运行时）", "python37.dll" in names)
    ok("含 KARDS.exe", "kards.exe" in names)
    ok("扁平 onedir（没有 _internal/）", "_internal" not in names)
    others = sorted(n for n in names
                    if n.startswith("python3") and n.endswith(".dll")
                    and n not in ("python37.dll", "python3.dll"))
    ok("无其它版本 python3x.dll", not others, ", ".join(others))
    ok("含 ucrtbase.dll（app-local）", "ucrtbase.dll" in names)

    # ---------- B. PE 头 ----------
    # ⚠ SDK 10 提供的 UCRT 可再发行文件（api-ms-win-* / ucrtbase.dll）PE 头统一标 10.0，
    #   这是微软官方 Win7 app-local 部署包的正常形态（DLL 加载不看 PE 版本）；
    #   它们由 C 项按「与 SDK 逐字节一致」单独判定，这里只查其它 PE。
    print("\n[B] PE 头（x64，OS/子系统版本 ≤ 6.1）")
    game_pes = pe_files([GAME_DIR])
    tool_pes = pe_files([TOOLS_DIR]) if os.path.isdir(TOOLS_DIR) else []
    bad_machine, bad_ver, bad_parse = [], [], []
    for p in game_pes + tool_pes:
        try:
            info = pe_info(p)
        except Exception as e:                              # noqa: BLE001
            bad_parse.append((p, str(e)))
            continue
        if info["machine"] != 0x8664:
            bad_machine.append(os.path.relpath(p, ROOT))
        low = os.path.basename(p).lower()
        if low.startswith("api-ms-win-") or low == "ucrtbase.dll":
            continue
        if info["os"] > (6, 1) or info["subsys"] > (6, 1):
            bad_ver.append(f"{os.path.relpath(p, ROOT)} os={info['os']} subsys={info['subsys']}")
    ok(f"{len(game_pes)} 个游戏 PE + {len(tool_pes)} 个工具 PE 全部可解析", not bad_parse,
       str(bad_parse[:2]))
    ok("全部 x64", not bad_machine, ", ".join(bad_machine[:4]))
    ok("非 UCRT 的 PE OS/子系统版本 ≤ 6.1（Win7）", not bad_ver, "; ".join(bad_ver[:4]))

    # ---------- C. UCRT app-local ----------
    print("\n[C] UCRT app-local（对照 Windows SDK 可再发行文件）")
    try:
        import spec_compat
        redist = spec_compat.find_ucrt_redist()
    except Exception as e:                                  # noqa: BLE001
        redist = ""
        print(f"  （spec_compat 导入失败: {e}）")
    if not redist:
        ok("找到 SDK UCRT 可再发行目录", False, "可设 KARDS_UCRT_DIR")
    else:
        sdk_files = sorted(f for f in os.listdir(redist) if f.lower().endswith(".dll"))
        missing, diff = [], []
        for fn in sdk_files:
            p = os.path.join(GAME_DIR, fn)
            if not os.path.isfile(p):
                missing.append(fn)
            elif sha256(p) != sha256(os.path.join(redist, fn)):
                diff.append(fn)
        ok(f"包内 {len(sdk_files)} 个 UCRT 文件齐全（ucrtbase + api-ms-win-*）",
           not missing, ", ".join(missing[:5]))
        ok("全部与 SDK 可再发行文件逐字节一致（非 System32 版）", not diff,
           ", ".join(diff[:5]))
        extra = [n for n in sorted(names) if n.startswith("api-ms-win-")
                 and n not in {x.lower() for x in sdk_files}]
        ok("没有多出来的 api-ms-win-*（如 Win8+ 才有的 core-path）", not extra,
           ", ".join(extra[:5]))

    # ---------- D. 静态导入 ----------
    print("\n[D] 静态导入（包内自带 或 Win7 系统 DLL）")
    local_names = {n.lower() for n in os.listdir(GAME_DIR)}
    unresolved = {}
    api_outside = set()
    for p in game_pes:
        try:
            info = pe_info(p)
        except Exception:                                   # noqa: BLE001
            continue
        for dll in info["imports"]:
            if dll in local_names:
                continue
            if dll in WIN7_SYSTEM_DLLS:
                continue
            if dll.startswith("api-ms-win-") or dll in ("ucrtbase.dll",
                                                         "vcruntime140.dll",
                                                         "vcruntime140_1.dll",
                                                         "msvcp140.dll"):
                api_outside.add(dll)
                continue
            unresolved.setdefault(dll, []).append(os.path.relpath(p, GAME_DIR))
    ok("没有未解析的包外导入", not unresolved,
       "; ".join(f"{k} ← {v[:2]}" for k, v in list(unresolved.items())[:4]))
    ok("没有包外的 api-ms-win-* / ucrt 依赖", not api_outside,
       ", ".join(sorted(api_outside)[:6]))

    return finish()


def finish():
    print("\n" + "=" * 56)
    print(f"Win7 兼容自检：{_pass} 通过 / {_fail} 失败")
    if _fails:
        print("失败项：")
        for n in _fails:
            print("  -", n)
    return 0 if _fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
