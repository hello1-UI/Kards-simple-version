# -*- coding: utf-8 -*-
"""Win7 兼容构建（PyInstaller 5 扁平布局）回归测试

覆盖：
  1. spec_compat：PyInstaller 5/6 参数差异、UCRT 可再发行目录探测
  2. kards_update：扁平 onedir（P5）的 _MEIPASS 判定、旧 _internal 残留不影响目标目录、
     更新 bat 会清理旧版残留 _internal/
  3. apk/install.py：扁平 zip 的版本读取、解压、models 识别/删除、覆盖安装清残留
  4. 若 pyinst/dist_win7/KARDS_win7.zip 已构建：沙箱完整安装一遍并跑 KARDS.exe --smoke

用法: python debug/test_win7_layout.py   （3.8 / 3.13 都可跑）
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "apk"))

FAIL = []


def check(name, cond, detail=""):
    tag = "[OK]  " if cond else "[FAIL]"
    print(f"  {tag} {name}" + (f"  -- {detail}" if detail and not cond else ""))
    if not cond:
        FAIL.append(name)


def test_spec_compat():
    print("\n1. spec_compat")
    sys.path.insert(0, os.path.join(ROOT, "pyinst"))
    import spec_compat as sc
    check("analysis_kwargs(5) 不带 optimize", sc.analysis_kwargs(5) == {})
    check("analysis_kwargs(6) 带 optimize=0", sc.analysis_kwargs(6) == {"optimize": 0})
    d = sc.find_ucrt_redist()
    print(f"    UCRT redist: {d or '(未找到 Windows SDK)'}")
    if d:
        check("UCRT 目录含 ucrtbase.dll", os.path.isfile(os.path.join(d, "ucrtbase.dll")))
        check("UCRT 目录含 api-ms-win-crt-*", any(
            n.lower().startswith("api-ms-win-crt-") for n in os.listdir(d)))


def test_update_layout():
    print("\n2. kards_update：PyInstaller 5 扁平布局")
    import kards_update as upd
    tmp = tempfile.mkdtemp(prefix="kards_win7_upd_")
    saved = (getattr(sys, "frozen", None), getattr(sys, "_MEIPASS", None), sys.executable)

    def as_frozen(exe, mei):
        sys.frozen = True
        sys.executable = exe
        if mei is None:
            if hasattr(sys, "_MEIPASS"):
                del sys._MEIPASS
        else:
            sys._MEIPASS = mei

    try:
        exe_dir = os.path.join(tmp, "KARDS")
        os.makedirs(exe_dir)
        fake_exe = os.path.join(exe_dir, "KARDS.exe")
        open(fake_exe, "wb").close()

        # P5 扁平：_MEIPASS = exe 目录；即便残留旧 _internal/ 也应返回 exe 目录
        legacy = os.path.join(exe_dir, "_internal")
        os.makedirs(legacy)
        as_frozen(fake_exe, exe_dir)
        check("扁平版 has_meipass=False", upd.has_meipass() is False)
        check("扁平版 can_self_update 指向 exe 目录（无视图残留 _internal）",
              upd.can_self_update() == exe_dir, str(upd.can_self_update()))
        check("扁平版 restart_dir 指向 exe 目录", upd.restart_dir() == exe_dir)
        check("扁平版需要暂存安装", upd.needs_staged_install() is True)

        # P6 布局：_MEIPASS = exe_dir/_internal
        as_frozen(fake_exe, legacy)
        check("6.x 版 can_self_update 指向 _internal",
              upd.can_self_update() == legacy, str(upd.can_self_update()))
        check("6.x 版 restart_dir 指向 exe 目录", upd.restart_dir() == exe_dir)

        # 更新 bat：staged 是扁平包（无 _internal）时应清理旧残留
        as_frozen(fake_exe, exe_dir)
        staged = os.path.join(tmp, "staged")
        os.makedirs(staged)
        with open(os.path.join(staged, "KARDS.exe"), "wb") as f:
            f.write(b"NEW")
        bat = upd.write_update_bat(pid=987654, exe=fake_exe, args=[], staged=staged)
        txt = io.open(bat, "rb").read().decode("mbcs")
        check("bat 含扁平包清理旧 _internal 的语句",
              "if not exist" in txt and "_internal" in txt and "rd /s /q" in txt)
        check("bat 仍含 xcopy 覆盖", "xcopy /E /Y" in txt and "/H /R" in txt)
        os.remove(bat)
    finally:
        if saved[0] is None:
            if hasattr(sys, "frozen"):
                del sys.frozen
        else:
            sys.frozen = saved[0]
        if saved[1] is None:
            if hasattr(sys, "_MEIPASS"):
                del sys._MEIPASS
        else:
            sys._MEIPASS = saved[1]
        sys.executable = saved[2]
        shutil.rmtree(tmp, ignore_errors=True)


def _mini_flat_zip(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("KARDS/KARDS.exe", b"MZ fake")
        z.writestr("KARDS/VERSION.txt", "9.9.9.9\n")
        z.writestr("KARDS/models/t1.json", '{"name":"T1"}')
        z.writestr("KARDS/models/t2.json", '{"name":"T2"}')
        z.writestr("KARDS/models/readme.txt", "not a template")
    return path


def test_installer_flat():
    print("\n3. apk/install.py：扁平 zip 安装/模板/覆盖清理")
    import install as inst
    tmp = tempfile.mkdtemp(prefix="kards_win7_inst_")
    try:
        z = _mini_flat_zip(os.path.join(tmp, "mini.zip"))
        check("zip_version 读取顶层 VERSION.txt", inst.zip_version(z) == "9.9.9.9")
        target = os.path.join(tmp, "安装 目录 KARDS")
        inst.extract(z, target)
        check("KARDS.exe 落在安装目录根", os.path.isfile(os.path.join(target, "KARDS.exe")))
        check("扁平布局没有 _internal",
              not os.path.exists(os.path.join(target, "_internal")))
        check("models/ 在安装目录根", os.path.isdir(os.path.join(target, "models")))
        n, _size = inst.models_info(target)
        check("models_info 只数 json（2 套）", n == 2, str(n))
        removed = inst.remove_models(target)
        check("remove_models 删除 2 套", removed == 2, str(removed))
        check("models/ 已删除", not os.path.isdir(os.path.join(target, "models")))

        # 覆盖安装：旧 PyInstaller 6 的 _internal 残留应被清掉
        os.makedirs(os.path.join(target, "_internal", "old"), exist_ok=True)
        with open(os.path.join(target, "_internal", "old", "x.dll"), "wb") as f:
            f.write(b"old")
        inst.cleanup_old(target)
        check("覆盖安装清理旧 _internal",
              not os.path.exists(os.path.join(target, "_internal")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_real_flat_zip():
    print("\n4. 实包验证：KARDS_win7.zip 沙箱安装 + 冒烟")
    real_zip = os.path.join(ROOT, "pyinst", "dist_win7", "KARDS_win7.zip")
    if not os.path.isfile(real_zip):
        print("  (跳过：尚未构建 pyinst/dist_win7/KARDS_win7.zip)")
        return
    import install as inst
    tmp = tempfile.mkdtemp(prefix="kards_win7_real_")
    orig = (inst.download, inst.find_uninstaller, inst.make_shortcut,
            inst.DATA_DIR, inst.cleanup_old)
    try:
        target = os.path.join(tmp, "KARDS 安装 测试")

        def fake_download(dest):
            shutil.copyfile(real_zip, dest)
            return True

        inst.download = fake_download
        inst.find_uninstaller = lambda: None       # 跳过注册表/卸载器复制
        inst.make_shortcut = lambda *a, **k: None
        inst.DATA_DIR = os.path.join(tmp, "data")
        os.makedirs(inst.DATA_DIR, exist_ok=True)
        res = inst.install_core(target, keep_models=True, open_dir=False)
        check("install_core 报告安装成功", res.get("exe_ok") is True and
              os.path.isfile(os.path.join(target, "KARDS.exe")))
        check("安装后是扁平布局（无 _internal）",
              not os.path.exists(os.path.join(target, "_internal")))
        n_models = len([x for x in os.listdir(os.path.join(target, "models"))
                        if x.endswith(".json")])
        check("安装后 models 套数正确（12）", n_models == 12, str(n_models))
        check("报告保留模板数匹配", res.get("models") == n_models, str(res.get("models")))
        env = dict(os.environ)
        env["KARDS_DATA_DIR"] = os.path.join(tmp, "game_data")
        r = subprocess.run([os.path.join(target, "KARDS.exe"), "--smoke"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=180, env=env)
        out = (r.stdout or "") + (r.stderr or "")
        check("安装后的 KARDS.exe 可运行（--smoke）",
              r.returncode == 0 and "[smoke]" in out,
              f"rc={r.returncode} {out.strip()[-120:]}")

        # 再装一次并选择删除模板 + 旧 _internal 残留清理
        os.makedirs(os.path.join(target, "_internal", "x"), exist_ok=True)
        res2 = inst.install_core(target, keep_models=False, open_dir=False)
        check("覆盖安装清掉旧 _internal",
              not os.path.exists(os.path.join(target, "_internal")))
        check("--no-models 等价选择后 models/ 为空/不存在",
              not os.path.isdir(os.path.join(target, "models")) or
              len(os.listdir(os.path.join(target, "models"))) == 0)
        check("二次安装成功", res2.get("exe_ok") is True and res2.get("models") == 0)
    finally:
        (inst.download, inst.find_uninstaller, inst.make_shortcut,
         inst.DATA_DIR, inst.cleanup_old) = orig
        shutil.rmtree(tmp, ignore_errors=True)


def test_gc_spawn():
    print("\n5. apk/uninstall.py：后台清理进程的启动标志")
    import uninstall as un
    captured = {}

    class FakePopen(object):
        def __init__(self, cmd, **kw):
            captured["cmd"] = cmd
            captured["flags"] = kw.get("creationflags", 0)

    orig = un.subprocess.Popen
    try:
        un.subprocess.Popen = FakePopen
        un._spawn_detached(["cmd", "/c", "kards_gc_x.bat"])
    finally:
        un.subprocess.Popen = orig
    flags = captured.get("flags", 0)
    check("使用 CREATE_NO_WINDOW", bool(flags & 0x08000000), hex(flags))
    check("使用 CREATE_NEW_PROCESS_GROUP", bool(flags & 0x00000200), hex(flags))
    # PyInstaller 5 onefile exe 被 DETACHED_PROCESS 启动会 0xC000013A 静默退出
    check("不使用 DETACHED_PROCESS", not (flags & 0x00000008), hex(flags))

    exe = os.path.join(ROOT, "pyinst", "dist_tools_win7", "KARDS卸载器.exe")
    if not os.path.isfile(exe):
        print("  (跳过实包 gc：未找到 pyinst/dist_tools_win7/KARDS卸载器.exe)")
        return
    tmp = tempfile.mkdtemp(prefix="kards_gc_t_")
    target = os.path.join(tmp, "安装 目录")
    os.makedirs(target)
    for name in ("KARDS.exe", "KARDS卸载器.exe", "data.bin"):
        with open(os.path.join(target, name), "wb") as f:
            f.write(b"x" * 64)
    try:
        p = un._spawn_detached([exe, "--gc", target, exe])
        try:
            rc = p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
            rc = "timeout"
        check("--gc 子进程正常退出(rc=0)", rc == 0, str(rc))
        gone = False
        for _ in range(120):
            if not os.path.isdir(target):
                gone = True
                break
            time.sleep(0.5)
        check("--gc 删掉整个安装目录", gone,
              str(os.listdir(target) if os.path.isdir(target) else ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    print(f"Python {sys.version.split()[0]}  |  {sys.executable}")
    test_spec_compat()
    test_update_layout()
    test_installer_flat()
    test_real_flat_zip()
    test_gc_spawn()
    print()
    if FAIL:
        print(f"失败 {len(FAIL)} 项: {FAIL}")
        return 1
    print("ALL WIN7 LAYOUT TESTS OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
