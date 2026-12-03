# test_bake_project.py for github-docs-cookiecutter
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

"""Integration tests for real Cookiecutter-generated Jekyll projects."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from pytest_cookies.plugin import Cookies, Result

JUST_THE_DOCS = "just-the-docs/just-the-docs@v0.12.0"
JUST_THE_DOCS_LEGACY = "just-the-docs/just-the-docs@v0.11.0"
JUST_THE_DOCS_ALIAS = "pmarsceill/just-the-docs"
READ_THE_DOCS = "carlosperate/jekyll-theme-rtd"
MINIMAL_MISTAKES = "mmistakes/minimal-mistakes"
AGENCY = "raviriley/agency-jekyll-theme"

SUPPORTED_THEMES = (
    (JUST_THE_DOCS, "documentation", JUST_THE_DOCS, "default"),
    (JUST_THE_DOCS_ALIAS, "documentation", JUST_THE_DOCS, "default"),
    (JUST_THE_DOCS_LEGACY, "documentation", JUST_THE_DOCS_LEGACY, "default"),
    (READ_THE_DOCS, "documentation", f"{READ_THE_DOCS}@v1.4.0", "default"),
    (MINIMAL_MISTAKES, "blog", f"{MINIMAL_MISTAKES}@4.28.1", "home"),
    (
        AGENCY,
        "company",
        f"{AGENCY}@d477a171ec9633c980c8ef9098eeac39b60ceba3",
        "home",
    ),
)

UNSUPPORTED_THEMES = (
    "alshedivat/al-folio",
    "poole/lanyon",
    "zerostaticthemes/jekyll-serif-theme",
    "CloudCannon/hydra-jekyll-template",
    "emilbaehr/automatic-app-landing-page",
    "LeNPaul/Millennial",
)

SITE_TYPE_CASES = (
    ("documentation", JUST_THE_DOCS, "_manual/introduction/index.md"),
    ("company", MINIMAL_MISTAKES, "about.md"),
    ("blog", MINIMAL_MISTAKES, "categories.md"),
    ("portfolio", MINIMAL_MISTAKES, "_projects/featured-project.md"),
    ("landing_page", MINIMAL_MISTAKES, "features.md"),
)

MINIMAL_MISTAKES_NAVIGATION_CASES = (
    ("documentation", "/manual/introduction/getting-started"),
    ("company", "/services/"),
    ("blog", "/categories/"),
    ("portfolio", "/projects/featured/"),
    ("landing_page", "/features/"),
)


@pytest.fixture(autouse=True)
def _cookiecutter_ci(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run only deterministic generation steps in Cookiecutter hooks.

    CI mode still exercises Nutri-Matic's suffix renamer and this template's
    site finalization, while skipping unrelated project-seeding commands.
    """
    monkeypatch.setenv("CI", "1")


def _bake(cookies: Cookies, **extra_context: object) -> Path:
    """Bake a project and return its generated path.

    Args:
        cookies: pytest-cookies fixture.
        **extra_context: Cookiecutter context overrides.

    Returns:
        Path to the successfully generated project.
    """
    result = cookies.bake(extra_context=extra_context or None)
    assert result.exit_code == 0, result.exception
    assert result.exception is None
    project_path = result.project_path
    assert isinstance(project_path, Path)
    return project_path


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML mapping and assert that it is nonempty."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _load_front_matter(path: Path) -> dict[str, Any]:
    """Load and validate a Markdown file's leading YAML front matter."""
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines and lines[0] == "---", f"front matter must start {path}"
    try:
        closing_index = lines.index("---", 1)
    except ValueError as error:  # pragma: no cover - assertion message path
        raise AssertionError(f"front matter is not closed in {path}") from error
    data = yaml.safe_load("\n".join(lines[1:closing_index]))
    assert isinstance(data, dict)
    assert isinstance(data.get("title"), str)
    assert isinstance(data.get("layout"), str)
    return data


def _assert_no_jinja_suffixes(project_path: Path) -> None:
    """Assert Nutri-Matic finalized every generated Jinja filename."""
    remaining = [path for path in project_path.rglob("*") if path.name.endswith(".j2")]
    assert remaining == []


