"""Browser acceptance: real Rust server, files, canvas preview, downloads and history."""

from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path

import numpy as np
from playwright.sync_api import expect, sync_playwright

from scripts.release.screenshot_manifest import write_captures
from scripts.verify.verify_design import gallery_checks, type_check, workbench_checks


def browser_checks(base: str, folder: Path, captures: Path | None) -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
        p = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        p.set_default_timeout(30000)
        images = {}
        errors = []
        p.on("pageerror", lambda err: errors.append(str(err)))

        def capture(name):
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if captures:
                p.evaluate("""async () => {
                  await document.fonts.ready
                  await Promise.all([...document.images]
                    .filter(i=>i.getBoundingClientRect().top<innerHeight)
                    .map(i=>i.decode()))
                }""")
                images[name] = p.screenshot(animations="disabled")

        def ready():
            expect(p.locator("#export")).to_be_enabled(timeout=45000)
            expect(p.locator("#paper img")).to_be_visible()
            expect(p.locator("#overlay")).to_be_hidden()

        # Hold only the first request while we check the true cold-start state.
        blocked = []
        p.route("**/api/preview", blocked.append, times=1)
        p.goto(base, wait_until="domcontentloaded")
        expect(p.locator(".plot-header h1")).to_have_text("单炮记录")
        expect(p.locator("#source-name")).to_have_text("合成示例")
        expect(p.locator("#paper[data-opening] img")).to_be_visible()
        expect(p.locator("#export")).to_be_disabled()
        p.locator("#paper img").evaluate("img => img.decode()")
        assert p.locator("#paper img").evaluate("img => img.naturalWidth") == 1680
        assert len(blocked) == 1
        blocked.pop().continue_()
        ready()
        expect(p.locator("#paper img")).to_have_attribute("src", re.compile("^data:image/png;"))
        p.locator("#paper img").evaluate("img => img.decode()")
        assert p.locator("#paper img").evaluate("img => img.naturalWidth") == 1680
        capture("workbench")
        p.set_viewport_size({"width": 390, "height": 844})
        capture("workbench-mobile")
        p.set_viewport_size({"width": 1440, "height": 900})
        normal = p.locator("#paper img").bounding_box()["width"]
        p.locator("#panel-toggle").click()
        expect(p.locator("#inspector")).to_be_hidden()
        assert p.locator("#paper img").bounding_box()["width"] > normal
        p.locator("#expand").click()
        expect(p.locator("#expand")).to_have_attribute("aria-pressed", "true")
        assert p.locator("#drawing").bounding_box()["width"] == 1440
        assert p.locator("#top").evaluate("el => el.inert")
        p.keyboard.press("Escape")
        expect(p.locator("#inspector")).to_be_hidden()
        p.locator("#panel-toggle").click()
        expect(p.locator("#inspector")).to_be_visible()
        p.locator("#tab-style").focus()
        p.keyboard.press("ArrowRight")
        expect(p.locator("#tab-data")).to_be_focused()
        p.keyboard.press("Home")
        expect(p.locator("#tab-style")).to_be_focused()
        p.locator("#reverse").click()
        expect(p.locator("#palette")).to_have_value("RdBu")
        p.keyboard.press("Control+z")
        expect(p.locator("#palette")).to_have_value("RdBu_r")
        p.keyboard.press("Control+Shift+z")
        expect(p.locator("#palette")).to_have_value("RdBu")
        p.locator("#undo").click()
        p.locator("#clip-slider").press("ArrowLeft")
        expect(p.locator("#percentile")).to_have_value("98.9")
        expect(p.locator("#redo")).to_be_disabled()
        p.locator("#undo").click()
        expect(p.locator("#percentile")).to_have_value("99")
        p.locator(".width-select label").first.click()
        ready()
        expect(p.locator("#status")).to_contain_text("3.5 ×")
        p.locator("#undo").click()
        ready()
        expect(p.locator("#status")).to_contain_text("7 ×")
        p.keyboard.press("/")
        expect(p.locator("#search")).to_be_focused()
        p.reload(wait_until="networkidle")
        total = p.locator(".figure-item").count()
        assert total >= 44
        expect(p.locator("#count")).to_contain_text("预览均为合成示例")
        capture("gallery")
        gallery_checks(p)
        p.locator('[data-category="地震勘探"]').click()
        expect(p.locator(".figure-item")).to_have_count(6)
        expect(p.locator('.figure-item a[href="#plot/seismic_time_slice"]')).to_be_visible()
        p.locator('[data-star="shot_record"]').click()
        p.locator('[data-category="favorites"]').click()
        expect(p.locator(".figure-item")).to_have_count(1)
        p.locator('[data-category=""]').click()
        p.keyboard.press("/")
        expect(p.locator("#search")).to_be_focused()
        p.locator("#search").fill("布格")
        p.locator('[data-view="list"]').click()
        expect(p.locator(".description")).to_have_count(1)
        expect(p.locator("#count")).to_have_text("1 种 · 预览均为合成示例")
        with p.expect_download() as dl:
            p.locator("#csv").click()
        data = Path(dl.value.path()).read_text("utf-8-sig")
        assert "gravity_anomaly" in data and "shot_record" not in data
        p.locator("#clear").click()
        p.locator('[data-view="grid"]').click()
        p.locator("#help").click()
        with p.expect_download() as handbook:
            p.locator('a[href="/api/atlas.pdf"]').click()
        assert Path(handbook.value.path()).read_bytes()[:4] == b"%PDF"
        p.keyboard.press("Escape")
        p.locator("#mcp").click()
        expect(p.locator("#mcp-config")).to_contain_text("mcpServers")
        type_check(p, {"#mcp-config": "code"})
        p.keyboard.press("Escape")
        p.locator('.figure-item a[href="#plot/multi_method_comparison"]').click()
        ready()
        expect(p.locator("#pane-analysis")).to_be_visible()
        p.locator("#measurements").click()
        expect(p.locator("#measure-panel")).to_be_visible()
        capture("comparison")
        if captures:
            p.locator("#export").click()
            expect(p.locator("#modal-title")).to_have_text("图件已导出", timeout=60000)
            expect(p.locator(".success-preview")).to_be_visible()
            capture("export")
            p.keyboard.press("Escape")
        p.locator("#measurements").click()
        workbench_checks(p)
        p.locator("#tab-data").click()
        expect(p.locator("tbody tr")).to_have_count(3)
        with p.expect_download() as sample:
            p.get_by_text("示例 D", exact=True).click()
        assert sample.value.suggested_filename.endswith("_4.npy")
        assert Path(sample.value.path()).read_bytes()[:6] == b"\x93NUMPY"
        p.get_by_text("移除末幅", exact=True).click()
        ready()
        expect(p.locator("tbody tr")).to_have_count(2)
        p.locator("#tab-analysis").click()
        p.locator("#residuals").select_option("signed")
        ready()
        p.get_by_text("查看残差图", exact=True).click()
        expect(p.locator("#modal")).to_contain_text("pred - ref")
        capture("residuals")
        p.keyboard.press("Escape")
        p.locator("#tab-style").click()
        p.locator("input[name=fixed]").check()
        ready()
        p.locator("input[name=limit]").fill("1.2")
        ready()
        p.locator("#tab-analysis").click()
        p.locator("input[name=roi]").check()
        ready()
        p.locator("input[name=profile]").check()
        ready()
        p.get_by_text("查看曲线 · ", exact=False).click()
        expect(p.locator(".profile-preview")).to_be_visible()
        capture("profile")
        p.keyboard.press("Escape")
        p.locator("#details").click()
        expect(p.locator(".checks")).to_contain_text("全局色限")
        expect(p.locator(".audit-detail")).to_contain_text("[-1.2, 1.2]")
        p.locator("a[href='#data']").click()
        expect(p.locator(".section-head")).to_be_visible()
        p.locator("nav a[href='#plot/multi_method_comparison']").click()
        ready()
        expect(p.locator("#residuals")).to_have_value("signed")
        expect(p.locator("input[name=limit]")).to_have_value("1.2")
        p.locator("#zoomin").click()
        expect(p.locator("#percent")).to_have_text("120%")
        p.locator("#fit").click()
        if captures:
            p.goto(base + "/#plot/amplitude_spectrum")
            ready()
            capture("spectrum")
        volume_dialog(p, base, folder, capture)
        p.goto(base + "/#plot/shot_record")
        ready()
        p.locator("#tab-data").click()
        p.get_by_text("我的数据", exact=True).click()
        expect(p.locator("#paper")).to_be_hidden()
        expect(p.locator("#tab-data")).to_have_attribute("data-invalid", "true")
        p.locator("#tab-style").click()
        expect(p.locator("#export")).to_be_disabled()
        p.locator("#tab-data").click()
        p.locator("[data-import]").click()
        filename = "研究区-深反射地震剖面-" + "Line07_2026" * 5 + "-测线.csv"
        p.locator("#pick").set_input_files(
            {
                "name": filename,
                "mimeType": "text/csv",
                "buffer": b"1,2,3\n4,5,6\n7,8,9\n10,11,12\n",
            }
        )
        expect(p.locator("#send")).to_be_enabled()
        expect(p.locator("input[name=header]")).not_to_be_checked()
        p.locator("#send").click()
        expect(p.locator("#modal")).not_to_be_visible(timeout=15000)
        for key, value in SAMPLING_INPUTS.items():
            p.locator(f"input[name={key}]").fill(value)
        p.locator("#tab-style").click()
        p.locator("#palette").select_option("gray")
        p.locator("#dpi").select_option("300")
        p.locator("input[name=svg]").check()
        p.locator("input[name=title]").fill("Line 37")
        ready()
        p.locator("#details").click()
        expect(p.locator("#review-panel")).to_contain_text(filename)
        # Delay the reset request. No imported result can sit under a demo label,
        # including when the user undoes the source switch.
        for button, source in (("#reset", "合成示例"), ("#undo", "导入数据")):
            p.route("**/api/preview", blocked.append, times=1)
            with p.expect_request("**/api/preview"):
                p.locator(button).click()
            expect(p.locator("#source-name")).to_have_text(source)
            expect(p.locator("#export")).to_be_disabled()
            expect(p.locator("#paper")).to_be_hidden()
            expect(p.locator("#audit")).to_be_hidden()
            for slot in ("#audit", "#summary", "#extras"):
                expect(p.locator(slot)).to_be_empty()
            blocked.pop().continue_()
            ready()
        expect(p.locator("#review-panel")).to_contain_text(filename)
        p.locator("#export").click()
        expect(p.locator("#modal-title")).to_have_text("图件已导出", timeout=45000)
        with p.expect_download() as dl:
            p.get_by_text("下载完整 ZIP", exact=True).click()
        with zipfile.ZipFile(dl.value.path()) as z:
            assert {"figure.svg", "figure.pdf", "manifest.json", "figure.png"} <= set(z.namelist())
        p.get_by_text("查看导出记录", exact=True).click()
        expect(p.locator(".recordlist")).to_contain_text("Line 37")
        p.locator('a[href^="#replay/"]').first.click()
        ready()
        expect(p.locator("input[name=title]")).to_have_value("Line 37")
        expect(p.locator("#palette")).to_have_value("gray")
        p.locator("a[href='#data']").click()
        expect(p.locator(".recordlist")).to_contain_text(filename)
        for w in (1440, 800, 390, 320):
            p.set_viewport_size({"width": w, "height": 900})
            title = p.get_by_role("heading", name=filename, exact=True)
            expect(title).to_be_visible()
            assert title.evaluate("""el =>
              el.scrollWidth <= el.clientWidth + 1 &&
              el.scrollHeight <= el.clientHeight + 1 &&
              document.documentElement.scrollWidth <= innerWidth"""), w
        p.set_viewport_size({"width": 1440, "height": 900})
        p.locator("button[data-info]").first.click()
        expect(p.locator("#modal")).to_contain_text("SHA-256")
        p.keyboard.press("Escape")
        for width in [1024, 800, 390, 320]:
            p.set_viewport_size(dict(width=width, height=844))
            p.locator("nav a[href='#gallery']").click()
            expect(p.locator(".figure-item")).to_have_count(total)
            expect(p.locator("#count")).to_contain_text("预览均为合成示例")
            if width == 390:
                capture("mobile")
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
            p.locator('.figure-item a[href="#plot/velocity_model"]').click()
            ready()
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        if captures:
            write_captures(captures, browser.version, images)
        browser.close()
        print("Browser: gallery, import, editing, profile, export, replay and mobile views passed")


