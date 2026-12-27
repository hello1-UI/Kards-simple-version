# -*- coding: utf-8 -*-
"""spec_compat —— 让 pyinst/*.spec 同时兼容 PyInstaller 5.13（Win7 构建）与 6.x（现行构建）

背景：
  · Windows 7 只能跑 Python ≤3.8 + PyInstaller 5.13.x（PyInstaller 6 / Python 3.9+ 已不支持 Win7）
    本仓库 Win7 构建用 Python 3.7（3.8 依赖 Win7 补丁 KB2533623，未打补丁 import .pyd 会报「参数错误」）
  · PyInstaller 6 的 Analysis/PYZ 支持 `optimize=` 参数，5.x 不认（传了直接 TypeError）
  · PyInstaller 5 在 Analysis 阶段会把 `python3x.dll` 依赖的 api-ms-win-* / ucrtbase.dll
    从**本机 System32** 拷进产物 —— 那是 Win10/11 版，放到 Win7 上会加载失败。
    Win7 必须用 Windows SDK 自带的 UCRT 可再发行文件（app-local 部署）替换它们。

这里只放 spec 共用的小函数；正常流程不参与运行期。
"""
import glob
import os
import sys


def pyinstaller_major():
    """当前构建用的 PyInstaller 主版本号；拿不到时按 6 处理（保持现行行为）"""
    try:
        import PyInstaller
        return int(str(PyInstaller.__version__).split(".")[0])
    except Exception:                                          # noqa: BLE001
        return 6


def analysis_kwargs(major=None):
    """Analysis/PYZ 的版本差异参数：只有 6.x 认 optimize"""
    major = pyinstaller_major() if major is None else major
    return {"optimize": 0} if major >= 6 else {}


def find_ucrt_redist():
    """找 Windows SDK 的 UCRT app-local 可再发行目录（含 46 个 DLL）。找不到返回 ""。"""
    env = os.environ.get("KARDS_UCRT_DIR")
    if env and os.path.isfile(os.path.join(env, "ucrtbase.dll")):
        return env
    roots = []
    for env_name in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(env_name)
        if base:
            roots.append(os.path.join(base, "Windows Kits", "10", "Redist"))
    # 非标准安装位置兜底（环境变量被改过时）
    roots += [r"C:\Program Files (x86)\Windows Kits\10\Redist",
              r"C:\Program Files\Windows Kits\10\Redist"]
    for base in roots:
        pat = os.path.join(base, "*", "ucrt", "DLLs", "x64")
        for d in sorted(glob.glob(pat), reverse=True):
            if os.path.isfile(os.path.join(d, "ucrtbase.dll")):
                return d
    return ""


_UCRT_PREFIX = "api-ms-win-"
_UCRT_SELF = "ucrtbase.dll"


def patch_ucrt_binaries(analysis, major=None):
    """PyInstaller 5 构建时：把从 System32 收来的 UCRT 相关 DLL 换成 SDK 可再发行版。

    返回 True 表示已替换；False 表示无需替换（PyInstaller 6）或没找到 SDK。
    """
    major = pyinstaller_major() if major is None else major
    if major >= 6:
        return False
    redist = find_ucrt_redist()
    if not redist:
        print("[spec_compat] ⚠ 找不到 Windows SDK 的 UCRT 可再发行目录，"
              "产物里的 api-ms-win-* / ucrtbase.dll 来自本机 System32，Win7 上可能无法启动。"
              " 请安装 Windows 10/11 SDK 或设置 KARDS_UCRT_DIR。")
        return False

    def _is_ucrt(name):
        low = os.path.basename(name).lower()
        return low == _UCRT_SELF or low.startswith(_UCRT_PREFIX)

    from PyInstaller.building.datastruct import TOC
    kept = [(dest, src, typ) for (dest, src, typ) in analysis.binaries
            if not _is_ucrt(dest)]
    have = {os.path.basename(dest).lower() for dest, _, _ in kept}
    added = 0
    for fn in sorted(os.listdir(redist)):
        if not fn.lower().endswith(".dll"):
            continue
        low = fn.lower()
        if low in have:
            continue
        p = os.path.join(redist, fn)
        if os.path.isfile(p):
            kept.append((fn, p, "BINARY"))
            added += 1
    analysis.binaries = TOC(kept)
    print(f"[spec_compat] UCRT app-local ← {redist}（替换 System32 版本，新增 {added} 个）")
    return True


if __name__ == "__main__":
    print("pyinstaller major:", pyinstaller_major())
    print("ucrt redist:", find_ucrt_redist() or "(not found)")
