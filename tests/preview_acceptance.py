# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verify an isolated generated preview against a native production build."""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote

MAX_FILE = 25 * 1024 * 1024
MAX_FILES = 2000
MAX_TOTAL = 100 * 1024 * 1024


def inventory(root: Path) -> dict[str, Path]:
    if not root.is_dir() or root.is_symlink():
        raise ValueError("Expected a regular site directory")
    files: dict[str, Path] = {}
    size = 0
    for file in sorted(root.rglob("*")):
        if file.is_symlink() or not (file.is_file() or file.is_dir()):
            raise ValueError("Unexpected site entry")
        if not file.is_file():
            continue
        relative = file.relative_to(root).as_posix()
        if any(
            part in {".git", "_site", "node_modules", "scripts"}
            for part in relative.split("/")
        ):
            raise ValueError("Source or tooling in generated site")
        if relative in {
            "Gemfile",
            "Gemfile.lock",
            "_config.yml",
            "compose.yml",
            "Makefile",
        }:
            raise ValueError("Source configuration in generated site")
        if relative == "sitemap.xml":
            # Jekyll generates lastmod values from file metadata. Validate
            # sitemap separately rather than equating build timestamps.
            continue
        count = file.stat().st_size
        size += count
        if count > MAX_FILE or size > MAX_TOTAL or len(files) >= MAX_FILES:
            raise ValueError("Site exceeds acceptance bounds")
        route = "/" + quote(relative, safe="/")
        if route.endswith("/index.html"):
            route = route.removesuffix("index.html")
        if route in files:
            raise ValueError("Ambiguous route")
        files[route] = file
    if "/" not in files:
        raise ValueError("Missing native index")
    return files


def fetch(port: int, route: str, max_bytes: int) -> tuple[int, bytes, str]:
    # No proxy, redirects, external endpoints or credential-bearing client.
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request("GET", route, headers={"Accept-Encoding": "identity"})
        response = connection.getresponse()
        if response.status == 200:
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise ValueError(f"Response exceeds expected size: {route}")
        else:
            body = b""
        return response.status, body, response.getheader("Content-Type", "")
    finally:
        connection.close()


def sitemap_locations(body: bytes) -> list[str]:
    text = body.decode("utf-8")
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("Unsupported sitemap declaration")
    root = ET.fromstring(text)
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    if root.tag != ns + "urlset":
        raise ValueError("Invalid sitemap root")
    locations = [node.text or "" for node in root.findall(f"{ns}url/{ns}loc")]
    if not locations or len(locations) != len(set(locations)):
        raise ValueError("Missing or duplicate sitemap locations")
    return sorted(locations)


def normalize_source_map(body: bytes) -> bytes:
    value = json.loads(body)
    if not isinstance(value, dict) or not isinstance(value.get("sources"), list):
        raise TypeError("Invalid source map")
    # The pinned remote-theme plugin extracts into a randomly named temporary
    # directory; a build in a container also has a different directory depth.
    # Normalize only this generated prefix, not paths or mappings underneath.
    pattern = re.compile(
        r"^(?:\.\./)+tmp/jekyll-remote-theme-[0-9]{8}-[0-9]+-[A-Za-z0-9]+/"
    )
    sources = []
    for source in value["sources"]:
        if not isinstance(source, str):
            raise TypeError("Invalid source map path")
        sources.append(pattern.sub("remote-theme/", source, count=1))
    value["sources"] = sources
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def verify_sitemap(root: Path, base: str, port: int) -> int:
    sitemap = root / "sitemap.xml"
    if sitemap.is_file():
        if sitemap.stat().st_size > MAX_FILE:
            raise ValueError("Sitemap exceeds size bound")
        expected_locations = sitemap_locations(sitemap.read_bytes())
        status, actual, _ = fetch(port, base + "/sitemap.xml", MAX_FILE)
        if status != 200 or sitemap_locations(actual) != expected_locations:
            raise ValueError("Sitemap locations differ")
        return len(expected_locations)
    return 0


def verify_font_notices(files: dict[str, Path]) -> None:
    # Agency's pinned font pack requires the reviewed publisher notices.
    if any(route.startswith("/assets/css/webfonts/fa-") for route in files):
        for route, digest in {
            "/licenses/font-awesome.txt": "e779748dfe75e84f974df3c7bc07f842011a100159158b0f1f49b2f2a5a515cb",
            "/licenses/font-awesome-ofl-1.1.txt": "270bed5ba74ad44015fbe4e6fa63078de2d3d01e4d33e686ac49983d059e2aae",
        }.items():
            if (
                route not in files
                or hashlib.sha256(files[route].read_bytes()).hexdigest() != digest
            ):
                raise ValueError(f"Missing or altered reviewed font notice: {route}")


def verify_agency_jquery(files: dict[str, Path]) -> None:
    """Require the exact reviewed Agency jQuery asset and its license."""
    if "/assets/js/agency.min.js" not in files:
        return
    for route, digest in {
        "/assets/js/jquery.min.js": "fc9a93dd241f6b045cbff0481cf4e1901becd0e12fb45166a8f17f95823f0b1a",
        "/licenses/jquery.txt": "d4db9ebe6f29f5168eac45ad713f055623ac5d0dcd5ba92da23d650ae012020d",
    }.items():
        if (
            route not in files
            or hashlib.sha256(files[route].read_bytes()).hexdigest() != digest
        ):
            raise ValueError(f"Missing or altered reviewed jQuery asset: {route}")


def verify(root: Path, base: str, port: int) -> dict[str, object]:
    if base and not re.fullmatch(r"/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", base):
        raise ValueError("Invalid project base")
    if not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    files = inventory(root)
    verify_font_notices(files)
    verify_agency_jquery(files)
    checked = []
    normalized = []
    for route, file in files.items():
        expected = file.read_bytes()
        source_map = route.endswith(".css.map")
        status, actual, content_type = fetch(
            port, base + route, MAX_FILE if source_map else len(expected)
        )
        if status != 200:
            raise ValueError(f"Preview mismatch: {base + route}")
        if actual != expected:
            if not source_map or normalize_source_map(actual) != normalize_source_map(
                expected
            ):
                raise ValueError(f"Preview mismatch: {base + route}")
            normalized.append(base + route)
            continue
        if route.endswith("/") and not content_type.startswith("text/html"):
            raise ValueError("Incorrect HTML media type")
        checked.append(
            {
                "route": base + route,
                "bytes": len(expected),
                "sha256": hashlib.sha256(expected).hexdigest(),
            }
        )
    sitemap_count = verify_sitemap(root, base, port)
    blocked = [
        "/_config.yml",
        "/Gemfile",
        "/Gemfile.lock",
        "/compose.yml",
        "/docker/Dockerfile",
        "/scripts/preview_site.rb",
        "/.git/config",
    ]
    if base:
        blocked += ["/", "/assets/css/agency.css"]
    for route in blocked:
        target = (
            route if base and route in {"/", "/assets/css/agency.css"} else base + route
        )
        status, _, _ = fetch(port, target, 0)
        if status not in {403, 404}:
            raise ValueError(f"Unexpected source access: {target} ({status})")
    return {
        "base": base,
        "matched": checked,
        "normalized_source_maps": normalized,
        "blocked": len(blocked),
        "sitemap_locations": sitemap_count,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("base")
    parser.add_argument("port", type=int)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    result = verify(args.site, args.base, args.port)
    with args.evidence.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print("Preview acceptance passed; evidence saved.")


if __name__ == "__main__":
    main()
