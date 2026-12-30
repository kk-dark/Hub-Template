"""只读快照和可恢复的本地文件写入。"""

import os
import re
import stat
from pathlib import Path
from tempfile import NamedTemporaryFile


def project_path(root, name):
    """逐段检查 Git 路径，避免通过链接、目录联接或跨平台别名写到其他位置。"""
    path = root
    for part in name.split("/"):
        if (not part or not part.isprintable() or part.endswith((" ", "."))
                or re.search(r'[<>:"\\|?*]', part) or part.casefold() == ".git"
                or re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", part.split(".")[0], re.I)):
            raise ValueError(f"项目文件路径无效 {name!r}")
        path /= part
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError(f"拒绝经过链接或目录联接 {name}")
    return path


def snapshot(path):
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None, None
    if not stat.S_ISREG(mode):
        raise ValueError(f"需要普通文件 {path}")
    return path.read_bytes(), stat.S_IMODE(mode)


def replace_file(path, content, mode):
    if content is None:
        path.unlink()
        return
    handle = NamedTemporaryFile(dir=path.parent, delete=False)
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(content)
        if mode is not None:
            temporary.chmod(mode)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class Workspace:
    def __init__(self, root):
        self.root = root
        self.original = {}
        self.names = {}

    def read(self, name):
        if name not in self.original:
            previous = self.names.setdefault(name.casefold(), name)
            if previous != name:
                raise ValueError(f"路径大小写冲突 {previous} 与 {name}")
            self.original[name] = snapshot(project_path(self.root, name))
        return self.original[name][0]

    def verify(self, name):
        path = project_path(self.root, name)
        if snapshot(path) != self.original[name]:
            raise ValueError(f"计划生成后文件已变化，请重新预览 {name}")
        return path

    def apply(self, changes):
        """按计划顺序写入，调用者最后放入锁。失败时逆序恢复本次写入。"""
        for name in self.original:
            self.verify(name)
        written = []
        created = []
        try:
            for name, content in changes.items():
                path = self.verify(name)
                for parent in reversed(path.parents):
                    if parent.is_relative_to(self.root) and not parent.exists():
                        parent.mkdir()
                        created.append(parent)
                replace_file(path, content, self.original[name][1])
                written.append(name)
        except BaseException as error:
            failed = []
            for name in reversed(written):
                try:
                    path = project_path(self.root, name)
                    if snapshot(path)[0] != changes[name]:
                        raise ValueError("写入后被其他进程修改")
                    replace_file(path, *self.original[name])
                except (ValueError, OSError):
                    failed.append(name)
            for directory in reversed(created):
                try:
                    directory.rmdir()
                except OSError:
                    failed.append(str(directory))
            if failed:
                raise OSError(f"写入中断，请从项目备份恢复 {failed}") from error
            raise
