#!/usr/bin/env python3
"""
scan_project.py — 扫描项目目录，识别关键文件，输出 scan_result.json

用法:
  python3 scan_project.py <project_dir> [--output scan_result.json]
"""

import argparse
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Optional, Tuple

# ─── 语言识别 ────────────────────────────────────────────────────────────────

LANG_EXTENSIONS = {
    ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
    ".jsx": "JavaScript", ".tsx": "TypeScript", ".go": "Go",
    ".java": "Java", ".rb": "Ruby", ".rs": "Rust",
    ".cpp": "C++", ".cc": "C++", ".c": "C", ".cs": "C#",
    ".php": "PHP", ".swift": "Swift", ".kt": "Kotlin",
    ".sh": "Shell", ".bash": "Shell",
}

CODE_EXTENSIONS = set(LANG_EXTENSIONS.keys())

SKIP_DIRS = {
    ".git", ".svn", "node_modules", "__pycache__", ".pytest_cache",
    "venv", "env", ".venv", "dist", "build", "target", ".next",
    ".nuxt", "vendor", ".gradle", ".idea", ".vscode", "coverage",
    ".tox", ".mypy_cache", ".ruff_cache", "eggs", ".eggs",
}

ENTRY_PATTERNS = [
    "main.py", "main.ts", "main.tsx", "main.js", "main.go",
    "index.ts", "index.js", "index.py",
    "app.ts", "app.tsx", "app.js", "app.py",
    "server.ts", "server.tsx", "server.js", "server.py",
    "cli.ts", "cli.tsx", "cli.js", "cli.py",
    "__main__.py",
]

ROOT_ENTRY_PATTERNS = {
    "main.py", "main.ts", "main.tsx", "main.js", "main.go",
    "app.ts", "app.tsx", "app.js", "app.py",
    "server.ts", "server.tsx", "server.js", "server.py",
    "cli.ts", "cli.tsx", "cli.js", "cli.py",
    "__main__.py",
}

ENTRY_DIR_HINTS = {
    "src", "app", "cmd", "cli", "server", "bin",
}

NON_ENTRY_DIR_HINTS = {
    "components", "component", "widgets", "ui", "views", "screens",
}

HIGH_SIGNAL_PATH_PATTERNS = [
    (re.compile(r"(^|/)(main|app|server|cli)\.(tsx?|jsx?|py|go|rs|java|rb)$"), 120, "主入口文件"),
    (re.compile(r"(^|/)commands?\.(tsx?|jsx?|py|go|rs|java|rb)$"), 90, "命令注册中心"),
    (re.compile(r"(^|/)tools?\.(tsx?|jsx?|py|go|rs|java|rb)$"), 90, "工具注册中心"),
    (re.compile(r"(^|/)state/.*(AppState|Store|state).*\.(tsx?|jsx?|py|go|rs|java|rb)$"), 80, "状态中心"),
    (re.compile(r"(^|/)services/mcp/.*\.(tsx?|jsx?|py|go|rs|java|rb)$"), 75, "MCP 接入核心"),
    (re.compile(r"(^|/)services/plugins?/.*\.(tsx?|jsx?|py|go|rs|java|rb)$"), 75, "插件系统核心"),
    (re.compile(r"(^|/)services/tools?/.*\.(tsx?|jsx?|py|go|rs|java|rb)$"), 75, "工具执行核心"),
    (re.compile(r"(^|/)remote/.*\.(tsx?|jsx?|py|go|rs|java|rb)$"), 60, "远程执行核心"),
]

CONTENT_SIGNAL_PATTERNS = [
    (re.compile(r"\b(CommanderCommand|argparse|click\.|cobra\.Command|urfave/cli)\b"), 60, "CLI 入口特征"),
    (re.compile(r"\bgetCommands\s*\("), 55, "命令编排特征"),
    (re.compile(r"\b(getAllBaseTools|getTools|runTools|runToolUse)\s*\("), 55, "工具编排特征"),
    (re.compile(r"\b(createStore|getDefaultAppState|AppState)\b"), 50, "状态中心特征"),
    (re.compile(r"\b(MCP|ModelContextProtocol|ListMcpResourcesTool|ReadMcpResourceTool)\b"), 45, "MCP 特征"),
    (re.compile(r"\b(plugin|marketplace|refreshActivePlugins|loadKnownMarketplacesConfig)\b", re.IGNORECASE), 40, "插件特征"),
]


# ─── 文件扫描 ────────────────────────────────────────────────────────────────

