# -*- coding: utf-8 -*-
"""LuLu 棱镜工作台 —— 更新器。

优先用本机 git 拉取；没有 git 或拉不动时，退回 GitHub 分支 zip 覆盖。
config.json / models / taggers / bin / logs / runtime 这些用户数据一律不碰。

单独使用：
    python updater.py check     看有没有新的
    python updater.py update    直接更新（本地有改动时会拒绝）
    python updater.py update --force   丢弃本地改动强制对齐远端
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

REPO = "373AA/prompt-prism-tool"
BRANCH = "main"
API_URL = f"https://api.github.com/repos/{REPO}/commits/{BRANCH}"
ZIP_URL = f"https://github.com/{REPO}/archive/refs/heads/{BRANCH}.zip"
GH_PROXY = "https://gh-proxy.com/"
UA = "lulu-prism-launcher/1.1"

# 用户自己的东西：更新时一律跳过，连备份都不需要
KEEP = {
    "config.json", ".secrets", "models", "taggers", "bin",
    "logs", "runtime", "backup", "__pycache__", ".git",
    "version.json", "dist", "build", "_launcher",
    "LuLu启动器.exe", ".buildenv",
}
# 这些后缀即使散落在别处也不覆盖
KEEP_SUFFIX = {".gguf", ".onnx", ".onnx.data", ".log", ".pyc"}


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _git(args, d, timeout=120):
    return subprocess.run(["git", "-C", str(d)] + args, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def git_available(d: Path) -> bool:
    if not (d / ".git").exists():
        return False
    try:
        return _git(["rev-parse", "--is-inside-work-tree"], d, 15).returncode == 0
    except Exception:
        return False


def local_commit(d: Path) -> str:
    r = _git(["rev-parse", "--short", "HEAD"], d)
    return r.stdout.strip() if r.returncode == 0 else ""


def dirty_files(d: Path) -> list[str]:
    r = _git(["status", "--porcelain"], d)
    if r.returncode != 0:
        return []
    return [ln[3:].strip() for ln in r.stdout.splitlines() if ln.strip()]


def read_version(d: Path) -> str:
    p = d / "version.json"
    if p.exists():
        try:
            return str(json.loads(p.read_text(encoding="utf-8")).get("version") or "")
        except Exception:
            pass
    md = d / "README.md"
    if md.exists():
        m = re.search(r"\*\*v(\d+\.\d+[^*\s]*)\*\*", md.read_text(encoding="utf-8", errors="replace"))
        if m:
            return "v" + m.group(1)
    return ""


def write_version(d: Path, commit: str):
    p = d / "version.json"
    old = {}
    if p.exists():
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            old = {}
    old.update({"version": read_version(d) or old.get("version", ""),
                "commit": commit, "date": time.strftime("%Y-%m-%d %H:%M"), "repo": REPO})
    p.write_text(json.dumps(old, ensure_ascii=False, indent=2), encoding="utf-8")


def _http(url: str, timeout=30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        return opener.open(req, timeout=timeout).read()
    except urllib.error.URLError:
        # 直连不行，交给系统代理再试一次（国内网络常见）
        return urllib.request.urlopen(req, timeout=timeout).read()


def remote_commit_via_api() -> tuple[str, str]:
    """返回 (sha, 提交标题)。国内直连 GitHub API 常常超时，先试代理前缀。"""
    last = ""
    for url in (GH_PROXY + f"https://api.github.com/repos/{REPO}/commits/{BRANCH}",
                f"https://api.github.com/repos/{REPO}/commits/{BRANCH}"):
        try:
            j = json.loads(_http(url, 25).decode("utf-8", "replace"))
            return str(j.get("sha", ""))[:7], (j.get("commit", {}).get("message") or "").splitlines()[0]
        except Exception as e:  # noqa: BLE001
            last = str(e)
    raise RuntimeError("拿不到远端版本：" + last[:160])


def check(d: Path | None = None) -> dict:
    d = d or app_dir()
    out = {"dir": str(d), "mode": "git" if git_available(d) else "zip",
           "version": read_version(d), "local": "", "remote": "", "behind": 0,
           "dirty": [], "log": [], "error": ""}
    try:
        if out["mode"] == "git":
            out["local"] = local_commit(d)
            out["dirty"] = dirty_files(d)
            r = _git(["fetch", "origin", BRANCH, "--quiet"], d, 180)
            if r.returncode != 0:
                # fetch 失败（代理/网络）时退回 API 比对
                out["mode"] = "api"
                out["remote"] = remote_commit_via_api()[0]
            else:
                out["remote"] = _git(["rev-parse", "--short", f"origin/{BRANCH}"], d).stdout.strip()
                lg = _git(["log", "--oneline", f"HEAD..origin/{BRANCH}", "-n", "8"], d)
                out["log"] = [x for x in lg.stdout.splitlines() if x.strip()]
                out["behind"] = len(out["log"])
                return out
        else:
            out["remote"] = remote_commit_via_api()[0]
            out["local"] = json.loads((d / "version.json").read_text(encoding="utf-8")).get("commit", "") \
                if (d / "version.json").exists() else ""
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)
        return out
    if out["mode"] == "api" and out["remote"] and out["local"] and \
            out["remote"] != out["local"][:7]:
        out["behind"] = 1
        out["log"] = [f"远端最新 {out['remote']}（本地 {out['local']}）"]
    return out


def _backup(d: Path, files: list[str]) -> str:
    if not files:
        return ""
    root = d / "backup" / time.strftime("%Y%m%d-%H%M%S")
    for rel in files:
        src = d / rel
        if not src.is_file():
            continue
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(src, dst)
        except Exception:
            pass
    return str(root)


def update_git(d: Path, force: bool = False) -> dict:
    """git 模式更新。有本地改动且不 force 时直接拒绝，避免抹掉还没提交的活。"""
    dirty = dirty_files(d)
    if dirty and not force:
        return {"ok": False, "need_force": True, "dirty": dirty,
                "msg": f"本地有 {len(dirty)} 个文件改过没提交，先提交再更新，或者选强制覆盖"}
    bak = _backup(d, dirty) if dirty else ""
    if force:
        _git(["fetch", "origin", BRANCH], d, 180)
        r = _git(["reset", "--hard", f"origin/{BRANCH}"], d, 180)
    else:
        r = _git(["pull", "--ff-only", "origin", BRANCH], d, 180)
    if r.returncode != 0:
        return {"ok": False, "msg": (r.stdout + r.stderr).strip()[-600:], "backup": bak}
    write_version(d, local_commit(d))
    return {"ok": True, "msg": "已更新到远端最新", "backup": bak,
            "commit": local_commit(d), "version": read_version(d)}


def _safe_member(name: str) -> bool:
    p = Path(name)
    if p.is_absolute() or ".." in p.parts:
        return False
    if p.parts and p.parts[0] in KEEP:
        return False
    return p.suffix.lower() not in KEEP_SUFFIX


def update_zip(d: Path, log=None) -> dict:
    """没有 git 时的办法：下分支 zip，解压后按白名单覆盖。"""
    say = log or (lambda s: None)
    tmp = Path(tempfile.mkdtemp(prefix="lulu_upd_"))
    try:
        data = b""
        for url in (ZIP_URL, GH_PROXY + ZIP_URL):
            try:
                say("下载更新包…")
                data = _http(url, 180)
                if len(data) > 4096:
                    break
            except Exception as e:  # noqa: BLE001
                say(f"  这条线不行：{str(e)[:80]}")
        if not data:
            return {"ok": False, "msg": "下载失败，检查网络或代理"}
        z = tmp / "pkg.zip"
        z.write_bytes(data)
        say(f"包大小 {len(data) // 1024} KB，解压…")
        with zipfile.ZipFile(z) as f:
            names = f.namelist()
            f.extractall(tmp)
        tops = {Path(n).parts[0] for n in names if Path(n).parts}
        src_root = tmp / sorted(tops)[0]
        changed, skipped = [], []
        for f in sorted(src_root.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(src_root)
            if not _safe_member(str(rel)):
                skipped.append(str(rel))
                continue
            dst = d / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                if dst.exists() and dst.read_bytes() == f.read_bytes():
                    continue
            except Exception:
                pass
            shutil.copy2(f, dst)
            changed.append(str(rel))
        sha = ""
        try:
            sha = remote_commit_via_api()[0]
        except Exception:
            pass
        write_version(d, sha)
        return {"ok": True, "msg": f"覆盖 {len(changed)} 个文件，跳过 {len(skipped)} 个",
                "changed": changed[:50], "skipped": skipped[:50], "commit": sha}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def do_update(d: Path | None = None, force: bool = False, log=None) -> dict:
    d = d or app_dir()
    say = log or (lambda s: None)
    if git_available(d):
        say("检测到 git 仓库，走 git 更新…")
        r = update_git(d, force)
        if r.get("backup"):
            say(f"  改动已备份到 {r['backup']}")
        return r
    say("没有 git，改用 zip 覆盖…")
    return update_zip(d, say)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    force = "--force" in sys.argv
    here = app_dir()
    if cmd == "check":
        info = check(here)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        print("\n有新版本" if info.get("behind") else "\n已是最新")
    elif cmd == "update":
        print(json.dumps(do_update(here, force, print), ensure_ascii=False, indent=2))
    else:
        print("用法：python updater.py [check|update] [--force]")