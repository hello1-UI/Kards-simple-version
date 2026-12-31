# -*- coding: utf-8 -*-
"""GitHub Release 上传工具

用法:
    GITHUB_TOKEN=<token> python debug/make_release.py [tag] [资产1 资产2 ...]

不带参数时：
    tag  = 从 KARDS.py 的 VERSION 推导（v1.2.0.3）
    资产 = KARDS.zip + KARDS_SimpleVersion-Setup.zip（存在才上传）
           + 自动生成的 SHA256SUMS.txt

行为：
    1. 为本次上传的每个 zip 算 SHA256，写出 SHA256SUMS.txt 一起上传
       （客户端 kards_update 会拿它对下载到的包做完整性校验；
        没有它，客户端只能"未校验"地安装，镜像源也就用不了了）
    2. 若同名 tag 的 Release 已存在，先删掉（便于反复执行）
    3. POST /releases 创建 Release
    4. 逐个上传资产（二进制 POST，timeout 放宽到 600s）

配套: 推送代码用 debug/push_via_api.py（推送 ≠ 发 Release，两者分开）
"""
import json
import os
import re
import http.client
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# 本机代理对 GitHub 的大请求会 502 / 中途掐断，GitHub 域名一律直连
_GH_HOSTS = ("api.github.com,uploads.github.com,github.com,"
             "codeload.github.com,raw.githubusercontent.com,"
             "objects.githubusercontent.com")
for _k in ("no_proxy", "NO_PROXY"):
    os.environ[_k] = ",".join(x for x in (os.environ.get(_k, ""), _GH_HOSTS) if x)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gh_dns                                        # noqa: E402
gh_dns.install()

OWNER, REPO = "hello1-UI", "Kards-simple-version"
API = f"https://api.github.com/repos/{OWNER}/{REPO}"
TOKEN = os.environ.get("GITHUB_TOKEN")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def api(method, url, payload=None, raw=None, ctype=None, timeout=60, tries=3):
    data, headers = None, {}
    if raw is not None:
        data = raw
        headers["Content-Type"] = ctype or "application/octet-stream"
    elif payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    last = "?"
    for i in range(1, tries + 1):
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", f"Bearer {TOKEN}")
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("Connection", "close")
        for k, v in headers.items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                return r.status, (json.loads(body) if body else {})
        except urllib.error.HTTPError as e:
            body = e.read()
            try:
                body = json.loads(body)
            except Exception:
                body = body[:400]
            if e.code in (429, 500, 502, 503, 504) and i < tries:
                last = f"HTTP {e.code}"
            else:
                return e.code, body
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            last = f"{type(e).__name__}: {e}"[:120]
        if i < tries:
            wait = min(2 * i, 15)
            print(f"    网络异常（{last}），{wait}s 后重试 {i}/{tries - 1}")
            time.sleep(wait)
    return 0, f"连续 {tries} 次网络失败：{last}"


def version_tag():
    src = open(os.path.join(ROOT, "KARDS.py"), encoding="utf-8").read()
    m = re.search(r"^VERSION\s*=\s*\(([^)]+)\)", src, re.M)
    if not m:
        raise SystemExit("找不到 VERSION 常量")
    nums = [p.strip() for p in m.group(1).split(",") if p.strip()]
    return "v" + ".".join(nums)


def write_sums(paths, out_dir):
    """为要上传的资产生成 SHA256SUMS.txt（标准 `sha256sum` 格式）。

    客户端（kards_update.parse_sums）按「哈希 + 两空格 + 文件名」解析，
    所以这里必须严格用这个格式，别改成 JSON 或 csv。
    """
    import hashlib
    lines = []
    for p in paths:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(262144), b""):
                h.update(chunk)
        lines.append(f"{h.hexdigest()}  {os.path.basename(p)}")
    out = os.path.join(out_dir, "SHA256SUMS.txt")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return out


