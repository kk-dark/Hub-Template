"""从本地 Git 正式标签接入、检查、预览或更新项目模板。需要 Python 3.11+。"""

import argparse
import difflib
import json
import sys
import tomllib
from pathlib import Path

# 隔离模式下只从工具自身目录加载相邻模块，检查和预览期间不生成缓存。
TOOLS = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(TOOLS))
from check_pr import read_github_settings
from check_stack import BASELINE, PROJECT_DOCS, SETTINGS, check_cpp_standard, enabled_stacks
from sync_merge import merge_content, normalize
from sync_source import Release, Source, version_key
from sync_workspace import Workspace

LOCK = ".hub-template.lock.json"


def encode_lock(record):
    return (json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()


def read_settings(data):
    if data is None:
        return {}
    try:
        return tomllib.loads(data.decode("utf-8-sig"))
    except ValueError as exc:
        raise ValueError(f"{SETTINGS} 配置格式错误，{exc}") from exc


def identify(source, work, stacks, version=None, *, option="adopt --version"):
    """先核实指定的接入版本。自动识别时，同一版本须解释其他候选的全部匹配证据。"""
    if version is not None:
        base = source.release(version)
        if not base.files(stacks):
            raise ValueError("指定版本中没有可接入的模板文件")
        return base
    candidates = []
    evidence = set()
    for tag in source.tags:
        release = source.release(tag)
        files = release.files(stacks)
        blobs = source.blobs(files.values())
        matches = {name for name, oid in files.items()
                   if normalize(work.read(name)) == normalize(blobs[oid])}
        evidence.update(matches)
        candidates.append((release, matches))
        different = sorted(name for name in files.keys() - matches if work.read(name) is not None)
        print(f"候选 {tag}  一致 {len(matches)}/{len(files)}  本地差异 {', '.join(different) or '无'}")
    best = [release for release, matches in candidates if matches == evidence]
    if len(evidence) < 2 or len(best) != 1:
        raise ValueError(f"历史来源不确定，未写入。核实基线后用 {option} vX.Y.Z 指定")
    return best[0]


def load_baseline(source, raw):
    record = json.loads(raw)
    if not isinstance(record, dict) or record.get("format") != 1:
        raise ValueError(f"{LOCK} 格式不支持")
    stacks = enabled_stacks({"stacks": {"enabled": record.get("stacks")}})
    base = source.release(record.get("version"))
    if record != base.lock(stacks):
        raise ValueError(f"{LOCK} 与模板来源、标签提交或文件基线不符，停止同步")
    return base, stacks


def missing_keys(expected, settings, prefix=""):
    for key, example in expected.items():
        name = prefix + key
        if name == "release.doxygen_pages":  # 未设置时按关闭处理。
            continue
        value = settings.get(key)
        if isinstance(example, dict):
            yield from missing_keys(example, value if isinstance(value, dict) else {}, name + ".")
        elif (type(value) is not type(example) or isinstance(value, str) and not value.strip()
              or name == "github.required_jobs" and not value):
            yield f"{SETTINGS}  {name}"


def requirements(source, target, settings, work, changes, stacks):
    """项目文件仅检查是否具备，配置参考目标版本的键和类型，不照搬示例值。"""
    if SETTINGS in target.tree:
        oid = target.tree[SETTINGS]
        expected = read_settings(source.blobs([oid])[oid])
        yield from missing_keys(expected, settings)
        if isinstance(expected.get("github"), dict) and "required_jobs" in expected["github"] and settings.get("github"):
            try:
                read_github_settings(work.root / SETTINGS)
            except ValueError as exc:
                yield str(exc)
        release = settings.get("release", {})
        if isinstance(release, dict) and "doxygen_pages" in release:
            if type(release["doxygen_pages"]) is not bool:
                yield "release.doxygen_pages 应为布尔值"
            elif release["doxygen_pages"] and "cpp" not in stacks:
                yield "release.doxygen_pages 需要启用 cpp"
    for name in (BASELINE, *PROJECT_DOCS):
        if name in target.tree and not (work.read(name) or b"").strip():
            yield name
    if "tools/check_stack.py" in target.tree or any(p.startswith("docs/stacks/") for p in target.tree):
        for stack in stacks:
            entry = f"docs/stacks/{stack}/README.md"
            content = changes[entry] if entry in changes else work.read(entry)
            if not (content or b"").strip():
                yield entry
    if "cpp" in stacks and "tools/check_stack.py" in target.tree and work.read(BASELINE):
        try:
            work.read(".clang-format")
            check_cpp_standard(work.root, work.read(BASELINE).decode("utf-8-sig"))
        except ValueError as exc:
            yield str(exc)


def preview(name, before, after):
    if normalize(before)[1] or normalize(after)[1]:
        print(f"  二进制文件 {name}")
        return
    diff = difflib.unified_diff(
        (before or b"").decode().splitlines(keepends=True),
        (after or b"").decode().splitlines(keepends=True),
        f"a/{name}" if before is not None else "/dev/null",
        f"b/{name}" if after is not None else "/dev/null",
    )
    for line in diff:
        print(line, end="" if line.endswith("\n") else "\n\\ 文件末尾无换行\n")


def plan(source, work, base, target, previous, stacks, show_diff):
    # 停用的模块原样留在项目。新启用模块按新增处理，不能吞掉同名本地文件。
    old = base.files(set(previous) & set(stacks))
    new = target.files(stacks)
    if not new:
        raise ValueError("目标版本中没有可同步的文件，请核实模板来源及版本")
    blobs = source.blobs(set(old.values()) | set(new.values()))
    moves = {}
    for name, dest in source.renames(base, target).items():
        if name in old and dest in new:
            moves[name] = dest
        elif name in old:
            # 目标已改由项目维护或移入未启用模块，不能据此删除原文件。
            print(f"退出同步范围，保留原路径  {name}")
            del old[name]
    changes = {}
    conflicts = []
    for name in sorted((old.keys() | new.keys()) - set(moves.values())):
        dest = moves.get(name, name)
        local = work.read(name)
        before = blobs.get(old.get(name))
        after = blobs.get(new.get(dest))
        try:
            if dest != name:
                if work.read(dest) is not None:
                    raise ValueError(f"改名目标已存在 {dest}")
                if local is None:
                    raise ValueError(f"本地已删除，模板改名为 {dest}")
                merged = merge_content(before, local, after)
                print(f"改名  {name} -> {dest}")
                changes[dest] = merged
                changes[name] = None
            else:
                merged = merge_content(before, local, after)
                if merged == local:
                    if normalize(local) != normalize(after):
                        print(f"保留本地差异  {name}")
                    continue
                action = "新增" if local is None else "删除" if merged is None else "更新"
                print(f"{action}  {name}")
                changes[name] = merged
        except ValueError as exc:
            conflicts.append(f"{name}  {exc}")
            if show_diff:
                preview(name, local, after)
    if show_diff:
        for name, content in changes.items():
            preview(name, work.read(name), content)
    return changes, conflicts


def build_plan(
    source: Source, work: Workspace, version: str | None, *,
    show_diff: bool = False, allow_adopt: bool = False, from_version: str | None = None,
) -> tuple[Release, Release, dict[str, bytes | None]]:
    """只读核对基线和目标，返回三方合并计划。首次接入时在内存中确定基线。"""
    settings = read_settings(work.read(SETTINGS))
    stacks = sorted(enabled_stacks(settings))
    raw = work.read(LOCK)
    if raw is None:
        if not allow_adopt:
            raise ValueError(f"缺少 {LOCK}，请先用 adopt 确定历史版本")
        base = identify(source, work, stacks, from_version, option="--from-version")
        previous = stacks
    else:
        base, previous = load_baseline(source, raw)
        if from_version is not None and from_version != base.version:
            raise ValueError(f"--from-version 必须与 {LOCK} 中的 {base.version} 一致")
    target = source.release(source.tags[-1] if version is None else version)
    if version_key(target.version) < version_key(base.version) or base.source != target.source:
        raise ValueError("目标版本低于基线或来源不同，回滚请同时恢复文件和锁")
    source.git("merge-base", "--is-ancestor", base.commit, target.commit)
    print(f"模板 {base.version} -> {target.version}  {target.commit}  启用模块 {stacks}")
    changes, conflicts = plan(source, work, base, target, previous, stacks, show_diff)
    missing = list(requirements(source, target, settings, work, changes, stacks))
    for item in missing:
        print(f"待补充  {item}")
    for item in conflicts:
        print(f"冲突  {item}")
    if missing or conflicts:
        raise ValueError("请补充项目信息或解决冲突后重试，本次未写入")
    if raw is None or target.version != base.version or stacks != previous:
        changes[LOCK] = encode_lock(target.lock(stacks))
        print(f"更新  {LOCK}")
    return base, target, changes


def sync(args):
    root = args.project.resolve(strict=True)
    repo = args.source.resolve(strict=True)
    if not root.is_dir() or root.is_relative_to(repo) or repo.is_relative_to(root):
        raise ValueError("请提供两个独立且不嵌套的模板与项目目录")
    source = Source(repo)
    work = Workspace(root)
    if args.command == "adopt":
        stacks = sorted(enabled_stacks(read_settings(work.read(SETTINGS))))
        if work.read(LOCK) is not None:
            raise ValueError(f"已存在 {LOCK}，请使用 check 核对版本")
        base = identify(source, work, stacks, args.version or None)
        work.apply({LOCK: encode_lock(base.lock(stacks))})
        print(f"已接入 {base.version}  {base.commit}  仅写入 {LOCK}")
        return

    _, _, changes = build_plan(source, work, args.version or None, show_diff=args.command == "preview")
    if not changes:
        print("无需更新")
    elif args.command == "update":
        work.apply(changes)
        print(f"已写入 {len(changes)} 个路径，请一并审查和提交")
    else:
        print(f"计划变更 {len(changes)} 个路径，未写入")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=("adopt", "check", "preview", "update"))
    parser.add_argument("--source", type=Path, default=TOOLS.parent, help="本地模板仓库，默认取工具所在仓库")
    parser.add_argument("--project", type=Path, required=True, help="独立下游项目目录")
    parser.add_argument("--version", help="接入基线或更新目标 vX.Y.Z，省略时自动识别基线或选择最新正式版")
    try:
        sync(parser.parse_args())
    except (OSError, ValueError) as exc:
        raise SystemExit(f"停止  {exc}") from exc
