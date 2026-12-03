# post_gen_logic/contribution.py for cookiecutter-cookiecutter
#
# SPDX-FileCopyrightText: Copyright (c) 2025-2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Publish generated CLA terms locally before enabling signature recording."""

import hashlib
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .starter import SOURCE, seed

MARKER = "CLA_AGREEMENT_BLOB_SHA"


def finalize_cla(context: dict[str, Any], root: Path) -> None:
    """Bind new workflows to exact agreement bytes; never rewrite old policies."""
    if context.get("contribution_model", "").upper() == "DCO":
        finalize_dco(context, root)
        return
    if context.get("contribution_model", "").upper() != "CLA":
        return
    workflow = root / ".github/workflows/cla.yml"
    if not workflow.resolve().is_relative_to(root.resolve()):
        raise ValueError("CLA workflow escapes the generated project.")
    if workflow.is_symlink():
        raise ValueError("CLA workflow must not be a symlink.")
    if workflow.exists():
        original = workflow.read_text(encoding="utf-8")
        # Existing specialized workflows are migrated explicitly, not overwritten.
        if MARKER not in original:
            return
    else:
        original = ""
    env = Environment(
        loader=FileSystemLoader(str(SOURCE)),
        undefined=StrictUndefined,
        extensions=[
            "jinja2.ext.do",
            "jinja2.ext.loopcontrols",
            "jinja2_time.TimeExtension",
        ],
        **context.get("_jinja2_env_vars", {}),
    )
    env.globals["cookiecutter"] = context
    agreement = (
        env.get_template(".cookiecutter_includes/contribution/agreement.md.j2")
        .render()
        .rstrip()
        + "\n"
    )
    privacy = (
        env.get_template(".cookiecutter_includes/contribution/privacy.md.j2")
        .render()
        .rstrip()
        + "\n"
    )
    data = agreement.encode("utf-8")
    digest = hashlib.sha1(
        f"blob {len(data)}\0".encode() + data, usedforsecurity=False
    ).hexdigest()
    if not original:
        original = env.from_string(
            "{% import '.cookiecutter_includes/workflows/contributor-assistant.j2' "
            "as cla with context %}{{ cla.create() }}"
        ).render()
    if original.count(MARKER) != 1:
        raise ValueError("Expected one CLA agreement digest marker.")
    for relative, content in (
        ("cla/v2/agreement.md", agreement),
        ("cla/v2/privacy.md", privacy),
    ):
        target = root / relative
        if target.is_symlink() or (
            target.exists() and target.read_bytes() != content.encode("utf-8")
        ):
            raise ValueError(f"Existing CLA policy differs: {relative}")
    seed(root, "cla/v2/agreement.md", agreement)
    seed(root, "cla/v2/privacy.md", privacy)
    rendered = original.replace(MARKER, digest)
    if workflow.exists():
        workflow.write_text(rendered, encoding="utf-8")
    else:
        seed(root, ".github/workflows/cla.yml", rendered)


def finalize_dco(context: dict[str, Any], root: Path) -> None:
    """Seed a read-only per-commit DCO check for opt-in generated projects."""
    workflow = root / ".github/workflows/dco.yml"
    if not workflow.resolve().is_relative_to(root.resolve()) or workflow.is_symlink():
        raise ValueError("DCO workflow escapes the generated project or is a symlink.")
    if not workflow.exists():
        env = Environment(
            loader=FileSystemLoader(str(SOURCE)),
            undefined=StrictUndefined,
            extensions=[
                "jinja2.ext.do",
                "jinja2.ext.loopcontrols",
                "jinja2_time.TimeExtension",
            ],
            **context.get("_jinja2_env_vars", {}),
        )
        env.globals["cookiecutter"] = context
        rendered = env.from_string(
            "{% import '.cookiecutter_includes/workflows/contributor-assistant.j2' "
            "as dco with context %}{{ dco.create() }}"
        ).render()
        seed(root, ".github/workflows/dco.yml", rendered)
    seed(
        root,
        "CONTRIBUTING.md",
        "# Contributing\n\n"
        "Read the [Developer Certificate of Origin](https://developercertificate.org/). "
        "Sign off every commit using your Git author identity with "
        "`git commit -s`. The DCO check verifies each commit's sign-off. "
        "Maintainers must require the DCO check on protected branches.\n",
    )
