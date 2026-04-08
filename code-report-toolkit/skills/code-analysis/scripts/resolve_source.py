#!/usr/bin/env python3
"""
resolve_source.py — 将本地项目路径或 GitHub URL 解析为可扫描的本地目录。

用法:
  python3 resolve_source.py <source> [--output /tmp/prepared_source.json]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse


DEFAULT_WORKDIR = Path("/tmp/code-report-toolkit-sources")


def _sanitize_repo_dir(owner: str, repo: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", f"{owner}_{repo}")


def _parse_github_repo(url: str) -> tuple[str, str, str]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() != "github.com":
        raise ValueError(f"暂不支持的远程仓库地址：{url}")

    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        raise ValueError(f"无法从 URL 解析 owner/repo：{url}")

    owner = parts[0]
    repo = parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]

    clone_url = f"https://github.com/{owner}/{repo}.git"
    return owner, repo, clone_url


def _prepare_local_path(source: str) -> dict:
    project_dir = Path(source).expanduser().resolve()
    if not project_dir.is_dir():
        raise ValueError(f"不是有效目录：{project_dir}")

    return {
        "source_kind": "local_path",
        "input": source,
        "project_dir": str(project_dir),
        "project_name": project_dir.name,
    }


def _prepare_github_url(source: str, workdir: Path) -> dict:
    owner, repo, clone_url = _parse_github_repo(source)
    repo_dir = workdir / _sanitize_repo_dir(owner, repo)
    git_dir = repo_dir / ".git"

    workdir.mkdir(parents=True, exist_ok=True)

    if git_dir.is_dir():
        status = "reused_existing_clone"
    elif repo_dir.exists():
        raise ValueError(f"目标目录已存在但不是 git 仓库：{repo_dir}")
    else:
        cmd = ["git", "clone", clone_url, str(repo_dir)]
        result = subprocess.run(cmd, check=False, capture_output=True, text=True)
        if result.returncode != 0:
            stderr = result.stderr.strip() or result.stdout.strip() or "未知错误"
            raise RuntimeError(f"git clone 失败：{stderr}")
        status = "cloned"

    return {
        "source_kind": "github_url",
        "input": source,
        "project_dir": str(repo_dir.resolve()),
        "project_name": repo,
        "clone_url": clone_url,
        "clone_status": status,
    }


def resolve_source(source: str, workdir: Path) -> dict:
    if re.match(r"^https?://", source):
        return _prepare_github_url(source, workdir)
    return _prepare_local_path(source)


def main() -> None:
    parser = argparse.ArgumentParser(description="解析本地路径或 GitHub URL，准备源码目录")
    parser.add_argument("source", help="本地项目路径或 GitHub URL")
    parser.add_argument("--workdir", default=str(DEFAULT_WORKDIR), help="远程仓库 clone 目录")
    parser.add_argument("--output", "-o", help="输出 JSON 文件路径；默认打印到 stdout")
    args = parser.parse_args()

    payload = resolve_source(args.source, Path(args.workdir).expanduser())

    if args.output:
        output_path = Path(args.output).expanduser()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
