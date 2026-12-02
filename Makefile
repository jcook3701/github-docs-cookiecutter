# Makefile for github-docs-cookiecutter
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
TOOLCHAIN ?= native
ifeq ($(TOOLCHAIN),container)
include docker/toolchain.mk
else
# --------------------------------------------------
# ⚙️ Environment Settings
# --------------------------------------------------
SHELL := /bin/bash
.SHELLFLAGS := -O globstar -c
# If V is set to '1' or 'y' on the command line,
# AT will be empty (verbose).  Otherwise, AT will
# contain '@' (quiet by default).  The '?' is a
# conditional assignment operator: it only sets V
# if it hasn't been set externally.
V ?= 0
CONTAINER_RUN_ARGS ?= --rm -it
ifeq ($(V),0)
    AT = @
else
    AT =
endif
# Detect if we are running inside GitHub Actions CI.
# GitHub sets the environment variable GITHUB_ACTIONS=true in workflows.
# We set CI=1 if running in GitHub Actions, otherwise CI=0 for local runs.
ifeq ($(GITHUB_ACTIONS),true)
CI := 1
else
CI := 0
endif
# Detect if we are running inside Cookiecutter (pre/post) hooks.
# Cookiecutter hooks are used to set the environment variable COOKIECUTTER_HOOKS=true.
# We set CC=1 if running in Cookiecutter hooks, otherwise CC=0 for standard runs.
COOKIECUTTER_RENDER_DIR := /tmp/rendered
ifeq ($(COOKIECUTTER_HOOKS),true)
CC := 1
else
CC := 0
endif
# --------------------------------------------------
# 🏗️ CI/CD Functions
# --------------------------------------------------
# Returns true when CI is off and gracefully moves through failed checks.
define run_ci_safe =
( $1 || \
	if [ "$(CI)" != "1" ]; then \
		echo "❌ process finished with error; continuing..."; \
		true; \
	else \
		echo "❌ process finished with error"; \
		exit 1; \
	fi \
)
endef
# cc_or_std:
#   Selects between Cookiecutter hook context and standard execution context.
#
#   If COOKIECUTTER_HOOKS=true, expands to the first argument (Cookiecutter render).
#   Otherwise, expands to the second argument (normal project execution).
#
#   Usage:
#     PROJECT_ROOT := $(call cc_or_std,$(COOKIECUTTER_RENDER_DIR),$(PWD))
cc_or_std = $(if $(filter true,$(COOKIECUTTER_HOOKS)),$(1),$(2))
# --------------------------------------------------
# ⚙️ Build Settings
# --------------------------------------------------
PROJECT_NAME := "github-docs-cookiecutter"
PROJECT_SLUG := github-docs-cookiecutter
DESCRIPTION := "Github docs cookiecutter template generation."
AUTHOR := "Jared W. Cook"
EMAIL := jcook3701+github@gmail.com
LICENSE := AGPL-3.0-or-later
COPYRIGHT := "Copyright (c) 2025-2026, Jared W. Cook"
VERSION := 0.1.1
RELEASE := v$(VERSION)
# --------------------------------------------------
# 🐙 Github Build Settings
# --------------------------------------------------
GITHUB_USER := "jcook3701"
GITHUB_REPO := $(GITHUB_USER)/$(PROJECT_SLUG)
# --------------------------------------------------
# 📁 Build Directories
# --------------------------------------------------
PROJECT_ROOT := $(CURDIR)
SRC_DIR := $(PROJECT_ROOT)/hooks
TEST_DIR := $(PROJECT_ROOT)/tests
CHANGELOG_DIR := $(PROJECT_ROOT)/changelogs
DOCS_DIR := $(PROJECT_ROOT)/docs
JEKYLL_DIR := $(DOCS_DIR)/jekyll
README_GEN_DIR := $(JEKYLL_DIR)/tmp_readme
HEALTH_DIR := $(PROJECT_ROOT)/.github
HOOKS_DIR := $(PROJECT_ROOT)/hooks
# --------------------------------------------------
# 🍪 Template Directories
# --------------------------------------------------
COOKIE_DIR := {{ cookiecutter.project_slug }}
COOKIE_MACRO_DIR := $(COOKIE_DIR)/.cookiecutter_includes
RENDERED_COOKIE_DIR := /tmp/rendered
RENDERED_VENV_DIR := $(RENDERED_COOKIE_DIR)/**/.venv
# --------------------------------------------------
# 📄 Build Files
# --------------------------------------------------
CHANGELOG_FILE := $(CHANGELOG_DIR)/CHANGELOG.md
CHANGELOG_RELEASE_FILE := $(CHANGELOG_DIR)/releases/$(RELEASE).md
README_FILE := $(PROJECT_ROOT)/README.md
# --------------------------------------------------
# 🔗 Urls
# --------------------------------------------------
REPO_URL := https://github.com/cookscodeinc/github-docs-cookiecutter
GITHUB_IO_URL := https://cookscodeinc.github.io/github-docs-cookiecutter
# --------------------------------------------------
# 🐍 Python Settings
# --------------------------------------------------
DEPS := .
DEV_DEPS := .[dev]
DEV_DOCS := .[docs]
# --------------------------------------------------
# 🐍 Python Commands (venv, activate, pip)
# --------------------------------------------------
PYTHON_CMD := python3.11
ifeq ($(TOOLCHAIN_CONTAINER),1)
VENV_DIR := /opt/venv
CI := 1
RUBY_INSTALL_OVERRIDE := RUBY_INSTALL="bundle check"
else
VENV_DIR := $(PROJECT_ROOT)/.venv
endif
ACTIVATE := source $(VENV_DIR)/bin/activate
PYTHON := $(ACTIVATE) && $(PYTHON_CMD)
# --------------------------------------------------
# 💎 Ruby Settings
# --------------------------------------------------
RUBY_VERSION := 3.3.0
ifeq ($(TOOLCHAIN_CONTAINER),1)
GEMFILE := /opt/jekyll/Gemfile
BUNDLE_PATH := /opt/bundle
else
GEMFILE := $(PROJECT_ROOT)/Gemfile
BUNDLE_PATH := $(PROJECT_ROOT)/vendor/bundle
endif
# --------------------------------------------------
# 💎 Ruby Commands (bundler)
# --------------------------------------------------
BUNDLER := bundle
# --------------------------------------------------
# 📝 Changelog Generation (git-cliff)
# --------------------------------------------------
GIT_CLIFF := git-cliff
# --------------------------------------------------
# 🧬 Dependencies (deptry, pipdeptree)
# --------------------------------------------------
DEPTRY := $(ACTIVATE) && deptry
PIPDEPTREE := $(PYTHON) -m pipdeptree
# --------------------------------------------------
# 📚 Documentation (nutrimatic, jekyll)
# --------------------------------------------------
NUTRIMATIC := $(PYTHON) -m nutrimatic
JEKYLL := $(MAKE) -C $(JEKYLL_DIR)
# --------------------------------------------------
# 🎨 Formatting (black)
# --------------------------------------------------
BLACK := $(PYTHON) -m black
# --------------------------------------------------
# 🔍 Linting (djlint, ruff, tomllint, yamllint)
# --------------------------------------------------
DJLINT := $(ACTIVATE) && djlint
RUFF := $(PYTHON) -m ruff
TOMLLINT := tomllint
YAMLLINT := $(PYTHON) -m yamllint
# --------------------------------------------------
# 📦 Packaging (pip)
# --------------------------------------------------
PIP := $(PYTHON) -m pip
# --------------------------------------------------
# 🛠️ Setup (venv)
# --------------------------------------------------
VENV := $(PYTHON_CMD) -m venv
# --------------------------------------------------
# 🎓 Spelling (codespell)
# --------------------------------------------------
CODESPELL := $(ACTIVATE) && codespell
# --------------------------------------------------
# 🛡️ Security (bandit, pip-audit)
# --------------------------------------------------
BANDIT := $(PYTHON) -m bandit
PIP_AUDIT := $(ACTIVATE) && pip-audit
# --------------------------------------------------
# 🍪 Template (cookiecutter)
# --------------------------------------------------
COOKIECUTTER := $(ACTIVATE) && cookiecutter
# --------------------------------------------------
# 🧪 Testing (pytest)
# --------------------------------------------------
PYTEST := $(PYTHON) -m pytest
# --------------------------------------------------
# 🧠 Static Typing (mypy)
# --------------------------------------------------
MYPY := $(PYTHON) -m mypy
# --------------------------------------------------
# ⬆️ Upgrader (cookiecutter_project_upgrader)
# --------------------------------------------------
COOKIECUTTER_PROJECT_UPGRADER := $(ACTIVATE) && cookiecutter_project_upgrader
# --------------------------------------------------
# 🐙 Version Control (pre-commit, git, github)
# --------------------------------------------------
PRE_COMMIT := $(ACTIVATE) && pre-commit
GIT := git
GITHUB := gh
# --------------------------------------------------
# 🔖 Versioning (bumpversion)
# --------------------------------------------------
BUMPVERSION := $(ACTIVATE) && bump-my-version
# --------------------------------------------------
# Functions
# --------------------------------------------------
# Finds files of a given extension or "*" (all files) under a directory,
# skipping VENV_DIR and template markers like {{ }}.
define get_files_by_extension
	find "$(1)" \
		-type d \( -name ".git" -o -name ".venv" -o -name ".venv.backup.*" \
		-o -name "node_modules" -o -name "_site" \) -prune -o \
		-type f -name "$(2)" \
		! -path "$(VENV_DIR)/*" \
		! -path "$(RENDERED_VENV_DIR)/*" \
		! -path "*{{*" \
		! -path "*}}*" \
		! -name "__init__.j2" \
		-print0
