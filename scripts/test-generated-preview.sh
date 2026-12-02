#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
set -euo pipefail

# Run only on a dedicated hosted CI runner. The generated preview deliberately
# binds a loopback port and has no access to the Docker socket or credentials.
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "$root"
[[ "$(id -u)" != 0 ]]
[[ -z "${CLOUDFLARE_API_TOKEN:-}${GH_TOKEN:-}${GITHUB_TOKEN:-}${JEKYLL_GITHUB_TOKEN:-}" ]]
export LC_ALL=C.UTF-8 LANG=C.UTF-8 JEKYLL_ENV=production BUNDLE_FROZEN=true
work=$(mktemp -d "${RUNNER_TEMP:?Dedicated runner temp required}/generated-preview.XXXXXX")
generation=$(mktemp -d "$root/.git/generated-preview.XXXXXX")
evidence="$work/evidence"
mkdir "$evidence"
compose=()
cleanup() {
    local status=$?
    trap - EXIT
    if (( ${#compose[@]} )); then
        "${compose[@]}" logs --no-color > "$evidence/last-container.log" 2>&1 || true
        if ! "${compose[@]}" down --timeout 10; then
            echo "Could not stop the isolated acceptance project." >&2
            if (( status == 0 )); then status=1; fi
        fi
    fi
    echo "Generated preview acceptance evidence: $evidence"
    exit "$status"
}
trap cleanup EXIT

for kind in root project; do
    output="$work/$kind"
    mkdir "$output" "$generation/$kind"
    # The existing pinned generator toolchain produces the fixture; no
    # credentials or host Docker socket are passed into that container.
    options=(pages_site_type=project)
    if [[ "$kind" == root ]]; then
        options=(pages_site_type=user_or_organization custom_domain=example.invalid)
    fi
    scripts/toolchain.sh run cookiecutter "$root" --no-input --output-dir "$generation/$kind" \
        project_name="Agency Fixture" site_type=company theme=raviriley/agency-jekyll-theme \
        github_username=example author="Fixture Maintainer" email=fixture@example.invalid \
        company="Fixture Company" linkedin_usercode= buymeacoffee_username= \
        website_quality_checks=disabled "${options[@]}"
    mv -- "$generation/$kind/agency-fixture" "$output/"
    site="$output/agency-fixture"
    cp "$root/tests/fixtures/agency-preview.Gemfile.lock" "$site/Gemfile.lock"
    cd "$site"
    # Native reference uses the same reviewed Gemfile lock and Ruby release.
    bundle _2.5.23_ install
    bundle _2.5.23_ check
    GITHUB_ACTIONS=true make build JEKYLL_BUILD_ARGS="--destination $output/reference"
    project="jekyll-acceptance-$(printf '%s' "$site" | sha256sum | cut -c1-12)"
    export LOCAL_UID="$(id -u)" LOCAL_GID="$(id -g)"
    compose=(docker compose --env-file /dev/null --project-name "$project" --project-directory "$site" -f "$site/compose.yml")
    "${compose[@]}" up --build --detach
    container=$("${compose[@]}" ps -q website)
    test -n "$container"
    docker inspect "$container" --format '{{json .}}' | python3 -c '
import json,sys
c=json.load(sys.stdin)
assert c["HostConfig"]["ReadonlyRootfs"] is True
assert c["Config"]["User"] == sys.argv[1]
assert "ALL" in c["HostConfig"]["CapDrop"]
assert any(s.startswith("no-new-privileges") for s in c["HostConfig"]["SecurityOpt"])
mounts=c["Mounts"]
binds=[m for m in mounts if m["Type"]=="bind"]
assert len(binds)==1 and binds[0]["Destination"]=="/workspace" and not binds[0]["RW"]
assert all(m["Type"]=="bind" or (m["Type"]=="tmpfs" and m["Destination"]=="/tmp") for m in mounts)
assert c["HostConfig"]["PortBindings"]["4000/tcp"] == [{"HostIp":"127.0.0.1","HostPort":"4000"}]
' "$LOCAL_UID:$LOCAL_GID"
    ready=false
    for attempt in $(seq 1 120); do
        if "${compose[@]}" logs --no-color website | grep 'Production-build preview:' >/dev/null; then
            ready=true
            break
        fi
        test "$(docker inspect "$container" --format '{{.State.Running}}')" = true
        sleep 1
    done
    test "$ready" = true
    base=""
    if [[ "$kind" == project ]]; then base="/agency-fixture"; fi
    python3 "$root/tests/preview_acceptance.py" "$output/reference" "$base" 4000 "$evidence/$kind.json"
    "${compose[@]}" logs --no-color > "$evidence/$kind-container.log"
    "${compose[@]}" down --timeout 10
    test -z "$(docker ps -aq --filter "label=com.docker.compose.project=$project")"
    test -z "$(docker network ls --filter "label=com.docker.compose.project=$project" --format '{{.ID}}')"
    compose=()
    cd "$root"
done
