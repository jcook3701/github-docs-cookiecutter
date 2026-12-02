#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "$root"

# Keep absolute paths identical inside and outside the container, including
# Git's temporary index and commit-message files.
if [[ ! -d .git || -L .git || "$(git rev-parse --absolute-git-dir)" != "$root/.git" ]]; then
    echo "The toolchain requires a normal checkout with a local .git directory." >&2
    exit 1
fi

export LOCAL_UID="$(id -u)" LOCAL_GID="$(id -g)" TOOLCHAIN_ROOT="$root"
if [[ "$LOCAL_UID" == 0 ]]; then
    echo "Run the toolchain as your ordinary user, not root." >&2
    exit 1
fi

project="cc-toolchain-$(printf '%s' "$root" | sha256sum | cut -c1-12)"
compose=(docker compose --env-file /dev/null --project-name "$project" --project-directory "$root" -f "$root/compose.yml")
environment=()
if [[ -n "${GIT_INDEX_FILE:-}" ]]; then
    index=$(realpath -m -- "$GIT_INDEX_FILE")
    if [[ "$index" != "$root/.git/"* ]]; then
        echo "Refusing a Git index outside the checkout." >&2
        exit 1
    fi
    environment+=(-e "GIT_INDEX_FILE=$index")
fi

case "${1:-}" in
    build)
        [[ "$#" == 1 ]]
        exec "${compose[@]}" build toolchain
        ;;
    run)
        shift
        [[ "$#" -gt 0 ]]
        exec "${compose[@]}" run --rm --build -T --no-deps "${environment[@]}" toolchain "$@"
        ;;
    hook)
        shift
        case "${1:-}" in
            pre-commit|commit-msg) hook="$1" ;;
            *) echo "Unsupported hook type." >&2; exit 1 ;;
        esac
        shift
        exec "${compose[@]}" run --rm --build -T --no-deps "${environment[@]}" toolchain \
            pre-commit hook-impl --config .pre-commit-config.yaml \
            --hook-type "$hook" --hook-dir "$root/.git/hooks" -- "$@"
        ;;
    *)
        echo "Usage: scripts/toolchain.sh build | run COMMAND [ARGS...] | hook TYPE [ARGS...]" >&2
        exit 2
        ;;
esac
