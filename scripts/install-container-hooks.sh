#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "$root"
if [[ ! -d .git || -L .git || "$(git rev-parse --absolute-git-dir)" != "$root/.git" ]]; then
    echo "The installer requires a normal checkout." >&2
    exit 1
fi
if [[ "$(id -u)" == 0 ]] || git config --get core.hooksPath >/dev/null; then
    echo "Refusing root or a custom core.hooksPath; review existing hooks first." >&2
    exit 1
fi

hooks="$root/.git/hooks"
[[ ! -L "$hooks" ]] || { echo "Refusing a symlinked hooks directory." >&2; exit 1; }
mkdir -p "$hooks"
for hook in pre-commit commit-msg; do
    path="$hooks/$hook"
    if [[ -e "$path.legacy" || -L "$path.legacy" || -L "$path" ]]; then
        echo "Refusing to replace a legacy or symlinked hook: $hook" >&2
        exit 1
    fi
    if [[ -e "$path" ]] && ! cmp -s "$path" scripts/git-hooks/container-hook; then
        # Match the complete standard pre-commit wrapper, ignoring only its
        # generated interpreter path. Refuse unknown or edited wrappers.
        case "$hook" in
            pre-commit) expected=22d4acab4e6eb61a60930bd57beb25215333670589c811f2cd914dc3c21a385e ;;
            commit-msg) expected=abf4d1dc4f02630c82108e9e23cae32b6c99f2e265f397890da257236f6adf7a ;;
        esac
        if [[ ! -f "$path" ]] || [[ "$(sed "s|^INSTALL_PYTHON=.*$|INSTALL_PYTHON=''|" "$path" | sha256sum | cut -d ' ' -f 1)" != "$expected" ]]; then
            echo "Refusing to replace a custom hook: $hook" >&2
            exit 1
        fi
    fi
done

# Do not alter existing hooks until the image and all configured hook
# environments have been prepared successfully.
scripts/toolchain.sh run pre-commit install-hooks
backup=$(mktemp -d "$root/.git/container-hook-backup.XXXXXX")
for hook in pre-commit commit-msg; do
    path="$hooks/$hook"
    if [[ -e "$path" ]]; then
        cp -p -- "$path" "$backup/$hook"
    fi
    temp=$(mktemp "$hooks/.${hook}.XXXXXX")
    install -m 0755 scripts/git-hooks/container-hook "$temp"
    mv -- "$temp" "$path"
done
printf 'Container hooks installed. Previous hooks (if any): %s\n' "$backup"
