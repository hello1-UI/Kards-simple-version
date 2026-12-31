# -*- mode: python ; coding: utf-8 -*-
"""全应用终验脚本打包 spec：debug/final_acceptance.py → KARDS终验.exe（单文件）

用 Python 3.7 + PyInstaller 5.13.2 构建，产物 PE 5.2 + 46 个 SDK UCRT，
Windows 7 SP1 64 位及以上可直接运行（与游戏本体同一工具链）。

终验 exe 自带完整 KARDS 源码与 models/assets，运行时放到 _MEIPASS/src，
因此对 App 做白盒全行为遍历，不依赖外部 Python / 源码目录。
"""
import glob
import os
import sys

ROOT = os.path.dirname(SPECPATH)
sys.path.insert(0, SPECPATH)
import spec_compat as _spec
_PYI_MAJOR = _spec.pyinstaller_major()

_SRC_NAMES = ['KARDS.py'] + [os.path.basename(p)
                             for p in glob.glob(os.path.join(ROOT, 'kards_*.py'))]
_DATAS = [(os.path.join(ROOT, n), 'src') for n in _SRC_NAMES]
_DATAS += [(p, 'src/models') for p in glob.glob(os.path.join(ROOT, 'models', '*.json'))]
_DATAS += [(p, 'src/assets') for p in glob.glob(os.path.join(ROOT, 'assets', '*'))
           if os.path.isfile(p)]
# 自带 tcl/tk 数据由 PyInstaller rthook 自动收进 _MEIPASS/tcl、_MEIPASS/tk

_HIDDEN = ([os.path.splitext(n)[0] for n in _SRC_NAMES] +
           ['pygame', 'pygame.display', 'pygame.event', 'pygame.font',
            'pygame.draw', 'pygame.image', 'pygame.time', 'pygame.mixer',
            'sqlite3', 'tkinter.font', 'tkinter.colorchooser', 'tkinter.filedialog',
            'tkinter.messagebox', 'tkinter.simpledialog', 'xml.parsers.expat'])

_A_KW = dict(
    scripts=[os.path.join(ROOT, 'debug', 'final_acceptance.py')],
    pathex=[ROOT, os.path.join(ROOT, 'debug')],
    binaries=[],
    datas=_DATAS,
    hiddenimports=_HIDDEN,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
_A_KW.update(_spec.analysis_kwargs(_PYI_MAJOR))
a = Analysis(**_A_KW)
_spec.patch_ucrt_binaries(a, _PYI_MAJOR)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='KARDS终验',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