def test_bake_with_defaults(cookies: Cookies) -> None:
    """Ensure the default documentation project is fully finalized."""
    project_path = _bake(cookies)

    assert (project_path / "Makefile").is_file()
    assert (project_path / "Gemfile").is_file()
    assert (project_path / "_config.yml").is_file()
    assert (project_path / "_manual").is_dir()
    assert not (project_path / ".cookiecutter-site.json").exists()
    config = _load_yaml(project_path / "_config.yml")
    assert {"Makefile", "README.md", "docs"}.issubset(config["exclude"])
    _assert_no_jinja_suffixes(project_path)


def test_quality_tooling_not_generated_by_default(cookies: Cookies) -> None:
    """Existing generated workflows and dependencies are unchanged by default."""
    project = _bake(cookies)
    assert not (project / "package.json").exists()
    assert not (project / ".github/site-quality-routes.json").exists()
    assert not (project / ".github/workflows/site-quality.yml").exists()
    assert not (project / "scripts/pages-release").exists()
    assert (project / ".github/workflows/pages.yml").is_file()


@pytest.mark.parametrize(
    "theme,site_type,expected_paths",
    (
        (JUST_THE_DOCS, "documentation", ["/"]),
        (AGENCY, "company", ["/", "/services/", "/portfolio/featured-project/"]),
    ),
)
def test_quality_tooling_is_optional_and_read_only(
    cookies: Cookies, theme: str, site_type: str, expected_paths: list[str]
) -> None:
    """Copy the locked read-only resource pack without rendering its code."""
    project = _bake(
        cookies,
        theme=theme,
        site_type=site_type,
        website_quality_checks="enabled",
    )
    assert (project / ".github/workflows/pages.yml").is_file()
    workflow_path = project / ".github/workflows/site-quality.yml"
    workflow = _load_yaml(workflow_path)
    assert workflow["on"] == {
        "workflow_dispatch": {
            "inputs": {
                "capture_screenshots": {
                    "description": "Retain private local-preview screenshots for one day",
                    "type": "boolean",
                    "default": False,
                }
            }
        }
    }
    assert workflow["jobs"]["verify"]["runs-on"] == "ubuntu-22.04"
    assert (project / "scripts/pages-release/private-capture.mjs").is_file()
    assert (project / "scripts/pages-release/capture-image.mjs").is_file()
    assert (project / "scripts/pages-release/capture-image.test.mjs").is_file()
    assert "retention-days: 1" in workflow_path.read_text()
    assert workflow["permissions"] == {"contents": "read"}
    text = workflow_path.read_text()
    assert "secrets." not in text
    assert "deploy-pages" not in text
    assert "wrangler" not in text
    assert "persist-credentials: false" in text
    config = _load_yaml(project / "_config.yml")
    assert {"scripts", "package.json", "package-lock.json", "node_modules"}.issubset(
        config["exclude"]
    )
    routes = json.loads((project / ".github/site-quality-routes.json").read_text())
    assert [route["path"] for route in routes["routes"]] == expected_paths
    package = json.loads((project / "package.json").read_text())
    lock = json.loads((project / "package-lock.json").read_text())
    assert package["devDependencies"] == lock["packages"][""]["devDependencies"]
    assert "wrangler" not in package["devDependencies"]
    assert "node_modules/wrangler" not in lock["packages"]
    assert (project / "scripts/pages-release/verify-local-site.mjs").is_file()
    assert not (project / "node_modules").exists()
    assert "node_modules/" in (project / ".gitignore").read_text()
    assert "node_modules" in (project / ".dockerignore").read_text()
    for name in ("GPL-3.0.txt", "AGPL-3.0.md"):
        assert (project / "scripts/pages-release/licenses" / name).is_file()
    _assert_no_jinja_suffixes(project)


@pytest.mark.parametrize(
    "theme", (JUST_THE_DOCS, JUST_THE_DOCS_LEGACY, JUST_THE_DOCS_ALIAS)
)
def test_documentation_browser_dependencies_are_opt_in(
    cookies: Cookies, theme: str
) -> None:
    """Do not load a shared tracking property or a Mermaid CDN by default."""
    project_path = _bake(cookies, theme=theme)
    config = _load_yaml(project_path / "_config.yml")
    assert "ga_tracking" not in config
    assert "mermaid" not in config
    readme = (project_path / "README.md").read_text()
    assert "Mermaid is disabled by default" in readme
    assert "mermaid.path" in readme


