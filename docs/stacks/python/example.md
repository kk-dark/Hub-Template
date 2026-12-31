# 计算所需批次的示例

一个导入任务按固定容量分批处理记录。空任务需要零批，最后不足一批的记录单独计一批。调用方负责把输入解析为整数，函数检查数值范围。

```pycon
>>> def count_batches(total: int, capacity: int) -> int:
...     """返回处理 total 条记录所需的批数。总数为负或容量非正时抛出 ValueError。"""
...     if total < 0:
...         raise ValueError("记录数不能为负")
...     if capacity <= 0:
...         raise ValueError("每批容量必须大于零")
...     full, remainder = divmod(total, capacity)
...     return full + int(remainder != 0)

```

用具体结果验证空任务、恰好装满、需要额外一批和两种非法输入。

```pycon
>>> count_batches(0, 4)
0
>>> count_batches(8, 4)
2
>>> count_batches(9, 4)
3
>>> count_batches(-1, 4)
Traceback (most recent call last):
    ...
ValueError: 记录数不能为负
>>> count_batches(1, 0)
Traceback (most recent call last):
    ...
ValueError: 每批容量必须大于零

```

在项目根目录运行本页示例。

```powershell
python -X utf8 -I -m doctest -v docs/stacks/python/example.md
# 直接执行本页代码并核对返回值和异常，确保示例与约定一致。
```
