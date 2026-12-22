# Agent Skills 目录

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

给不同编码工具提供同一份地球物理任务说明，并校验项目内副本的来源和安装条件。规范源位于仓库顶层 [skills/](../../skills/)。具体选择见[科研规则索引](../conventions.md)。

## 接口

[agent_skills.py](../../src/geophysics_forward_plotting/agent_skills.py) 导出 `resolve_agent_skills_root`、`discover_agent_skills`、`validate_agent_skills` 和 `install_agent_skills`。校验返回 `CatalogValidation`，包含发现的技能和问题。命令及目标位置见 [Agent Skills 安装](../agent-skills.md)。

## 数据流

从指定的起点向上寻找包含总入口技能的源码目录，找不到时尝试安装包的 `_agent_skills`。识别各技能的 `SKILL.md`，解析 YAML 元数据和正文，校验命名、描述、必需章节和重复条目。安装前先验证整套目录，再展开工具名、检查同名目录冲突、复制各技能，最后写每个工具的安装记录。

## 状态管理

源码目录是维护位置。wheel 由 [pyproject.toml](../../pyproject.toml) 收入构建当时的技能。安装动作是单次复制，之后不会自动更新。目标目录的 `.gfp-agent-skills.json` 记录格式版本、绝对来源路径、工具与技能列表。它不提供增量同步或回滚。复制中断后应复查各目标再重试。

## 依赖关系

依赖 PyYAML 和本机文件系统。调用方是 [Python CLI](python.md) 与源码仓库的 [manage_agent_skills.py](../../scripts/agent/manage_agent_skills.py)。工具启动时读取的[项目开发规范](../../AGENTS.md)独立于这些按科研任务选择的技能。

## 验证

运行 `gfp agent-skills validate` 和 `python -m pytest tests/delivery/test_agent_skills.py`。更改安装逻辑时在临时项目中核对所有目标、重复安装冲突和标记文件。不要把本机安装目录提交到仓库。
