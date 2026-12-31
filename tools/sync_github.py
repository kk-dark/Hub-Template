"""协调者使用的 GitHub 操作。所有目标均由已核验的下游仓库名限定。"""

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass

from check_issue import check_issue
from check_pr import check_pr, check_ready, nodes, read_pr, reviewed


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def report_body(text):
    """记录生成内容，重试时识别手工改动，避免覆盖项目维护者补充的说明。"""
    text = text.replace("\r\n", "\n").strip()
    digest = hashlib.sha256(text.encode()).hexdigest()
    return f"{text}\n\n<!-- hub-template-report {digest} -->"


@dataclass(frozen=True)
class Task:
    version: str
    commit: str

    @property
    def branch(self):
        return f"chore/sync-template-{self.version.replace('.', '-')}-{self.commit[:12]}"

    @property
    def marker(self):
        return f"<!-- hub-template-sync {self.version} {self.commit} -->"

    @property
    def title(self):
        return f"chore(sync): 同步项目模板至 {self.version}"

    def issue_body(self, details=""):
        check_issue(self.title)
        return (f"{self.marker}\n\n## 维护目标与范围\n\n同步到 {self.version}（`{self.commit}`），"
                f"保留本地补充与未启用模块。{details}\n\n## 验收标准\n\n"
                "- [ ] 复核差异、项目补充和模板锁，完成项目验证。\n"
                "- [ ] 通过最新提交的审查与 CI，合并并核对默认分支和远端清理。")

    def validate_pr(self, pr, issue):
        lines = pr["body"].splitlines()
        require(pr["body"] == report_body("\n".join(lines[:-1])), "PR 说明有变化，请核对现有内容")
        require(pr["title"] == self.title and self.marker in lines
                and [line for line in lines if line.startswith("Fixes ")] == [f"Fixes #{issue}"],
                "PR 标题、同步标识或关联 Issue 不符")
        if pr["state"] == "OPEN":
            require(all(label["name"] != "人工审核" for label in pr["labels"]), "人工审核中，等待人处理")

    def check_evidence(self, pr, base_sha, sha):
        require(f"验证提交 `{sha}`" in pr["body"].splitlines()
                and f"下游基线 `{base_sha}`" in pr["body"], "PR 验证证据已过期，请重新验证并发布")

    def report(self, issue, base_sha, sha, previous, diff, notes, validation):
        require(notes.strip() and validation.strip(), "缺少项目补充或验证证据")
        closing = r"\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?):?\s+(?:[\w.-]+/[\w.-]+)?#\d+"
        require(not re.search(closing, notes + "\n" + validation, re.I), "项目补充与验证说明不能包含额外关单指令")
        body = (f"{self.marker}\n\n## 变更简述\n\n模板 `{previous}` → `{self.version}`"
                f"（`{self.commit}`）。下游基线 `{base_sha}`。\n\n```text\n{diff}\n```\n\n"
                f"## 项目补充与兼容性\n\n{notes.strip()}\n\n## 验证结果\n\n"
                f"验证提交 `{sha}`\n\n{validation.strip()}\n\n## 回滚\n\n"
                "在下游工作分支撤销整笔 Squash 提交，将受管文件与模板锁一起恢复。"
                "已发布版本按下游策略另发新版本。\n\n"
                f"## 关联议题\n\nFixes #{issue}")
        body = report_body(body)
        require(len(body) < 65000, "PR 正文过长，请精简摘要")
        return body


class Repository:
    def __init__(self, repo, project):
        self.repo = repo
        self.project = project

    def gh(self, *args, body=None):
        return subprocess.run(["gh", *args], cwd=self.project, input=body, stdout=subprocess.PIPE,
                              encoding="utf-8", check=True).stdout.strip()

    def read(self, *args):
        return json.loads(self.gh(*args))

    def number(self, url, kind):
        match = re.fullmatch(rf"https://github\.com/{re.escape(self.repo)}/{kind}/([1-9][0-9]*)", url, re.I)
        require(match, "返回的 GitHub 地址与下游仓库不符")
        return int(match[1])

    def find_issue(self, task):
        # 分页读取真实记录，避免创建响应丢失后因搜索索引延迟重复建单。
        pages = self.read("api", f"repos/{self.repo}/issues?state=all&per_page=100", "--paginate", "--slurp")
        matches = [row["number"] for page in pages for row in page if "pull_request" not in row
                   and (task.marker in (row["body"] or "").splitlines() or row["title"] == task.title)]
        require(len(matches) <= 1, "存在多个同目标 Issue，请先核对")
        return matches[0] if matches else None


