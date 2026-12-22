"""Regression checks for changes that can leave an otherwise valid guide obsolete."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def docs(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    from scripts.verify.check_docs import Documents

    result = Documents(ROOT)
    result.shared_pages()
    assert not result.errors
    return result


@pytest.mark.parametrize(
    ("page", "old", "new", "failure"),
    [
        ("mcp", "`preview_figure`", "`plot_now`", "MCP"),
        ("subsystems/http", "GET、POST", "GET", "HTTP"),
        ("subsystems/catalog", "`profile_at`", "`profile`", "Request"),
        ("subsystems/engine", "`doctor`", "`status`", "worker"),
        ("subsystems/runtime", "`render`", "`paint`", "Rust CLI"),
        ("subsystems/python", "`review`", "`evaluate`", "Python CLI"),
        ("agent-skills", "`.agents/skills`", "`.other`", "技能安装目录"),
    ],
)
def test_stale_interface_is_detected(docs, page, old, new, failure):
    key = f"docs/{page}.md"
    docs.pages[key] = docs.pages[key].replace(old, new)
    docs.contracts()
    assert any(failure in err for err in docs.errors)


@pytest.mark.parametrize("page", ["README.md", "README_en.md"])
def test_release_links_require_current_repository_and_windows_asset(docs, page):
    docs.release_links()
    assert not docs.errors
    original = docs.pages[page]
    for old, new in (("/releases/tag/", "/old/repo/releases/tag/"), ("-windows-x64.", "-x64.")):
        docs.pages[page] = original.replace(old, new)
        docs.errors.clear()
        docs.release_links()
        assert any(page in err for err in docs.errors)


def test_incomplete_subsystem_and_unmapped_file(docs):
    key = "docs/subsystems/workspace.md"
    docs.pages[key] = docs.pages[key].replace("## 状态管理", "## 其他")
    index = "docs/subsystems/README.md"
    docs.pages[index] = docs.pages[index].replace(
        "../../studio/src/domain/engine.rs", "../../studio/src/domain/other.rs"
    )
    docs.subsystems()
    assert any(key in err for err in docs.errors)
    assert any("studio/src/domain/engine.rs 无子系统归属" in err for err in docs.errors)


def test_navigation_and_duplicate_prose(docs):
    prose = "同一条指导原则重复写在两个页面，后续更新时容易遗漏。" * 4
    docs.pages["README.md"] += "\n\n" + prose
    docs.pages["docs/README.md"] += "\n\n" + prose + "\n\n[错误锚点](studio.md#无此标题)"
    docs.links_and_repetition()
    assert any("重复长段落" in err for err in docs.errors)
    assert any("无此标题" in err for err in docs.errors)


def test_screenshot_evidence_tracks_ui_and_bytes_but_ignores_line_endings(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    from scripts.release.screenshot_manifest import check_captures, manifest

    web = tmp_path / "web"
    web.mkdir()
    source = web / "view.js"
    source.write_bytes(b"show()\n")
    images = {p.stem: p.read_bytes() for p in (ROOT / "docs/screenshots").glob("*.png")}
    folder = tmp_path / "docs/screenshots"
    folder.mkdir(parents=True)
    for name, data in images.items():
        (folder / (name + ".png")).write_bytes(data)
    record = manifest(tmp_path, "test", images)
    (folder / "manifest.json").write_text(json.dumps(record), encoding="utf-8")

    source.write_bytes(b"show()\r\n")
    check_captures(tmp_path)
    source.write_bytes(b"new_view()\n")
    with pytest.raises(ValueError, match="截图记录"):
        check_captures(tmp_path)
    source.write_bytes(b"show()\n")
    (folder / "gallery.png").write_bytes(images["gallery"][:-12])
    with pytest.raises(ValueError, match="截图记录"):
        check_captures(tmp_path)


def test_error_example_uses_the_time_axis_and_origin():
    import numpy as np

    from geophysics_forward_plotting.agent.planner import Planner
    from geophysics_forward_plotting.backend.adapters import vertical_sampling
    from geophysics_forward_plotting.core.models import DataContext
    from geophysics_forward_plotting.skills.analysis.data_inspector_skill import DataInspectorSkill

    task = Planner.from_yaml(ROOT / "examples/configs/error_map.yaml")
    assert task.y_label == "Time (s)"
    assert task.parameters["data_layout"] == "nt_nx"
    assert task.dt == 0.001 and task.dz is None
    # Zero origins hide a mistaken depth branch, even when the label says "Time".
    task.t0, task.z0 = 0.25, 7
    arrays = DataContext(raw_data=(np.ones((4, 7)), np.zeros((4, 7))))
    context = DataInspectorSkill().run(task, arrays).metadata["context"]
    assert vertical_sampling(task, context) == (0.001, 0.25, True)


def test_managed_skill_copy_cannot_drift(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    from scripts.verify.check_docs import Documents

    docs = Documents(tmp_path)
    source = tmp_path / "skills/example/SKILL.md"
    source.parent.mkdir(parents=True)
    source.write_text("Current", encoding="utf-8")
    target = tmp_path / ".agents/skills"
    other = target / "example/SKILL.md"
    other.parent.mkdir(parents=True)
    other.write_text("Old", encoding="utf-8")
    docs.installed_skills(target)
    assert not docs.errors  # No GFP install marker.
    (target / ".gfp-agent-skills.json").write_text('{"skills":["example"]}', encoding="utf-8")
    docs.installed_skills(target)
    assert any("副本已过期" in error for error in docs.errors)


def test_documented_four_method_example_numbers_panels_once():
    import re

    import matplotlib.pyplot as plt
    import numpy as np

    from geophysics_forward_plotting import PlottingAgent
    from geophysics_forward_plotting.agent.planner import Planner
    from geophysics_forward_plotting.core.models import DataContext

    task = Planner.from_yaml(ROOT / "examples/configs/compare_4methods.yaml")
    task.export_formats = ()
    task.dpi = 100
    arrays = tuple(np.arange(20).reshape((4, 5)) + i for i in range(4))
    result = PlottingAgent().run(task, DataContext(raw_data=arrays))
    try:
        axes = result.figure.axes
        assert len(axes) == 5
        assert len({axis.images[0].get_clim() for axis in axes[:4]}) == 1
        for label, axis in zip("abcd", axes[:4], strict=True):
            assert re.findall(r"\(([a-d])\)", axis.get_title()) == [label]
    finally:
        plt.close(result.figure)
