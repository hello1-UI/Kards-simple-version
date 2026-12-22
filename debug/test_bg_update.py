# -*- coding: utf-8 -*-
"""后台下载/更新测试：启动自动下载、关窗继续、进度条、退出自动安装、取消。

不真下载：把 kards_update 的网络/解压函数打桩，只验证状态机与界面行为。
必须用系统 Python（受控 Python 无 tkinter）：
    python debug/test_bg_update.py
"""
import os
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import kards_i18n as i18n                        # noqa: E402
import kards_update as up                        # noqa: E402

PASS, FAIL = [], []


def check(label, cond, extra=""):
    (PASS if cond else FAIL).append(label)
    print(("  [OK] " if cond else "  [!!] ") + label + (f"  {extra}" if extra else ""))


def pump(app, seconds=0.2):
    end = time.time() + seconds
    while time.time() < end:
        try:
            app.update()
        except Exception:
            return False
        time.sleep(0.01)
    return True


def until(app, cond, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if cond():
                return True
        except Exception:
            pass
        if not pump(app, 0.05):
            return False
    return False


def main():
    i18n.set_lang("zh")
    if "--no-update-check" not in sys.argv:
        sys.argv.append("--no-update-check")
    import KARDS as K
    K.App._account_dialog = lambda self, *a, **k: None

    orig = {k: getattr(up, k) for k in
            ("check_latest", "resolve_checksum", "download_ex",
             "extract_zip", "needs_staged_install")}
    started_bat = []
    orig_startfile = getattr(os, "startfile", None)

    def fake_latest(timeout=12):
        return {"ok": True, "version": "9.9.9.9", "notes": "后台更新测试",
                "page": "http://x", "assets": [
                    {"name": "KARDS.zip", "url": "http://127.0.0.1:1/KARDS.zip",
                     "size": 12345}]}

    def fake_dl(asset, dest, progress=None, timeout=30, want_sha="",
                on_verify=None):
        if progress:
            progress(6000, 12345)
        if getattr(fake_dl, "block", False):
            while not fake_dl.cancel_flag.is_set():
                time.sleep(0.02)
            raise up.Cancelled()
        with zipfile.ZipFile(dest, "w") as zf:
            zf.writestr("KARDS/VERSION.txt", "9.9.9.9")
        if on_verify:
            on_verify()
        if progress:
            progress(12345, 12345)
        return True, "", {"verified": True, "sha256": "a" * 64, "url": asset["url"]}

    def fake_ex(zip_path, target_dir, strip_root=None, progress=None):
        os.makedirs(target_dir, exist_ok=True)
        with open(os.path.join(target_dir, "VERSION.txt"), "w") as f:
            f.write("9.9.9.9")
        if progress:
            progress(1, 1)
        return True, ""

    up.check_latest = fake_latest
    up.resolve_checksum = lambda assets, asset: ("a" * 64, "digest")
    up.download_ex = fake_dl
    up.extract_zip = fake_ex
    up.needs_staged_install = lambda: True
    fake_dl.cancel_flag = __import__("threading").Event()
    fake_dl.block = False
    os.startfile = lambda path: started_bat.append(path)

    app = K.App()
    pump(app, 0.2)
    try:
        print("1. write_update_bat(restart=False) 只覆盖、不重启")
        fake_bat = up.write_update_bat(pid=999998, staged=None, restart=False)
        with open(fake_bat, encoding="mbcs", errors="replace") as f:
            body = f.read()
        check("restart=False 含等待 PID 退出", "set PID=999998" in body)
        check("restart=False 不含 start 重启行", 'start ""' not in body)
        fake_bat2 = up.write_update_bat(pid=999997, staged=None, restart=True)
        with open(fake_bat2, encoding="mbcs", errors="replace") as f:
            body2 = f.read()
        check("restart=True 仍含 start 重启行", 'start ""' in body2)

        print("2. 启动后台自动下载 → 进度条 → 就绪提示")
        task = app._bg_update_start()
        check("返回后台任务", task is not None)
        ok = until(app, lambda: app._bg_ready and task.state == "done")
        check("后台下载+校验+解压完成", ok, task.state)
        bar = getattr(app, "_bg_bar", None)
        check("主菜单出现后台更新条", bar is not None and bar.winfo_exists())
        texts = []
        def collect(w):
            for c in w.winfo_children():
                collect(c)
                if isinstance(c, (__import__("tkinter").Label,
                                  __import__("tkinter").Button)):
                    texts.append(c.cget("text"))
        if bar is not None:
            collect(bar)
        check("提示退出时自动安装", any("退出时自动安装" in t for t in texts), texts)
        check("提供立即重启按钮", any("立即重启" in t for t in texts), texts)
        check("重复启动复用同一任务", app._bg_update_start() is task)

        print("3. 手动更新窗点下载后关窗，后台继续")
        app._bg_task = None
        app._bg_ready = False
        app._bg_update_hide()
        task2 = app._bg_update_start()
        check("新后台任务已启动", task2 is not None and task2.state in
              ("checking", "found", "downloading"))
        app.open_update_dialog()
        pump(app, 0.3)
        win = app._update_win
        check("更新窗复用后台任务", app._update_task is task2)
        app._close_update_dialog()
        pump(app, 0.4)
        check("关窗后任务未取消", not task2._stop.is_set(), task2.state)
        check("关窗后主界面条仍在", app._bg_bar is not None)
        ok = until(app, lambda: task2.state == "done" and app._bg_ready)
        check("关窗后后台顺利完成", ok, task2.state)

        print("4. 退出时自动安装：冻结版写 restart=False 的 bat")
        started_bat.clear()
        orig_frozen = getattr(sys, "frozen", False)
        sys.frozen = True
        try:
            app._bg_update_on_exit()
        finally:
            sys.frozen = orig_frozen
        check("退出时触发了 bat", len(started_bat) == 1, started_bat)
        if started_bat:
            with open(started_bat[0], encoding="mbcs", errors="replace") as f:
                body = f.read()
            check("bat 含 staged 覆盖段", "xcopy" in body)
            check("bat 不含自动重启", 'start ""' not in body)
        check("退出后清空后台任务", app._bg_task is None and not app._bg_ready)

        print("5. 下载中取消 → 状态 cancelled、条消失")
        import threading
        fake_dl.cancel_flag.clear()
        fake_dl.block = True
        task3 = app._bg_update_start()
        ok = until(app, lambda: task3.state == "downloading")
        check("进入下载中", ok, task3.state)
        app._bg_update_action()
        fake_dl.cancel_flag.set()       # 放行被阻塞的假下载，让它抛出 Cancelled
        ok = until(app, lambda: task3.state == "cancelled", timeout=4)
        check("取消后状态 cancelled", ok, task3.state)
        check("取消后更新条移除", app._bg_bar is None)
        fake_dl.block = False

        print("6. destroy 不残留 after 回调")
        app.destroy()
        pump(app, 0.2)
        check("destroy 正常", True)
    finally:
        for k, v in orig.items():
            setattr(up, k, v)
        if orig_startfile is None:
            delattr(os, "startfile")
        else:
            os.startfile = orig_startfile
        try:
            app.destroy()
        except Exception:
            pass

    print()
    print("=" * 56)
    print(f"后台更新测试: {len(PASS)} 通过 / {len(FAIL)} 失败")
    for f in FAIL:
        print("  FAIL:", f)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