endef

JINJA_FILE_LIST := ( \
		$(call get_files_by_extension,$(PROJECT_ROOT),*.j2); \
		$(call get_files_by_extension,$(RENDERED_COOKIE_DIR),*.j2) \
	)
TOML_FILE_LIST := 	( \
		$(call get_files_by_extension,$(PROJECT_ROOT),*.toml); \
		$(call get_files_by_extension,$(RENDERED_COOKIE_DIR),*.toml) \
	)
# --------------------------------------------------
# ⚙️ Phony
# --------------------------------------------------
.PHONY: \
    git-cliff-full git-cliff-unreleased git-cliff-preview git-cliff-init \
    deptry-check pipdeptree-tree pipdeptree-freeze deps-check \
    nutrimatic-readme jekyll-build jekyll-serve jekyll-clean docs-build docs-serve \
    black-check black-fix ruff-format ruff-format-check format-check format-fix \
    git-check git-branch github-check github-repo-view \
    djlint-lint-check djlint-lint-fix ruff-lint-check ruff-lint-fix tomllint-check yamllint-check lint-check lint-fix \
    pip-install \
    git-push github-release \
    venv-create git-init git-remote github-auth \
    codespell-check spelling-check \
    bandit-check pip-audit-run security-check \
    cookiecutter-render \
    pytest-run test-run \
    mypy-check typing-check \
    cookiecutter_project_upgrader-run \
    pre-commit-init git-status git-stage git-commit \
    bumpversion-patch bumpversion-minor bumpversion-major git-tag
