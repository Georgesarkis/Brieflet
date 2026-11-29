"""`brieflet` command: installed entry point exists and the repo defaults to the current folder."""
import tomllib
from pathlib import Path

from brieflet.presentation.cli import main

from .test_engine import repo

ROOT = Path(__file__).resolve().parents[1]


def test_console_script_points_at_cli():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert meta["project"]["scripts"]["brieflet"] == "brieflet.presentation.cli:main"


def test_repo_defaults_to_current_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(repo(tmp_path))
    assert main(["init", "--plan"]) == 0
    assert "components" in capsys.readouterr().out


def test_dockerfile_runs_init_in_mounted_repo():
    d = (ROOT / "Dockerfile").read_text()
    assert 'ENTRYPOINT ["brieflet"]' in d and "WORKDIR /repo" in d and "safe.directory" in d


def test_site_has_seo_basics():
    html = (ROOT / "site" / "index.html").read_text()
    for needle in ('<link rel="canonical"', 'name="description"', 'property="og:image"', '"@type": "FAQPage"', "<h1"):
        assert needle in html, needle
    assert html.count("<h1") == 1
    assert (ROOT / "site" / "sitemap.xml").exists() and (ROOT / "site" / "og.png").exists()
