# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verify the parent CLA version and fail-closed signature initialization."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/cla.yml"
PHRASE = "I have read the github-docs-cookiecutter CLA v2.0 and I hereby sign the CLA"


def test_agreement_matches_workflow() -> None:
    """The published agreement, website, and signing phrase must agree."""
    agreement = (ROOT / "cla/v2/agreement.md").read_bytes()
    digest = hashlib.sha1(
        f"blob {len(agreement)}\0".encode() + agreement, usedforsecurity=False
    ).hexdigest()
    document = (ROOT / "docs/jekyll/_manual/developer-resources/cla.md").read_text()
    assert document.split("---\n", 2)[2].lstrip().encode() == agreement
    workflow = yaml.safe_load(WORKFLOW.read_text())
    job = workflow["jobs"]["CLAAssistant"]
    assert job["timeout-minutes"] == 5
    steps = job["steps"]
    assert digest in steps[0]["run"]
    assert steps[-1]["with"]["path-to-signatures"] == "cla/v2/signatures.json"
    assert steps[-1]["with"]["path-to-document"].endswith(
        "/${{ github.event.repository.default_branch }}/cla/v2/agreement.md"
    )
    assert steps[-1]["with"]["custom-pr-sign-comment"] == PHRASE
    assert PHRASE in document
    assert PHRASE in (ROOT / ".github/CONTRIBUTING.md").read_text()
    assert set(steps[-1]["with"]["allowlist"].split(",")) == {
        "jcook3701",
        "cookscodeinc-bot",
        "github-actions[bot]",
        "dependabot[bot]",
    }
    assert (ROOT / "cla/v1/signatures.json").is_file()


@pytest.mark.parametrize(
    "case", ["existing", "missing", "forbidden", "race", "unpublished", "wrong-version"]
)
def test_signature_initialization(case: str, tmp_path: Path) -> None:
    """Only initialize absent storage after verifying the published version."""
    workflow = yaml.safe_load(WORKFLOW.read_text())
    steps = workflow["jobs"]["CLAAssistant"]["steps"]
    agreement = (ROOT / "cla/v2/agreement.md").read_bytes()
    digest = hashlib.sha1(
        f"blob {len(agreement)}\0".encode() + agreement, usedforsecurity=False
    ).hexdigest()
    mock = tmp_path / "gh"
    mock_script = """#!/bin/bash
set -eu
echo "$*" >> "$CALLS"
case "$*" in
  *agreement.md*)
    case "$CASE" in
      unpublished) echo "HTTP 404" >&2; exit 1 ;;
      wrong-version) echo invalid; exit 0 ;;
      *) echo "$DIGEST"; exit 0 ;;
    esac ;;
  *'--method GET'*)
    if [[ "$CASE" == existing || -f "$CREATED" ]]; then exit 0; fi
    if [[ "$CASE" == forbidden ]]; then echo "HTTP 403" >&2; exit 1; fi
    echo "HTTP 404" >&2; exit 1 ;;
  *'--method PUT'*)
    touch "$CREATED"
    if [[ "$CASE" == race ]]; then exit 1; fi
    exit 0 ;;
  *) exit 99 ;;
esac
"""
    mock.write_text(mock_script)
    mock.chmod(0o700)
    calls = tmp_path / "calls"
    env = {
        **os.environ,
        "MOCK_GH": str(mock),
        "CASE": case,
        "DIGEST": digest,
        "CALLS": str(calls),
        "CREATED": str(tmp_path / "created"),
        "GITHUB_REPOSITORY": "example/example",
        "SIGNATURE_BRANCH": "cla-signatures",
        "AGREEMENT_BRANCH": "main",
        "SIGNATURE_PATH": "cla/v2/signatures.json",
    }
    result = subprocess.run(
        [
            "bash",
            "-c",
            'gh() { bash "$MOCK_GH" "$@"; }\n'
            + steps[0]["run"]
            + "\n"
            + steps[2]["run"],
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode == 0) == (case in {"existing", "missing", "race"})
    log = calls.read_text()
    assert ("--method PUT" in log) == (case in {"missing", "race"})
    assert ("signatures.json" in log) == (case not in {"unpublished", "wrong-version"})
    assert "cla/v1/" not in log


@pytest.mark.parametrize(
    ("count", "authors", "expected"),
    [
        ("1", [{"author": {"id": 123, "login": "contributor"}}], True),
        ("101", [], False),
        ("0", [], False),
        ("2", [{"author": {"id": 123, "login": "contributor"}}], False),
        ("1", [{"author": None}], False),
        ("1", [{"author": {"id": 123, "login": ""}}], False),
    ],
)
def test_contributor_coverage(
    count: str, authors: list[dict[str, object]], expected: bool, tmp_path: Path
) -> None:
    """Reject incomplete contributor coverage before recording signatures."""
    workflow = yaml.safe_load(WORKFLOW.read_text())
    guard = workflow["jobs"]["CLAAssistant"]["steps"][1]["run"]
    fake = tmp_path / "gh"
    fake.write_text(
        "#!/bin/bash\n"
        'if [[ "$*" == *"/commits"* ]]; then printf "%s\\n" "$AUTHORS"; '
        'else printf "%s\\n" "$COUNT"; fi\n'
    )
    fake.chmod(0o700)
    env = {
        **os.environ,
        "MOCK_GH": str(fake),
        "GITHUB_REPOSITORY": "example/example",
        "PR_NUMBER": "123",
        "COUNT": count,
        "AUTHORS": json.dumps(authors),
    }
    result = subprocess.run(
        ["bash", "-c", 'gh() { bash "$MOCK_GH" "$@"; }\n' + guard],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode == 0) is expected