# --------------------------------------------------
# 📝 Changelog Generation (git-cliff-full, git-cliff-unreleased, git-cliff-preview, git-cliff-init)
# --------------------------------------------------
git-cliff-full: ## A highly customizable changelog generator that follows Conventional Commits.
	$(AT)echo "Running 📝 Generating full project changelog from git history..."
	$(AT)$(GIT_CLIFF) --output $(CHANGELOG_FILE)
	$(AT)echo "✅ Full changelog generation complete!"

git-cliff-unreleased: ## A highly customizable changelog generator that follows Conventional Commits.
	$(AT)echo "Running 📝 Updating changelog with unreleased changes for $(RELEASE)..."
	$(AT)$(GIT_CLIFF) --unreleased --tag $(RELEASE) --output $(CHANGELOG_RELEASE_FILE)
	$(AT)echo "✅ Unreleased changes added to changelog!"

git-cliff-preview: ## A highly customizable changelog generator that follows Conventional Commits.
	$(AT)echo "Running 🔍 Previewing unreleased changes..."
	$(AT)$(GIT_CLIFF) --unreleased --stdout
	$(AT)echo "✅ Preview complete!"

git-cliff-init: ## A highly customizable changelog generator that follows Conventional Commits.
	$(AT)echo "Running ⚙️ Initializing git-cliff configuration..."
	$(AT)$(GIT_CLIFF) --init
	$(AT)echo "✅ git-cliff initialized!"
# --------------------------------------------------
# 🧬 Dependencies (deptry-check, pipdeptree-tree, pipdeptree-freeze)
# --------------------------------------------------
deptry-check: ## Finds unused, missing, and transitive dependencies in Python projects.
	$(AT)echo "Running 🧬 Checking Python dependency health with Deptry..."
	$(AT)$(DEPTRY) --optional-dependencies-dev-groups dev,docs $(SRC_DIR) cookiecutter_template_source .cookiecutter_includes/hooks
	$(AT)echo "✅ Finished checking for dependency issues!"

pipdeptree-tree: ## Command line utility for displaying the installed python packages in form of a dependency tree.
	$(AT)echo "Running 🌲 Visualizing Python dependency tree..."
	$(AT)$(PIPDEPTREE) --warn silence
	$(AT)echo "✅ Dependency tree generated!"

