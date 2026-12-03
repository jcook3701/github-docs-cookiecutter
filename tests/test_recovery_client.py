# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verify opt-in recovery generation without deployment credentials."""

from pathlib import Path

import pytest
import yaml
from pytest_cookies.plugin import Cookies


@pytest.fixture(autouse=True)
def _ci(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CI", "1")


@pytest.mark.parametrize("quality", ("disabled", "enabled"))
@pytest.mark.parametrize("recovery", ("disabled", "enabled"))
def test_recovery_pack_is_independent(
    cookies: Cookies, quality: str, recovery: str
) -> None:
    result = cookies.bake(
        extra_context={
            "website_quality_checks": quality,
            "cloudflare_recovery": recovery,
            "custom_domain": "fixture.example.com",
        }
    )
    assert result.exit_code == 0, result.exception
    root = result.project_path
    assert isinstance(root, Path)
    enabled = recovery == "enabled"
    quality_enabled = quality == "enabled"
    assert (root / ".github/workflows/pages.yml").is_file()
    assert (root / ".github/workflows/site-quality.yml").exists() == quality_enabled
    assert (root / "package.json").exists() == quality_enabled
    assert (root / "scripts/pages-release").exists() == quality_enabled
    client = root / "scripts/pages-recovery"
    workflow = root / ".github/workflows/cloudflare-recovery-verify.yml"
    assert client.exists() == enabled
    assert workflow.exists() == enabled
    assert not (root / "scripts/pages-release/recovery-controller.mjs").exists()
    if quality_enabled:
        assert "wrangler" not in (root / "package-lock.json").read_text()
        assert "jose" not in (root / "package-lock.json").read_text()
    if enabled:
        assert sorted(p.name for p in client.iterdir()) == [
            "AGPL-3.0.md",
            "request-phases.mjs",
            "request-phases.test.mjs",
        ]
        text = workflow.read_text()
        assert "secrets." not in text
        assert "deploy-pages" not in text
        assert "upload-artifact" not in text
        assert "persist-credentials: false" in text
        data = yaml.safe_load(text)
        assert data["on"] == {"workflow_dispatch": None}
        assert data["permissions"] == {}
        job = data["jobs"]["verify"]
        assert job["permissions"] == {"contents": "read", "id-token": "write"}
        assert job["environment"] == "pages-recovery-verify"
        assert "vars.CLOUDFLARE_BASELINE_RECOVERY_ENABLED == 'true'" in job["if"]
        assert (
            "scripts" in yaml.safe_load((root / "_config.yml").read_text())["exclude"]
        )


def test_recovery_requires_custom_domain(cookies: Cookies) -> None:
    result = cookies.bake(extra_context={"cloudflare_recovery": "enabled"})
    assert result.exit_code != 0
