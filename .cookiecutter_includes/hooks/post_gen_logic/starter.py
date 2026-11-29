# post_gen_logic/starter.py for cookiecutter-cookiecutter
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

"""Render missing starter files using the shared project registry."""

import json
import keyword
import re
from copy import deepcopy
from pathlib import Path
from typing import Any

from cookiecutter.environment import StrictEnvironment
from jinja2 import FileSystemLoader

SOURCE = Path(__file__).resolve().parents[3]
STARTER = ".cookiecutter_includes/starter"
# Manifest and files use paths relative to the output project. The source
# assets remain part of the generator, not the generated application.
LANGUAGES = {
    "python": {
        "src/{package}/__init__.py": "python/library.py.j2",
        "tests/test_starter.py": "python/test.py.j2",
    },
    "c/c++": {
        "CMakeLists.txt": "gcc/CMakeLists.txt.j2",
        "include/starter.hpp": "gcc/starter.hpp.j2",
        "src/starter.cpp": "gcc/starter.cpp.j2",
        "src/main.cpp": "gcc/main.cpp.j2",
        "tests/starter.cpp": "gcc/test.cpp.j2",
        ".clang-format": "gcc/clang-format.j2",
    },
    "typescript": {
        "package.json": "typescript/package.json.j2",
        "tsconfig.json": "typescript/tsconfig.json.j2",
        "src/index.ts": "typescript/index.ts.j2",
        "tests/starter.mjs": "typescript/test.mjs.j2",
    },
    "ruby": {
        "Gemfile": "ruby/Gemfile.j2",
        "Rakefile": "ruby/Rakefile.j2",
        "lib/starter.rb": "ruby/starter.rb.j2",
        "spec/starter_spec.rb": "ruby/spec.rb.j2",
    },
    "rust": {
        "Cargo.toml": "rust/Cargo.toml.j2",
        "src/lib.rs": "rust/lib.rs.j2",
    },
    "ansible": {
        "galaxy.yml": "ansible/galaxy.yml.j2",
        "requirements.yml": "ansible/requirements.yml.j2",
        "meta/runtime.yml": "ansible/runtime.yml.j2",
    },
    "ros2": {
        "src/{package}/package.xml": "ros2/package.xml.j2",
        "src/{package}/CMakeLists.txt": "ros2/CMakeLists.txt.j2",
        "src/{package}/src/main.cpp": "ros2/main.cpp.j2",
        "src/{package}/test/starter.cpp": "ros2/test.cpp.j2",
    },
    "documentation": {"docs/index.md": "documentation/index.md.j2"},
    "cookiecutter": {
        "cookiecutter.json": "cookiecutter/context.json.j2",
        "{{{{ cookiecutter.project_slug }}}}/README.md": "cookiecutter/readme.md.j2",
        "tests/test_bake_project.py": "cookiecutter/test.py.j2",
    },
}
DEFAULT_TOOLS: dict[str, dict[str, tuple[str, ...]]] = {
    "__python": {
        "pytest": ("python", "cookiecutter"),
        "build": ("python",),
        "cookiecutter": ("cookiecutter",),
    },
    "__gcc": {"cmake": ("c/c++",), "ctest": ("c/c++",)},
    "__rust": {"built_in": ("rust",)},
    "__ruby": {"bundler": ("ruby",), "rake": ("ruby",), "rspec": ("ruby",)},
    "__typescript": {"npm": ("typescript",), "tsc": ("typescript",)},
    "__ansible": {"galaxy": ("ansible",)},
    "_ros2": {"colcon": ("ros2",)},
}


def identifier(value: str) -> str:
    """Return a safe, lowercase Python/ROS/Galaxy-compatible identifier."""
    name = re.sub(r"[^a-z0-9_]+", "_", value.lower()).strip("_")
    return (
        name
        if name and name[0].isalpha() and not keyword.iskeyword(name)
        else "project_" + name
    )


