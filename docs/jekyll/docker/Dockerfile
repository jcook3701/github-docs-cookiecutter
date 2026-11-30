# SPDX-FileCopyrightText: Copyright (c) 2025-2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later

FROM ruby:3.3.14-bookworm@sha256:e2bd2e75c5543d79ce392526f3b53ebae08d7004449771fac54d4303ab1ec22d

ENV BUNDLE_PATH=/usr/local/bundle \
    BUNDLE_GEMFILE=/opt/jekyll/Gemfile \
    LANG=C.UTF-8

WORKDIR /opt/jekyll

COPY Gemfile* ./

RUN gem install bundler --version 2.5.23 --no-document \
    && if [ -f Gemfile.lock ]; then \
        BUNDLE_FROZEN=true bundle _2.5.23_ install; \
    else \
        bundle _2.5.23_ install; \
    fi \
    && BUNDLE_FROZEN=true bundle _2.5.23_ check

ENV BUNDLE_FROZEN=true

WORKDIR /workspace
