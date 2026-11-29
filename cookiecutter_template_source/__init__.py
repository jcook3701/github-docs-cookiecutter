# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Resolve the template source directory during hook rendering."""

from pathlib import Path

from jinja2 import Environment
from jinja2.ext import Extension


def template_source_path() -> str:
    """Return the absolute source directory while the hook is rendered."""
    return str(Path.cwd().resolve())


class TemplateSourceExtension(Extension):
    """Make the source directory available to the rendered hook."""

    def __init__(self, environment: Environment) -> None:
        super().__init__(environment)
        environment.globals["template_source_path"] = template_source_path
