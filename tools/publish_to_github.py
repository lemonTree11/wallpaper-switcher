# -*- coding: utf-8 -*-
"""
一条命令完成：创建 GitHub 仓库 -> 写入仓库描述 -> 设置 topics -> 推送 main 分支。

为什么单独写这个脚本：
    本机网络下 github.com:443 被阻断（网页打不开），但 api.github.com 可访问、SSH(22) 可访问。
    所以"建仓库"只能走 REST API，"推代码"走 SSH，两者正好可以组合。

用法：
    python publish_to_github.py --token ghp_xxxxxxxx
    python publish_to_github.py --token ghp_xxxxxxxx --name my-wallpaper --private
    python publish_to_github.py --dry-run          # 只检查本地状态，不联网不推送

token 只需 classic PAT 的 repo 权限，用完即可在 GitHub 设置里删除。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
DEFAULT_NAME = "wallpaper-switcher"
DEFAULT_DESC = (
    "Windows 桌面壁纸自动切换工具（Python + Win32 API），"
    "支持定时轮换、6 种填充方式、托盘常驻。当前完成 M1 命令行核心。"
)
TOPICS = ["python", "windows", "wallpaper", "desktop", "pyside6", "automation"]


def api_request(method: str, path: str, token: str, payload: dict | None = None) -> tuple[int, dict]:
    """调用 GitHub REST API，返回 (状态码, 解析后的 JSON)。"""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "wallpaper-switcher-publisher",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8") or "{}"
            return resp.status, json.loads(body)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8") or "{}"
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"message": body}


def run_git(*args: str, cwd: Path) -> None:
    print(f"[git] git {' '.join(args)}")
    result = subprocess.run(["git", *args], cwd=str(cwd), text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败：{result.stderr.strip() or result.stdout.strip()}")
    if result.stdout.strip():
        print(result.stdout.strip())


def git_output(*args: str, cwd: Path) -> str:
    result = subprocess.run(["git", *args], cwd=str(cwd), text=True, capture_output=True)
    return result.stdout.strip()


def check_local(repo_dir: Path) -> None:
    """发布前确认本地是干净的 git 仓库，避免把半成品推上去。"""
    if not (repo_dir / ".git").exists():
        raise RuntimeError(f"{repo_dir} 不是 git 仓库，请先 git init 并提交")
    if not (repo_dir / "README.md").exists():
        raise RuntimeError("缺少 README.md，仓库会被推成空说明")
    dirty = git_output("status", "--porcelain", cwd=repo_dir)
    if dirty:
        print(f"[warn] 工作区有未提交的改动，将按当前已提交内容推送：\n{dirty}")
    print(f"[ok] 本地仓库就绪，分支 {git_output('rev-parse', '--abbrev-ref', 'HEAD', cwd=repo_dir)}"
          f"，最新提交 {git_output('log', '-1', '--oneline', cwd=repo_dir)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="创建 GitHub 仓库并推送当前项目")
    parser.add_argument("--token", help="GitHub classic PAT（需要 repo 权限）")
    parser.add_argument("--name", default=DEFAULT_NAME, help=f"仓库名，默认 {DEFAULT_NAME}")
    parser.add_argument("--desc", default=DEFAULT_DESC, help="仓库描述")
    parser.add_argument("--private", action="store_true", help="建私有仓库（默认公开）")
    parser.add_argument("--dry-run", action="store_true", help="只检查本地状态，不联网")
    parser.add_argument("--dir", default=".", help="项目目录，默认当前目录")
    args = parser.parse_args(argv)

    repo_dir = Path(args.dir).resolve()
    try:
        check_local(repo_dir)
        if args.dry_run:
            print("[ok] dry-run 结束，未做任何网络操作")
            return 0
        if not args.token:
            print("[ERROR] 缺少 --token；或用 --dry-run 只做本地检查")
            return 2

        # 1. 确认 token 身份
        status, me = api_request("GET", "/user", args.token)
        if status != 200:
            print(f"[ERROR] token 无效或权限不足（HTTP {status}）：{me.get('message')}")
            return 1
        owner = me["login"]
        print(f"[ok] 已认证：{owner}")

        # 2. 创建仓库（已存在时跳过创建，避免报错中断）
        status, repo = api_request(
            "POST",
            "/user/repos",
            args.token,
            {
                "name": args.name,
                "description": args.desc,
                "private": args.private,
                "has_issues": True,
                "has_wiki": False,
                "auto_init": False,
            },
        )
        if status == 201:
            print(f"[ok] 仓库已创建：{repo['html_url']}")
            print(f"[ok] 描述已写入：{repo['description']}")
        elif status == 422:
            print(f"[warn] 仓库 {owner}/{args.name} 已存在，跳过创建，改用现有仓库")
            status, repo = api_request("GET", f"/repos/{owner}/{args.name}", args.token)
            if status != 200:
                print(f"[ERROR] 读取现有仓库失败（HTTP {status}）：{repo.get('message')}")
                return 1
        else:
            print(f"[ERROR] 创建仓库失败（HTTP {status}）：{repo.get('message')}")
            return 1

        # 3. 设置 topics，方便别人搜到
        t_status, _ = api_request("PUT", f"/repos/{owner}/{args.name}/topics", args.token, {"names": TOPICS})
        print("[ok] topics 已设置" if t_status == 200 else f"[warn] topics 设置失败（HTTP {t_status}），不影响推送")

        # 4. 走 SSH 推送（本机 github.com:443 不通，SSH 可通）
        ssh_url = repo["ssh_url"]
        remote_url = git_output("remote", "get-url", "origin", cwd=repo_dir) if git_output(
            "remote", cwd=repo_dir
        ) else ""
        if remote_url:
            if remote_url != ssh_url:
                run_git("remote", "set-url", "origin", ssh_url, cwd=repo_dir)
        else:
            run_git("remote", "add", "origin", ssh_url, cwd=repo_dir)
        run_git("push", "-u", "origin", "HEAD:main", cwd=repo_dir)

        print(f"\n[done] {repo['html_url']}")
        print(f"[done] 描述：{repo['description']}")
        return 0

    except (RuntimeError, urllib.error.URLError) as exc:
        print(f"[ERROR] {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
