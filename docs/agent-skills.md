# Agent Skills 的校验与安装

工具启动时遵循 [AGENTS.md](../AGENTS.md) 与 [LESSONS.md](../LESSONS.md)。本页处理可分发的[科研任务说明](conventions.md)。`gfp skills` 查看 Python 可执行技能，`gfp agent-skills list` 查看文本技能。工作台图型另见[清单](catalog.md)。

## 校验源目录

```bash
gfp agent-skills list
gfp agent-skills validate
```

在源码仓库也可运行 `python -m scripts.agent.manage_agent_skills validate`。优先使用项目的 `skills/`，安装包可使用构建时收录的副本。`--project-root` 指定查找起点。更新一项后校验整套，定位报错的技能目录并修复源文件。发现和校验流程见[子系统说明](subsystems/skills.md)。

## 安装到项目

下例把副本写入当前项目。只需要某一个目标时，可以只保留相应工具名。`--tool all` 和省略 `--tool` 都会选择全部目标。用 `--destination` 指定另一项目的根目录。

```bash
gfp agent-skills install --tool codex claude cursor gemini copilot opencode
```

| 工具参数 | 相对目标目录 |
|---|---|
| `codex` | `.agents/skills` |
| `claude` | `.claude/skills` |
| `cursor` | `.cursor/skills` |
| `gemini` | `.gemini/skills` |
| `copilot` | `.github/skills` |
| `opencode` | `.opencode/skills` |

同名目录存在时默认停止。先检查其中有无本地修改，确认可替换后再使用 `--force`。它会合并目录并覆盖同名文件，源中已移除的旧文件可能仍在。不要在安装副本里维护规范，避免把含本机绝对路径的安装记录提交或分享。

仓库的[文档同步检查](engineering.md#文档同步检查)会读取有 GFP 安装标记的本地目标，核对技能名单、Markdown 和 YAML。没有安装副本的干净环境可以直接运行检查。更新源目录后，只刷新相应的受管副本并重新执行检查。
