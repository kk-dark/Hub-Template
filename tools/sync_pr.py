"""由协调者在指定下游仓库准备、提交或合并一次模板更新。"""

import argparse
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_pr import read_github_settings
from check_version import check_version
from sync_github import GitHub, Task, require
from sync_identity import verify_identity
from sync_merge import normalize
from sync_template import LOCK, SETTINGS, Source, Workspace, build_plan, load_baseline, read_settings


class Project:
    def __init__(self, root):
        self.root = root

    def git(self, *args, env=None):
        return subprocess.run(["git", *args], cwd=self.root, env=env or os.environ, check=True,
                              stdout=subprocess.PIPE, encoding="utf-8").stdout.strip()

    def remote_head(self, branch):
        ref = "refs/heads/" + branch
        try:
            row = self.git("ls-remote", "--exit-code", "origin", ref)
        except subprocess.CalledProcessError as exc:
            if exc.returncode == 2:
                return None
            raise
        sha, name = row.split()
        require(name == ref, "下游远端分支名不符")
        return sha

    def clean(self):
        return not self.git("status", "--porcelain", "--untracked-files=all")

    def changed_paths(self, *revisions):
        entries = self.git("diff", "--raw", "--no-renames", "-z", *revisions).split("\0")
        paths = set()
        for header, path in zip(entries[::2], entries[1::2]):
            old, new = header[1:].split()[:2]
            require({old, new} <= {"000000", "100644"}, f"不支持的文件模式 {path}")
            paths.add(path)
        return paths

    def check_baseline(self, work, base_sha, changes):
        metadata = set()
        release = read_settings(work.read(SETTINGS)).get("release")
        if isinstance(release, dict) and release.get("version_docs") is True:
            metadata = {"package.json", "package-lock.json"}
            for name in metadata:
                work.read(name)  # 先核对链接和文件类型，再交给版本检查读取内容。
        for entry in self.git("ls-tree", "-rz", base_sha).split("\0"):
            if entry:
                info, name = entry.split("\t", 1)
                if name in changes or name in metadata:
                    require(info.startswith("100644 "), f"下游基线含不支持的文件模式 {name}")
        check_version(work.root)
        return metadata

    def prepare(self, hub, task, base_sha, work, changes, metadata, pr):
        branch = task.branch
        current = self.git("branch", "--show-current")
        require(current in (hub.base, branch), "请先保存其他任务并切回下游默认分支")
        local = self.git("branch", "--list", branch, "--format=%(objectname)")
        remote = self.remote_head(branch)
        fresh = not (local or remote or pr)
        if current == hub.base:
            require(self.clean(), "下游默认分支工作区不干净")
            self.git("merge-base", "--is-ancestor", "HEAD", base_sha)
            self.git("merge", "--no-overwrite-ignore", "--ff-only", base_sha)
        if fresh:
            # 也要保护被 .gitignore 隐藏的本地定制。
            live = Workspace(self.root)
            for name in changes:
                require(normalize(live.read(name)) == normalize(work.read(name)), f"下游文件与基线不符 {name}")
        issue = hub.issue(task, create=fresh)
        if pr:
            task.validate_pr(pr, issue)
            require(pr["headRefOid"] == remote and pr["baseRefOid"] == base_sha, "远端分支与 PR 不符")
        if remote:
            self.git("fetch", "--no-tags", "--refmap=", "origin", "refs/heads/" + branch)
            require(self.git("rev-parse", "FETCH_HEAD") == remote, "远端同步分支已变化")
        if current != branch:
            if local:
                self.git("switch", "--no-overwrite-ignore", branch)
            else:
                self.git("switch", "--no-overwrite-ignore", "-c", branch, remote or base_sha)
        self.git("merge-base", "--is-ancestor", base_sha, "HEAD")
        head = self.git("rev-parse", "HEAD")
        if head != base_sha:
            if remote:
                self.git("merge-base", "--is-ancestor", remote, head)
            self.validate(task, base_sha, head, work, changes, metadata)
            print(f"复用已提交的同步分支  {branch}  请重新验证后提交 PR")
            return
        require(not remote and not pr, "本地分支落后于远端，请先核对")
        # 支持中途仅写入或暂存了部分计划。任何额外修改都交给协调者处理。
        dirty = self.git("diff", "--no-renames", "--name-only", "-z", "HEAD")
        untracked = self.git("ls-files", "-z", "--others", "--exclude-standard")
        for names in (dirty, untracked):
            require(set(names.split("\0")) - {""} <= changes.keys(), "存在同步计划之外的本地改动")
        staged = self.changed_paths("--cached")
        if staged:
            require(staged <= changes.keys(), "存在同步计划之外的暂存改动")
            with self.baseline(self.git("write-tree")) as index:
                for name in staged:
                    require(normalize(index.read(name)) == normalize(changes[name]), f"暂存区另有改动 {name}")
        live = Workspace(self.root)
        pending = {}
        for name, content in changes.items():
            actual = live.read(name)
            if normalize(actual) != normalize(content):
                require(normalize(actual) == normalize(work.read(name)), f"下游已有其他改动 {name}")
                pending[name] = content
        live.apply(pending)
        remaining = changes.keys() - staged
        if remaining:
            self.git("add", "-A", "--", *sorted(remaining))
        self.git("diff", "--cached", "--check")
        print(f"已准备  {branch}  关联 #{issue}  请检查暂存差异并按下游规范验证和提交")

    def validate(self, task, base_sha, sha, work, changes, metadata):
        require(sha == self.git("rev-parse", "HEAD") and self.git("branch", "--show-current") == task.branch
                and self.clean(), "请在干净的同步分支重新验证，并提供最新完整 SHA")
        self.git("merge-base", "--is-ancestor", base_sha, sha)
        self.git("diff", "--check", base_sha, sha)
        paths = self.changed_paths(base_sha, sha)
        require(paths == changes.keys() | metadata, "提交范围与同步计划不符，请检查文件、锁和文档版本")
        # 合入最新默认分支时，排除直接继承自该分支的修改，仍检查合并时额外引入的文件。
        history = self.git("log", "--format=", "--name-only", "--no-renames", "--diff-merges=combined",
                           "-z", f"{base_sha}..{sha}")
        require(set(history.split("\0")) - {""} <= paths, "提交历史含计划外文件，停止推送")
        with self.baseline(sha) as result:
            for name, content in changes.items():
                require(normalize(result.read(name)) == normalize(content), f"提交偏离已核实的计划 {name}")
            for name in metadata:
                before, after = (json.loads(w.read(name)) for w in (work, result))
                before["version"] = after["version"]
                if name == "package-lock.json":
                    before["packages"][""]["version"] = after["packages"][""]["version"]
                require(before == after, f"版本之外的包元数据有变化 {name}")
        print(check_version(self.root, base_sha))
        return self.git("diff", "--stat", "--stat-count=50", base_sha, sha)

    def push(self, task, sha, pr):
        current = self.remote_head(task.branch)
        if current != sha:
            require(not pr or pr["headRefOid"] == current, "远端工作分支与 PR 不符")
            if current:
                self.git("merge-base", "--is-ancestor", current, sha)
            self.git("push", "--no-follow-tags", "origin", f"{sha}:refs/heads/{task.branch}")
            require(self.remote_head(task.branch) == sha, "推送的 SHA 尚未核实")

    def fetch_base(self, base):
        self.git("fetch", "--tags", "--refmap=", "origin", f"refs/heads/{base}")
        return self.git("rev-parse", "FETCH_HEAD")

    def confirm_merge(self, source, hub, task, pr, base_sha, expected_sha):
        head, merged = pr["headRefOid"], pr["mergeCommit"]["oid"]
        require(not expected_sha or expected_sha == head, "合并的源 SHA 不符")
        hub.confirm_closed(task, pr)
        self.git("merge-base", "--is-ancestor", merged, base_sha)
        parent = self.git("show", "-s", "--format=%P", merged)
        task.check_evidence(pr, parent, head)
        # 新副本可能没有已删除工作分支的提交，按 GitHub 的 PR 引用只读找回。
        try:
            self.git("cat-file", "-e", f"{head}^{{commit}}")
        except subprocess.CalledProcessError:
            self.git("fetch", "--no-tags", "--refmap=", "origin", f"refs/pull/{pr['number']}/head")
        require(self.git("rev-parse", f"{merged}^{{tree}}") == self.git("rev-parse", f"{head}^{{tree}}"),
                "合并内容与审查提交不符")
        locked, _ = load_baseline(source, self.git("show", f"{merged}:{LOCK}"))
        require(locked.version == task.version and locked.commit == task.commit, "合并后的模板锁不符")
        if merged != base_sha:
            with self.baseline(base_sha) as current:
                require(current.read(LOCK) is not None, "当前默认分支缺少模板锁，请核对后续回滚")
                _, _, changes = build_plan(source, current, task.version)
                require(not changes, "当前默认分支与历史同步结果不同，请核对后续变更")
        require(self.remote_head(task.branch) is None, "等待 GitHub 自动删除远端工作分支")
        current = self.git("branch", "--show-current")
        if current == task.branch and self.clean() and self.git("rev-parse", "HEAD") == head:
            self.git("switch", "--no-overwrite-ignore", hub.base)
            current = hub.base
        if current == hub.base and self.clean():
            self.git("merge", "--no-overwrite-ignore", "--ff-only", base_sha)
        else:
            print("本地工作区或分支已变化，保留现场，未同步默认分支")
        print(f"已核验  {pr['url']}  合并提交 {merged}  模板 {task.version}  远端工作分支已删除")

    @contextmanager
    def baseline(self, sha):
        """在独立索引中还原目标分支，工作分支上已有的新锁不影响重试判断。"""
        with TemporaryDirectory(prefix="hub-base-") as directory:
            root = Path(directory) / "project"
            root.mkdir()
            env = dict(os.environ, GIT_INDEX_FILE=str(Path(directory) / "index"), GIT_WORK_TREE=str(root))
            self.git("read-tree", sha, env=env)
            self.git("checkout-index", "--all", "--prefix=" + root.as_posix() + "/", env=env)
            yield Workspace(root)


