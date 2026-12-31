"""从正式 Release 检查下游模板变更，只允许在下游提交更新提醒。"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_pr import read_github_settings
from sync_github import Repository, Task, require
from sync_identity import verify_identity
from sync_pr import Project, prepare_environment
from sync_source import STABLE, Source, version_key
from sync_template import LOCK, SETTINGS, build_plan

TEMPLATE = "kk-dark/Hub-Template"


def latest_release(hub):
    pages = hub.read("api", f"repos/{TEMPLATE}/releases?per_page=100", "--paginate", "--slurp")
    tags = [row["tag_name"] for page in pages for row in page
            if row["draft"] is False and row["prerelease"] is False and STABLE.fullmatch(row["tag_name"])]
    require(tags, "未找到模板正式 Release")
    return max(tags, key=version_key)


def check_default(hub, branch, head):
    info = hub.read("api", f"repos/{hub.repo}")
    require(info["full_name"].casefold() == hub.repo.casefold(), "下游仓库身份不符")
    endpoint = f"repos/{hub.repo}/commits/{quote(branch, safe='')}"
    require(info["default_branch"] == branch and hub.read("api", endpoint)["sha"] == head,
            "下游默认分支或提交已变化，请重新运行")


def notify(hub, task, previous, count, head, branch):
    number = hub.find_issue(task)
    issues = f"repos/{hub.repo}/issues"
    if number is None:
        details = (f"\n\n下游基线 `{head}`，模板 `{previous}` → `{task.version}`，"
                   f"预计更新 {count} 个受管文件及模板锁。"
                   f"请核对[发布说明](https://github.com/{TEMPLATE}/releases/tag/{task.version})，"
                   f"由协调者按[同步指南](https://github.com/{TEMPLATE}/blob/{task.commit}/docs/agent-template-sync.md)"
                   "重新计算计划并交付。此提醒未修改代码。")
        payload = {"title": task.title, "body": task.issue_body(details)}
        check_default(hub, branch, head)
        created = json.loads(hub.gh("api", issues, "--method", "POST", "--input", "-", body=json.dumps(payload)))
        number = hub.number(created["html_url"], "issues")
    issue = hub.read("api", f"{issues}/{number}")
    require("pull_request" not in issue and issue["number"] == number == hub.number(issue["html_url"], "issues")
            and issue["title"] == task.title and task.marker in (issue["body"] or "").splitlines()
            and issue["state"] in ("open", "closed"), "下游 Issue 的版本、来源或状态不符，请核对")
    state = "已关闭，不重复建单" if issue["state"] == "closed" else "待处理"
    print(f"下游 Issue  {issue['html_url']}  {state}")


def run(args):
    prepare_environment()
    source = Source(args.source.resolve(strict=True))
    project = Project(args.project.resolve(strict=True))
    verify_identity(source.root, project.root, args.repo, expected_source=TEMPLATE)
    hub = Repository(args.repo, project.root)
    head = project.git("rev-parse", "HEAD")
    with project.baseline(head) as work:
        work.read(SETTINGS)
        branch, _ = read_github_settings(work.root / SETTINGS)
        check_default(hub, branch, head)
        version = latest_release(hub)
        base, target, changes = build_plan(source, work, version, allow_adopt=True)
        paths = changes.keys() - {LOCK}
        if not paths:
            print("无需更新，未写入远端")
            return
        project.check_baseline(work, head, changes)
    if args.dry_run:
        print(f"预览  {base.version} → {target.version}  {len(paths)} 个文件，未写入远端")
        return
    notify(hub, Task(target.version, target.commit), base.version, len(paths), head, branch)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", type=Path, required=True, help="含完整历史和标签的官方模板副本")
    parser.add_argument("--project", type=Path, required=True, help="下游默认分支副本")
    parser.add_argument("--repo", required=True, help="下游 OWNER/REPO")
    parser.add_argument("--dry-run", action="store_true", help="只读检查，有更新也不建单")
    try:
        run(parser.parse_args())
    except (KeyError, OSError, TypeError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"停止  {exc}") from exc