def scan_project(root_dir: str) -> dict:
    root = Path(root_dir).resolve()
    files = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fname in filenames:
            ext = Path(fname).suffix.lower()
            if ext not in CODE_EXTENSIONS:
                continue
            fpath = Path(dirpath) / fname
            try:
                content = fpath.read_text(encoding="utf-8", errors="replace")
                loc = len([l for l in content.splitlines() if l.strip()])
            except Exception:
                continue
            rel = str(fpath.relative_to(root))
            files.append({
                "path": rel,
                "lang": LANG_EXTENSIONS[ext],
                "loc": loc,
                "ext": ext,
                "name": fname,
            })

    return files


def _is_probable_entry_file(file_info: dict) -> bool:
    path = Path(file_info["path"])
    name = file_info["name"].lower()
    parts = path.parts

    if name in ROOT_ENTRY_PATTERNS:
        if any(part.lower() in NON_ENTRY_DIR_HINTS for part in parts[:-1]):
            return False
        return True

    if name.startswith("index."):
        if len(parts) == 1:
            return True
        if any(part.lower() in NON_ENTRY_DIR_HINTS for part in parts[:-1]):
            return False
        if len(parts) >= 2 and parts[0] in ENTRY_DIR_HINTS and len(parts) == 2:
            return True
        return False

    if name in ENTRY_PATTERNS:
        if any(part.lower() in NON_ENTRY_DIR_HINTS for part in parts[:-1]):
            return False
        return True

    return False


def _score_core_file(root: Path, file_info: dict) -> Tuple[int, Optional[str], list[str]]:
    rel_path = file_info["path"]
    full_path = root / rel_path
    score = 0
    reasons = []

    for pattern, points, reason in HIGH_SIGNAL_PATH_PATTERNS:
        if pattern.search(rel_path):
            score += points
            reasons.append(reason)

    try:
        content = full_path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        content = ""

    for pattern, points, reason in CONTENT_SIGNAL_PATTERNS:
        if pattern.search(content):
            score += points
            reasons.append(reason)

    if file_info["loc"] >= 800:
        score += 40
        reasons.append("超大核心文件")
    elif file_info["loc"] >= 300:
        score += 20
        reasons.append("高信息密度文件")

    if rel_path.startswith("src/"):
        score += 10

    if score <= 0:
        return 0, None, []

    primary_reason = reasons[0] if reasons else "核心文件"
    evidence = reasons[:3]
    return score, primary_reason, evidence


def get_primary_language(files: list) -> str:
    lang_loc = defaultdict(int)
    for f in files:
        lang_loc[f["lang"]] += f["loc"]
    return max(lang_loc, key=lang_loc.get) if lang_loc else "unknown"


def find_key_files(root: Path, files: list) -> list:
    """识别最值得阅读的文件：入口文件 + 各模块核心文件。"""
    key = []
    seen = set()

    # 1. 入口文件（优先级最高）
    for f in files:
        if _is_probable_entry_file(f):
            key.append({"path": f["path"], "reason": "入口文件", "loc": f["loc"]})
            seen.add(f["path"])

    # 2. 高价值编排/状态/扩展核心文件
    scored = []
    for f in files:
        if f["path"] in seen:
            continue
        score, reason, evidence = _score_core_file(root, f)
        if score > 0:
            scored.append((score, f, reason, evidence))

    for score, f, reason, evidence in sorted(scored, key=lambda item: (-item[0], -item[1]["loc"], item[1]["path"]))[:10]:
        if f["path"] in seen:
            continue
        item = {"path": f["path"], "reason": reason or "核心文件", "loc": f["loc"]}
        if evidence:
            item["evidence"] = evidence
        key.append(item)
        seen.add(f["path"])

    # 3. 按目录分组，取每个目录中 LOC 最大的 1-2 个文件
    by_dir = defaultdict(list)
    for f in files:
        parts = Path(f["path"]).parts
        if len(parts) >= 2:
            # 对于 src/xxx 结构，按 src/xxx 分组
            if len(parts) >= 3:
                group = "/".join(parts[:2])
            else:
                group = parts[0]
            by_dir[group].append(f)
        else:
            by_dir["(root)"].append(f)

    for group, group_files in sorted(by_dir.items(), key=lambda x: -sum(f["loc"] for f in x[1])):
        top = sorted(group_files, key=lambda f: -f["loc"])[:2]
        for f in top:
            if f["path"] not in seen and f["loc"] >= 30:
                reason = f"模块核心文件（{group}）"
                key.append({"path": f["path"], "reason": reason, "loc": f["loc"]})
                seen.add(f["path"])
        if len(key) >= 20:
            break

    return key[:20]


