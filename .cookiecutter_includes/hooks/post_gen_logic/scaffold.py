# post_gen_logic/scaffold.py for cookiecutter-cookiecutter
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

"""Create only the directory and file scaffolds selected by the project."""

from pathlib import Path
from typing import Any

from .starter import generate_starter


def prepare_scaffold(context: dict[str, Any], *, generator: bool = False) -> None:
    """Preserve existing files; seed only absent scaffold paths."""
    root = Path.cwd()
    if generator:
        # A generator has its own metadata, Makefile, hooks and tests. The
        # nested project template is kept distinct from those development files.
        template = root / "{{ cookiecutter.project_slug }}"
        template.mkdir(exist_ok=True)
        if not any(template.iterdir()):
            (template / "README.md").write_text(
                "# {{ cookiecutter.project_name }}\n", encoding="utf-8"
            )
    else:
        kind = context.get("template_type", "")
        directories = {
            "python": ("src", "tests"),
            "c/c++": ("src", "include", "tests"),
            "typescript": ("src", "tests"),
            "ros2": ("src",),
            "documentation": ("docs",),
            "cookiecutter": ("hooks", "tests"),
        }
        for directory in directories.get(kind, ()):
            (root / directory).mkdir(parents=True, exist_ok=True)

    readme = root / "README.md"
    if not readme.exists():
        name = context.get("project_name") or root.name
        readme.write_text(f"# {name}\n", encoding="utf-8")

    if not generator:
        generate_starter(context, root)
