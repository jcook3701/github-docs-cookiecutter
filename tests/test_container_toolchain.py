# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Validate the host-only Compose dispatcher and Git hook migration."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Exercise real host scripts in a disposable checkout with a fake engine."""
    repo = tmp_path / "checkout"
    repo.mkdir()
    for name in (
        "Makefile",
        "compose.yml",
        "docker/toolchain.mk",
        "scripts/toolchain.sh",
        "scripts/install-container-hooks.sh",
        "scripts/git-hooks/container-hook",
    ):
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)

    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_CONFIG_COUNT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", "/dev/null")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / ".pre-commit-config.yaml").write_text("repos: []\n")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "if sys.argv[1:3] == ['network', 'inspect']:\n"
        "    with open(os.environ['DOCKER_TEST_LOG'] + '.network', 'a') as stream:\n"
        "        stream.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "    info = os.environ.get('DOCKER_TEST_NETWORK', '')\n"
        "    if info: print(info)\n"
        "    sys.exit(0 if info else 1)\n"
        "if sys.argv[1:3] == ['network', 'rm']:\n"
        "    with open(os.environ['DOCKER_TEST_LOG'] + '.network', 'a') as stream:\n"
        "        stream.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "    sys.exit(int(os.environ.get('DOCKER_TEST_REMOVE_EXIT', '0')))\n"
        "with open(os.environ['DOCKER_TEST_LOG'], 'a') as stream:\n"
        "    stream.write(json.dumps({'args': sys.argv[1:], "
        "'uid': os.environ['LOCAL_UID'], 'gid': os.environ['LOCAL_GID'], "
        "'root': os.environ['TOOLCHAIN_ROOT']}) + '\\n')\n"
        "sys.exit(int(os.environ.get('DOCKER_TEST_EXIT', '0')))\n"
    )
    docker.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setenv("DOCKER_TEST_LOG", str(repo / ".git/engine.log"))
    return repo


def invoke(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=repo, capture_output=True, text=True, check=False)


def engine_calls(repo: Path) -> list[dict[str, object]]:
    log = repo / ".git/engine.log"
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_compose_boundary() -> None:
    config = yaml.safe_load((ROOT / "compose.yml").read_text())
    service = config["services"]["toolchain"]
    assert service["read_only"]
    assert service["cap_drop"] == ["ALL"]
    assert service["security_opt"] == ["no-new-privileges:true"]
    assert service["user"].startswith("${LOCAL_UID:")
    assert service["environment"]["TOOLCHAIN"] == "native"
    assert service["environment"]["CI"] == "1"
    assert len(service["volumes"]) == 1
    assert service["volumes"][0]["source"] == "."
    assert not service.get("privileged")
    assert not service.get("ports")
    assert not service.get("env_file")
    assert "SSH_AUTH_SOCK" not in service["environment"]
    assert "docker.sock" not in (ROOT / "compose.yml").read_text()
    dockerfile = (ROOT / "docker/toolchain.Dockerfile").read_text()
    assert "BUNDLE_GEMFILE=/opt/jekyll/Gemfile" in dockerfile
    assert "BUNDLE_FROZEN=true" in dockerfile


