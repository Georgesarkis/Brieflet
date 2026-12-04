"""Git submodules: their code is part of the repo (a team's core lib often lives in one)."""
import subprocess

from brieflet.infrastructure.git_snapshot import GitSnapshot


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
                    "-c", "protocol.file.allow=always", *args], check=True, capture_output=True)


def make_repo(path, files):
    path.mkdir(parents=True)
    for rel, txt in files.items():
        f = path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(txt)
    git(path, "init", "-q")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "init")
    return path


def test_checked_out_submodule_is_read(tmp_path):
    core = make_repo(tmp_path / "core-src", {"Core.Api/Core.Api.csproj": "<Project></Project>",
                                              "Core.Api/Hub.cs": "class Hub {}"})
    app = make_repo(tmp_path / "app", {"App/App.csproj": "<Project></Project>"})
    git(app, "submodule", "add", "-q", str(core), "core")
    git(app, "commit", "-qm", "add core")
    (core / "Core.Api" / "Later.cs").write_text("class Later {}")      # a newer core commit the app doesn't pin
    git(core, "add", "-A")
    git(core, "commit", "-qm", "later")
    s = GitSnapshot(app)
    assert "core/Core.Api/Hub.cs" in s.files and "App/App.csproj" in s.files
    assert "core/Core.Api/Later.cs" not in s.files                     # read at the commit the parent pins
    assert s.read("core/Core.Api/Hub.cs") == "class Hub {}" and s.has_dir("core/Core.Api")
    assert s.commit_that_added("core/Core.Api/Hub.cs").split()[2] == "init"
    assert not s.notes


def test_missing_submodule_is_a_note(tmp_path, capsys):
    core = make_repo(tmp_path / "core-src", {"lib/package.json": '{"name": "lib"}'})
    app = make_repo(tmp_path / "app", {"web/package.json": '{"name": "web"}'})
    git(app, "submodule", "add", "-q", str(core), "core")
    git(app, "commit", "-qm", "add core")
    subprocess.run(["git", "clone", "-q", str(app), str(tmp_path / "fresh")], check=True)   # no --recurse-submodules
    s = GitSnapshot(tmp_path / "fresh")
    assert not any(f.startswith("core/") for f in s.files)
    assert s.notes and "submodule core not checked out" in s.notes[0]
    from brieflet.__main__ import main
    assert main(["init", str(tmp_path / "fresh"), "--plan"]) == 0
    assert "submodule core not checked out" in capsys.readouterr().out


def test_no_decision_records_no_dead_links():
    from brieflet.application.generate_brief import Brief
    from brieflet.application.model_answers import ContextDraft
    from brieflet.domain.components import ComponentGraph
    from brieflet.presentation.brief_presenter import present
    brief = Brief(ComponentGraph(None), {}, ContextDraft("x"), [], [], True, True, [])
    files = present(brief, footer=False)
    assert "DECISIONS.md" not in files
    assert not any("DECISIONS.md" in txt for txt in files.values())
