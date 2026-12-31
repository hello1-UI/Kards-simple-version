# -*- mode: python ; coding: utf-8 -*-
"""Win7 pygame 窗口诊断打包 spec：debug/win7_pygame_diag.py → KARDS_pygame诊断.exe

与游戏本体同一工具链（Python 3.7 + PyInstaller 5.13.2 + SDK UCRT app-local），
产物 PE 5.2，Windows 7 SP1 x64 可直接运行。独立单文件，便于发给玩家排障。
"""
import os
import sys

ROOT = os.path.dirname(SPECPATH)
sys.path.insert(0, SPECPATH)
import spec_compat as _spec
_PYI_MAJOR = _spec.pyinstaller_major()

_A_KW = dict(
    scripts=[os.path.join(ROOT, 'debug', 'win7_pygame_diag.py')],
    pathex=[ROOT, os.path.join(ROOT, 'debug')],
    binaries=[],
    datas=[],
    hiddenimports=['pygame', 'pygame.display', 'pygame.font',
                   'pygame.time', 'pygame.event'],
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
    name='KARDS_pygame诊断',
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
