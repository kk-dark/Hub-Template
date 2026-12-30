"""检查文档版本元数据、PR 递增和发布标签。需要 Python 3.11+。"""

import argparse
import json
import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STABLE = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")


def numbers(version):
    if not isinstance(version, str) or not STABLE.fullmatch(version):
        raise ValueError("文档版本必须是无前导零的 X.Y.Z 正式版本")
    return tuple(map(int, version.split(".")))


def check_increment(current, previous, tags):
    baseline = numbers(previous)
    for tag in tags:
        if tag.startswith("v") and STABLE.fullmatch(tag[1:]):
            baseline = max(baseline, numbers(tag[1:]))
    major, minor, patch = baseline
    if numbers(current) not in {
        (major + 1, 0, 0), (major, minor + 1, 0), (major, minor, patch + 1),
    }:
        raise ValueError(f"须从 {major}.{minor}.{patch} 递增一次主、次或修订版本，实际为 {current}")


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, encoding="utf-8").strip()


def read_metadata(root, revision=None):
    """读取工作区或指定提交中的版本元数据。"""
    def read(path):
        if revision is None:
            return (root / path).read_text(encoding="utf-8-sig")
        return git(root, "show", f"{revision}:{path}").lstrip("\ufeff")

    settings = tomllib.loads(read("docs/project/settings.toml"))
    release = settings.get("release")
    if not isinstance(release, dict):
        raise ValueError("缺少 [release] 配置")
    enabled = release.get("version_docs")
    if type(enabled) is not bool:
        raise ValueError("release.version_docs 应为布尔值")
    if not enabled:
        return enabled, None

    package = json.loads(read("package.json"))
    current = package["version"]
    lock = json.loads(read("package-lock.json"))
    if current != lock["version"] or current != lock["packages"][""]["version"]:
        raise ValueError("package.json 与 package-lock.json 的根版本不一致")
    return enabled, current


def check_version(root, base=None, tag=None, commit=None):
    metadata_revision = None
    if commit is not None:
        if not tag:
            raise ValueError("--commit 必须与 --tag 一起使用")
        try:
            tagged_commit = git(
                root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"refs/tags/{tag}^{{commit}}"
            )
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"标签 {tag} 不存在或无法解析") from exc
        try:
            requested_commit = git(
                root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{commit}^{{commit}}"
            )
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"提交 {commit} 不存在或无法解析") from exc
        if tagged_commit != requested_commit:
            raise ValueError(f"{tag} 未指向经核验的合并提交 {commit}")
        metadata_revision = tagged_commit

    enabled, current = read_metadata(root, metadata_revision)
    if not enabled:
        if tag is not None or commit is not None:
            raise ValueError("release.version_docs 为 false，禁止执行模板版本发布")
        return "SKIP  项目独立管理产品版本"

    numbers(current)
    expected = f"v{current}"
    if tag is not None and tag != expected:
        raise ValueError(f"发布标签应为 {expected}，实际为 {tag}")
    if base is not None:
        sha = git(root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}")
        previous = json.loads(git(root, "show", f"{sha}:package.json"))["version"]
        tags = git(root, "tag", "--merged", sha).splitlines()
        all_tags = git(root, "tag", "--list").splitlines()
        if expected in all_tags:
            raise ValueError(f"标签 {expected} 已被占用")
        check_increment(current, previous, tags)
    return f"PASS  文档版本 {expected}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--base", help="对比 PR 目标提交和已有正式标签")
    mode.add_argument("--tag", help="预检标签名，配合 --commit 核验实际 Git 标签")
    parser.add_argument("--commit", help="要求发布标签指向已核验的合并提交")
    args = parser.parse_args()
    try:
        print(check_version(ROOT, args.base, args.tag, args.commit))
    except (KeyError, OSError, TypeError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"FAIL  请核对文档版本设置、元数据和 Git 基线，{exc}") from exc
