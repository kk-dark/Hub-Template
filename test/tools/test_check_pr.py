"""用离线 GraphQL 样例核对 PR 合并条件。"""

import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SCRIPT = runpy.run_path(Path(__file__).resolve().parents[2] / "tools/check_pr.py")
check_pr = SCRIPT["check_pr"]
read_github_settings = SCRIPT["read_github_settings"]
BRANCH = "chore/example"
SHA = "a" * 40
OLD_SHA = "b" * 40
PR_NUMBER = 1
CREATED = "2026-01-01T00:00:00Z"
GITHUB = """[github]
base_branch = "release/next"
required_jobs = [
    { workflow = "Build", job = "编译" },
    { workflow = "Tests", job = "测试" },
]
"""


def page(*nodes):
    return {"nodes": list(nodes), "pageInfo": {"hasNextPage": False}}


def check_run(name, workflow, event="pull_request"):
    run = {"event": event, "workflow": {"name": workflow}, "createdAt": CREATED}
    suite = {"workflowRun": run, "matchingPullRequests": page({"number": PR_NUMBER})}
    return {"name": name, "status": "COMPLETED", "conclusion": "SUCCESS",
            "checkSuite": suite}


class CheckPullRequest(unittest.TestCase):
    def setUp(self):
        self.settings = Path(self.enterContext(TemporaryDirectory())) / "settings.toml"
        self.settings.write_text(GITHUB, encoding="utf-8")
        self.build = check_run("编译", "Build")
        self.tests = check_run("测试", "Tests")
        self.contexts = page(self.build, self.tests)
        self.rollup = {"state": "SUCCESS", "contexts": self.contexts}
        self.commit = {"oid": SHA, "statusCheckRollup": self.rollup}
        self.review = {"state": "COMMENTED", "commit": {"oid": SHA}, "body": "自审通过 " + SHA}
        self.pr = {
            "number": PR_NUMBER, "createdAt": CREATED,
            "state": "OPEN", "isDraft": False, "isCrossRepository": False,
            "baseRefName": "release/next", "baseRefOid": OLD_SHA, "headRefName": BRANCH, "headRefOid": SHA,
            "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN", "reviewDecision": None,
            "isInMergeQueue": False, "autoMergeRequest": None,
            "labels": page(), "reviewThreads": page(), "viewerLatestReview": self.review,
            "commits": {"nodes": [{"commit": self.commit}]},
        }

    def assertBlocked(self, **changes):
        with self.assertRaises(ValueError):
            check_pr(self.pr | changes, BRANCH, SHA, self.settings)

    def test_ready(self):
        check_pr(self.pr, BRANCH, SHA, self.settings)
        self.pr.update(labels=page({"name": "docs"}), reviewThreads=page({"isResolved": True}))
        self.contexts["nodes"].append(check_run(self.build["name"], "Build", "push"))
        check_pr(self.pr, BRANCH, SHA, self.settings)

    def test_project_settings(self):
        base, jobs = read_github_settings()
        self.pr["baseRefName"] = base
        self.contexts["nodes"] = [check_run(job, workflow) for workflow, job in jobs]
        check_pr(self.pr, BRANCH, SHA)
        self.contexts["nodes"].pop()
        with self.assertRaisesRegex(ValueError, "缺少必要"):
            check_pr(self.pr, BRANCH, SHA)

    def test_invalid_settings_block_even_successful_rollup(self):
        header = GITHUB.split("required_jobs")[0]
        for config in (
            "", "[github", 'github = true', "[github]", 'base_branch = "release/next"',
            GITHUB.replace('base_branch = "release/next"', ""),
            GITHUB.replace('"release/next"', '""'),
            GITHUB.replace('"release/next"', '"release next"'),
            GITHUB.replace('"release/next"', "false"),
            header, header + "required_jobs = []", header + 'required_jobs = "Build"',
            GITHUB.replace('{ workflow = "Tests", job = "测试" }', "1"),
            GITHUB.replace('workflow = "Tests", ', ""),
            GITHUB.replace('workflow = "Tests"', 'workflow = ""'),
            GITHUB.replace('job = "测试"', 'job = "  "'),
            GITHUB.replace('job = "测试"', 'job = 42'),
            GITHUB.replace('job = "测试"', 'name = "测试"'),
            GITHUB.replace('"Tests"', '"Build"').replace('"测试"', '"编译"'),
        ):
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.settings.write_text(config, encoding="utf-8")
                read_github_settings(self.settings)
        self.settings.write_text(header + "required_jobs = []", encoding="utf-8")
        self.assertBlocked()
        self.settings.unlink()
        with self.assertRaises(FileNotFoundError):
            check_pr(self.pr, BRANCH, SHA, self.settings)

    def test_manual_review_or_unresolved_thread(self):
        self.assertBlocked(labels=page({"name": "docs"}, {"name": "人工审核"}))
        self.assertBlocked(reviewThreads=page({"isResolved": True}, {"isResolved": False}))

    def test_new_target_commit_requires_rechecking_version(self):
        check_pr(self.pr, BRANCH, SHA, self.settings, base_sha=OLD_SHA)
        self.pr["baseRefOid"] = "d" * 40
        with self.assertRaisesRegex(ValueError, "目标提交"):
            check_pr(self.pr, BRANCH, SHA, self.settings, base_sha=OLD_SHA)

    def test_target_and_protection(self):
        for change in (
            {"state": "CLOSED"}, {"isDraft": True}, {"isCrossRepository": True},
            {"baseRefName": "main"}, {"headRefName": "chore/other"}, {"headRefOid": OLD_SHA},
            {"mergeable": "CONFLICTING"}, {"mergeStateStatus": "BLOCKED"},
            {"reviewDecision": "REVIEW_REQUIRED"}, {"reviewDecision": "CHANGES_REQUESTED"},
            {"isInMergeQueue": True}, {"autoMergeRequest": {"enabledAt": "2025-01-01T00:00:00Z"}},
        ):
            with self.subTest(change=change):
                self.assertBlocked(**change)

    def test_latest_comment_must_match_head(self):
        self.assertBlocked(viewerLatestReview=None)
        for change in ({"state": "APPROVED"}, {"commit": {"oid": OLD_SHA}},
                       {"body": "自审通过 " + OLD_SHA}, {"body": "自审通过 " + SHA[:7]}):
            with self.subTest(change=change):
                self.assertBlocked(viewerLatestReview=self.review | change)

    def test_ci_must_match_head_and_succeed(self):
        for change in ({"oid": OLD_SHA}, {"statusCheckRollup": None},
                       {"statusCheckRollup": self.rollup | {"state": "PENDING"}}):
            with self.subTest(change=change):
                self.assertBlocked(commits={"nodes": [{"commit": self.commit | change}]})

    def test_required_pr_checks(self):
        for nodes in (
            [], [self.build], [self.tests],
            [self.build, self.tests | {"status": "IN_PROGRESS", "conclusion": None}],
            [self.build, self.tests | {"conclusion": "FAILURE"}],
            [self.build, self.tests | {"conclusion": "SKIPPED"}],
            [self.build, check_run("other", "Tests")],
            [self.build, check_run(self.tests["name"], "other")],
            [self.build, check_run(self.tests["name"], "Tests", "push")],
        ):
            with self.subTest(nodes=nodes):
                self.contexts["nodes"] = nodes
                self.assertBlocked()

    def test_other_pr_checks_on_same_commit_do_not_count(self):
        suite = self.tests["checkSuite"]
        with patch.dict(suite["workflowRun"], createdAt="2025-12-31T23:59:59Z"):
            self.assertBlocked()
        with patch.dict(suite, matchingPullRequests=page({"number": PR_NUMBER + 1})):
            self.assertBlocked()

    def test_incomplete_pages(self):
        pages = {"labels": self.pr["labels"], "reviewThreads": self.pr["reviewThreads"],
                 "contexts": self.contexts, "prs": self.tests["checkSuite"]["matchingPullRequests"]}
        for name, data in pages.items():
            with self.subTest(connection=name), patch.dict(data["pageInfo"], hasNextPage=True):
                self.assertBlocked()
