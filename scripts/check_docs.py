"""Check the shared repository instructions, source ownership and documented interfaces."""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import tomllib
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import unquote, urlsplit

if __package__:
    from .release_version import read_version
    from .screenshot_manifest import VIEWPORTS, check_captures, check_demos
else:
    from release_version import read_version
    from screenshot_manifest import VIEWPORTS, check_captures, check_demos

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "src/geophysics_forward_plotting"
SUBSYSTEMS = "docs/subsystems"
SECTIONS = ("职责", "接口", "数据流", "状态管理", "依赖关系", "验证")
ADAPTERS = (
    "GEMINI.md",
    ".github/copilot-instructions.md",
    ".github/instructions/geophysics-forward-plotting.instructions.md",
    ".cursor/rules/geophysics-forward-plotting.mdc",
    ".clinerules/geophysics-forward-plotting.md",
    ".roo/rules/geophysics-forward-plotting.md",
    ".windsurf/rules/geophysics-forward-plotting.md",
)
LINK = re.compile(r"\[[^]\n]*\]\(([^\s)]+)(?:\s+\"[^\"\n]*\")?\)")
FENCE = re.compile(r"^```[^\n]*\n.*?^```[ \t]*$", re.S | re.M)
ROW = re.compile(r"^\|\s*`([^`|]+)`\s*\|\s*([^|\n]*)\|", re.M)


def page_links(body: str) -> list[str]:
    html_targets = re.findall(r'<(?:img|a)\b[^>]+(?:src|href)="([^"]+)"', body)
    return [*LINK.findall(body), *html_targets]


def headings(body: str) -> set[str]:
    """Slugs for the simple Markdown headings used in this repository."""
    titles = re.findall(r"^#{1,6}\s+(.+)$", body, re.M)
    return {re.sub(r"[^\w -]", "", t.strip().lower()).replace(" ", "-") for t in titles}


def module_for(path: str, owners: dict[str, str]) -> str | None:
    """The most specific file or directory entry wins, regardless of table order."""
    paths = (p for p in owners if p == path or (p.endswith("/") and path.startswith(p)))
    return owners.get(max(paths, key=len, default=""))


