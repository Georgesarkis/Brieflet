"""PR bot (`brieflet pr`): commits only Brieflet's files into the branch, once, then stops (loop guard). Offline."""
import json
import subprocess

from brieflet.application.pr_docs import MARKER, UpdatePrDocs
from brieflet.bootstrap import pr_docs
from brieflet.infrastructure.git_worktree import BOT_NAME
from brieflet.infrastructure.llm.backends import register
from brieflet.presentation.cli import main

from .test_engine import FakeLLM, repo


def git(r, *args):
    return subprocess.run(["git", "-C", str(r), *args], capture_output=True, text=True, check=True).stdout


class FakeTree:
    def __init__(self, subject="feat: x", dirty=None):
        self.subject, self.dirty, self.commits, self.pushed = subject, dirty, [], []

    def head_subject(self):
        return self.subject

    def changed(self, paths):
        return [p for p in paths if self.dirty is None or p in self.dirty]

    def commit(self, paths, message):
        self.commits.append((paths, message))
        return "abc123"

    def push(self, branch):
        self.pushed.append(branch)


def test_commits_and_pushes_written_files():
    tree = FakeTree()
    r = UpdatePrDocs(tree, lambda: ["AI_CONTEXT.md", "LEARNED.md"]).run("feature")
    assert r.status == "committed" and r.sha == "abc123"
    assert tree.commits == [(["AI_CONTEXT.md", "LEARNED.md"], f"docs: update AI context {MARKER}")]
    assert tree.pushed == ["feature"]


def test_skips_own_commit_without_calling_the_model():
    called = []
    r = UpdatePrDocs(FakeTree(subject=f"docs: update AI context {MARKER}"), lambda: called.append(1) or []).run("b")
    assert r.status == "skipped" and not called


def test_nothing_changed_no_commit():
    tree = FakeTree(dirty=[])
    assert UpdatePrDocs(tree, lambda: ["AI_CONTEXT.md"]).run("b").status == "unchanged"
    assert tree.commits == [] and tree.pushed == []


def test_real_git_commits_only_brieflet_files(tmp_path):
    r = repo(tmp_path)
    (r / "scratch.txt").write_text("not ours")                   # a stray file must stay out of the commit
    job_files = ["AI_CONTEXT.md", "docs/architecture/components.md"]

    def write():
        for f in job_files:
            (r / f).parent.mkdir(parents=True, exist_ok=True)
            (r / f).write_text("x")
        return job_files

    res = pr_docs(r, write).run()
    assert res.status == "committed" and res.files == sorted(job_files)
    assert git(r, "log", "-1", "--format=%an %s").strip() == f"{BOT_NAME} docs: update AI context {MARKER}"
    assert sorted(git(r, "show", "--name-only", "--format=", "HEAD").split()) == sorted(job_files)
    assert "scratch.txt" in git(r, "status", "--porcelain")
    assert pr_docs(r, write).run().status == "skipped"            # next run: last commit is ours


def test_cli_pr_end_to_end(tmp_path, capsys):
    class Fake:
        paid, default_models, prices = False, {"small": "s", "write": "w"}, {}

        def complete(self, model, system, prompt, max_out):
            d, _ = FakeLLM().ask_json("x", system, prompt, max_out)
            return json.dumps(d), 1, 1

    register("fake-pr", Fake)
    r = repo(tmp_path)
    git(r, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "feat: change basket")
    assert main(["pr", str(r), "--llm", "fake-pr"]) == 0
    out = capsys.readouterr().out
    assert '"status": "committed"' in out
    files = git(r, "show", "--name-only", "--format=", "HEAD").split()
    assert "AI_CONTEXT.md" in files and "docs/architecture/components.md" in files
    assert main(["pr", str(r), "--llm", "fake-pr"]) == 0
    assert '"status": "skipped"' in capsys.readouterr().out


def test_push_to_pr_branch(tmp_path):
    r = repo(tmp_path)
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    git(r, "remote", "add", "origin", str(bare))

    def write():
        (r / "AI_CONTEXT.md").write_text("x")
        return ["AI_CONTEXT.md"]

    res = pr_docs(r, write).run("feature/basket")
    assert res.status == "committed"
    assert git(bare, "log", "-1", "--format=%s", "feature/basket").strip().endswith(MARKER)