def project_context(context: dict[str, Any]) -> dict[str, Any]:
    """Resolve automatic core tools without overriding explicit booleans."""
    result = deepcopy(context)
    kind = result["template_type"]
    for group, flags in DEFAULT_TOOLS.items():
        options = result.setdefault(group, {})
        for flag, kinds in flags.items():
            if options.get(flag) is None:
                options[flag] = kind in kinds
    # The existing shared optional-dependencies macro accepts a full map.
    python = result["__python"]
    for name in (
        "ansible",
        "bandit",
        "black",
        "bump_my_version",
        "codespell",
        "deptry",
        "djlint",
        "jinja2_cli",
        "mypy",
        "nameisok",
        "nutrimatic",
        "pip_audit",
        "pipdeptree",
        "pre_commit",
        "ruff",
        "tomllint",
        "tox",
        "twine",
        "yamllint",
    ):
        python.setdefault(name, False)
    result.setdefault("add_community_health_files", False)
    result["_is_template_generator"] = kind == "cookiecutter"
    result["__meta"] = {
        "is_python": kind == "python",
        "is_ansible": kind == "ansible",
        "is_cookiecutter": kind == "cookiecutter",
        "needs_pypi": kind == "python",
    }
    return result


def seed(root: Path, relative: str, content: str) -> None:
    """Create only missing paths; never overwrite a file or follow a symlink."""
    target = root / relative
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Starter path escapes project: {relative}")
    if target.exists() or target.is_symlink():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as stream:
        stream.write(content.rstrip() + "\n")


def generate_starter(context: dict[str, Any], root: Path) -> None:
    """Generate a buildable base for the selected project type.

    Specialized templates with an existing Makefile own their output layout.
    A generic starter uses the same tool registry as the parent generator.
    """
    if (root / "Makefile").exists():
        return
    cc = project_context(context)
    kind = cc["template_type"]
    if kind not in LANGUAGES:
        raise ValueError(f"Unsupported starter project type: {kind}")
    package = identifier(cc["project_slug"])
    owner = cc.get("github_org") or cc["github_username"]
    namespace = identifier(owner)
    if kind == "ansible" and "." in cc["project_slug"]:
        left, right = cc["project_slug"].split(".", 1)
        namespace, package = identifier(left), identifier(right)
    env = StrictEnvironment(
        context={"cookiecutter": cc},
        loader=FileSystemLoader(str(SOURCE)),
        **cc.get("_jinja2_env_vars", {}),
    )
    env.globals.update(
        cookiecutter=cc,
        starter_package=package,
        starter_namespace=namespace,
    )
    env.filters["literal"] = lambda value: json.dumps(value, ensure_ascii=False)
    files = dict(LANGUAGES[kind])
    if kind == "typescript" and cc["__typescript"].get("vitest"):
        files["tests/starter.test.ts"] = "typescript/vitest.ts.j2"
    if kind == "typescript" and cc["__typescript"].get("eslint"):
        files["eslint.config.mjs"] = "typescript/eslint.config.mjs.j2"
    if cc["__tools"].get("docker") or cc["__tools"].get("podman"):
        files["Dockerfile"] = "containers/Dockerfile.j2"
        files[".dockerignore"] = "containers/dockerignore.j2"
    files.update(
        {
            "LICENSE.md": "common/LICENSE.md.j2",
            "pyproject.toml": "common/pyproject.toml.j2",
            ".gitignore": "common/gitignore.j2",
            "STARTER.md": "common/STARTER.md.j2",
            "Makefile": "common/Makefile.j2",
        }
    )
    # Render first, so missing settings or a broken template never leave a
    # partially generated starter.
    rendered = {
        path.format(package=package): env.get_template(f"{STARTER}/{asset}").render()
        for path, asset in files.items()
    }
    for path, content in rendered.items():
        seed(root, path, content)
    # Preserve the saved inputs for explicit future template-upgrade commands.
    # Do not persist temporary internal checkout/output paths.
    saved = {k: v for k, v in cc.items() if k not in ("_repo_dir", "_output_dir")}
    seed(root, "docs/cookiecutter_input.json", json.dumps(saved, indent=2))
