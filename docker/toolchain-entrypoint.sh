#!/bin/sh
# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
set -eu
if [ "$(id -u)" -eq 0 ]; then
    echo "Refusing a root toolchain process." >&2
    exit 1
fi
mkdir -p "$HOME"
exec "$@"