class GitHub(Repository):
    def __init__(self, repo, project):
        super().__init__(repo, project)
        self.info = self.read("repo", "view", repo, "--json",
                              "nameWithOwner,defaultBranchRef,squashMergeAllowed,deleteBranchOnMerge")
        require(self.info["nameWithOwner"].casefold() == repo.casefold(), "GitHub 返回的下游仓库不符")
        self.base = self.info["defaultBranchRef"]["name"]

    def check_policy(self):
        require(self.info["deleteBranchOnMerge"] and self.info["squashMergeAllowed"],
                "下游需要允许 Squash 和自动删除远端工作分支")
        label = self.read("api", f"repos/{self.repo}/labels/人工审核")
        require(label["name"] == "人工审核", "下游缺少人工审核标签")

    def issue(self, task, create=False):
        number = self.find_issue(task)
        if not number:
            require(create, "未找到对应下游 Issue，不能认领已有分支或 PR")
            url = self.gh("issue", "create", "--repo", self.repo, "--title", task.title, "--body-file", "-",
                          body=task.issue_body())
            number = self.number(url, "issues")
        issue = self.read("issue", "view", str(number), "--repo", self.repo,
                          "--json", "number,url,state,title,body")
        require(issue["number"] == number == self.number(issue["url"], "issues")
                and task.marker in issue["body"].splitlines()
                and issue["title"] == task.title and issue["state"] == "OPEN", "Issue 已关闭或任务标识不符")
        print(f"下游 Issue  {issue['url']}")
        return issue["number"]

    def find_pr(self, branch):
        records = self.read("pr", "list", "--repo", self.repo, "--state", "all", "--head", branch,
                            "--limit", "100", "--json", "number,isCrossRepository,headRefName")
        require(len(records) < 100, "同名分支的 PR 列表不完整")
        matches = [row for row in records if not row["isCrossRepository"] and row["headRefName"] == branch]
        require(len(matches) <= 1, "同一同步分支有多个 PR，请核对历史记录")
        return self.view_pr(matches[0]["number"], branch) if matches else None

    def view_pr(self, number, branch):
        pr = self.read("pr", "view", str(number), "--repo", self.repo, "--json",
                       "number,url,state,title,body,isDraft,isCrossRepository,baseRefName,baseRefOid,"
                       "headRefName,headRefOid,mergeCommit,labels")
        require(pr["number"] == number == self.number(pr["url"], "pull")
                and pr["headRefName"] == branch and pr["baseRefName"] == self.base
                and not pr["isCrossRepository"] and not pr["isDraft"]
                and pr["state"] in ("OPEN", "MERGED"), "PR 已关闭或目标、来源、草稿状态不符")
        pr["body"] = pr["body"].replace("\r\n", "\n").strip()
        return pr

    def publish(self, task, pr, issue, base_sha, sha, body):
        if not pr:
            url = self.gh("pr", "create", "--repo", self.repo, "--base", self.base, "--head", task.branch,
                          "--title", task.title, "--body-file", "-", body=body)
            number = self.number(url, "pull")
        else:
            number = pr["number"]
            live = self.view_pr(number, task.branch)
            task.validate_pr(live, issue)
            require(live["state"] == "OPEN" and live["headRefOid"] == sha and live["baseRefOid"] == base_sha,
                    "PR 分支已变化，请核对后重新发布")
            if live["body"] != body:
                # 仅替换本工具为旧提交生成的记录，手工编辑先交协调者核对。
                require(re.search(r"^验证提交 `[0-9a-f]{40}`$", live["body"], re.M)
                        and f"验证提交 `{sha}`" not in live["body"], "PR 说明有变化，请核对现有内容")
                self.gh("pr", "edit", str(number), "--repo", self.repo, "--body-file", "-", body=body)
        live = self.view_pr(number, task.branch)
        task.validate_pr(live, issue)
        require(live["state"] == "OPEN" and live["headRefOid"] == sha and live["baseRefOid"] == base_sha
                and live["body"] == body, "PR 与验证版本不符")
        print(f"下游 PR  {live['url']}  {sha}")

    def finish(self, task, pr, issue, base_sha, sha, settings, review):
        require(pr and pr["headRefOid"] == sha, "缺少对应最新 SHA 的 PR")
        task.check_evidence(pr, base_sha, sha)
        number = pr["number"]

        def current():
            data = read_pr(self.repo, number)
            require(data["number"] == number and data["title"] == pr["title"]
                    and data["body"].replace("\r\n", "\n").strip() == pr["body"], "评审期间 PR 正文或标题已变化")
            closing = nodes(data["closingIssuesReferences"])
            require(len(closing) == 1 and closing[0]["number"] == issue
                    and closing[0]["url"].casefold() == f"https://github.com/{self.repo}/issues/{issue}".casefold(),
                    "实际关联 Issue 与下游任务不符")
            return data

        data = current()
        check_ready(data, task.branch, sha, settings, base_sha=base_sha)
        recorded = reviewed(data, sha)
        if review or not recorded:
            require(f"自审通过 {sha}" in review.splitlines(), "缺少协调者对最新 SHA 的自审结论")
        if not recorded:
            self.gh("pr", "review", str(number), "--repo", self.repo, "--comment", "--body-file", "-", body=review)
        check_pr(current(), task.branch, sha, settings, base_sha=base_sha)
        result = self.read("api", "--method", "PUT", f"repos/{self.repo}/pulls/{number}/merge",
                           "-f", "merge_method=squash", "-f", f"sha={sha}",
                           "-f", f"commit_title={task.title} (#{number})", "-f", f"commit_message=Fixes #{issue}")
        require(result["merged"] is True, "合并结果未确认，请重试核验")
        merged = self.view_pr(number, task.branch)
        require(merged["state"] == "MERGED" and merged["mergeCommit"]["oid"] == result["sha"],
                "GitHub 尚未确认合并提交")
        return merged

    def confirm_closed(self, task, pr):
        numbers = re.findall(r"^Fixes #([1-9][0-9]*)$", pr["body"], re.M)
        require(len(numbers) == 1, "已合并 PR 缺少唯一关联 Issue")
        task.validate_pr(pr, numbers[0])
        issue = self.read("issue", "view", numbers[0], "--repo", self.repo, "--json", "number,state,body")
        require(str(issue["number"]) == numbers[0] and issue["state"] == "CLOSED"
                and task.marker in issue["body"].splitlines(), "等待下游 Issue 关闭或确认关联")
