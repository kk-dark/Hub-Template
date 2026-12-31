"""真实的临时 Git 仓库。仅替换 GitHub CLI 和 origin 的网络传输。"""

import io
import json
import os
import runpy
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "tools/sync_pr.py"
REPO = "team/downstream"
URL = f"https://github.com/{REPO}"
LOCK = ".hub-template.lock.json"
SETTINGS = """[github]
base_branch = "stable"
required_jobs = [{workflow="Project", job="test"}]
[stacks]
enabled = []
[release]
version_docs = false
"""
RUN = subprocess.run


def write(root, name, text):
    path = root / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def git(root, *args):
    return RUN(["git", *args], cwd=root, env=os.environ, check=True, capture_output=True, encoding="utf-8").stdout.strip()


class Fixture(unittest.TestCase):
    def setUp(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file",
                   GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.org",
                   GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.org")
        self.enterContext(patch.object(os, "environ", env))
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source, self.project, self.remote = root / "模板", root / "下游 project", root / "server"
        for path, url in [(self.source, "https://github.com/team/template.git"), (self.project, URL)]:
            git(root, "init", "-qb", "stable", str(path))
            git(path, "remote", "add", "origin", url)
            write(path, "AGENTS.md", "入口\n")
            write(path, "CONTRIBUTING.md", "约定\n")
            write(path, "docs/project/settings.toml", SETTINGS)
            write(path, "README.md", path.name)
            git(path, "add", ".")
            git(path, "commit", "-qm", "init")
        git(root, "clone", "-q", "--bare", str(self.project), str(self.remote))
        self.base = git(self.project, "rev-parse", "HEAD")
        git(self.source, "tag", "v1.0.0")
        write(self.source, "AGENTS.md", "新入口\n")
        git(self.source, "commit", "-qam", "update")
        git(self.source, "tag", "v1.1.0")
        self.writes = []
        self.issue = self.pr = None
        self.review = None
        self.ci = "SUCCESS"
        self.threads = []
        self.closing = [{"number": 7, "url": URL + "/issues/7"}]
        self.lose_response = False
        self.label_after_review = False
        self.delay_cleanup = False

    def graphql(self):
        def page(*nodes):
            return {"nodes": list(nodes), "pageInfo": {"hasNextPage": False}}

        created = "2026-12-31T00:00:00Z"
        run = {"createdAt": created, "event": "pull_request", "workflow": {"name": "Project"}}
        suite = {"workflowRun": run, "matchingPullRequests": page({"number": 8})}
        job = {"name": "test", "checkSuite": suite, "status": "COMPLETED", "conclusion": self.ci}
        commit = {"oid": self.pr["headRefOid"], "statusCheckRollup": {"state": self.ci, "contexts": page(job)}}
        pr = dict(self.pr, createdAt=created, mergeable="MERGEABLE", mergeStateStatus="CLEAN", reviewDecision=None,
                  isInMergeQueue=False, autoMergeRequest=None, reviewThreads=page(*self.threads),
                  labels=page(*self.pr["labels"]), closingIssuesReferences=page(*self.closing),
                  viewerLatestReview=self.review, commits=page({"commit": commit}))
        return {"data": {"repository": {"pullRequest": pr}}}

    def github(self, args, data):
        if args[:2] == ["repo", "view"]:
            self.assertEqual(args[2], REPO)
            return {"nameWithOwner": REPO, "defaultBranchRef": {"name": "stable"},
                    "squashMergeAllowed": True, "deleteBranchOnMerge": True}
        if args[:2] == ["api", f"repos/{REPO}/labels/人工审核"]:
            return {"name": "人工审核"}
        if args[0] == "api" and args[1].startswith(f"repos/{REPO}/issues?"):
            return [[self.issue] if self.issue else []]
        if args[:2] == ["api", "graphql"]:
            self.assertEqual(json.loads(data)["variables"], {"owner": "team", "repo": "downstream", "number": 8})
            return self.graphql()
        if args[:3] == ["api", "--method", "PUT"]:
            self.assertIn(f"repos/{REPO}/pulls/8/merge", args)
            self.assertIn("merge_method=squash", args)
            self.assertIn("sha=" + self.sha, args)
            self.assertEqual(self.review["commit"]["oid"], self.sha)
            self.writes.append("merge")
            tree = git(self.remote, "rev-parse", self.sha + "^{tree}")
            merged = git(self.remote, "commit-tree", tree, "-p", self.base, "-m", "squash")
            git(self.remote, "update-ref", "refs/heads/stable", merged, self.base)
            if not self.delay_cleanup:
                git(self.remote, "update-ref", "-d", "refs/heads/" + self.pr["headRefName"], self.sha)
            self.issue["state"] = "CLOSED"
            self.pr.update(state="MERGED", mergeCommit={"oid": merged})
            if self.lose_response:
                raise OSError("合并请求中断")
            return {"merged": True, "sha": merged}
        self.assertEqual(args[args.index("--repo") + 1], REPO)
        if args[:2] == ["issue", "create"]:
            self.assertIsNone(self.issue)
            self.writes.append("issue")
            self.issue = {"number": 7, "url": URL + "/issues/7", "title": args[args.index("--title") + 1],
                          "body": data, "state": "OPEN"}
            return self.issue["url"]
        if args[:2] == ["issue", "view"]:
            self.assertEqual(args[2], "7")
            return self.issue
        if args[:2] == ["pr", "list"]:
            return [self.pr] if self.pr else []
        if args[:2] == ["pr", "create"]:
            self.assertIsNone(self.pr)
            self.assertEqual(args[args.index("--base") + 1], "stable")
            branch = args[args.index("--head") + 1]
            self.writes.append("pr")
            self.pr = {"number": 8, "url": URL + "/pull/8", "state": "OPEN", "isCrossRepository": False,
                       "title": args[args.index("--title") + 1], "body": data.replace("\n", "\r\n"),
                       "isDraft": False, "labels": [],
                       "baseRefName": "stable", "baseRefOid": self.base, "headRefName": branch,
                       "headRefOid": git(self.remote, "rev-parse", branch)}
            return self.pr["url"]
        if args[:2] == ["pr", "view"]:
            self.assertEqual(args[2], "8")
            return dict(self.pr, headRefOid=git(self.remote, "rev-parse", self.pr["headRefName"])) \
                if self.pr["state"] == "OPEN" else self.pr
        if args[:2] == ["pr", "edit"]:
            self.assertNotIn("--add-label", args)
            self.assertNotIn("--remove-label", args)
            self.pr.update(headRefOid=git(self.remote, "rev-parse", self.pr["headRefName"]), body=data)
            self.writes.append("edit")
            return self.pr["url"]
        if args[:2] == ["pr", "review"]:
            self.assertIn("--comment", args)
            self.assertIn("自审通过 " + self.sha, data.splitlines())
            self.writes.append("review")
            self.review = {"state": "COMMENTED", "body": data, "commit": {"oid": self.sha}}
            if self.label_after_review:
                self.pr["labels"] = [{"name": "人工审核"}]
            return ""
        self.fail(f"意外调用 gh {args}")

    def transport(self, command, *args, **kwargs):
        if command[0] == "gh":
            data = kwargs.get("input")
            if isinstance(data, bytes):
                data = data.decode()
            output = self.github(command[1:], data)
            if not isinstance(output, str):
                output = json.dumps(output, ensure_ascii=False)
            return subprocess.CompletedProcess(command, 0, output, "")
        self.assertEqual(command[0], "git")
        kwargs.setdefault("env", os.environ)
        if command[1] in ("fetch", "ls-remote", "push"):
            self.assertEqual(Path(kwargs["cwd"]), self.project)
            self.assertIn("origin", command)
            if "push" in command:
                self.writes.append("push")
            command = [str(self.remote) if value == "origin" else value for value in command]
        return RUN(command, *args, **kwargs)

    def sync(self, action, *extra, version="v1.1.0", error=None, repo=REPO):
        argv = [str(SCRIPT), action, "--repo", repo, "--project", str(self.project),
                "--source", str(self.source), "--version", version, *extra]
        output = io.StringIO()
        with (patch.object(sys, "argv", argv), patch.object(sys, "path", sys.path.copy()),
              patch.object(os, "environ", os.environ.copy()), patch("subprocess.run", self.transport),
              redirect_stdout(output)):
            try:
                runpy.run_path(str(SCRIPT), run_name="__main__")
            except SystemExit as exc:
                if error is None:
                    self.fail(f"{output.getvalue()} {exc}")
                self.assertIn(error, str(exc) + output.getvalue())
            else:
                self.assertIsNone(error, output.getvalue())
        return output.getvalue()

    def publish(self):
        self.sync("prepare")
        git(self.project, "commit", "-qm", "chore(sync): 模板更新")
        self.sha = git(self.project, "rev-parse", "HEAD")
        self.proof = ["--sha", self.sha, "--validation", "git diff --check 通过", "--notes", "保留项目规则"]
        self.sync("publish", *self.proof)

    def finish(self, error=None):
        return self.sync("finish", "--sha", self.sha, "--review",
                         f"自审通过 {self.sha}\n\n复核了文件、锁和下游测试。", error=error)


class Downstream(Fixture):
    def test_no_changes_do_not_create_a_lock_branch_or_issue(self):
        for tag in ("v1.0.0", "v1.2.0"):
            if tag == "v1.2.0":
                write(self.source, "AGENTS.md", "入口\n")
                write(self.source, "docs/stacks/qt/README.md", "未启用\n")
                git(self.source, "add", ".")
                git(self.source, "commit", "-qm", "qt only")
                git(self.source, "tag", tag)
            self.assertIn("无需更新", self.sync("prepare", "--from-version", "v1.0.0", version=tag))
            self.assertEqual(git(self.project, "branch", "--show-current"), "stable")
            self.assertFalse((self.project / LOCK).exists())
            self.assertEqual(self.writes, [])

    def test_prepare_resumes_in_place_and_only_stages_the_plan(self):
        self.sync("prepare")
        self.assertEqual(self.writes, ["issue"])
        self.assertTrue(git(self.project, "branch", "--show-current").startswith("chore/sync-template-"))
        self.assertEqual(git(self.project, "diff", "--cached", "--name-only").splitlines(), [LOCK, "AGENTS.md"])
        self.assertEqual((self.project / "AGENTS.md").read_bytes(), "新入口\n".encode())
        self.assertEqual(json.loads((self.project / LOCK).read_bytes())["version"], "v1.1.0")
        tree = git(self.project, "write-tree")
        self.sync("prepare")
        self.assertEqual(self.writes, ["issue"])
        self.assertEqual(git(self.project, "write-tree"), tree)
        write(self.project, "AGENTS.md", "暂存中的定制\n")
        git(self.project, "add", "AGENTS.md")
        custom = git(self.project, "write-tree")
        write(self.project, "AGENTS.md", "新入口\n")
        self.sync("prepare", error="暂存")
        self.assertEqual(git(self.project, "write-tree"), custom)

    def test_prepare_retries_after_a_staged_deletion(self):
        git(self.source, "rm", "-q", "CONTRIBUTING.md")
        git(self.source, "commit", "-qm", "remove")
        git(self.source, "tag", "v1.2.0")
        self.sync("prepare", version="v1.2.0")
        tree = git(self.project, "write-tree")
        self.sync("prepare", version="v1.2.0")
        self.assertEqual(git(self.project, "write-tree"), tree)
        self.assertFalse((self.project / "CONTRIBUTING.md").exists())
        self.assertEqual(self.writes, ["issue"])

    def test_publish_reuses_one_pr_and_binds_evidence_to_the_commit(self):
        self.publish()
        self.sync("publish", *self.proof)
        self.assertEqual(self.writes, ["issue", "push", "pr"])
        self.assertEqual(self.pr["headRefOid"], self.sha)
        for text in ("v1.0.0", "v1.1.0", "AGENTS.md", "保留项目规则", "git diff --check 通过",
                     "回滚", self.sha, "Fixes #7"):
            self.assertIn(text, self.pr["body"])
        self.assertEqual(git(self.remote, "rev-parse", "stable"), self.base)
        self.pr["body"] += "\n维护者的补充"
        self.sync("publish", *self.proof, error="PR 说明")
        self.assertEqual(self.writes, ["issue", "push", "pr"])

    def test_recover_after_issue_and_pr_creation_responses_are_lost(self):
        original = self.github

        def interrupted(args, data):
            result = original(args, data)
            if args[1] == "create":
                raise OSError("创建响应中断")
            return result

        self.github = interrupted
        self.sync("prepare", error="创建响应中断")
        self.sync("prepare")
        git(self.project, "commit", "-qm", "chore(sync): 模板更新")
        sha = git(self.project, "rev-parse", "HEAD")
        proof = ["--sha", sha, "--validation", "git diff --check 通过", "--notes", "保留项目规则"]
        self.sync("publish", *proof, error="创建响应中断")
        self.sync("publish", *proof)
        self.assertEqual(self.writes, ["issue", "push", "pr"])

    def test_squash_and_recover_after_lost_response(self):
        self.publish()
        self.lose_response = True
        self.finish(error="合并请求中断")
        self.assertIn("已核验", self.finish())
        self.assertIn("已核验", self.sync("prepare"))
        self.assertEqual(self.writes, ["issue", "push", "pr", "review", "merge"])
        self.assertEqual(git(self.project, "branch", "--show-current"), "stable")
        self.assertEqual(git(self.project, "rev-parse", "HEAD"), self.pr["mergeCommit"]["oid"])
        self.assertEqual(git(self.project, "rev-parse", "HEAD^"), self.base)
        self.assertEqual(git(self.project, "status", "--porcelain"), "")
        self.assertEqual(git(self.remote, "branch", "--list", "chore/*"), "")
        git(self.project, "revert", "--no-edit", "HEAD")
        git(self.project, "push", "-q", str(self.remote), "stable")
        self.sync("prepare", error="当前默认分支")
        self.assertEqual(self.writes, ["issue", "push", "pr", "review", "merge"])

    def test_document_version_is_downstream_owned_and_checked_before_opening(self):
        write(self.project, "docs/project/settings.toml", SETTINGS.replace("false", "true"))
        git(self.project, "commit", "-qam", "version docs")
        git(self.project, "push", "-q", str(self.remote), "stable")
        self.sync("prepare", error="package.json")
        self.assertEqual(self.writes, [])

        def metadata(version):
            write(self.project, "package.json", json.dumps({"version": version}) + "\n")
            lock = {"version": version, "packages": {"": {"version": version}}}
            write(self.project, "package-lock.json", json.dumps(lock) + "\n")
            git(self.project, "add", "package.json", "package-lock.json")

        metadata("6.1.2")
        git(self.project, "commit", "-qm", "metadata")
        git(self.project, "push", "-q", str(self.remote), "stable")
        self.base = git(self.project, "rev-parse", "HEAD")
        self.sync("prepare")
        metadata("6.2.0")
        git(self.project, "commit", "-qm", "chore(sync): 更新版本")
        self.sha = git(self.project, "rev-parse", "HEAD")
        self.sync("publish", "--sha", self.sha, "--validation", "已验证", "--notes", "文档版本 6.2.0")
        self.assertIn("已核验", self.finish())
        self.assertEqual(json.loads((self.project / "package.json").read_bytes())["version"], "6.2.0")

    def test_review_gates_and_retry_after_human_intervention(self):
        self.publish()
        self.ci = "FAILURE"
        self.finish(error="CI")
        self.ci = "SUCCESS"
        self.threads = [{"isResolved": False}]
        self.finish(error="讨论")
        self.threads.clear()
        self.pr["labels"] = [{"name": "人工审核"}]
        self.finish(error="人工审核")
        self.pr["labels"].clear()
        self.sync("finish", "--sha", self.sha, error="自审结论")
        for text in ("发现回归，自审不通过", f"自审通过 {self.base}\n旧提交"):
            self.sync("finish", "--sha", self.sha, "--review", text, error="自审结论")
        self.assertEqual(self.writes, ["issue", "push", "pr"])
        self.label_after_review = True
        self.finish(error="人工审核")
        self.assertEqual(self.pr["labels"], [{"name": "人工审核"}])
        self.assertEqual(git(self.remote, "rev-parse", "stable"), self.base)
        self.pr["labels"].clear()  # 模拟人移除标签，随后 GitHub 延迟清理远端分支。
        self.delay_cleanup = True
        self.finish(error="自动删除")
        git(self.remote, "update-ref", "-d", "refs/heads/" + self.pr["headRefName"], self.sha)
        self.assertIn("已核验", self.finish())
        self.assertEqual(self.writes, ["issue", "push", "pr", "review", "merge"])

    def test_new_head_requires_fresh_validation_and_review(self):
        self.publish()
        old = self.sha
        self.review = {"state": "COMMENTED", "body": "自审通过 " + old, "commit": {"oid": old}}
        git(self.project, "commit", "--allow-empty", "-qm", "chore(sync): 重新验证")
        self.sha = git(self.project, "rev-parse", "HEAD")
        self.sync("finish", "--sha", old, "--review", "已审", error="SHA")
        self.proof[1] = self.sha
        self.sync("publish", *self.proof)
        self.assertIn(self.sha, self.pr["body"])
        self.assertIn("已核验", self.finish())
        self.assertEqual(self.review["commit"]["oid"], self.sha)
        self.assertEqual(self.writes, ["issue", "push", "pr", "push", "edit", "review", "merge"])

    def test_republish_after_merging_new_default_branch_without_force_push(self):
        self.publish()
        branch = self.pr["headRefName"]
        git(self.project, "switch", "stable")
        write(self.project, "README.md", "下游新说明\n")
        git(self.project, "commit", "-qam", "docs: 更新说明")
        git(self.project, "push", "-q", str(self.remote), "stable")
        self.base = self.pr["baseRefOid"] = git(self.project, "rev-parse", "HEAD")
        git(self.project, "switch", branch)
        git(self.project, "merge", "--no-edit", "stable")
        self.proof[1] = self.sha = git(self.project, "rev-parse", "HEAD")
        self.sync("publish", *self.proof)
        self.assertIn(self.base, self.pr["body"])
        self.assertIn("已核验", self.finish())
        self.assertEqual(git(self.project, "show", "HEAD:README.md"), "下游新说明")
