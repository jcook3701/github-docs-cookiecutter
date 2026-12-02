# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later

.DEFAULT_GOAL := all
.PHONY: all build python-install toolchain-build pre-commit-init run-docs jekyll-serve help
.PHONY: test lint-check typecheck spellcheck format-check format-fix dependency-check security
.PHONY: build-docs jekyll readme clean pre-commit changelog

toolchain-build python-install:
	@./scripts/toolchain.sh build

all build:
	@./scripts/toolchain.sh run make lint-check typecheck spellcheck test build-docs

test lint-check typecheck spellcheck format-check format-fix dependency-check security build-docs jekyll readme clean pre-commit changelog:
	@./scripts/toolchain.sh run make $@

pre-commit-init:
	@./scripts/install-container-hooks.sh

run-docs jekyll-serve:
	@$(MAKE) -C docs/jekyll run

help:
	@printf '%s\n' "Container toolchain (TOOLCHAIN=container)" \
		"make TOOLCHAIN=container python-install   Build the toolchain image" \
		"make TOOLCHAIN=container test             Run tests" \
		"make TOOLCHAIN=container build            Run checks and build docs" \
		"make TOOLCHAIN=container pre-commit-init  Install container-backed Git hooks" \
		"make TOOLCHAIN=native help                Existing native toolchain"