def main():
    if not TOKEN:
        raise SystemExit("请设置 GITHUB_TOKEN=<token>")

    args = sys.argv[1:]
    tag = args[0] if args and args[0].startswith("v") else version_tag()
    if args and args[0].startswith("v"):
        assets = args[1:]
    else:
        assets = args or ["KARDS.zip", "KARDS_SimpleVersion-Setup.zip"]

    paths = []
    for a in assets:
        p = a if os.path.isabs(a) else os.path.join(ROOT, a)
        if os.path.isfile(p):
            paths.append(p)
        else:
            print(f"⚠ 跳过（不存在）: {a}")
    if not paths:
        raise SystemExit("没有可上传的资产")

    sums = write_sums(paths, ROOT)
    paths.append(sums)

    print(f"tag = {tag}")
    print("资产:")
    for p in paths:
        print(f"  {os.path.basename(p)}  {os.path.getsize(p)/1048576:.2f} MB")

    # 1. 删掉同名 tag 的旧 Release（可重复执行）
    st, rel = api("GET", f"{API}/releases/tags/{tag}")
    if st == 200:
        print(f"  已存在 Release (id={rel['id']})，先删除 ...")
        api("DELETE", f"{API}/releases/{rel['id']}")
    elif st != 404:
        raise SystemExit(f"查询 Release 失败: {st} {rel}")

    # 2. 创建 Release
    #
    # 正文会被客户端的自动更新窗口直接显示（kards_update.check_latest 取 body 当 notes），
    # 所以优先用项目根目录的 RELEASE_NOTES.md；没有才退回通用说明。
    notes_path = os.path.join(ROOT, "RELEASE_NOTES.md")
    if os.path.isfile(notes_path):
        with open(notes_path, encoding="utf-8") as f:
            notes = f.read().strip()
        print(f"  更新说明: RELEASE_NOTES.md ({len(notes)} 字)")
    else:
        notes = (f"KARDS 简化版 {tag}\n\n"
                 "下载 `KARDS_SimpleVersion-Setup.zip` → 解压 → 双击 `KARDS安装器.exe`，"
                 "安装时可自定义安装路径。")

    st, rel = api("POST", f"{API}/releases", {
        "tag_name": tag,
        "name": f"KARDS 简化版 {tag}",
        "body": notes,
        "draft": False,
        "prerelease": False,
    })
    if st not in (200, 201):
        raise SystemExit(f"创建 Release 失败: {st} {rel}")
    print(f"  创建成功: {rel['html_url']}")

    # 3. 上传资产
    #
    # ⚠ 本机网络对 GitHub 是间歇性可达的（同一域名几秒内可能一次成功一次超时），
    #   所以单个资产必须重试。之前没有重试，一次抖动就白白浪费一次发版。
    #   另外：GitHub 的资产上传端点是 **uploads.github.com**，和 api.github.com
    #   是两个主机 —— gh_dns 若把 uploads 指错 IP，拿到的会是 404 而不是
    #   连接错误，看起来像"Release 不存在"，非常容易误判。
    up = rel["upload_url"].split("{")[0]
    failed = []
    for p in paths:
        name = os.path.basename(p)
        with open(p, "rb") as f:
            blob = f.read()
        done = False
        for attempt in range(1, 4):
            print(f"  上传 {name} (第 {attempt} 次, {len(blob)/1048576:.1f} MB) ...",
                  end="", flush=True)
            ext = os.path.splitext(name)[1].lower()
            ctype = {".txt": "text/plain; charset=utf-8",
                     ".mp4": "video/mp4",
                     ".png": "image/png"}.get(ext, "application/zip")
            st, res = api("POST", f"{up}?name={urllib.parse.quote(name)}",
                          raw=blob, ctype=ctype, timeout=900)
            if st in (200, 201):
                print(f" OK {res.get('size', 0)/1048576:.1f} MB")
                done = True
                break
            print(f" 失败 {st} {str(res)[:160]}")
            time.sleep(3 * attempt)
        if not done:
            failed.append(name)

    if failed:
        raise SystemExit(f"\n=== RELEASE_PARTIAL === 以下资产上传失败: {failed}\n"
                         f"Release 已创建: {rel['html_url']}（可重跑本脚本重试）")

    print(f"\n=== RELEASE_OK === {rel['html_url']}")


if __name__ == "__main__":
    main()
