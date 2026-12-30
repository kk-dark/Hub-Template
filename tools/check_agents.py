"""离线检查 Codex 角色、ADR、协作文档及状态图。需要 Python 3.11+。"""

import os
import re
import tomllib
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
CODEX = ROOT / ".codex"


def read(path):
    return path.read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_effort(config, source):
    if "model_reasoning_effort" in config:
        effort = config["model_reasoning_effort"]
        require(isinstance(effort, str) and effort and not any(c.isspace() for c in effort),
                f"{source} 的 model_reasoning_effort 应为非空且不含空白的字符串")


def check_roles(codex=CODEX):
    config = tomllib.loads(read(codex / "config.toml"))
    check_effort(config, "config.toml")
    agents = config.get("agents")
    require(isinstance(agents, dict), "缺少有效的 [agents] 配置")
    require(agents.get("enabled") is True, "项目未启用子 Agent")
    limit = agents.get("max_concurrent_threads_per_session")
    require(type(limit) is int and limit > 0, "每个会话的并发上限应为正整数")
    roles = {p.stem for p in (codex / "agents").glob("*.toml")}
    registered = {k for k, v in agents.items() if isinstance(v, dict)}
    required = {"implementer", "verifier", "reviewer", "researcher"}
    missing = (required - roles) | (roles ^ registered)
    require(not missing, f"角色文件和注册项不匹配，检查 {sorted(missing)}")
    for name in sorted(roles):
        relative = f"agents/{name}.toml"
        require(agents[name].get("config_file") == relative, f"{name} 的 config_file 错误")
        role = tomllib.loads(read(codex / relative))
        require(role.get("name") == name, f"{relative} 的名称与注册名不符")
        for key in ("description", "developer_instructions"):
            require(isinstance(role.get(key), str) and role[key].strip(), f"{relative} 缺少 {key}")
        check_effort(role, relative)
    print(f"PASS  {len(roles)} 个角色，配置并发上限 {limit}")


def check_decisions():
    decisions = sorted((DOCS / "adr").glob("*.md"))
    numbers = set()
    for path in decisions:
        require(re.fullmatch(r"[0-9]{4}-[a-z0-9]+(?:-[a-z0-9]+)*\.md", path.name), f"ADR 文件名不规范 {path.name}")
        number = path.name[:4]
        require(number not in numbers and number != "0000", f"ADR 编号重复或无效 {number}")
        numbers.add(number)

        text = read(path)
        require(text.startswith(f"# ADR-{number} "), f"ADR 标题与编号不一致 {path.name}")
        statuses = re.findall(r"^- 状态：(.+)$", text, re.M)
        valid = {"Proposed", "Accepted", "Rejected", "Superseded"}
        require(len(statuses) == 1 and statuses[0] in valid, f"ADR 状态无效 {path.name}")
        require(re.search(r"^- 关联 Issue：.*#[1-9]\d*", text, re.M), f"{path.name} 缺少 Issue")
        require(re.search(r"^- 关联 PR：.+", text, re.M), f"{path.name} 缺少 PR 或待关联标记")
        for section in ("背景与问题", "决策", "候选方案", "影响", "验证与迁移"):
            require(f"\n## {section}\n" in text, f"{path.name} 缺少 {section}")
    print(f"PASS  {len(numbers)} 项独立 ADR")


def check_links(root=ROOT):
    root = root.resolve()
    documents = [root / name for name in ("AGENTS.md", "README.md", "CONTRIBUTING.md", "VERSIONING.md")]
    docs = root / "docs"
    for folder, directories, files in os.walk(docs):
        if Path(folder) == docs and "api" in directories:
            directories.remove("api")
        documents.extend(Path(folder) / name for name in files if name.lower().endswith(".md"))
    count = 0
    for path in sorted(documents):
        prose = re.sub(r"^```.*?^```[ \t]*$", "", read(path), flags=re.M | re.S)
        for target in re.findall(r"\]\(([^)\s]+)\)", prose):
            url = urlsplit(target)
            if url.scheme or url.netloc or not url.path:
                continue
            file = (path.parent / unquote(url.path)).resolve()
            require(file.is_relative_to(root) and file.exists(),
                    f"{path.relative_to(root).as_posix()} 的本地链接无效 {target}")
            count += 1
    print(f"PASS  {count} 个本地文件链接")


def check_transitions():
    workflow = read(DOCS / "agent-workflow.md")
    graphs = re.findall(r"```mermaid\n(.*?)\n```", workflow, re.S)
    sources = [read(DOCS / "diagrams" / f"{name}.mmd").strip() for name in ("plan", "work", "deliver")]
    require(graphs == sources, "工作流中的 Mermaid 代码与 docs/diagrams/ 源文件不一致")
    require("[*] --> 需求" in graphs[0], "缺少状态机入口")
    edges = set()
    for graph in graphs:
        labels = {key: label for label, key in re.findall(r'state "([^"]+)" as (\w+)', graph)}
        labels["[*]"] = "结束"
        for source, target in re.findall(r"^\s*(\S+) --> ([^\s:]+)", graph, re.M):
            if source == "[*]":
                continue
            edges.add((labels.get(source, source), labels.get(target, target)))

    table = workflow.split("### 节点交接表\n", 1)[-1].split("\n## ", 1)[0]
    rows = set()
    for line in table.splitlines():
        if line.startswith("| ") and "→" in line:
            state, inputs, success, failure = (cell.strip() for cell in line.strip("|").split("|"))
            require(all((state, inputs, success, failure)), f"节点交接信息不完整 {state}")
            rows.update((state, dest) for dest in re.findall(r"→\s*(\w+)", success + " " + failure))
    require(rows == edges, f"状态图与交接表差异 {sorted(rows ^ edges)}")
    critical = {
        ("方案", "ADR"), ("ADR", "等待决策"), ("等待决策", "ADR"),
        ("等待决策", "研究"), ("汇合", "验证"), ("验证", "实现"), ("验证", "审查"),
        ("审查", "验证"), ("审查", "方案"), ("审查", "实现"), ("审查", "交付"),
        ("交付", "结束"), ("交付", "PR"), ("PR", "汇合"), ("PR", "验证"), ("PR", "实现"),
        ("PR", "人工审核"), ("人工审核", "PR"), ("人工审核", "合并核验"),
        ("PR", "合并核验"), ("合并核验", "结束"),
    }
    require(critical <= edges, f"关键转移缺失 {sorted(critical - edges)}")
    require({s for s, t in edges if t == "结束"} == {"交付", "PR", "合并核验"}, "存在未授权的结束路径")
    print(f"PASS  {len(graphs)} 张图，{len(edges)} 条状态转移与交接表一致（不含起点）")


if __name__ == "__main__":
    try:
        check_roles()
        check_decisions()
        check_links()
        check_transitions()
    except (KeyError, OSError, ValueError) as exc:
        raise SystemExit(f"FAIL  {exc}") from exc
