"""通过 gh 只读核对同仓库 PR 的合并条件。不会更改标签或合并 PR。"""

import argparse
import json
import subprocess

REQUIRED_JOBS = {
    ("Agent workflow", "检查角色、ADR 和状态机"),
    ("commitlint", "检查 Commit 信息"),
}

QUERY = """
query($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $number) {
      number createdAt state isDraft isCrossRepository baseRefName headRefName headRefOid
      mergeable mergeStateStatus reviewDecision isInMergeQueue autoMergeRequest { enabledAt }
      labels(first: 100) { nodes { name } pageInfo { hasNextPage } }
      reviewThreads(first: 100) { nodes { isResolved } pageInfo { hasNextPage } }
      viewerLatestReview { state body commit { oid } }
      commits(last: 1) { nodes { commit {
        oid statusCheckRollup {
          state contexts(first: 100) {
            pageInfo { hasNextPage }
            nodes { ... on CheckRun {
              name status conclusion checkSuite {
                workflowRun { event createdAt workflow { name } }
                matchingPullRequests(first: 100) { nodes { number } pageInfo { hasNextPage } }
              }
            } }
          }
        }
      } } }
    }
  }
}
"""


def read_pr(repository, number):
    owner, repo = repository.split("/")
    variables = {"owner": owner, "repo": repo, "number": number}
    response = subprocess.run(
        ["gh", "api", "graphql", "--input", "-"],
        input=json.dumps({"query": QUERY, "variables": variables}),
        stdout=subprocess.PIPE, encoding="utf-8", check=True,
    )
    data = json.loads(response.stdout)
    if data.get("errors") or not data["data"]["repository"]["pullRequest"]:
        raise ValueError("无法获取完整的 PR 状态")
    return data["data"]["repository"]["pullRequest"]


def nodes(page):
    if page["pageInfo"]["hasNextPage"] is not False:
        raise ValueError("结果超过一页，需核对全部标签、讨论和 CI")
    return page["nodes"]


def check_pr(pr, branch, sha):
    if pr["state"] != "OPEN" or pr["isDraft"] or pr["isCrossRepository"]:
        raise ValueError("只支持同仓库、开放且非草稿的 PR")
    if (pr["baseRefName"], pr["headRefName"], pr["headRefOid"]) != ("main", branch, sha):
        raise ValueError("PR 的目标、来源或提交已变更，需重新验证")
    if any(label["name"] == "人工审核" for label in nodes(pr["labels"])):
        raise ValueError("人工审核中，等待人合并或移除标签")
    if pr["isInMergeQueue"] or pr["autoMergeRequest"] is not None:
        raise ValueError("PR 已排队或已启用自动合并")
    if any(not thread["isResolved"] for thread in nodes(pr["reviewThreads"])):
        raise ValueError("PR 仍有未解决的讨论")

    review = pr["viewerLatestReview"] or {}
    if (review.get("state") != "COMMENTED" or (review.get("commit") or {}).get("oid") != sha
            or f"自审通过 {sha}" not in review["body"].splitlines()):
        raise ValueError("当前账号缺少对应最新 SHA 的自审通过 Comment")

    commit, = pr["commits"]["nodes"]
    rollup = commit["commit"]["statusCheckRollup"]
    if commit["commit"]["oid"] != sha or not rollup or rollup["state"] != "SUCCESS":
        raise ValueError("最新 SHA 的 CI 缺失、未完成或未通过")
    passed = set()
    for job in nodes(rollup["contexts"]):
        suite = job.get("checkSuite") or {}
        run = suite.get("workflowRun")
        if not run or run["event"] != "pull_request" or run["createdAt"] < pr["createdAt"]:
            continue
        if not any(item["number"] == pr["number"] for item in nodes(suite["matchingPullRequests"])):
            continue
        key = (run["workflow"]["name"], job["name"])
        if key in REQUIRED_JOBS:
            if job["status"] != "COMPLETED" or job["conclusion"] != "SUCCESS":
                raise ValueError(f"必要检查未通过 {key}")
            passed.add(key)
    if REQUIRED_JOBS - passed:
        raise ValueError(f"缺少必要的 PR 检查 {sorted(REQUIRED_JOBS - passed)}")
    if (pr["mergeable"] != "MERGEABLE" or pr["mergeStateStatus"] != "CLEAN"
            or pr["reviewDecision"] not in (None, "APPROVED")):
        raise ValueError("PR 尚不可合并，请检查冲突、评审状态和分支保护")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    try:
        check_pr(read_pr(args.repo, args.pr), args.branch, args.sha)
    except (OSError, subprocess.CalledProcessError, KeyError, TypeError, ValueError) as exc:
        raise SystemExit(f"STOP  {exc}") from exc
    print(f"PASS  {args.repo} PR #{args.pr}  {args.sha}")
