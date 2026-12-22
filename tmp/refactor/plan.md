# 仓库骨架重构计划（临时工作文档，不入库）

目标：消除平铺代码文件，按职责分层；行为不变，文档与检查脚本同步。

基线（2026-12-22）：`cargo test` 21 通过、`pytest` 419 通过、`check_docs.py`、`ruff`、`gfp agent-skills validate` 全部通过。

## 阶段与提交

| 阶段 | 内容 | 提交信息 |
|---|---|---|
| P1 | Rust：`studio/*.rs` → `studio/src/` 分层，拆 `workspace.rs` 与 `tests.rs` | `refactor: 按入口、HTTP、领域与测试分层 Rust 工作台` |
| P2 | Web：`web/` 的 js、css、媒体、缩略图分目录；更新路由与生成脚本 | `refactor: 按类型分层浏览器资源` |
| P3 | Python：`studio/` 平铺模块按数据、绘图、审查分子包 | `refactor: 按职责分层工作台 Python 模块` |
| P4 | Python：`skills/` 执行技能按领域分子包 | `refactor: 按领域分层执行技能` |
| P5 | `scripts/` 按 build/verify/release/lib 分组，改为 `python -m scripts.<组>.<脚本>` | `refactor: 按用途分层仓库脚本` |
| P6 | `tests/` 按 core/skills/studio/delivery 分组 | `refactor: 按被测子系统分层测试` |
| P7 | 文档收尾与全量回归 | `docs: 同步重构后的仓库骨架` |

每个阶段完成后必须通过：`cargo fmt --check`、`cargo clippy --locked --all-targets -- -D warnings`、`cargo test --locked`、`cargo build --locked`（P1/P2）、`uv run --no-sync ruff check src tests scripts`、`uv run --no-sync pytest -q`、`uv run --no-sync python scripts/check_docs.py`、`git diff --check`。

## 约束

- 不改任何行为、协议、版本号、协议字符串、用户可见文案。
- 不新增依赖；不改 `catalog.json` 内容；不动 `output/`、`docs/screenshots/`、`docs/demos/`。
- 所有移动后的路径必须同步：`scripts/check_docs.py`、`docs/subsystems/README.md` 归属表、各子系统文档链接、CI、`pyproject.toml`、`.impeccable/design.json`、工具规则副本。
- 每个 `.py/.rs/.js/.css/.html/.json/.md/.yaml`（src、studio、web、scripts、tests、skills、examples 下）必须仍能被子系统归属表覆盖，否则 `check_docs.py` 报错。
- 完成一个阶段后由主会话提交，子 agent 不执行 git commit。
