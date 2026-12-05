"""Offline tests for dashboard helpers: Markdown → HTML and finding neighbour bench configs."""
import yaml

from bench.infrastructure.config_loader import load, sibling_configs
from bench.presentation.dashboard.markdown_html import md


def test_markdown_blocks():
    out = md("# Title\n- a `x`\n- **b**\n\n|h|\n|-|\n|c|\n```mermaid\nA-->B\n```\n```\n<x>\n```\n<!-- hidden -->\ntext [l](u)")
    assert out.splitlines() == [
        "<h3>Title</h3>",
        "<ul><li>a <code>x</code></li><li><strong>b</strong></li></ul>",
        '<div class="tw"><table><thead><tr><th>h</th></tr></thead><tbody><tr><td>c</td></tr></tbody></table></div>',
        '<pre class="mermaid">A--&gt;B</pre>',
        "<pre><code>&lt;x&gt;</code></pre>",
        '<p>text <span class="lnk">l</span></p>',
    ]


def test_sibling_configs_share_the_results_root(tmp_path):
    (tmp_path / "q.yaml").write_text(yaml.safe_dump({"questions": []}))
    for name in ("a", "b", "c"):
        cfg = {"results": str(tmp_path / "res" / name), "models": [],
               "repos": {"r": {"path": str(tmp_path), "questions": "q.yaml"}}, "arms": {"none": {}}}
        (tmp_path / f"{name}.yaml").write_text(yaml.safe_dump(cfg))
    (tmp_path / "broken.yaml").write_text("repos: [\n")
    (tmp_path / "other.yaml").write_text(yaml.safe_dump({"not": "a bench config"}))
    for name in ("a", "b"):                                    # c has no runs yet → left out
        (tmp_path / "res" / name).mkdir(parents=True)
        (tmp_path / "res" / name / "runs.jsonl").write_text("")
    me = load(tmp_path / "a.yaml")
    found = sibling_configs(me, (tmp_path / "a.yaml").resolve())
    assert [c.results_dir.name for c in found] == ["a", "b"] and found[0] is me
