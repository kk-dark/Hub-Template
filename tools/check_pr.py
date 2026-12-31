"""通过 gh 只读核对同仓库 PR 的合并条件。不会更改标签或合并 PR。"""

import argparse
import json
import subprocess
import tomllib
from pathlib import Path

SETTINGS = Path(__file__).resolve().parents[1] / "docs/project/settings.toml"

QUERY = """
query($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $number) {
      number title body createdAt state isDraft isCrossRepository baseRefName baseRefOid headRefName headRefOid
      mergeable mergeStateStatus reviewDecision isInMergeQueue autoMergeRequest { enabledAt }
      labels(first: 100) { nodes { name } pageInfo { hasNextPage } }
      closingIssuesReferences(first: 2) { nodes { number url } pageInfo { hasNextPage } }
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


def read_github_settings(path=SETTINGS):
    github = tomllib.loads(path.read_text(encoding="utf-8-sig")).get("github")
    if not isinstance(github, dict):
        raise ValueError(f"{path} 缺少有效的 [github] 配置")
    base = github.get("base_branch")
    if not isinstance(base, str) or not base or not base.isprintable() or any(c.isspace() for c in base):
        raise ValueError("github.base_branch 必须是非空且不含空白的分支名")
    jobs = github.get("required_jobs")
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("github.required_jobs 必须是非空任务列表")
    required = set()
    for index, item in enumerate(jobs):
        if not isinstance(item, dict) or set(item) != {"workflow", "job"}:
            raise ValueError(f"github.required_jobs[{index}] 应仅含 workflow 和 job")
        for field, name in item.items():
            if not isinstance(name, str) or not name or name != name.strip() or not name.isprintable():
                raise ValueError(f"github.required_jobs[{index}].{field} 的名称无效")
        pair = item["workflow"], item["job"]
        if pair in required:
            raise ValueError(f"github.required_jobs 包含重复任务 {pair}")
        required.add(pair)
    return base, required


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


def check_ready(pr, branch, sha, settings_path=SETTINGS, *, base_sha=None):
    """提交自审前先核对 PR、讨论和 CI。实际合并仍须通过 check_pr。"""
    base, required_jobs = read_github_settings(settings_path)
    if pr["state"] != "OPEN" or pr["isDraft"] or pr["isCrossRepository"]:
        raise ValueError("只支持同仓库、开放且非草稿的 PR")
    if (pr["baseRefName"], pr["headRefName"], pr["headRefOid"]) != (base, branch, sha):
        raise ValueError("PR 的目标、来源或提交已变更，需重新验证")
    if base_sha is not None and pr["baseRefOid"] != base_sha:
        raise ValueError("目标提交已变化，需同步分支并重新验证版本和 CI")
    if any(label["name"] == "人工审核" for label in nodes(pr["labels"])):
        raise ValueError("人工审核中，等待人合并或移除标签")
    if pr["isInMergeQueue"] or pr["autoMergeRequest"] is not None:
        raise ValueError("PR 已排队或已启用自动合并")
    if any(not thread["isResolved"] for thread in nodes(pr["reviewThreads"])):
        raise ValueError("PR 仍有未解决的讨论")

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
        if key in required_jobs:
            if job["status"] != "COMPLETED" or job["conclusion"] != "SUCCESS":
                raise ValueError(f"必要检查未通过 {key}")
            passed.add(key)
    if required_jobs - passed:
        raise ValueError(f"缺少必要的 PR 检查 {sorted(required_jobs - passed)}")
    if (pr["mergeable"] != "MERGEABLE" or pr["mergeStateStatus"] != "CLEAN"
            or pr["reviewDecision"] not in (None, "APPROVED")):
        raise ValueError("PR 尚不可合并，请检查冲突、评审状态和分支保护")


def reviewed(pr, sha):
    review = pr["viewerLatestReview"] or {}
    return (review.get("state") == "COMMENTED" and (review.get("commit") or {}).get("oid") == sha
            and f"自审通过 {sha}" in review["body"].splitlines())


def check_pr(pr, branch, sha, settings_path=SETTINGS, *, base_sha=None):
    check_ready(pr, branch, sha, settings_path, base_sha=base_sha)
    if not reviewed(pr, sha):
        raise ValueError("当前账号缺少对应最新 SHA 的自审通过 Comment")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--base-sha", required=True, help="本次版本核验所用的目标分支提交")
    args = parser.parse_args()
    try:
        check_pr(read_pr(args.repo, args.pr), args.branch, args.sha, base_sha=args.base_sha)
    except (OSError, subprocess.CalledProcessError, KeyError, TypeError, ValueError) as exc:
        raise SystemExit(f"STOP  {exc}") from exc
    print(f"PASS  {args.repo} PR #{args.pr}  {args.sha}")