SAMPLING_INPUTS = {"dx": "0.02", "dy": "0.004", "x0": "-2", "y0": "0"}


def volume_dialog(page, base, folder, capture):
    from geophysics_forward_plotting.studio.datasets.data import CATALOG
    from geophysics_forward_plotting.studio.datasets.samples import samples

    (matrix,) = samples(CATALOG["seismic_section"])
    cube = np.stack([np.roll(matrix, i - 5, axis=0) for i in range(11)]).astype("<f4")
    name = "合成三维地震体.npy"
    path = folder / "inbox" / name
    np.save(path, cube, allow_pickle=False)
    page.goto(base + "/#plot/seismic_section")
    expect(page.locator("#export")).to_be_enabled(timeout=45000)
    page.locator("#tab-data").click()
    page.get_by_text("我的数据", exact=True).click()
    page.locator("[data-import]").click()
    page.locator("#volume-mode").click()
    page.locator("[name=inbox]").select_option(name)
    expect(page.locator("[name=index]")).to_have_value("5")
    page.locator("#preview-slice").click()
    expect(page.locator("#plane-image")).to_be_visible(timeout=30000)
    expect(page.locator("#plane-stats")).to_contain_text("第 0 行在上方")
    capture("volume")
    for width in (390, 320, 1440):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.locator("#modal").evaluate("el=>el.scrollWidth<=el.clientWidth")
    page.locator("[name=axis]").select_option("1")
    expect(page.locator("#plane-image")).to_be_hidden()
    page.locator("[name=axis]").select_option("0")
    page.locator("[name=index]").fill("3")
    page.locator("#send").click()
    expect(page.locator("#modal")).to_be_hidden(timeout=20000)
    expect(page.locator('[name="file-0"] option:checked')).to_contain_text("索引 3")
    dataset = page.locator('[name="file-0"]').input_value()
    actual = np.load(folder / "data" / dataset / "input.npy", allow_pickle=False)
    np.testing.assert_array_equal(actual, cube[3])
    path.unlink()
