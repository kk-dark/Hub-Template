"""用离线 GraphQL 样例核对 PR 合并条件。"""

import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

check_pr = runpy.run_path(Path(__file__).resolve().parents[2] / "tools/check_pr.py")["check_pr"]
BRANCH = "chore/example"
SHA = "a" * 40
OLD_SHA = "b" * 40
PR_NUMBER = 1
CREATED = "2026-01-01T00:00:00Z"


def page(*nodes):
    return {"nodes": list(nodes), "pageInfo": {"hasNextPage": False}}


def check_run(name, workflow, event="pull_request"):
    run = {"event": event, "workflow": {"name": workflow}, "createdAt": CREATED}
    suite = {"workflowRun": run, "matchingPullRequests": page({"number": PR_NUMBER})}
    return {"name": name, "status": "COMPLETED", "conclusion": "SUCCESS",
            "checkSuite": suite}


class CheckPullRequest(unittest.TestCase):
    def setUp(self):
        self.agent = check_run("检查角色、ADR 和状态机", "Agent workflow")
        self.lint = check_run("检查 Commit 信息", "commitlint")
        self.contexts = page(self.agent, self.lint)
        self.rollup = {"state": "SUCCESS", "contexts": self.contexts}
        self.commit = {"oid": SHA, "statusCheckRollup": self.rollup}
        self.review = {"state": "COMMENTED", "commit": {"oid": SHA}, "body": "自审通过 " + SHA}
        self.pr = {
            "number": PR_NUMBER, "createdAt": CREATED,
            "state": "OPEN", "isDraft": False, "isCrossRepository": False,
            "baseRefName": "main", "headRefName": BRANCH, "headRefOid": SHA,
            "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN", "reviewDecision": None,
            "isInMergeQueue": False, "autoMergeRequest": None,
            "labels": page(), "reviewThreads": page(), "viewerLatestReview": self.review,
            "commits": {"nodes": [{"commit": self.commit}]},
        }

    def assertBlocked(self, **changes):
        with self.assertRaises(ValueError):
            check_pr(self.pr | changes, BRANCH, SHA)

    def test_ready(self):
        check_pr(self.pr, BRANCH, SHA)
        self.pr.update(labels=page({"name": "docs"}), reviewThreads=page({"isResolved": True}))
        self.contexts["nodes"].append(check_run(self.agent["name"], "Agent workflow", "push"))
        check_pr(self.pr, BRANCH, SHA)

    def test_manual_review_or_unresolved_thread(self):
        self.assertBlocked(labels=page({"name": "docs"}, {"name": "人工审核"}))
        self.assertBlocked(reviewThreads=page({"isResolved": True}, {"isResolved": False}))

    def test_target_and_protection(self):
        for change in (
            {"state": "CLOSED"}, {"isDraft": True}, {"isCrossRepository": True},
            {"baseRefName": "develop"}, {"headRefName": "chore/other"}, {"headRefOid": OLD_SHA},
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
            [], [self.agent], [self.lint],
            [self.agent, self.lint | {"status": "IN_PROGRESS", "conclusion": None}],
            [self.agent, self.lint | {"conclusion": "FAILURE"}],
            [self.agent, self.lint | {"conclusion": "SKIPPED"}],
            [self.agent, check_run("other", "commitlint")],
            [self.agent, check_run(self.lint["name"], "other")],
            [self.agent, check_run(self.lint["name"], "commitlint", "push")],
        ):
            with self.subTest(nodes=nodes):
                self.contexts["nodes"] = nodes
                self.assertBlocked()

    def test_other_pr_checks_on_same_commit_do_not_count(self):
        suite = self.lint["checkSuite"]
        with patch.dict(suite["workflowRun"], createdAt="2025-12-31T23:59:59Z"):
            self.assertBlocked()
        with patch.dict(suite, matchingPullRequests=page({"number": PR_NUMBER + 1})):
            self.assertBlocked()

    def test_incomplete_pages(self):
        pages = {"labels": self.pr["labels"], "reviewThreads": self.pr["reviewThreads"],
                 "contexts": self.contexts}
        for name, data in pages.items():
            with self.subTest(connection=name), patch.dict(data["pageInfo"], hasNextPage=True):
                self.assertBlocked()