def test_explicit_site_analytics_is_preserved(cookies: Cookies) -> None:
    """An explicit site-specific analytics choice is not silently discarded."""
    project_path = _bake(cookies, ga_tracking="G-EXAMPLE123")
    config = _load_yaml(project_path / "_config.yml")
    assert config["ga_tracking"] == "G-EXAMPLE123"
    assert "mermaid" not in config


@pytest.mark.parametrize("pages_site_type", ("project", "user_or_organization"))
def test_generated_container_preview(cookies: Cookies, pages_site_type: str) -> None:
    """Generate a local preview without changing native deployment targets."""
    project_path = _bake(cookies, pages_site_type=pages_site_type)
    config = _load_yaml(project_path / "_config.yml")
    compose = _load_yaml(project_path / "compose.yml")
    service = compose["services"]["website"]
    dockerfile = (project_path / "docker/Dockerfile").read_text()
    readme = (project_path / "README.md").read_text()
    assert compose["name"] == "jekyll-github-docs-cookiecutter"
    assert service["ports"] == ["127.0.0.1:4000:4000"]
    assert service["user"] == "${LOCAL_UID:-1000}:${LOCAL_GID:-1000}"
    assert service["read_only"] and service["volumes"][0]["read_only"]
    assert service["environment"]["JEKYLL_ENV"] == "production"
    assert "--livereload" not in service["command"]
    assert service["command"][-5:] == [
        "ruby",
        "scripts/preview_site.rb",
        "_config.yml",
        "0.0.0.0",
        "4000",
    ]
    preview = (project_path / "scripts/preview_site.rb").read_text()
    assert 'ENV["JEKYLL_ENV"] = "production"' in preview
    assert "Dir.mktmpdir" in preview
    assert "site.process" in preview
    assert "FancyIndexing: false" in preview
    assert "scripts" in config["exclude"]
    assert "Restart the preview" in readme
    assert "BUNDLE_GEMFILE=/opt/jekyll/Gemfile" in dockerfile
    assert "COPY --chmod=0644 Gemfile* ./" in dockerfile
    assert "chmod 0755 /opt/jekyll" in dockerfile
    assert "chmod 0644 Gemfile Gemfile.lock" in dockerfile
    assert "USER 65534:65534" in dockerfile
    assert "exec jekyll --version" in dockerfile
    assert "if [ -f Gemfile.lock ]" in dockerfile
    assert "BUNDLE_FROZEN=true" in dockerfile
    assert (project_path / ".dockerignore").is_file()
    assert {"compose.yml", "docker"}.issubset(config["exclude"])
    assert f"http://localhost:4000{config['baseurl']}/" in readme
    assert not (project_path / "Gemfile.lock").exists()
    run = subprocess.run(
        ["make", "-n", "run", "stop"],
        cwd=project_path,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "docker compose up --build --exit-code-from website" in run.stdout
    assert "LOCAL_UID=" in run.stdout
    assert "LOCAL_GID=" in run.stdout
    assert "docker compose down" in run.stdout
    native = subprocess.run(
        ["make", "-n", "jekyll-serve"],
        cwd=project_path,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "JEKYLL_ENV=production" in native.stdout
    assert "scripts/preview_site.rb" in native.stdout
    _assert_no_jinja_suffixes(project_path)


def test_bake_with_custom_name(cookies: Cookies) -> None:
    """Ensure a custom project name controls the output directory."""
    project_path = _bake(cookies, project_name="Test Project")
    assert project_path.name == "test-project"


@pytest.mark.parametrize(
    ("theme", "site_type", "remote_theme", "home_layout"),
    SUPPORTED_THEMES,
)
def test_supported_theme_outputs(
    cookies: Cookies,
    theme: str,
    site_type: str,
    remote_theme: str,
    home_layout: str,
) -> None:
    """Bake every functional remote theme selection with pinned metadata."""
    project_path = _bake(cookies, theme=theme, site_type=site_type)
    config = _load_yaml(project_path / "_config.yml")
    index = _load_front_matter(project_path / "index.md")
    gemfile = (project_path / "Gemfile").read_text(encoding="utf-8")

    assert config["remote_theme"] == remote_theme
    assert index["layout"] == home_layout
    assert "jekyll-remote-theme" in config["plugins"]
    assert 'gem "jekyll-remote-theme"' in gemfile
    for plugin in config["plugins"]:
        assert f'gem "{plugin}"' in gemfile
    _assert_no_jinja_suffixes(project_path)


@pytest.mark.parametrize("theme", UNSUPPORTED_THEMES)
def test_full_site_starters_fail_explicitly(cookies: Cookies, theme: str) -> None:
    """Do not emit sites for starters whose required resources are not vendored."""
    result: Result = cookies.bake(extra_context={"theme": theme})
    assert result.exit_code != 0
    assert result.exception is not None
    assert result.project_path is None


def test_theme_matrix_covers_every_configured_selection() -> None:
    """Keep the support contract in sync with configured theme choices."""
    covered = {theme for theme, *_rest in SUPPORTED_THEMES} | set(UNSUPPORTED_THEMES)
    config = json.loads(
        (Path(__file__).resolve().parents[1] / "cookiecutter.json").read_text()
    )
    assert covered == set(config["theme"])


@pytest.mark.parametrize(("site_type", "theme", "expected_path"), SITE_TYPE_CASES)
def test_site_type_content_selection(
    cookies: Cookies,
    site_type: str,
    theme: str,
    expected_path: str,
) -> None:
    """Generate useful content while excluding documentation from other sites."""
    project_path = _bake(cookies, site_type=site_type, theme=theme)

    assert (project_path / expected_path).is_file()
    _load_front_matter(project_path / "index.md")
    if site_type == "documentation":
        assert (project_path / "_manual").is_dir()
        assert (project_path / "_resources").is_dir()
    else:
        assert not (project_path / "_manual").exists()
        assert not (project_path / "_resources").exists()


@pytest.mark.parametrize(
    ("site_type", "expected_url"), MINIMAL_MISTAKES_NAVIGATION_CASES
)
def test_minimal_mistakes_navigation_matches_generated_content(
    cookies: Cookies, site_type: str, expected_url: str
) -> None:
    """Replace the remote theme's sample masthead links for every site type."""
    project_path = _bake(cookies, site_type=site_type, theme=MINIMAL_MISTAKES)
    navigation = _load_yaml(project_path / "_data/navigation.yml")
    entries = navigation["main"]

    assert isinstance(entries, list)
    assert expected_url in {entry["url"] for entry in entries}
    assert all(entry["title"] != "Quick-Start Guide" for entry in entries)


def test_company_values_yaml_and_repository_owner(cookies: Cookies) -> None:
    """Preserve apostrophes and distinguish repository ownership from socials."""
    project_path = _bake(
        cookies,
        project_name="Cooks Portal",
        company="Cook's Code, Inc.",
        description="Cook's products & services: reliable, fast, and friendly.",
        github_org="cooks-code",
        github_username="cook-personal",
        site_type="company",
        theme=MINIMAL_MISTAKES,
    )
    config = _load_yaml(project_path / "_config.yml")
    readme = (project_path / "README.md").read_text(encoding="utf-8")

    assert config["title"] == "Cook's Code, Inc."
    assert (
        config["description"]
        == "Cook's products & services: reliable, fast, and friendly."
    )
    assert config["repository"] == "cooks-code/cooks-portal"
    assert config["repo_url"] == "https://github.com/cooks-code/cooks-portal"
    assert config["url"] == "https://cooks-code.github.io"
    assert config["baseurl"] == "/cooks-portal"
    assert "jekyll-paginate" not in config["plugins"]
    assert config["atom_feed"]["hide"] is True
    assert "Cook's Code, Inc." in readme
    assert "{{" not in readme


def test_pages_routing_and_custom_domain(cookies: Cookies) -> None:
    """Generate correct custom-domain routing and a normalized CNAME."""
    project_path = _bake(
        cookies,
        site_type="company",
        theme=MINIMAL_MISTAKES,
        custom_domain="https://Docs.Example.com:8443/subpath?preview=1",
    )
    config = _load_yaml(project_path / "_config.yml")

    assert config["url"] == "https://docs.example.com"
    assert config["baseurl"] == ""
    assert (project_path / "CNAME").read_text(encoding="utf-8") == "docs.example.com\n"


def test_user_or_organization_pages_have_no_baseurl(cookies: Cookies) -> None:
    """Do not add a repository path to user or organization Pages sites."""
    project_path = _bake(
        cookies,
        pages_site_type="user_or_organization",
    )
    config = _load_yaml(project_path / "_config.yml")
    assert config["url"] == "https://jcook3701.github.io"
    assert config["baseurl"] == ""
    assert config["github_io_url"] == "https://jcook3701.github.io"
    assert not (project_path / "CNAME").exists()


def test_front_matter_is_valid_and_theme_aware(cookies: Cookies) -> None:
    """Validate all documentation front matter and Just-the-Docs navigation."""
    project_path = _bake(cookies)
    pages = [project_path / "index.md"]
    pages.extend(sorted((project_path / "_manual").rglob("*.md")))
    pages.extend(sorted((project_path / "_resources").rglob("*.md")))

    for page in pages:
        metadata = _load_front_matter(page)
        assert metadata["layout"] == "default"

    style_guide = _load_front_matter(
        project_path / "_manual/contribute/style-guides/python.md"
    )
    assert style_guide["parent"] == "Style Guide"
    assert style_guide["grand_parent"] == "Contribute"


def test_liquid_and_deployment_workflow_are_preserved(cookies: Cookies) -> None:
    """Keep Liquid expressions intact and emit a current Pages workflow."""
    project_path = _bake(cookies)
    carousel = (project_path / "_includes/image-carousel.html").read_text(
        encoding="utf-8"
    )
    workflow = (project_path / ".github/workflows/pages.yml").read_text(
        encoding="utf-8"
    )
    makefile = (project_path / "Makefile").read_text(encoding="utf-8")

    assert "{% assign slides = site.carousel_images %}" in carousel
    assert "{{ image.src | relative_url }}" in carousel
    assert "${{ steps.pages.outputs.base_path }}" in workflow
    assert "run: make build" in workflow
    assert "JEKYLL_BUILD_ARGS" in workflow
    assert "actions/configure-pages@v6" in workflow
    assert "actions/upload-pages-artifact@v5" in workflow
    assert "actions/deploy-pages@v5" in workflow
    assert "$(JEKYLL_BUILD_ARGS)" in makefile
    dry_run = subprocess.run(
        ["make", "-n", "build", "JEKYLL_BUILD_ARGS=--baseurl /preview"],
        cwd=project_path,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "--baseurl /preview" in dry_run.stdout


def test_generated_makefile_preserves_special_character_metadata(
    cookies: Cookies,
) -> None:
    """Keep Make and the shell from reinterpreting generated help metadata."""
    project_path = _bake(
        cookies,
        project_name="Cash #1 $HOME Site",
        author="D'Angelo #1 $USER",
        version="1.0 # beta $VERSION",
    )
    help_result = subprocess.run(
        ["make", "-s", "help"],
        cwd=project_path,
        check=True,
        capture_output=True,
        text=True,
    )

    assert "Cash #1 $HOME Site" in help_result.stdout
    assert "D'Angelo #1 $USER" in help_result.stdout
    assert "1.0 # beta $VERSION" in help_result.stdout


def test_agency_theme_materializes_required_data(cookies: Cookies) -> None:
    """Supply the data and portfolio content required by Agency's home layout."""
    project_path = _bake(cookies, site_type="company", theme=AGENCY)

    assert (project_path / "_data/navigation.yml").is_file()
    assert (project_path / "_data/sitetext.yml").is_file()
    assert (project_path / "_data/style.yml").is_file()
    assert (project_path / "THIRD_PARTY_NOTICES.md").is_file()
    for filename in ("font-awesome.txt", "font-awesome-ofl-1.1.txt"):
        resource = (
            Path(__file__).resolve().parents[1]
            / "{{ cookiecutter.project_slug }}/_theme_resources/agency/licenses"
            / filename
        )
        assert (
            project_path / "licenses" / filename
        ).read_bytes() == resource.read_bytes()
        assert f"/licenses/{filename}" in (project_path / "legal.md").read_text()
    assert (
        hashlib.sha256(
            (project_path / "assets/js/jquery.min.js").read_bytes()
        ).hexdigest()
        == "fc9a93dd241f6b045cbff0481cf4e1901becd0e12fb45166a8f17f95823f0b1a"
    )
    assert (
        hashlib.sha256((project_path / "licenses/jquery.txt").read_bytes()).hexdigest()
        == "d4db9ebe6f29f5168eac45ad713f055623ac5d0dcd5ba92da23d650ae012020d"
    )
    assert "/licenses/jquery.txt" in (project_path / "legal.md").read_text()
    assert (project_path / "legal.md").is_file()
    contact = (project_path / "_includes/contact.html").read_text(encoding="utf-8")
    footer = (project_path / "_includes/footer.html").read_text(encoding="utf-8")
    head = (project_path / "_includes/head.html").read_text(encoding="utf-8")
    layout = (project_path / "_layouts/default.html").read_text(encoding="utf-8")
    assert "mailto:{{ site.email | escape }}" in contact
    assert "{{ '/legal/' | relative_url }}" in footer
    assert "{{ '/assets/css/agency.css' | relative_url }}" in head
    assert "{{ '/assets/js/agency.min.js' | relative_url }}" in layout
    nav = (project_path / "_includes/nav.html").read_text(encoding="utf-8")
    portfolio = (project_path / "_includes/portfolio_grid.html").read_text(
        encoding="utf-8"
    )
    team = (project_path / "_includes/team.html").read_text(encoding="utf-8")
    assert 'aria-label="Primary navigation"' in nav
    assert "Toggle navigation" not in nav
    assert "Menu" in nav
    assert "{{ project.url | relative_url }}" in portfolio
    assert 'data-toggle="modal"' not in portfolio
    assert "{{ project.title | escape }}" in portfolio
    assert "{{ network.label | escape }}" in team
    assert "{{ link.label | escape }}" in footer
    assert (project_path / "assets/css/accessibility.css").is_file()
    assert "{{ '/assets/css/accessibility.css' | relative_url }}" in head
    portfolio_items = list((project_path / "_portfolio").glob("*.md"))
    assert portfolio_items
    _load_front_matter(portfolio_items[0])


def test_agency_formspree_path_uses_supported_theme_setting(cookies: Cookies) -> None:
    """Configure Agency's current Formspree endpoint instead of email fallback."""
    project_path = _bake(
        cookies,
        site_type="company",
        theme=AGENCY,
        formspree_form_path="f/example-form-id",
    )
    config = _load_yaml(project_path / "_config.yml")

    assert config["formspree_form_path"] == "f/example-form-id"


def test_rtd_theme_materializes_collection_navigation(cookies: Cookies) -> None:
    """Make generated documentation collections visible in RTD's sidebar."""
    project_path = _bake(cookies, theme=READ_THE_DOCS)
    navigation = (project_path / "_includes/nav.html").read_text(encoding="utf-8")
    page = _load_front_matter(project_path / "_manual/introduction/getting-started.md")

    assert "site.manual" in navigation
    assert "site.resources" in navigation
    assert page["nav_order"] == 1
    assert (project_path / "THIRD_PARTY_NOTICES.md").is_file()


@pytest.mark.parametrize(
    ("kind", "required", "excluded"),
    [
        ("ansible", {"ansible", "python", "containers"}, {"rust", "typescript"}),
        ("python", {"python", "containers"}, {"ansible", "ruby"}),
        ("rust", {"rust", "containers"}, {"ansible", "typescript"}),
        ("typescript", {"typescript", "containers"}, {"rust", "ansible"}),
        ("c/c++", {"cpp", "containers"}, {"rust", "ansible"}),
        ("ruby", {"ruby", "containers"}, {"rust", "cpp"}),
        ("ros2", {"ros2", "cpp", "python"}, {"rust", "typescript"}),
        ("documentation", {"ruby"}, {"ansible", "cpp"}),
        (
            "cookiecutter",
            {
                "python",
                "typescript",
                "ansible",
                "cpp",
                "rust",
                "ruby",
                "ros2",
                "containers",
            },
            set(),
        ),
    ],
)
def test_style_guide_selection(
    cookies: Cookies, kind: str, required: set[str], excluded: set[str]
) -> None:
    """Guide pages and all three link lists use the same selected set."""
    root = _bake(cookies, template_type=kind)
    folder = root / "_manual/contribute/style-guides"
    names = {path.stem for path in folder.glob("*.md")} - {"index"}
    assert required | {"yaml", "jinja2", "makefile", "markdown", "git"} <= names
    assert names.isdisjoint(excluded)
    for rel in (
        "_manual/contribute/style-guides/index.md",
        "_manual/contribute/index.md",
        "_manual/developer-resources/contribute.md",
    ):
        content = (root / rel).read_text()
        for name in names:
            assert f"style-guides/{name}.md" in content
        for name in excluded:
            assert f"style-guides/{name}.md" not in content
    if kind == "cookiecutter":
        assert len(names) == 13
        assert "{{ role_directory }}" in (folder / "ansible.md").read_text()
        assert "{% raw %}" in (folder / "jinja2.md").read_text()


def test_standalone_and_embedded_cla(cookies: Cookies) -> None:
    """Standalone sites own their CLA; embedded sites link to their host."""

    standalone = _bake(cookies, _is_sub_template=False, _default_branch="main")
    agreement = (standalone / "cla/v2/agreement.md").read_bytes()
    digest = hashlib.sha1(
        f"blob {len(agreement)}\0".encode() + agreement, usedforsecurity=False
    ).hexdigest()
    workflow = _load_yaml(standalone / ".github/workflows/cla.yml")
    job = workflow["jobs"]["CLAAssistant"]
    assert job["timeout-minutes"] == 5
    steps = job["steps"]
    assert (
        steps[0]["env"]["AGREEMENT_BRANCH"]
        == "${{ github.event.repository.default_branch }}"
    )
    assert steps[-1]["with"]["path-to-document"] == (
        "https://github.com/${{ github.repository }}/blob/"
        "${{ github.event.repository.default_branch }}/cla/v2/agreement.md"
    )
    assert digest in steps[0]["run"]
    assert steps[-1]["with"]["branch"] == "cla-signatures"
    assert steps[2]["env"]["SIGNATURE_BRANCH"] == "cla-signatures"
    assert (standalone / "cla/v2/privacy.md").is_file()
    assert not (standalone / "cla/v2/signatures.json").exists()
    embedded = _bake(cookies, _is_sub_template=True, _default_branch="master")
    assert not (embedded / "cla").exists()
    assert not (embedded / ".github/workflows/cla.yml").exists()
    page = (embedded / "_manual/developer-resources/cla.md").read_text()
    assert "/blob/master/cla/v2/agreement.md" in page


def test_non_ci_embedded_generation(
    cookies: Cookies, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Normal embedded generation must not recurse or initialize user config."""
    monkeypatch.delenv("CI", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    result = _bake(cookies, description='Example "quoted" description')
    assert (result / "_config.yml").exists()
    assert not (home / ".config/nutri-matic").exists()
    assert not (result / "docs/jekyll").exists()


def test_dco_standalone(cookies: Cookies) -> None:
    """A DCO site does not initialize a CLA signature workflow."""
    root = _bake(cookies, _is_sub_template=False, contribution_model="DCO")
    assert not (root / "cla").exists()
    assert not (root / ".github/workflows/cla.yml").exists()
    dco = yaml.safe_load((root / ".github/workflows/dco.yml").read_text())
    assert dco["permissions"] == {"pull-requests": "read", "contents": "read"}
    assert list(dco["jobs"]) == ["DCO"]
    assert "git commit -s" in (root / "_manual/developer-resources/cla.md").read_text()
    assert (
        "Developer Certificate of Origin (DCO)"
        in (root / "_manual/developer-resources/cla.md").read_text()
    )
    assert (
        "Contribution Privacy"
        in (root / "_manual/developer-resources/cla-privacy-policy.md").read_text()
    )
    embedded = _bake(cookies, contribution_model="DCO", _is_sub_template=True)
    assert not (embedded / ".github/workflows/dco.yml").exists()
    assert not (embedded / ".github/workflows/cla.yml").exists()
    assert (
        "Developer Certificate of Origin"
        in (root / "_manual/developer-resources/cla.md").read_text()
    )


def test_lint_targets_render_once(tmp_path: Path) -> None:
    """The aggregate lint invocation renders once for both configuration checks."""
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [
            "make",
            "-n",
            "lint-check",
            "jinja2-lint-check",
            "ACTIVATE=true",
            f"RENDERED_COOKIE_DIR={tmp_path / 'render'}",
        ],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.count("--no-input --output-dir") == 1
    for command in ("djlint", "ruff", "tomllint", "yamllint", "StrictEnvironment"):
        assert command in result.stdout
