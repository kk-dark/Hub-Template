"""只读取本地模板正式标签、目录树和文件对象，不检出分支。"""

import io
import os
import re
import subprocess
from dataclasses import dataclass

STABLE = re.compile(r"v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
COMMON = {
    "AGENTS.md", "CONTRIBUTING.md", "VERSIONING.md", "docs/template.md",
    "docs/template-sync.md", "docs/adr.md", "docs/branching-guidelines.md",
    "docs/commit-and-pr-examples.md", "docs/changelog-template.md", "docs/git-cliff.md",
}


def managed(name, stacks):
    if name in COMMON or name.startswith(("tools/", "test/tools/", "docs/diagrams/")):
        return True
    if re.fullmatch(r"docs/agent-[^/]+\.md", name):
        return True
    # v1.x 的技术规范尚未按模块分目录。
    legacy = re.fullmatch(r"docs/(cpp|qt|cmake)-[^/]+\.md", name)
    if legacy:
        return legacy[1] in stacks
    if name == "docs/doxygen.md":
        return "cpp" in stacks
    return name.startswith("docs/stacks/") and name.split("/", 3)[2] in stacks


def version_key(tag):
    return tuple(map(int, tag[1:].split(".")))


@dataclass
class Release:
    version: str
    commit: str
    source: str
    tree: dict[str, str]
    unsupported: set[str]

    def files(self, stacks):
        for name in sorted(self.unsupported):
            if managed(name, stacks):
                raise ValueError(f"仅同步普通非可执行文件，请单独核对 {name}")
        return {name: oid for name, oid in self.tree.items() if managed(name, stacks)}

    def lock(self, stacks):
        return {
            "format": 1, "source": self.source, "version": self.version, "commit": self.commit,
            "stacks": stacks, "files": self.files(stacks),
        }


class Source:
    def __init__(self, root):
        self.root = root
        if not (root / ".git").exists() or self.git("rev-parse", "--show-prefix").strip():
            raise ValueError(f"请指定本地模板 Git 工作区根目录 {root}")
        if self.git("rev-parse", "--is-shallow-repository").strip() != b"false":
            raise ValueError("模板历史不完整，请使用含历史标签的完整副本")
        tags = self.git("tag", "--list", "v*").decode().splitlines()
        self.tags = sorted((tag for tag in tags if STABLE.fullmatch(tag)), key=version_key)
        if not self.tags:
            raise ValueError("模板仓库没有 vX.Y.Z 正式标签")

    def git(self, *args, data=None):
        env = os.environ.copy()
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
            env.pop(key, None)
        env.update(GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
        result = subprocess.run(
            ["git", *args], cwd=self.root, input=data, capture_output=True, env=env,
        )
        if result.returncode:
            detail = result.stderr.decode(errors="replace").strip()
            raise ValueError(f"读取本地模板失败，git {args[0]} {detail}")
        return result.stdout

    def release(self, tag):
        if tag not in self.tags:
            raise ValueError(f"未找到正式版本 {tag}，请核对本地标签")
        commit = self.git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}").decode().strip()
        roots = self.git("rev-list", "--max-parents=0", commit).decode().splitlines()
        # 不把电脑路径、凭据或远端地址写入下游仓库。
        source = "git:" + ",".join(sorted(roots))
        tree, unsupported = {}, set()
        for record in self.git("ls-tree", "-rz", commit).split(b"\0"):
            if not record:
                continue
            meta, path = record.split(b"\t", 1)
            mode, kind, oid = meta.decode().split()
            name = path.decode()
            if kind != "blob" or mode != "100644":
                unsupported.add(name)
            else:
                tree[name] = oid
        return Release(tag, commit, source, tree, unsupported)

    def blobs(self, ids):
        ids = sorted(set(ids))
        if not ids:
            return {}
        stream = io.BytesIO(self.git("cat-file", "--batch", data="".join(f"{i}\n" for i in ids).encode()))
        result = {}
        for oid in ids:
            header = stream.readline().decode().split()
            if len(header) != 3 or header[:2] != [oid, "blob"]:
                raise ValueError(f"缺少模板文件对象 {oid}")
            result[oid] = stream.read(int(header[2]))
            if stream.read(1) != b"\n":
                raise ValueError(f"模板文件对象不完整 {oid}")
        return result

    def renames(self, base, target):
        data = self.git("diff-tree", "--no-commit-id", "--no-ext-diff", "--no-textconv",
                        "-r", "-M", "--name-status", "-z", base.commit, target.commit)
        paths = iter(data.decode().split("\0"))
        renamed = {}
        for status in paths:
            if status:
                old = next(paths)
                if status.startswith("R"):
                    renamed[old] = next(paths)
        return renamed
