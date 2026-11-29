# models/template.py for cookiecutter-cookiecutter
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

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from .github import GitHubRepo


class ConfigData(BaseModel):
    """
    Metadata from a cookiecutter template project's config.json

    Attributes:
         project_name: Cookiecutter
         author: Cookiecutter
         version: Cookiecutter template version.
         description: Cookiecutter project description.
         variables: Cookiecutter project variables.
    """

    project_name: str
    author: str
    version: str
    description: str
    variables: dict[str, Any] = Field(default_factory=dict)


class TemplateRepo(BaseModel):
    """
    A cookiecutter template repo

    Attributes:
         repo: (GitHubRepo) GitHub repository information.
         config: (ConfigData) Metadata from a cookiecutter template.
    """

    repo: GitHubRepo
    config: ConfigData | None = None


class Namespace(BaseModel):
    """
    A GitHub user/org containing templates

    Attributes:
        templates: (list[TemplateRepo]) List of GitHub namespace/organization template repositories.
    """

    templates: list[TemplateRepo] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