class Documents:
    def __init__(self, root: Path):
        self.root = root
        self.errors: list[str] = []
        self.owners: dict[str, str] = {}
        self.pages: dict[str, str] = {}

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def compare(self, title: str, actual: Iterable[str], documented: Iterable[str]) -> None:
        expected = set(actual)
        values = list(documented)
        if not expected:
            self.errors.append(f"{title} 无法从实现提取条目，请检查解析逻辑")
        if len(values) != len(set(values)):
            self.errors.append(f"{title} 文档存在重复条目")
        missing = sorted(expected.difference(values))
        extra = sorted(set(values) - expected)
        if missing or extra:
            self.errors.append(f"{title} 缺少 {missing}，多出 {extra}")

    def shared_pages(self) -> None:
        if self.read("CLAUDE.md").splitlines() != ["@AGENTS.md", "@LESSONS.md"]:
            self.errors.append("CLAUDE.md 只允许两行引用 @AGENTS.md 和 @LESSONS.md")
        paths = [*self.root.glob("*.md"), *(self.root / "docs").rglob("*.md")]
        paths.extend((self.root / "skills").rglob("*.md"))
        paths.extend(self.root / name for name in ADAPTERS)
        for path in paths:
            key = path.relative_to(self.root).as_posix()
            body = FENCE.sub("", self.read(key))
            self.pages[key] = body
            if key in ADAPTERS:
                rule = re.sub(r"\A---\n.*?\n---\n", "", body, flags=re.S).strip()
                links = [Path(url).name for url in LINK.findall(rule)]
                if "\n" in rule or links != ["AGENTS.md", "LESSONS.md"]:
                    self.errors.append(f"{key} 请仅指向共享开发规范与经验")
        for key in (
            "AGENTS.md",
            "LESSONS.md",
            "docs/README.md",
            "docs/product.md",
            "docs/architecture.md",
            "docs/engineering.md",
        ):
            if not self.pages.get(key, "").strip():
                self.errors.append(f"{key} 必需文档缺失或为空")
        front = self.pages["README.md"]
        names = re.findall(r"!\[[^]]+\]\(docs/screenshots/([\w-]+)\.png\)", front)
        if not re.search("[一-龥]", front) or not names or set(names) - VIEWPORTS.keys():
            self.errors.append("README.md 需要中文说明与真实运行截图")
        try:
            check_captures(self.root)
        except (OSError, ValueError) as err:
            self.errors.append(f"docs/screenshots/manifest.json {err}")

    def links_and_repetition(self) -> None:
        seen: dict[str, str] = {}
        anchors = {key: headings(body) for key, body in self.pages.items()}
        for key, body in self.pages.items():
            for url in page_links(body):
                parts = urlsplit(url)
                if parts.scheme or parts.netloc:
                    continue
                path = self.root / key
                if parts.path:
                    path = (path.parent / unquote(parts.path)).resolve()
                if not path.is_relative_to(self.root) or not path.exists():
                    self.errors.append(f"{key} 无效本地链接 {url}")
                    continue
                target = path.relative_to(self.root).as_posix()
                if (
                    parts.fragment
                    and target in anchors
                    and unquote(parts.fragment) not in anchors[target]
                ):
                    self.errors.append(f"{key} 找不到小节 {url}")
            if key == "docs/catalog.md":
                continue  # Generated from catalog.json and checked by build_catalog.py.
            for paragraph in re.split(r"\n\s*\n", body):
                prose = re.sub(r"\s+", "", LINK.sub("", paragraph))
                if len(prose) >= 70 and not prose.startswith(("#", "|", "<")):
                    first = seen.setdefault(prose, key)
                    if first != key:
                        self.errors.append(f"{first} 和 {key} 存在重复长段落 {prose[:24]}…")

    def subsystems(self) -> None:
        index = self.pages[f"{SUBSYSTEMS}/README.md"]
        rows = re.findall(r"^\| \[([^]]+)\]\(([\w-]+\.md)\) \| ([^|]+) \|", index, re.M)
        pages = {k.split("/")[-1] for k in self.pages if k.startswith(SUBSYSTEMS + "/")}
        self.compare("子系统索引", pages - {"README.md"}, [name for _, name, _ in rows])
        for title, name, paths in rows:
            key = f"{SUBSYSTEMS}/{name}"
            body = self.pages.get(key, "")
            if not body.startswith(f"# {title}\n"):
                self.errors.append(f"{key} 标题和索引不符")
            sections = re.split(r"^## ([^\n]+)\n", body, flags=re.M)
            if tuple(sections[1::2]) != SECTIONS or not all(s.strip() for s in sections[2::2]):
                self.errors.append(f"{key} 请按顺序填写 {'、'.join(SECTIONS)}")
            entries = [p[6:] for p in LINK.findall(paths) if p.startswith("../../")]
            if not entries:
                self.errors.append(f"{key} 没有声明实现路径")
            for entry in entries:
                if entry in self.owners:
                    self.errors.append(f"{entry} 重复分配给了多个子系统")
                self.owners[entry] = key
        for base in (
            "src",
            "studio",
            "web",
            "scripts",
            "tests",
            "skills",
            "examples/scripts",
            "examples/configs",
            "examples/studio",
        ):
            for path in (self.root / base).rglob("*"):
                if path.suffix in {".py", ".rs", ".js", ".css", ".html", ".json", ".md", ".yaml"}:
                    rel = path.relative_to(self.root).as_posix()
                    if not module_for(rel, self.owners):
                        self.errors.append(f"{rel} 无子系统归属")

    def installed_skills(self, folder: Path) -> None:
        # Only check GFP-managed targets. Other tools may keep unrelated skills here.
        marker = folder / ".gfp-agent-skills.json"
        if not marker.is_file():
            return
        catalog = self.root / "skills"
        selected = [p.parent for p in catalog.glob("*/SKILL.md")]
        self.compare(
            marker.relative_to(self.root).as_posix(),
            [d.name for d in selected],
            json.loads(marker.read_text(encoding="utf-8"))["skills"],
        )
        for skill in selected:
            for source in skill.rglob("*"):
                if source.is_file() and source.suffix in {".md", ".yaml"}:
                    path = folder / source.relative_to(catalog)
                    if not path.is_file() or source.read_text("utf-8") != path.read_text("utf-8"):
                        self.errors.append(f"{path.relative_to(self.root)} 技能副本已过期或缺失")

    def contracts(self) -> None:
        def table(key: str) -> list[str]:
            return [first for first, _ in ROW.findall(self.pages[f"{SUBSYSTEMS}/{key}.md"])]

        def rust_block(file: str, declaration: str) -> str:
            src = self.read(file)
            return src.partition(declaration + " {")[2].partition("\n}")[0]

        commands = re.findall(
            r"^    ([A-Z]\w*)\b", rust_block("studio/src/cli.rs", "enum Command"), re.M
        )
        self.compare("Rust CLI", map(str.lower, commands), table("runtime"))
        fields = re.findall(
            r"pub (\w+):", rust_block("studio/src/domain/catalog.rs", "pub struct Request")
        )
        self.compare("Request", fields, table("catalog"))
        tools = re.findall(
            r"#\[tool\(.*?\)\]\s*(?:async\s+)?fn\s+(\w+)",
            self.read("studio/src/mcp.rs"),
            re.S,
        )
        self.compare("MCP", tools, [k for k, _ in ROW.findall(self.pages["docs/mcp.md"])])

        router = rust_block("studio/src/http/mod.rs", "pub fn router(app: App) -> Router")
        if ".merge(volume::router())" in router:
            router += rust_block(
                "studio/src/http/volume.rs", "pub fn router() -> Router<Arc<Workspace>>"
            )
        routes = re.split(r'\.route\(\s*"([^"]+)"\s*,', router)
        api = []
        for path, block in zip(routes[1::2], routes[2::2], strict=True):
            verbs = re.findall(r"\b(get|post|delete|put|patch|head|options|trace)\s*\(", block)
            api.extend(f"{v.upper()} {path}" for v in verbs)
        rows = ROW.findall(self.pages[f"{SUBSYSTEMS}/http.md"])
        self.compare("HTTP", api, [f"{v} {k}" for k, s in rows for v in s.strip().split("、")])

        cli = self.read(f"{PACKAGE}/cli/main.py")
        self.compare(
            "Python CLI", re.findall(r'\bsub\.add_parser\(\s*"([^"]+)"', cli), table("python")
        )
        tree = ast.parse(self.read(f"{PACKAGE}/studio/worker.py"))
        process = next(
            n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "process"
        )
        ops = [
            item.value
            for node in ast.walk(process)
            if isinstance(node, ast.Compare) and ast.unparse(node.left) == "op"
            for item in ast.walk(node.comparators[0])
            if isinstance(item, ast.Constant)
        ]
        self.compare("worker", ops, table("engine"))

        targets = re.findall(r'"(\w+)": Path\("([^"]+)"\)', self.read(f"{PACKAGE}/agent_skills.py"))
        rows = ROW.findall(self.pages["docs/agent-skills.md"])
        self.compare(
            "技能安装目录",
            [f"{t} {p}" for t, p in targets],
            [f"{t} {p.strip().strip('`')}" for t, p in rows],
        )
        for _, folder in targets:
            self.installed_skills(self.root / folder)
        skills = (self.root / "skills").glob("*/SKILL.md")
        self.compare(
            "科研规则索引",
            [p.parent.name for p in skills],
            re.findall(r"\]\(\.\./skills/([^/]+)/SKILL\.md\)", self.pages["docs/conventions.md"]),
        )
        specs = json.loads(self.read(f"{PACKAGE}/studio/catalog.json"))
        summary = f"{len({s['group'] for s in specs})} 个方向、{len(specs)} 种图型"
        if summary not in self.pages["README.md"]:
            self.errors.append(f"README.md 应标明 {summary}")

    def release_links(self) -> None:
        version = read_version(self.root)
        repo = tomllib.loads(self.read("Cargo.toml"))["package"].get("repository")
        project = tomllib.loads(self.read("pyproject.toml"))["project"]
        if not repo or repo != project.get("urls", {}).get("Repository"):
            self.errors.append("Cargo.toml 和 pyproject.toml 应指向同一仓库")
            return
        tag = f"{repo}/releases/tag/v{version}"
        download = f"{repo}/releases/download/v{version}/"
        windows = f"{download}GFP-Studio-{version}-windows-x64.zip"
        for key in ("README.md", "README_en.md"):
            links = {url for url in page_links(self.pages.get(key, "")) if "/releases/" in url}
            if not {tag, windows} <= links:
                self.errors.append(f"{key} 需要 {tag} 和对应的 Windows x64 下载链接")
            for url in sorted(links - {tag}):
                if not url.startswith(download) or not url.removeprefix(download):
                    self.errors.append(f"{key} 发布链接与仓库或版本不符 {url}")

    def check(self) -> list[str]:
        self.shared_pages()
        self.release_links()
        front = self.pages["README.md"]
        if set(re.findall(r"!\[[^]]+\]\(docs/demos/([^/]+?\.gif)\)", front)) != {
            "compare.gif",
            "publish.gif",
        }:
            self.errors.append("README.md 缺少比较或导出动图")
        check_demos(self.root)
        self.links_and_repetition()
        self.subsystems()
        self.contracts()
        return self.errors

    def affected(self, base: str) -> list[str]:
        def git(*args: str) -> list[str]:
            files = subprocess.check_output(["git", *args], cwd=self.root)
            return files.decode("utf-8").split("\0")

        files = git("diff", "--name-only", "-z", "--no-renames", "--end-of-options", base, "--")
        files += git("ls-files", "-z", "--others", "--exclude-standard")
        return sorted({page for f in files if (page := module_for(f, self.owners))})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="列出相对此 Git 基线变更涉及的子系统文档")
    args = parser.parse_args()
    docs = Documents(ROOT)
    try:
        errors = docs.check()
        if args.base:
            for page in docs.affected(args.base):
                print(f"请复核 {page}")
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"文档检查未能完成 {exc}")
        return 1
    if errors:
        print("\n".join(errors))
        return 1
    print(
        f"文档检查通过，{len(docs.pages)} 个入口及页面，"
        f"{len(set(docs.owners.values()))} 个子系统，{len(VIEWPORTS)} 张截图和 2 段演示。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
