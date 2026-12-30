"""三方合并单个模板文件，调用方负责路径和写入。"""

import subprocess
from difflib import SequenceMatcher
from pathlib import Path
from tempfile import TemporaryDirectory


def normalize(data: bytes | None) -> tuple[bytes | None, bool]:
    """只统一 UTF-8 文本的行尾，返回比较内容和二进制标志。"""
    if data is None:
        return None, False
    if b"\0" in data:
        return data, True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return data, True
    return data.replace(b"\r\n", b"\n"), False


def _local_endings(local: bytes, merged: bytes) -> bytes:
    if b"\r\n" not in local:
        return merged
    if local.count(b"\r\n") == local.count(b"\n"):
        return merged.replace(b"\n", b"\r\n")

    # 混合行尾时按原行恢复，新增行沿用前一行的风格。
    original = local.splitlines(keepends=True)
    normalized = local.replace(b"\r\n", b"\n").splitlines(keepends=True)
    lines = merged.splitlines(keepends=True)
    for op, i, j, start, end in SequenceMatcher(None, normalized, lines).get_opcodes():
        if op == "insert":
            i = max(i - 1, 0)
            j = i + 1
        for index in range(start, end):
            previous = original[min(i + index - start, j - 1)]
            if previous.endswith(b"\r\n"):
                lines[index] = lines[index].replace(b"\n", b"\r\n")
    return b"".join(lines)


def _merge_text(base: bytes, local: bytes, target: bytes) -> bytes:
    try:
        with TemporaryDirectory(prefix="hub-merge-") as directory:
            for name, data in (("local", local), ("base", base), ("target", target)):
                (Path(directory) / name).write_bytes(data)
            result = subprocess.run(
                ["git", "merge-file", "-p", "local", "base", "target"],
                cwd=directory, capture_output=True,
            )
    except OSError as exc:
        raise ValueError(f"无法执行 git merge-file：{exc}") from exc
    if result.returncode == 0:
        return result.stdout
    # 正数 1 到 127 表示冲突数，此时 stdout 包含冲突标记，不能交给调用方。
    if 1 <= result.returncode <= 127:
        raise ValueError("本地和模板修改重叠，存在文本冲突")
    reason = result.stderr.decode("utf-8", errors="replace").strip()
    raise ValueError(f"git merge-file 失败（{result.returncode}）：{reason}")


def merge_content(base: bytes | None, local: bytes | None, target: bytes | None) -> bytes | None:
    """返回合并后的文件，None 表示缺失或删除，无法安全合并时抛出 ValueError。"""
    if target == base or local == target:
        return local
    before, base_binary = normalize(base)
    ours, local_binary = normalize(local)
    theirs, target_binary = normalize(target)
    if theirs == before or ours == theirs:
        return local
    if ours == before:
        if local is None or theirs is None or local_binary or target_binary or b"\n" not in local:
            return target
        return _local_endings(local, theirs)
    if before is None:
        raise ValueError("本地和模板新增了不同内容的同名文件")
    if ours is None:
        raise ValueError("本地删除了模板已修改的文件")
    if theirs is None:
        raise ValueError("模板删除了本地已修改的文件")
    if base_binary or local_binary or target_binary:
        raise ValueError("二进制或非 UTF-8 文件发生冲突，无法自动合并")
    return _local_endings(local, _merge_text(before, ours, theirs))