pipdeptree-freeze: ## Command line utility for displaying the installed python packages in form of a dependency tree.
	$(AT)echo "Running 🌲 Freezing Python dependency tree to requirements format..."
	$(AT)$(PIPDEPTREE) --warn silence --freeze
	$(AT)echo "✅ Dependency freeze complete!"

deps-check: deptry-check ## Run all Dependencies check tasks.
# --------------------------------------------------
# 📚 Documentation (nutrimatic-readme, jekyll-build, jekyll-serve, jekyll-clean)
# --------------------------------------------------
nutrimatic-readme: ## Automated documentation assistant for Jinja and Jekyll templates.
	$(AT)echo "Running ☕ Nutri-Matic readme generator..."
	$(AT)$(NUTRIMATIC) build readme $(JEKYLL_DIR) $(README_FILE) --tmp-dir $(README_GEN_DIR) --jekyll-cmd 'bundle exec jekyll build --quiet'
	$(AT)echo "✅ Nutri-Matic documentation generation complete!"

jekyll-build: ## A Ruby-based static site generator for project documentation.
	$(AT)echo "Running 🚀 Building Jekyll site in $(DOCS_DIR)..."
	$(AT)$(JEKYLL) all $(RUBY_INSTALL_OVERRIDE)
	$(AT)echo "✅ Jekyll build complete!"

jekyll-serve: ## A Ruby-based static site generator for project documentation.
	$(AT)echo "Running 🌐 Starting local Jekyll server..."
	$(AT)$(JEKYLL) run
	$(AT)echo "🛑 Jekyll server stopped."

jekyll-clean: ## A Ruby-based static site generator for project documentation.
	$(AT)echo "Running 🧹 Cleaning Jekyll build artifacts..."
	$(AT)$(JEKYLL) clean
	$(AT)echo "✅ Jekyll workspace cleaned!"

docs-build: jekyll-build ## Run all Documentation build tasks.

docs-serve: jekyll-serve ## Run all Documentation serve tasks.
# --------------------------------------------------
# 🎨 Formatting (black-check, black-fix, ruff-format, ruff-format-check)
# --------------------------------------------------
black-check: ## The uncompromising Python code formatter.
	$(AT)echo "Running 🔍 Checking Python code style with Black..."
	$(AT)$(BLACK) --check --diff $(SRC_DIR) cookiecutter_template_source
	$(AT)echo "✅ Style check complete!"

black-fix: ## The uncompromising Python code formatter.
	$(AT)echo "Running 🎨 Formatting Python code with Black..."
	$(AT)$(BLACK) $(SRC_DIR) cookiecutter_template_source
	$(AT)echo "✨ Code formatting complete!"

ruff-format: ## An extremely fast Python linter and code formatter, written in Rust.
	$(AT)echo "Running 🎨 Formatting Python code with Ruff..."
	$(AT)$(RUFF) format --config pyproject.toml $(SRC_DIR) $(TEST_DIR)
	$(AT)echo "✨ Ruff formatting complete!"

ruff-format-check: ## An extremely fast Python linter and code formatter, written in Rust.
	$(AT)echo "Running 🔍 Verifying Python code format with Ruff..."
	$(AT)$(RUFF) format --config pyproject.toml --check $(SRC_DIR) $(TEST_DIR)
	$(AT)echo "✅ Ruff format check complete!"

format-check: black-check ## Run all Formatting check tasks.

format-fix: black-fix ## Run all Formatting fix tasks.
# --------------------------------------------------
# ℹ️ Information (git-check, git-branch, github-check, github-repo-view)
# --------------------------------------------------
git-check: ## Distributed version control system for tracking changes in source code.
	$(AT)echo "Running 🔍 Checking Git version..."
	$(AT)$(GIT) --version
	$(AT)echo "✅ Git version check complete!"

git-branch: ## Distributed version control system for tracking changes in source code.
	$(AT)echo "Running 🔍 Identifying current branch..."
	$(AT)$(GIT) rev-parse --abbrev-ref HEAD
	$(AT)echo "✅ Branch identified!"

github-check: ## GitHub’s official command line tool for repository and release management.
	$(AT)echo "Running 🔍 Checking GitHub CLI version..."
	$(AT)$(GITHUB) --version
	$(AT)echo "✅ GitHub CLI version check complete!"

github-repo-view: ## GitHub’s official command line tool for repository and release management.
	$(AT)echo "Running 🌐 Opening GitHub repository in browser..."
	$(AT)$(GITHUB) repo view --web
	$(AT)echo "✅ Repository opened!"
