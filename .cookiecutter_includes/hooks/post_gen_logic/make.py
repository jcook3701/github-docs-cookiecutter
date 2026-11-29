# post_gen_logic/make.py for cookiecutter-cookiecutter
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

import logging
from typing import Any

logger = logging.getLogger(__name__)


def get_make_cmds(context: dict[str, Any]) -> list[str]:
    """Generate one or more documentation templates inside docs/"""

    make_cfg = context.get("_hooks", {}).get("post_gen_make_cmds", {})

    # Accept saved contexts from before the registry refactor. Explicit false
    # values remain false; do not run both the old and new install commands.
    install = make_cfg.get(
        "python-install", make_cfg.get("pip-install", make_cfg.get("install", False))
    )
    make_cmds = []
    if install:
        make_cmds.append("python-install")
    elif make_cfg.get("venv-create", False):
        make_cmds.append("venv-create")

    for cmd in ("git-init", "pre-commit-init", "changelog", "build-docs"):
        if make_cfg.get(cmd, False):
            make_cmds.append(cmd)

    return make_cmds
