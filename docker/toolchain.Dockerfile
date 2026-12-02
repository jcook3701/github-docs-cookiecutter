# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later

FROM ruby:3.3.14-bookworm@sha256:e2bd2e75c5543d79ce392526f3b53ebae08d7004449771fac54d4303ab1ec22d

ENV LANG=C.UTF-8 \
    PATH="/opt/venv/bin:${PATH}" \
    BUNDLE_PATH=/opt/bundle \
    BUNDLE_GEMFILE=/opt/jekyll/Gemfile \
    BUNDLE_FROZEN=true \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3.11 python3.11-venv python3.11-dev \
        ca-certificates git jq make libmagic1 libcairo2 \
    && rm -rf /var/lib/apt/lists/* \
    && python3.11 -m venv /opt/venv

WORKDIR /opt/dependency-source
COPY --chmod=0644 pyproject.toml README.md LICENSE.md ./
COPY hooks/ hooks/
COPY --chmod=0644 docker/constraints.txt /opt/constraints.txt
RUN umask 022 \
    && python -m pip install --constraint /opt/constraints.txt pip setuptools wheel \
    && python -m pip install --no-build-isolation \
        --constraint /opt/constraints.txt ".[dev,docs]" "git-cliff==2.14.2" \
    && python -m pip check

WORKDIR /opt/jekyll
COPY --chmod=0644 docs/jekyll/Gemfile docs/jekyll/Gemfile.lock ./
RUN umask 022 \
    && gem install bundler --version 2.5.23 --no-document \
    && bundle _2.5.23_ install \
    && bundle _2.5.23_ check

COPY --chmod=0755 docker/toolchain-entrypoint.sh /usr/local/bin/toolchain-entrypoint
USER 65534:65534
RUN HOME=/tmp python --version \
    && HOME=/tmp pre-commit --version \
    && jq -e -n 'true' \
    && HOME=/tmp git cliff --version \
    && HOME=/tmp bundle _2.5.23_ check

ENTRYPOINT ["/usr/local/bin/toolchain-entrypoint"]
CMD ["make", "test"]
