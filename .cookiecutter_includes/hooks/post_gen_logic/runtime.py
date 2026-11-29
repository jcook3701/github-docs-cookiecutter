# post_gen_logic/runtime.py for cookiecutter-cookiecutter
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

"""Shared post-generation lifecycle for template repositories and projects."""

import logging
import os
from pathlib import Path
from typing import Any

from core.bash import make

from .ansible import generate_ansible_dirs
from .changelogs import generate_cliff_changelog_dirs
from .contribution import finalize_cla
from .docs import generate_docs_templates
from .make import get_make_cmds
from .scaffold import prepare_scaffold


def run_post_generation(
    context: dict[str, Any],
    *,
    generator: bool = False,
    template_sources: dict[str, str] | None = None,
) -> None:
    """Create selected scaffolds, render documentation and run requested targets."""
    prepare_scaffold(context, generator=generator)
    if not context.get("_is_sub_template"):
        finalize_cla(context, Path.cwd())
    if generator or context.get("changelog") == "git-cliff":
        generate_cliff_changelog_dirs()
    if not generator and context.get("template_type") == "ansible":
        generate_ansible_dirs()
        if context.get("changelog") == "antsibull":
            Path("changelogs/fragments").mkdir(parents=True, exist_ok=True)
    if os.getenv("CI"):
        return
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    os.environ["COOKIECUTTER_HOOKS"] = "true"
    generate_docs_templates(context, template_sources=template_sources)
    for command in get_make_cmds(context):
        make(command)