# --------------------------------------------------
# 🔍 Linting (djlint-lint-check, djlint-lint-fix, ruff-lint-check, ruff-lint-fix, tomllint-check, yamllint-check)
# --------------------------------------------------
djlint-lint-check: ## Linting and reformatting for Jinja2 and HTML templates.
	$(AT)echo "Running 🔍 Running djLint style check on Jinja2 templates..."
	$(AT)$(DJLINT) $(PROJECT_ROOT) --lint --profile=jinja
	$(AT)echo "✅ Finished linting check of jinja2 macro files with djlint!"

djlint-lint-fix: ## Linting and reformatting for Jinja2 and HTML templates.
	$(AT)echo "Running ✨ Reformatting Jinja2 templates with djLint..."
	$(AT)$(DJLINT) $(PROJECT_ROOT) --reformat
	$(AT)echo "🎨 djLint reformat complete!"

ruff-lint-check: ## An extremely fast Python linter and code formatter, written in Rust.
	$(AT)echo "Running 🔍 Running Ruff style and logic check..."
	$(AT)$(RUFF) check --config pyproject.toml $(SRC_DIR) cookiecutter_template_source $(TEST_DIR)
	$(AT)echo "✅ Finished Ruff check of Python code!"

ruff-lint-fix: ## An extremely fast Python linter and code formatter, written in Rust.
	$(AT)echo "Running 🛠️  Applying Ruff automated fixes..."
	$(AT)$(RUFF) check --config pyproject.toml --fix $(SRC_DIR) cookiecutter_template_source $(TEST_DIR)
	$(AT)echo "✨ Ruff fixes applied successfully!"

tomllint-check: ## Linting and validation for TOML configuration files.
	$(AT)echo "Running 🔍 Running Tomllint on project configuration..."
	$(AT)$(TOML_FILE_LIST) | tr '\0' '\n'; $(ACTIVATE) && $(TOML_FILE_LIST) | xargs -0 -n 1 $(TOMLLINT)
	$(AT)echo "✅ Finished linting check of toml files with Tomllint!"

yamllint-check: ## A linter for YAML files that checks for syntax validity and style.
	$(AT)echo "Running 🔍 Running Yamllint check on YAML files..."
	$(AT)$(YAMLLINT) $(PROJECT_ROOT) $(RENDERED_COOKIE_DIR)
	$(AT)echo "✅ Finished linting check of yaml files with yamllint!"

lint-check: djlint-lint-check ruff-lint-check tomllint-check yamllint-check ## Run all Linting check tasks.

lint-fix: ruff-lint-fix ## Run all Linting fix tasks.
# --------------------------------------------------
# 📦 Packaging (pip-install)
# --------------------------------------------------
pip-install: ## The standard package installer for Python.
	$(AT)echo "Running 📦 Installing project dependencies and development tools..."
	$(AT)$(PIP) install --upgrade pip setuptools wheel && $(PIP) install -e $(DEV_DEPS) && $(PIP) install -e $(DEV_DOCS)
	$(AT)echo "✅ Dependencies installed successfully!"
# --------------------------------------------------
# 🚀 Release (git-push, github-release)
# --------------------------------------------------
git-push:
	$(AT)echo "Use reviewed release preparation; direct release mutations are disabled."
	$(AT)false

github-release:
	$(AT)echo "Use reviewed release preparation; direct release mutations are disabled."
	$(AT)false
# --------------------------------------------------
# 🛠️ Setup (venv-create, git-init, git-remote, github-auth)
# --------------------------------------------------
venv-create: ## Creation of virtual environments for Python package isolation.
	$(AT)echo "Running 🐍 Creating Python virtual environment..."
	$(AT)$(VENV) $(VENV_DIR)
	$(AT)echo "✅ Virtual environment created successfully!"

git-init: ## Distributed version control system for tracking changes in source code.
	$(AT)echo "Running 📁 Initializing new Git repository..."
	$(AT)if [ ! -e .git ]; then $(GIT) init -b main && $(GIT) add --all && $(GIT) commit -m 'chore(init): initial commit'; fi
	$(AT)echo "✅ Repository initialized!"

git-remote: ## Distributed version control system for tracking changes in source code.
	$(AT)echo "Running 🌐 Adding remote origin..."
	$(AT)$(GIT) remote add origin https://github.com/cookscodeinc/github-docs-cookiecutter.git
	$(AT)echo "✅ Remote added!"

github-auth: ## GitHub’s official command line tool for repository and release management.
	$(AT)echo "Running 🔐 Checking GitHub authentication status..."
	$(AT)$(GITHUB) auth status
	$(AT)echo "✅ Authentication check complete!"
