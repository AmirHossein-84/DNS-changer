"""
Semantic version calculator, synchronizer, and release notes helper for CI/CD.
Uses standard library only so it runs before or without third-party packages.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SEMVER_TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
BREAKING_SUBJECT_RE = re.compile(r"^[a-zA-Z0-9_-]+(?:\([^)]+\))?!:")
FEAT_SUBJECT_RE = re.compile(r"^feat(?:\([^)]+\))?:")


def parse_semver(version_str: str) -> Tuple[int, int, int]:
    """Parses 'X.Y.Z' or 'vX.Y.Z' into a (major, minor, patch) tuple."""
    clean = version_str.strip()
    if clean.startswith("v"):
        clean = clean[1:]
    match = SEMVER_RE.match(clean)
    if not match:
        raise ValueError(f"Invalid semantic version: {version_str!r}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def format_semver(version: Tuple[int, int, int]) -> str:
    """Formats a (major, minor, patch) tuple as 'X.Y.Z'."""
    return f"{version[0]}.{version[1]}.{version[2]}"


def bump_semver(version: Tuple[int, int, int], level: str) -> Tuple[int, int, int]:
    """Increments a semantic version according to 'major', 'minor', or 'patch'."""
    major, minor, patch = version
    if level == "major":
        return (major + 1, 0, 0)
    if level == "minor":
        return (major, minor + 1, 0)
    if level == "patch":
        return (major, minor, patch + 1)
    raise ValueError(f"Unsupported bump level: {level!r}")


def find_latest_semver_tag(tags: List[str]) -> Optional[Tuple[str, Tuple[int, int, int]]]:
    """Finds the highest valid vX.Y.Z tag from a list of tag names."""
    best: Optional[Tuple[str, Tuple[int, int, int]]] = None
    for raw in tags:
        tag = raw.strip()
        match = SEMVER_TAG_RE.match(tag)
        if not match:
            continue
        ver = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if best is None or ver > best[1]:
            best = (tag, ver)
    return best


def is_release_commit(subject: str, body: str = "") -> bool:
    """Returns True if commit is an automated release commit or explicitly skips release."""
    subj_low = (subject or "").strip().lower()
    body_low = (body or "").lower()
    return (
        subj_low.startswith("chore(release):")
        or "[skip release]" in subj_low
        or "[skip release]" in body_low
        or "[no release]" in subj_low
        or "[no release]" in body_low
    )


def classify_commits(commits: List[Tuple[str, str]]) -> Optional[str]:
    """
    Determines SemVer bump level from commits since the latest tag:
    - major: any commit with '<type>!:' or 'BREAKING CHANGE:' / 'BREAKING-CHANGE:'
    - minor: any commit with 'feat:' / 'feat(...):'
    - patch: default for all other releasable commits (fix, perf, refactor, docs, etc.)
    Returns None if there are no non-release commits.
    """
    releasable = [(s.strip(), b or "") for s, b in commits if s.strip() and not is_release_commit(s, b)]
    if not releasable:
        return None

    has_feat = False
    for subject, body in releasable:
        if BREAKING_SUBJECT_RE.match(subject) or "BREAKING CHANGE:" in body or "BREAKING-CHANGE:" in body:
            return "major"
        if FEAT_SUBJECT_RE.match(subject):
            has_feat = True

    return "minor" if has_feat else "patch"


def decide_release(
    repo_version_str: str,
    latest_tag_info: Optional[Tuple[str, Tuple[int, int, int]]],
    commits_since_tag: List[Tuple[str, str]],
    head_subject: str,
    head_body: str = "",
    override_bump: str = "auto",
    event_name: str = "push",
) -> Dict[str, str]:
    """Computes release plan metadata for CI workflows."""
    repo_ver = parse_semver(repo_version_str)
    latest_tag = latest_tag_info[0] if latest_tag_info else ""
    latest_ver = latest_tag_info[1] if latest_tag_info else (0, 0, 0)

    if event_name == "push" and is_release_commit(head_subject, head_body):
        return {
            "should_release": "false",
            "version": format_semver(repo_ver),
            "tag": f"v{format_semver(repo_ver)}",
            "needs_bump": "false",
            "bump_level": "none",
            "latest_tag": latest_tag,
            "reason": "HEAD is a release/skip-release commit; skipping to prevent recursion.",
        }

    if override_bump in ("major", "minor", "patch"):
        base_ver = repo_ver if repo_ver > latest_ver else latest_ver
        next_ver = bump_semver(base_ver, override_bump)
        ver_str = format_semver(next_ver)
        return {
            "should_release": "true",
            "version": ver_str,
            "tag": f"v{ver_str}",
            "needs_bump": "true" if next_ver != repo_ver else "false",
            "bump_level": override_bump,
            "latest_tag": latest_tag,
            "reason": f"Manual {override_bump} release override.",
        }

    # Explicit version bump already committed in code (e.g. v3.1.0 preparation)
    if latest_tag_info is None or repo_ver > latest_ver:
        ver_str = format_semver(repo_ver)
        return {
            "should_release": "true",
            "version": ver_str,
            "tag": f"v{ver_str}",
            "needs_bump": "false",
            "bump_level": "explicit",
            "latest_tag": latest_tag,
            "reason": f"Repository version {ver_str} is ahead of latest tag {latest_tag or 'none'}.",
        }

    # Automatic SemVer bump from commits since latest tag
    level = classify_commits(commits_since_tag)
    if level is None:
        return {
            "should_release": "false",
            "version": format_semver(repo_ver),
            "tag": f"v{format_semver(repo_ver)}",
            "needs_bump": "false",
            "bump_level": "none",
            "latest_tag": latest_tag,
            "reason": "No new releasable commits since latest tag.",
        }

    next_ver = bump_semver(latest_ver, level)
    ver_str = format_semver(next_ver)
    return {
        "should_release": "true",
        "version": ver_str,
        "tag": f"v{ver_str}",
        "needs_bump": "true",
        "bump_level": level,
        "latest_tag": latest_tag,
        "reason": f"Auto-determined {level} bump from {latest_tag} to v{ver_str}.",
    }


def read_repo_versions(root: Path) -> Tuple[str, str]:
    """Reads version strings from core/__init__.py and pyproject.toml."""
    init_text = (root / "core" / "__init__.py").read_text(encoding="utf-8")
    init_match = re.search(r'^__version__\s*=\s*"([^"]+)"', init_text, re.MULTILINE)
    if not init_match:
        raise RuntimeError("Could not find __version__ in core/__init__.py")

    pyproject_text = (root / "pyproject.toml").read_text(encoding="utf-8")
    proj_match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject_text, re.MULTILINE)
    if not proj_match:
        raise RuntimeError("Could not find version in pyproject.toml")

    return init_match.group(1), proj_match.group(1)


def _run_git(args: List[str], root: Path) -> str:
    res = subprocess.run(
        ["git"] + args,
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return res.stdout


def get_head_commit(root: Path) -> Tuple[str, str]:
    """Returns (subject, body) for HEAD commit safely."""
    raw = _run_git(["log", "-n", "1", "--format=%s%x1f%b%x1e", "HEAD"], root)
    for record in raw.split("\x1e"):
        record = record.strip()
        if not record:
            continue
        if "\x1f" in record:
            s, b = record.split("\x1f", 1)
            return s.strip(), b.strip()
        return record, ""
    return "", ""


def get_commits_since(root: Path, tag: Optional[str]) -> List[Tuple[str, str]]:
    """Returns (subject, body) pairs for commits since tag (or all reachable commits)."""
    rev_range = f"{tag}..HEAD" if tag else "HEAD"
    raw = _run_git(["log", "--format=%s%x1f%b%x1e", rev_range], root)
    commits: List[Tuple[str, str]] = []
    for record in raw.split("\x1e"):
        record = record.strip()
        if not record:
            continue
        if "\x1f" in record:
            subject, body = record.split("\x1f", 1)
        else:
            subject, body = record, ""
        commits.append((subject.strip(), body.strip()))
    return commits


def generate_release_notes(version_str: str, commits: List[Tuple[str, str]], latest_tag: str = "") -> str:
    """Generates structured Markdown release notes from commit subjects."""
    breaking: List[str] = []
    features: List[str] = []
    fixes: List[str] = []
    other: List[str] = []

    for subject, body in commits:
        if not subject or is_release_commit(subject, body):
            continue
        if BREAKING_SUBJECT_RE.match(subject) or "BREAKING CHANGE:" in body or "BREAKING-CHANGE:" in body:
            breaking.append(subject)
        elif FEAT_SUBJECT_RE.match(subject):
            features.append(subject)
        elif subject.startswith("fix"):
            fixes.append(subject)
        else:
            other.append(subject)

    lines = [
        f"# ⚡ DNS Changer Pro v{version_str}",
        "",
        f"Automated release **v{version_str}**" + (f" (changes since `{latest_tag}`)." if latest_tag else "."),
        "",
    ]
    if breaking:
        lines.extend(["## ⚠️ Breaking Changes", ""] + [f"- {c}" for c in breaking] + [""])
    if features:
        lines.extend(["## 🌟 Features", ""] + [f"- {c}" for c in features] + [""])
    if fixes:
        lines.extend(["## 🐛 Bug Fixes", ""] + [f"- {c}" for c in fixes] + [""])
    if other:
        lines.extend(["## 🔧 Maintenance & Improvements", ""] + [f"- {c}" for c in other] + [""])

    lines.extend([
        "## 📥 Release Assets",
        "",
        "- `DNS-Changer-Windows.exe` (Windows x86_64, UAC-enabled)",
        "- `DNS-Changer-macOS-arm64.zip` (macOS Apple Silicon + `.command` launcher)",
        "- `DNS-Changer-Linux-x86_64` / `DNS-Changer-Linux.tar.gz` (Linux x86_64)",
        "- `SHA256SUMS.txt` (SHA256 checksums for all assets)",
        "",
    ])
    return "\n".join(lines)


def apply_version_to_repo(root: Path, new_version: str, latest_tag: str = "") -> None:
    """Synchronizes version strings in core/__init__.py, pyproject.toml, README.md, and RELEASE_NOTES.md."""
    parse_semver(new_version)  # Validate

    init_path = root / "core" / "__init__.py"
    init_text = init_path.read_text(encoding="utf-8")
    init_updated = re.sub(
        r'^(?P<prefix>__version__\s*=\s*")[^"]+(?P<suffix>")',
        rf"\g<prefix>{new_version}\g<suffix>",
        init_text,
        count=1,
        flags=re.MULTILINE,
    )
    init_path.write_text(init_updated, encoding="utf-8")

    proj_path = root / "pyproject.toml"
    proj_text = proj_path.read_text(encoding="utf-8")
    proj_updated = re.sub(
        r'^(?P<prefix>version\s*=\s*")[^"]+(?P<suffix>")',
        rf"\g<prefix>{new_version}\g<suffix>",
        proj_text,
        count=1,
        flags=re.MULTILINE,
    )
    proj_path.write_text(proj_updated, encoding="utf-8")

    readme_path = root / "README.md"
    if readme_path.exists():
        readme_text = readme_path.read_text(encoding="utf-8")
        readme_updated = re.sub(
            r'(#\s*__version__\s*=\s*")[^"]+(")',
            rf"\g<1>{new_version}\g<2>",
            readme_text,
        )
        readme_path.write_text(readme_updated, encoding="utf-8")

    notes_path = root / "RELEASE_NOTES.md"
    existing_notes = notes_path.read_text(encoding="utf-8") if notes_path.exists() else ""
    if f"v{new_version}" not in existing_notes.splitlines()[0:3]:
        commits = get_commits_since(root, latest_tag or None)
        notes_content = generate_release_notes(new_version, commits, latest_tag=latest_tag)
        notes_path.write_text(notes_content, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="CI Release Versioning Helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--override-bump", default="auto", choices=["auto", "major", "minor", "patch"])
    p_plan.add_argument("--event-name", default="push")
    p_plan.add_argument("--github-output", default=os.environ.get("GITHUB_OUTPUT", ""))

    p_apply = sub.add_parser("apply")
    p_apply.add_argument("--version", required=True)
    p_apply.add_argument("--latest-tag", default="")

    p_notes = sub.add_parser("notes")
    p_notes.add_argument("--version", required=True)
    p_notes.add_argument("--latest-tag", default="")
    p_notes.add_argument("--output", required=True)

    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent.parent

    if args.cmd == "plan":
        init_ver, proj_ver = read_repo_versions(root)
        if init_ver != proj_ver:
            print(
                f"Version mismatch: core/__init__.py ({init_ver}) != pyproject.toml ({proj_ver})",
                file=sys.stderr,
            )
            return 1

        raw_tags = _run_git(["tag", "-l", "v[0-9]*.[0-9]*.[0-9]*"], root).splitlines()
        latest_tag_info = find_latest_semver_tag(raw_tags)
        latest_tag = latest_tag_info[0] if latest_tag_info else None
        commits = get_commits_since(root, latest_tag)
        head_subj, head_body = get_head_commit(root)

        plan = decide_release(
            repo_version_str=init_ver,
            latest_tag_info=latest_tag_info,
            commits_since_tag=commits,
            head_subject=head_subj,
            head_body=head_body,
            override_bump=args.override_bump,
            event_name=args.event_name,
        )

        for k, v in plan.items():
            print(f"{k}={v}")

        if args.github_output:
            with open(args.github_output, "a", encoding="utf-8") as fh:
                for k, v in plan.items():
                    fh.write(f"{k}={v}\n")
        return 0

    if args.cmd == "apply":
        latest_tag = args.latest_tag
        if not latest_tag:
            raw_tags = _run_git(["tag", "-l", "v[0-9]*.[0-9]*.[0-9]*"], root).splitlines()
            info = find_latest_semver_tag(raw_tags)
            latest_tag = info[0] if info else ""
        apply_version_to_repo(root, args.version, latest_tag=latest_tag)
        return 0

    if args.cmd == "notes":
        notes_path = root / "RELEASE_NOTES.md"
        if notes_path.exists():
            text = notes_path.read_text(encoding="utf-8")
            first_lines = "\n".join(text.splitlines()[:3])
            if f"v{args.version}" in first_lines:
                Path(args.output).write_text(text, encoding="utf-8")
                return 0
        latest_tag = args.latest_tag
        if not latest_tag:
            raw_tags = _run_git(["tag", "-l", "v[0-9]*.[0-9]*.[0-9]*"], root).splitlines()
            info = find_latest_semver_tag(raw_tags)
            latest_tag = info[0] if info else ""
        commits = get_commits_since(root, latest_tag or None)
        Path(args.output).write_text(
            generate_release_notes(args.version, commits, latest_tag=latest_tag),
            encoding="utf-8",
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
