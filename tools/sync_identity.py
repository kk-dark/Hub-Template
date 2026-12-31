"""离线核对模板与下游的 Git 工作区和 GitHub 仓库身份。"""

import os
import re
import subprocess
from pathlib import Path

SLUG = re.compile(r"[a-z0-9](?:[a-z0-9]|-(?=[a-z0-9])){0,38}/[a-z0-9_.-]{1,100}", re.ASCII | re.I)
GITHUB_URL = re.compile(
    r"(?:(?:https://|ssh://git@)(?i:github\.com)/|git@(?i:github\.com):)(.+?)(?i:\.git)?",
    re.ASCII,
)


def _slug(repo, error):
    if (not isinstance(repo, str) or not SLUG.fullmatch(repo)
            or repo.lower().endswith(("/.", "/..", ".git"))):
        raise ValueError(error)
    return repo.lower()


def _git(root, error, *args):
    # Git 诊断信息可能含有带凭证的地址，失败时只报告正在核对的项目。
    try:
        data = subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE, env=os.environ)
        return data.decode("utf-8").removesuffix("\n").split("\n")
    except (OSError, subprocess.CalledProcessError, UnicodeError):
        raise ValueError(error) from None


def _common_dir(root, role):
    error = f"请指定{role}的 Git 工作区根目录"
    paths = _git(root, error, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir")
    if len(paths) != 2 or not root.samefile(paths[0]):
        raise ValueError(error)
    return Path(paths[1])


def _destination(root, role, *options):
    direction = "push" if options else "fetch"
    error = f"请为{role} origin 配置唯一有效的 GitHub {direction} 地址"
    urls = _git(root, error, "remote", "get-url", *options, "--all", "origin")
    match = GITHUB_URL.fullmatch(urls[0]) if len(urls) == 1 else None
    if not match:
        raise ValueError(error)
    return _slug(match[1], error)


def _origin(root, role):
    # get-url 展开 insteadOf 和 pushInsteadOf，不能只看配置中的原始地址。
    fetch = _destination(root, role)
    if _destination(root, role, "--push") != fetch:
        raise ValueError(f"{role} origin 的 fetch 与 push 指向不同仓库")
    return fetch


def verify_identity(source: Path, project: Path, repo: str, *, expected_source=None) -> None:
    target = _slug(repo, "请提供有效的 GitHub 仓库名 OWNER/REPO")
    if target == "kk-dark/hub-template":
        raise ValueError("禁止将模板仓库作为下游写入目标")
    if source.is_relative_to(project) or project.is_relative_to(source):
        raise ValueError("请提供两个独立且不嵌套的模板与下游目录")
    try:
        if _common_dir(source, "模板").samefile(_common_dir(project, "下游")):
            raise ValueError("模板与下游共用 git-common-dir，请使用独立仓库")
    except OSError:
        raise ValueError("无法核对模板与下游 Git 目录") from None
    upstream = _origin(source, "模板")
    if expected_source and upstream != expected_source.lower():
        raise ValueError("模板 origin 与正式发布仓库不一致")
    if upstream == target:
        raise ValueError("禁止将模板仓库作为下游写入目标")
    if _origin(project, "下游") != target:
        raise ValueError("下游 origin 与指定仓库不一致")
    error = "下游 origin 不支持 mirror 推送"
    if _git(project, error, "config", "--type=bool", "--default=false", "--get", "remote.origin.mirror") != ["false"]:
        raise ValueError(error)