# --------------------------------------------------
# 🎓 Spelling (codespell-check)
# --------------------------------------------------
codespell-check: ## Fix common misspellings in text files and source code.
	$(AT)echo "Running 🎓 Checking Spelling (codespell) across project..."
	$(AT)$(CODESPELL) $(PROJECT_ROOT)
	$(AT)echo "✅ Finished spellcheck!"

spelling-check: codespell-check ## Run all Spelling check tasks.
# --------------------------------------------------
# 🛡️ Security (bandit-check, pip-audit-run)
# --------------------------------------------------
bandit-check: ## Security linter for Python code to find common security issues.
	$(AT)echo "Running 🛡️ Running deep security scan with Bandit..."
	$(AT)$(BANDIT) -r $(SRC_DIR) cookiecutter_template_source -lll
	$(AT)echo "✅ Security scan complete!"

pip-audit-run: ## Scans Python environments for packages with known vulnerabilities.
	$(AT)echo "Running 🛡️ Running security audit on Python dependencies..."
	$(AT)$(PIP_AUDIT)
	$(AT)echo "✅ Finished security audit!"

security-check: bandit-check pip-audit-run ## Run all Security check tasks.
# --------------------------------------------------
# 🍪 Template (cookiecutter-render)
# --------------------------------------------------
cookiecutter-render: ## Command line utility for creating projects from templates.
	$(AT)echo "Running 🍪 Rendering project from initial cookiecutter template..."
	$(AT)$(COOKIECUTTER) "$(PROJECT_ROOT)" --no-input --output-dir $(RENDERED_COOKIE_DIR) --overwrite-if-exists --keep-project-on-failure
	$(AT)echo "✅ Finished project render!"
# --------------------------------------------------
# 🧪 Testing (pytest-run)
# --------------------------------------------------
pytest-run: ## A framework that makes it easy to write small, readable tests.
	$(AT)echo "Running 🧪 Running Python tests with Pytest..."
	$(AT)$(PYTEST) $(TEST_DIR)
	$(AT)echo "✅ Python tests complete!"

test-run: pytest-run ## Run all Testing run tasks.
# --------------------------------------------------
# 🧠 Static Typing (mypy-check)
# --------------------------------------------------
mypy-check: ## Optional static typing for Python using PEP 484 annotations.
	$(AT)echo "Running 🧠 Checking Python types with MyPy..."
	$(AT)$(MYPY) $(SRC_DIR) cookiecutter_template_source $(TEST_DIR)
	$(AT)echo "✅ Python typecheck complete!"

typing-check: mypy-check ## Run all Static Typing check tasks.
# --------------------------------------------------
# ⬆️ Upgrader (cookiecutter_project_upgrader-run)
# --------------------------------------------------
cookiecutter_project_upgrader-run: ## Syncs the project with the latest version of its parent template.
	$(AT)echo "Running 🍪 Upgrading project from initial cookiecutter template..."
	$(AT)$(COOKIECUTTER_PROJECT_UPGRADER) --context-file $(DOCS_DIR)/cookiecutter_input.json --upgrade-branch main --merge-now false --push-template-branch-changes false -e 'cookiecutter.json' -e '$(COOKIE_DIR)'
	$(AT)echo "✅ Finished project upgrade!"
# --------------------------------------------------
# 🐙 Version Control (pre-commit-init, git-status, git-stage, git-commit)
# --------------------------------------------------
pre-commit-init: ## A framework for managing and maintaining multi-language pre-commit hooks.
	$(AT)echo "Running ⚓ Installing pre-commit hooks and specialized hook-types..."
	$(AT)$(PRE_COMMIT) install --install-hooks && $(PRE_COMMIT) install --hook-type pre-commit --hook-type commit-msg
	$(AT)echo "✅ pre-commit dependencies and hooks installed!"

git-status: ## Distributed version control system for tracking changes in source code.
	$(AT)echo "Running 🔍 Checking repository status..."
	$(AT)$(GIT) status
	$(AT)echo "✅ Status check complete!"

git-stage: ## Distributed version control system for tracking changes in source code.
	$(AT)echo "Running 📥 Staging all changes..."
	$(AT)$(GIT) add -A
	$(AT)echo "✅ Changes staged!"

git-commit: ## Distributed version control system for tracking changes in source code.
	$(AT)echo "Running 💾 Committing initial project structure..."
	$(AT)$(GIT) commit -m 'chore(init): initial commit'
	$(AT)echo "✅ Initial commit created!"
# --------------------------------------------------
# 🔖 Versioning (bumpversion-patch, bumpversion-minor, bumpversion-major, git-tag)
# --------------------------------------------------
bumpversion-patch:
	$(AT)echo "Use reviewed release preparation; direct release mutations are disabled."
	$(AT)false

