#!/usr/bin/env python3
"""
Sync Claude marketplace-installed skills to Droid/Factory skills directories.

- Source discovery order:
  1) ~/.claude/plugins/installed_plugins.json -> each installPath/skills/*
  2) Fallback scan: ~/.claude/plugins/cache/**/skills/* (contains SKILL.md)
  3) Optional: ~/.claude/skills/* (if you also keep local skills)

- Dest:
  - user scope: ~/.factory/skills
  - project scope: ./.factory/skills

Usage examples:
  scripts/sync-skills --scope user
  scripts/sync-skills --scope project
  scripts/sync-skills --scope user --from installed_json
  scripts/sync-skills --scope user --dry-run
"""
from __future__ import annotations
import argparse
import json
import shutil
from pathlib import Path
from typing import Iterable, List, Set


def log(msg: str):
    print(msg)


def read_installed_plugin_paths(installed_json: Path) -> List[Path]:
    if not installed_json.exists():
        return []
    try:
        data = json.loads(installed_json.read_text())
    except Exception as e:
        log(f"[warn] failed to parse {installed_json}: {e}")
        return []

    paths: List[Path] = []

    def walk(o):
        if isinstance(o, dict):
            if "installPath" in o and isinstance(o["installPath"], str):
                paths.append(Path(o["installPath"]))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for it in o:
                walk(it)

    walk(data)

    # de-dup preserve order
    seen: Set[str] = set()
    out: List[Path] = []
    for p in paths:
        s = str(p)
        if s not in seen:
            seen.add(s)
            out.append(p)
    return out


def iter_skill_dirs_from_root(skills_root: Path) -> Iterable[Path]:
    if not skills_root.is_dir():
        return
    for d in skills_root.iterdir():
        if d.is_dir() and (d / "SKILL.md").exists():
            yield d


def discover_sources(mode: str) -> List[Path]:
    home = Path.home()
    sources: List[Path] = []

    installed_json = home / ".claude/plugins/installed_plugins.json"
    cache_dir = home / ".claude/plugins/cache"
    local_skills = home / ".claude/skills"

    if mode in ("auto", "installed_json"):
        for install_path in read_installed_plugin_paths(installed_json):
            skills_root = install_path / "skills"
            for sd in iter_skill_dirs_from_root(skills_root):
                sources.append(sd)

    if mode in ("auto", "cache_scan") and cache_dir.is_dir():
        # cache/**/skills/*/SKILL.md
        for skill_md in cache_dir.glob("**/skills/*/SKILL.md"):
            sources.append(skill_md.parent)

    if mode in ("auto", "local") and local_skills.is_dir():
        for sd in iter_skill_dirs_from_root(local_skills):
            sources.append(sd)

    # de-dup by real path
    out: List[Path] = []
    seen: Set[str] = set()
    for s in sources:
        try:
            rp = str(s.resolve())
        except Exception:
            rp = str(s)
        if rp not in seen:
            seen.add(rp)
            out.append(s)
    return out


def copy_tree(src: Path, dst: Path, *, dry_run: bool):
    if dry_run:
        log(f"[dry-run] copy {src} -> {dst}")
        return
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--scope",
        choices=["user", "project"],
        default="user",
        help="Sync to ~/.factory/skills (user) or ./.factory/skills (project)",
    )
    ap.add_argument(
        "--from",
        dest="mode",
        choices=["auto", "installed_json", "cache_scan", "local"],
        default="auto",
        help="Where to discover skills",
    )
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    dest_root = (
        (Path.home() / ".factory/skills")
        if args.scope == "user"
        else (Path.cwd() / ".factory/skills")
    )
    if not args.dry_run:
        dest_root.mkdir(parents=True, exist_ok=True)

    sources = discover_sources(args.mode)
    if not sources:
        log(
            "[warn] no skills found. (check Claude plugin cache or installed_plugins.json)"
        )
        log(
            "      tried: ~/.claude/plugins/installed_plugins.json, ~/.claude/plugins/cache/**/skills/*, ~/.claude/skills"
        )
        raise SystemExit(2)

    copied = 0
    for src in sources:
        name = src.name
        dst = dest_root / name
        if args.verbose:
            log(f"[info] {name}: {src}")
        copy_tree(src, dst, dry_run=args.dry_run)
        copied += 1

    log(f"[ok] synced {copied} skills -> {dest_root}")


if __name__ == "__main__":
    main()