def _with_legacy_key_file_fields(key_files: list) -> list:
    """补充旧版消费方使用的字段，避免外部脚本因契约迁移直接报错。"""
    enriched = []
    for item in key_files:
        legacy_item = dict(item)
        reason = legacy_item.get("reason") or "核心文件"

        if reason == "入口文件":
            importance = "critical"
        elif reason.startswith("模块核心文件"):
            importance = "medium"
        else:
            importance = "high"

        legacy_item.setdefault("importance", importance)
        enriched.append(legacy_item)
    return enriched


def get_module_summary(root: Path, files: list) -> list:
    """按模块汇总文件数和 LOC。"""
    # 检测是否有单根目录（如 src/）
    top_dirs = defaultdict(list)
    for f in files:
        parts = Path(f["path"]).parts
        top_dirs[parts[0]].append(f)

    if len(top_dirs) == 1:
        # 单根目录，向下一层
        single = list(top_dirs.keys())[0]
        module_dirs = defaultdict(list)
        for f in files:
            parts = Path(f["path"]).parts
            if len(parts) >= 2:
                module_dirs[parts[1]].append(f)
        result = []
        for mod, mfiles in sorted(module_dirs.items(), key=lambda x: -sum(f["loc"] for f in x[1])):
            result.append({
                "name": mod,
                "files": len(mfiles),
                "loc": sum(f["loc"] for f in mfiles),
            })
        return result[:16]
    else:
        result = []
        for d, dfiles in sorted(top_dirs.items(), key=lambda x: -sum(f["loc"] for f in x[1])):
            result.append({
                "name": d,
                "files": len(dfiles),
                "loc": sum(f["loc"] for f in dfiles),
            })
        return result[:16]


def get_external_deps(root: Path) -> list:
    deps = []

    pkg_json = root / "package.json"
    if pkg_json.exists():
        try:
            pkg = json.loads(pkg_json.read_text())
            for name in list(pkg.get("dependencies", {}).keys()) + list(pkg.get("devDependencies", {}).keys()):
                deps.append({"name": name, "source": "package.json"})
        except Exception:
            pass

    req = root / "requirements.txt"
    if req.exists():
        for line in req.read_text(errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                pkg = re.split(r"[>=<!\[]", line)[0].strip()
                if pkg:
                    deps.append({"name": pkg, "source": "requirements.txt"})

    go_mod = root / "go.mod"
    if go_mod.exists():
        for line in go_mod.read_text(errors="replace").splitlines():
            m = re.match(r"\s+(\S+)\s+v", line)
            if m:
                deps.append({"name": m.group(1), "source": "go.mod"})

    seen = set()
    result = []
    for d in deps:
        if d["name"] not in seen:
            seen.add(d["name"])
            result.append(d)
    return result[:30]


# ─── 主程序 ──────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="扫描项目目录，输出关键文件清单")
    parser.add_argument("project_dir", help="项目根目录")
    parser.add_argument("--output", "-o", default="scan_result.json")
    args = parser.parse_args()

    root = Path(args.project_dir).resolve()
    if not root.is_dir():
        print(f"错误：不是有效目录：{root}")
        raise SystemExit(1)

    print(f"扫描项目：{root}")
    files = scan_project(str(root))
    print(f"  发现 {len(files)} 个源码文件")

    primary_lang = get_primary_language(files)
    print(f"  主要语言：{primary_lang}")

    key_files = find_key_files(root, files)
    module_summary = get_module_summary(root, files)
    ext_deps = get_external_deps(root)

    key_files = _with_legacy_key_file_fields(key_files)

    result = {
        "name": root.name,
        "project_name": root.name,
        "root": str(root),
        "primary_language": primary_lang,
        "total_files": len(files),
        "total_loc": sum(f["loc"] for f in files),
        "key_files": key_files,
        "module_summary": module_summary,
        "modules": module_summary,
        "ext_deps": ext_deps,
        "top_modules": [m["name"] for m in module_summary[:10]],
    }

    out_path = args.output
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    print(f"  关键文件：{len(key_files)} 个")
    print(f"  模块数：{len(module_summary)}")
    print(f"  外部依赖：{len(ext_deps)}")
    print(f"✓ 扫描结果已保存：{out_path}")
    print()
    print("建议 Claude 阅读的关键文件：")
    for f in key_files[:10]:
        print(f"  [{f['reason']}] {f['path']}  ({f['loc']} 行)")


if __name__ == "__main__":
    main()