bumpversion-minor:
	$(AT)echo "Use reviewed release preparation; direct release mutations are disabled."
	$(AT)false

bumpversion-major:
	$(AT)echo "Use reviewed release preparation; direct release mutations are disabled."
	$(AT)false

git-tag:
	$(AT)echo "Use reviewed release preparation; direct release mutations are disabled."
	$(AT)false

    # --------------------------------------------------
# Compatibility targets (existing CI, hooks and project commands)
# --------------------------------------------------
.DEFAULT_GOAL := all
.PHONY: all venv python-install pre-commit pre-release list-folders
list-folders:
	$(AT)printf "src: %s\nTests: %s\n" "$(SRC_DIR)" "$(TEST_DIR)"
.PHONY: git-dependency-check
git-dependency-check: git-check
.PHONY: gh-dependency-check
gh-dependency-check: github-check
venv: venv-create
pip-install: venv-create
python-install: pip-install
.PHONY: project-upgrade
project-upgrade: cookiecutter_project_upgrader-run
.PHONY: dependency-check
dependency-check: deps-check
.PHONY: security
security: security-check
.PHONY: black-formatter-check
black-formatter-check: black-check
.PHONY: black-formatter-fix
black-formatter-fix: black-fix
.PHONY: jinja2-lint-check
jinja2-lint-check:
	$(AT)$(PYTHON) -c 'from pathlib import Path; from cookiecutter.environment import StrictEnvironment; env = StrictEnvironment(context={"cookiecutter": {"_extensions": ["jinja2.ext.do", "jinja2.ext.loopcontrols", "jinja2.ext.debug"]}}); [env.parse(p.read_text(encoding="utf-8")) for p in Path(".").rglob("*.j2") if not any(part in (".venv", ".git") for part in p.parts)]'
.PHONY: render-cookiecutter
render-cookiecutter: cookiecutter-render
lint-check: render-cookiecutter
tomllint-check: render-cookiecutter
yamllint-check: render-cookiecutter
.PHONY: toml-lint-check
toml-lint-check: tomllint-check
.PHONY: yaml-lint-check
yaml-lint-check: yamllint-check
.PHONY: spellcheck
spellcheck: spelling-check
.PHONY: typecheck
typecheck: typing-check
.PHONY: test
test: test-run
.PHONY: readme
readme: nutrimatic-readme
.PHONY: bump-version-patch
bump-version-patch:
	$(AT)echo "Use reviewed release preparation; direct release mutations are disabled."
	$(AT)false
.PHONY: changelog
changelog: git-cliff-full git-cliff-unreleased
	$(AT)$(GIT) add "$(CHANGELOG_FILE)" "$(CHANGELOG_RELEASE_FILE)"
.PHONY: git-release release
git-release:
	$(AT)echo "Use reviewed release preparation; direct release mutations are disabled."
	$(AT)false
# Version planning is read-only. Publishing is separately authorized.
.PHONY: release-plan package-source release-prepare
release-plan:
	$(AT)python3 scripts/release_plan.py --baseline "$$RELEASE_BASELINE" \
		--published-version "$$PUBLISHED_VERSION" --current-version "$(VERSION)"

release-prepare:
	$(AT)test -n "$$RELEASE_OUTPUT"
	$(AT)$(PYTHON) scripts/release_prepare.py --baseline "$$RELEASE_BASELINE" \
		--published-version "$$PUBLISHED_VERSION" --current-version "$(VERSION)" \
		--output "$$RELEASE_OUTPUT"

package-source:
	$(AT)test -n "$$RELEASE_OUTPUT"
	$(AT)python3 scripts/release_plan.py --current-version "$(VERSION)" \
		--package-dir "$$RELEASE_OUTPUT"

release: release-plan
# Keep setup and checks sequential even when make is invoked with -j.
all: python-install
	$(AT)$(MAKE) lint-check
	$(AT)$(MAKE) typecheck
	$(AT)$(MAKE) spellcheck
	$(AT)$(MAKE) test
	$(AT)$(MAKE) build-docs
pre-commit:
	$(AT)$(MAKE) test
	$(AT)$(MAKE) security
	$(AT)$(MAKE) dependency-check
	$(AT)$(MAKE) format-fix
	$(AT)$(MAKE) lint-check
	$(AT)$(MAKE) spellcheck
	$(AT)$(MAKE) typecheck
pre-release:
	$(AT)$(MAKE) clean
	$(AT)$(MAKE) python-install
	$(AT)$(MAKE) pre-commit
	$(AT)$(MAKE) build-docs
	$(AT)$(MAKE) changelog


