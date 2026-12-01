# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Test the generator's own reviewed release cycle without remote writes."""

import json
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def test_generator_release(tmp_path: Path) -> None:
    root = tmp_path / "source"
    root.mkdir()
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    files = {
        "pyproject.toml",
        "Makefile",
        "docs/cookiecutter_input.json",
        "docs/jekyll/Makefile",
        "docs/jekyll/_config.yml",
    }
    for name in files | {"cookiecutter.json", "release-policy.json"}:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / name).read_bytes())
    git(root, "init", "-b", "feat-001")
    git(root, "config", "user.name", "Synthetic Test")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "add", "-A")
    git(root, "commit", "-m", "chore: synthetic published baseline")
    baseline = git(root, "rev-parse", "HEAD")
    git(root, "commit", "--allow-empty", "-m", "fix: synthetic generator fix")
    head = git(root, "rev-parse", "HEAD")
    out = tmp_path / "prepared"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/release_prepare.py"),
            "--baseline",
            baseline,
            "--published-version",
            version,
            "--current-version",
            version,
            "--output",
            str(out),
        ],
        cwd=root,
        check=True,
    )
    major, minor, patch = map(int, version.split("."))
    proposed = f"{major}.{minor}.{patch + 1}"
    assert json.loads((out / "plan.json").read_text())["proposed_version"] == proposed
    assert git(root, "rev-parse", "HEAD") == head
    assert not git(root, "status", "--porcelain")
    candidate = tmp_path / "candidate"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/release_plan.py"),
            "--current-version",
            version,
            "--package-dir",
            str(candidate),
        ],
        cwd=root,
        check=True,
    )
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=candidate, check=True)
    manifest = json.loads((candidate / "release.json").read_text())
    assert manifest["commit"] == head and manifest["version"] == version
    git(root, "apply", str(out / "version.patch"))
    assert set(git(root, "diff", "--name-only").splitlines()) == files
    assert (
        tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
        == proposed
    )
    assert not git(root, "tag", "--list")
    for target in (
        "git-release",
        "github-release",
        "git-tag",
        "git-push",
        "bump-version-patch",
        "bumpversion-patch",
        "bumpversion-minor",
        "bumpversion-major",
    ):
        result = subprocess.run(
            ["make", target], cwd=root, capture_output=True, text=True, check=False
        )
        assert result.returncode != 0
        assert "direct release mutations are disabled" in result.stdout