def test_host_make_and_failure(checkout: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result = invoke(checkout, "make", "TOOLCHAIN=container", "test")
    assert result.returncode == 0, result.stderr
    call = engine_calls(checkout)[-1]
    assert call["root"] == str(checkout.resolve())
    assert call["uid"] == str(os.getuid())
    assert call["gid"] == str(os.getgid())
    args = call["args"]
    assert isinstance(args, list)
    assert args[:3] == ["compose", "--env-file", "/dev/null"]
    assert args[-8:] == [
        "run",
        "--rm",
        "--build",
        "-T",
        "--no-deps",
        "toolchain",
        "make",
        "test",
    ]
    monkeypatch.setenv("DOCKER_TEST_EXIT", "17")
    result = invoke(checkout, "make", "TOOLCHAIN=container", "test")
    assert result.returncode != 0
    assert not (checkout / ".venv").exists()


def test_make_native_inside_container(checkout: Path) -> None:
    result = invoke(
        checkout,
        "make",
        "-n",
        "TOOLCHAIN=native",
        "TOOLCHAIN_CONTAINER=1",
        "test",
        "clean-build",
    )
    assert result.returncode == 0, result.stderr
    assert "source /opt/venv/bin/activate" in result.stdout
    assert "rm -r /opt/venv" not in result.stdout
    assert "scripts/toolchain.sh" not in result.stdout

    result = invoke(
        checkout,
        "make",
        "-s",
        "TOOLCHAIN=native",
        "TOOLCHAIN_CONTAINER=1",
        "--eval",
        "bundle-path-test: ; @printf '%s' '$(BUNDLE_PATH)'",
        "bundle-path-test",
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "/opt/bundle"


def test_install_and_invoke_hooks(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = invoke(
        checkout,
        sys.executable,
        "-m",
        "pre_commit",
        "install",
        "--hook-type",
        "pre-commit",
        "--hook-type",
        "commit-msg",
    )
    assert result.returncode == 0, result.stderr
    hooks = checkout / ".git/hooks"
    original = {
        name: (hooks / name).read_bytes() for name in ("pre-commit", "commit-msg")
    }
    result = invoke(checkout, "scripts/install-container-hooks.sh")
    assert result.returncode == 0, result.stderr
    install_args = engine_calls(checkout)[-1]["args"]
    assert isinstance(install_args, list)
    assert install_args[-3:] == [
        "toolchain",
        "pre-commit",
        "install-hooks",
    ]
    backups = list((checkout / ".git").glob("container-hook-backup.*"))
    assert len(backups) == 1
    for name, contents in original.items():
        assert (backups[0] / name).read_bytes() == contents
        assert (hooks / name).read_bytes() == (
            checkout / "scripts/git-hooks/container-hook"
        ).read_bytes()
    message = checkout / ".git/message with spaces"
    message.write_text("feat: synthetic change\n")
    index = checkout / ".git/index.synthetic"
    monkeypatch.setenv("GIT_INDEX_FILE", str(index))
    result = invoke(checkout, str(hooks / "commit-msg"), str(message))
    assert result.returncode == 0, result.stderr
    args = engine_calls(checkout)[-1]["args"]
    assert isinstance(args, list)
    assert f"GIT_INDEX_FILE={index}" in args
    assert args[-2:] == ["--", str(message)]
    assert args[args.index("--hook-type") + 1] == "commit-msg"
    monkeypatch.setenv("DOCKER_TEST_EXIT", "23")
    result = invoke(checkout, str(hooks / "pre-commit"))
    assert result.returncode == 23


def test_custom_hook_and_failed_setup_are_preserved(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hook = checkout / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\necho custom\n")
    hook.chmod(0o755)
    before = hook.read_bytes()
    result = invoke(checkout, "scripts/install-container-hooks.sh")
    assert result.returncode != 0
    assert hook.read_bytes() == before
    assert not (checkout / ".git/engine.log").exists()
    hook.unlink()
    monkeypatch.setenv("DOCKER_TEST_EXIT", "9")
    result = invoke(checkout, "scripts/install-container-hooks.sh")
    assert result.returncode == 9
    assert not hook.exists()
    assert not (checkout / ".git/hooks/commit-msg").exists()


def test_external_index_and_custom_hook_path_refused(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_INDEX_FILE", str(checkout.parent / "external-index"))
    result = invoke(checkout, "scripts/toolchain.sh", "run", "true")
    assert result.returncode != 0
    assert "outside" in result.stderr
    monkeypatch.delenv("GIT_INDEX_FILE")
    subprocess.run(
        ["git", "config", "core.hooksPath", "custom-hooks"], cwd=checkout, check=True
    )
    result = invoke(checkout, "scripts/install-container-hooks.sh")
    assert result.returncode != 0
    assert "core.hooksPath" in result.stderr
    assert not (checkout / ".git/engine.log").exists()


def test_container_discovery_excludes_host_caches(checkout: Path) -> None:
    for name in (
        "pyproject.toml",
        ".git/container-toolchain-cache/pyproject.toml",
        ".venv/pyproject.toml",
        ".venv.backup.123/pyproject.toml",
        "node_modules/pyproject.toml",
        "_site/pyproject.toml",
        "rendered/pyproject.toml",
    ):
        target = checkout / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()

    result = invoke(
        checkout,
        "make",
        "-s",
        "TOOLCHAIN=native",
        "TOOLCHAIN_CONTAINER=1",
        "--eval",
        "discovery-test: ; @$(call get_files_by_extension,$(CURDIR),*.toml)",
        "discovery-test",
    )
    assert result.returncode == 0, result.stderr
    assert set(result.stdout.rstrip("\0").split("\0")) == {
        str(checkout / "pyproject.toml"),
        str(checkout / "rendered/pyproject.toml"),
    }


@pytest.mark.parametrize(
    "active,owner_matches,remove",
    [(0, True, True), (1, True, False), (0, False, False)],
)
def test_network_cleanup_is_scoped(
    checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
    active: int,
    owner_matches: bool,
    remove: bool,
) -> None:

    project = (
        "cc-toolchain-"
        + hashlib.sha256(str(checkout.resolve()).encode()).hexdigest()[:12]
    )
    network_id = "a" * 64
    owner = project if owner_matches else "unrelated"
    monkeypatch.setenv(
        "DOCKER_TEST_NETWORK",
        f"{network_id} {project}_default {owner} default {active}",
    )
    monkeypatch.setenv("DOCKER_TEST_EXIT", "17")
    result = invoke(checkout, "scripts/toolchain.sh", "run", "false")
    assert result.returncode == 17
    log = checkout / ".git/engine.log.network"
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert calls[0][:3] == ["network", "inspect", project + "_default"]
    assert calls[1:] == ([["network", "rm", network_id]] if remove else [])


def test_cleanup_failure_preserves_success(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = (
        "cc-toolchain-"
        + hashlib.sha256(str(checkout.resolve()).encode()).hexdigest()[:12]
    )
    monkeypatch.setenv(
        "DOCKER_TEST_NETWORK", f"{'b' * 64} {project}_default {project} default 0"
    )
    monkeypatch.setenv("DOCKER_TEST_REMOVE_EXIT", "1")
    result = invoke(checkout, "scripts/toolchain.sh", "run", "true")
    assert result.returncode == 0
    assert "may still be in use" in result.stderr


def test_wrapper_waits_for_checkout_lock(checkout: Path) -> None:
    lock = checkout / ".git/container-toolchain.lock"
    with lock.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        with subprocess.Popen(
            ["scripts/toolchain.sh", "run", "true"],
            cwd=checkout,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as process:
            try:
                with pytest.raises(subprocess.TimeoutExpired):
                    process.communicate(timeout=0.25)
                assert not (checkout / ".git/engine.log").exists()
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)
                process.communicate(timeout=10)
            assert process.returncode == 0
    assert engine_calls(checkout)