# --------------------------------------------------
# 📚 Documentation (Jekyll + nutrimatic)
# --------------------------------------------------
ruby-install:
	$(AT)$(MAKE) -C "$(JEKYLL_DIR)" ruby-install $(RUBY_INSTALL_OVERRIDE)
jekyll: jekyll-build
run-docs: jekyll-serve
.PHONY: build-docs
build-docs: jekyll nutrimatic-readme
	$(AT)$(GIT) add "$(DOCS_DIR)"
	$(AT)$(GIT) add "$(README_FILE)"

# --------------------------------------------------
# 🧹 Clean artifacts
# --------------------------------------------------
clean-docs:
	$(AT)echo "🧹 Cleaning documentation artifacts..."
	$(AT)if [ -d "$(JEKYLL_DIR)" ]; then $(MAKE) -C "$(JEKYLL_DIR)" clean; fi
	$(AT)echo "✅ Cleaned documentation artifacts..."

clean-build:
	$(AT)echo "🧹 Cleaning build artifacts..."
	$(AT)rm -rf build dist *.egg-info
	$(AT)for dir in "$(SRC_DIR)" "$(TEST_DIR)"; do if [ -d "$$dir" ]; then find "$$dir" -name "__pycache__" -type d -exec rm -rf {} +; fi; done
ifneq ($(TOOLCHAIN_CONTAINER),1)
	$(AT)-[ -d "$(VENV_DIR)" ] && rm -r $(VENV_DIR)
endif
	$(AT)echo "🧹 Cleaned build artifacts."

clean: clean-docs clean-build
# --------------------------------------------------
# ⚙️ Version
# --------------------------------------------------
version: ## Show project and tool versions.
	$(AT)echo "$(PROJECT_NAME)"
	$(AT)echo "  author: $(AUTHOR)"
	$(AT)echo "  version: $(VERSION)"
	$(AT)echo "  tools:"
	$(AT)echo -n "  - Git-cliff (full): " && $(GIT_CLIFF) --version
	$(AT)echo -n "  - Deptry (check): " && $(DEPTRY) --version
	$(AT)echo -n "  - pipdeptree (tree): " && $(PIPDEPTREE) --version
	$(AT)echo -n "  - Nutri-Matic (readme): " && $(NUTRIMATIC) --version
	$(AT)echo -n "  - Jekyll (build): " && $(JEKYLL) --version
	$(AT)echo -n "  - Black (check): " && $(BLACK) --version
	$(AT)echo -n "  - djLint (lint-check): " && $(DJLINT) --version
	$(AT)echo -n "  - Ruff (lint-check): " && $(RUFF) --version
	$(AT)echo -n "  - Tomllint (check): " && $(TOMLLINT) --version
	$(AT)echo -n "  - Yamllint (check): " && $(YAMLLINT) --version
	$(AT)echo -n "  - pip (install): " && $(PIP) --version
	$(AT)echo -n "  - Virtual Environment (create): " && $(VENV) --version
	$(AT)echo -n "  - Codespell (check): " && $(CODESPELL) --version
	$(AT)echo -n "  - Bandit (check): " && $(BANDIT) --version
	$(AT)echo -n "  - pip-audit (run): " && $(PIP_AUDIT) --version
	$(AT)echo -n "  - Cookiecutter (render): " && $(COOKIECUTTER) --version
	$(AT)echo -n "  - Pytest (run): " && $(PYTEST) --version
	$(AT)echo -n "  - MyPy (check): " && $(MYPY) --version
	$(AT)echo -n "  - Project Upgrader (run): " && $(COOKIECUTTER_PROJECT_UPGRADER) --version
	$(AT)echo -n "  - pre-commit (init): " && $(PRE_COMMIT) --version
	$(AT)echo -n "  - Git (check): " && $(GIT) --version
	$(AT)echo -n "  - GitHub CLI (check): " && $(GITHUB) --version
	$(AT)echo -n "  - Bump-My-Version (patch): " && $(BUMPVERSION) --version
# --------------------------------------------------
# ❓ Help
# --------------------------------------------------
help: ## Show this help message.
	$(AT)printf "📦 \033[1m%s Makefile\033[0m\n\n" "$(PROJECT_NAME)"
	$(AT)grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-30s\033[0m %s\n", $$1, $$2}'
	$(AT)printf "\n\033[1mOptions:\033[0m\n"
	$(AT)printf "  \033[36m%-30s\033[0m %s\n" "V=1" "Enable verbose output (show all commands)"
	$(AT)printf "  \033[36m%-30s\033[0m %s\n" "make -s" "Run completely silently (suppress output)"

endif # TOOLCHAIN
