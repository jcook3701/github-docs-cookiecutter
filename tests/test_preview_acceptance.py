# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Negative tests for the generated-site preview verifier."""

import json
from pathlib import Path

import pytest

from preview_acceptance import (
    inventory,
    normalize_source_map,
    sitemap_locations,
    verify,
    verify_agency_jquery,
)


def test_inventory_rejects_source_and_symlinks(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("fixture")
    assert set(inventory(tmp_path)) == {"/"}
    source = tmp_path / "Gemfile"
    source.write_text("private")
    with pytest.raises(ValueError, match="Source configuration"):
        inventory(tmp_path)
    source.unlink()
    (tmp_path / "linked").symlink_to(tmp_path / "index.html")
    with pytest.raises(ValueError, match="Unexpected site entry"):
        inventory(tmp_path)


def test_source_map_normalizes_only_theme_directory() -> None:
    def content(source: str, mappings: str = "AAAA") -> bytes:
        return json.dumps({"sources": [source], "mappings": mappings}).encode()

    first = "../../tmp/jekyll-remote-theme-20261202-1234-abc/_sass/a.scss"
    second = "../tmp/jekyll-remote-theme-20261202-5678-def/_sass/a.scss"
    assert normalize_source_map(content(first)) == normalize_source_map(content(second))
    assert normalize_source_map(content(first)) != normalize_source_map(
        content(second, "BBBB")
    )
    assert normalize_source_map(content(first)) != normalize_source_map(
        content(second.replace("a.scss", "b.scss"))
    )
    with pytest.raises(TypeError):
        normalize_source_map(b'{"sources":[null]}')


def test_sitemap_rejects_duplicate_locations_and_entities() -> None:
    prefix = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    location = "<url><loc>https://example.invalid/</loc></url>"
    assert sitemap_locations((prefix + location + "</urlset>").encode()) == [
        "https://example.invalid/"
    ]
    with pytest.raises(ValueError, match="duplicate"):
        sitemap_locations((prefix + location * 2 + "</urlset>").encode())
    with pytest.raises(ValueError, match="Unsupported"):
        sitemap_locations(b"<!DOCTYPE x><x/>")


def test_verifier_rejects_changed_bytes_and_source_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "index.html").write_bytes(b"fixture")

    def changed(port: int, route: str, max_bytes: int) -> tuple[int, bytes, str]:
        return 200, b"altered", "text/html"

    monkeypatch.setattr("preview_acceptance.fetch", changed)
    with pytest.raises(ValueError, match="Preview mismatch"):
        verify(tmp_path, "", 4000)

    def exposed(port: int, route: str, max_bytes: int) -> tuple[int, bytes, str]:
        return (
            (200, b"fixture", "text/html") if route == "/" else (200, b"", "text/plain")
        )

    monkeypatch.setattr("preview_acceptance.fetch", exposed)
    with pytest.raises(ValueError, match="Unexpected source access"):
        verify(tmp_path, "", 4000)


def test_agency_preview_requires_reviewed_font_notices(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("fixture")
    font = tmp_path / "assets/css/webfonts/fa-solid-900.woff2"
    font.parent.mkdir(parents=True)
    font.write_bytes(b"synthetic font marker")
    with pytest.raises(ValueError, match="Missing or altered reviewed font notice"):
        verify(tmp_path, "", 4000)


@pytest.mark.parametrize(
    "missing", ["asset", "license", "changed-asset", "changed-license"]
)
def test_agency_jquery_reviewed_inventory(tmp_path: Path, missing: str) -> None:
    pack = (
        Path(__file__).resolve().parents[1]
        / "{{ cookiecutter.project_slug }}/_theme_resources/agency"
    )
    asset = tmp_path / "jquery.min.js"
    license_file = tmp_path / "jquery.txt"
    asset.write_bytes((pack / "assets/js/jquery.min.js").read_bytes())
    license_file.write_bytes((pack / "licenses/jquery.txt").read_bytes())
    files = {
        "/assets/js/agency.min.js": tmp_path / "agency.min.js",
        "/assets/js/jquery.min.js": asset,
        "/licenses/jquery.txt": license_file,
    }
    verify_agency_jquery(files)
    if missing == "asset":
        del files["/assets/js/jquery.min.js"]
    elif missing == "license":
        del files["/licenses/jquery.txt"]
    elif missing == "changed-asset":
        asset.write_bytes(b"old or unreviewed JavaScript")
    else:
        license_file.write_bytes(b"unreviewed license")
    with pytest.raises(ValueError, match="Missing or altered reviewed jQuery asset"):
        verify_agency_jquery(files)