def prepare_environment():
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_NAMESPACE",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GH_REPO"):
        os.environ.pop(key, None)
    os.environ.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0",
                      GIT_NO_REPLACE_OBJECTS="1", GIT_LITERAL_PATHSPECS="1")


def run(args):
    prepare_environment()
    source = Source(args.source.resolve(strict=True))
    project = Project(args.project.resolve(strict=True))
    verify_identity(source.root, project.root, args.repo)
    target = source.release(args.version)
    task = Task(target.version, target.commit)
    hub = GitHub(args.repo, project.root)
    require(hub.base != task.branch, "同步分支不能是默认分支")
    project.git("check-ref-format", "--branch", hub.base)
    base_sha = project.fetch_base(hub.base)
    pr = hub.find_pr(task.branch)
    if pr and pr["state"] == "MERGED":
        project.confirm_merge(source, hub, task, pr, base_sha, args.sha)
        return
    with project.baseline(base_sha) as work:
        work.read(SETTINGS)
        require(read_github_settings(work.root / SETTINGS)[0] == hub.base, "下游默认分支与项目设置不一致")
        base, release, changes = build_plan(source, work, target.version, allow_adopt=True,
                                           from_version=args.from_version)
        require(target.commit == release.commit, "模板标签发生变化")
        if not changes.keys() - {LOCK}:
            require(not pr, "已有 PR 与当前计划不符，请复核")
            print("无需更新，未写入远端")
            return
        metadata = project.check_baseline(work, base_sha, changes)
        hub.check_policy()
        if args.action == "prepare":
            project.prepare(hub, task, base_sha, work, changes, metadata, pr)
            return
        diff = project.validate(task, base_sha, args.sha, work, changes, metadata)
        issue = hub.issue(task)
        if pr:
            task.validate_pr(pr, issue)
            require(pr["baseRefOid"] == base_sha, "下游默认分支已变化，请重新汇合")
        if args.action == "publish":
            body = task.report(issue, base_sha, args.sha, base.version, diff, args.notes, args.validation)
            verify_identity(source.root, project.root, args.repo)
            project.push(task, args.sha, pr)
            hub.publish(task, pr, issue, base_sha, args.sha, body)
            return
        require(project.remote_head(task.branch) == args.sha, "远端工作分支与验证提交不符")
        merged = hub.finish(task, pr, issue, base_sha, args.sha, work.root / SETTINGS, args.review)
        project.confirm_merge(source, hub, task, merged, project.fetch_base(hub.base), args.sha)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("prepare", "publish", "finish"))
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--repo", required=True, help="预期的下游 OWNER/REPO")
    parser.add_argument("--version", required=True, help="目标正式标签")
    parser.add_argument("--from-version", help="首次接入时已核实的基线标签")
    parser.add_argument("--sha", help="本次验证或审查对应的下游完整提交 SHA")
    parser.add_argument("--validation", default="", help="实际验证命令和结果")
    parser.add_argument("--notes", default="", help="项目补充与兼容性说明")
    parser.add_argument("--review", default="", help="协调者核对最新提交后的自审结论")
    try:
        run(parser.parse_args())
    except (KeyError, OSError, TypeError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"停止  {exc}") from exc
