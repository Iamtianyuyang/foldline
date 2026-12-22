"""Measure the GFP Studio identity, type, and grid where their CSS is actually applied."""

from __future__ import annotations

from scripts.build.design_tokens import design

WIDTHS = [
    # viewport, columns, desktop rail, settings, gutter, gap
    (320, 1, 0, 0, 16, 12),
    (390, 1, 0, 0, 16, 12),
    (520, 1, 0, 0, 16, 12),
    (540, 1, 0, 0, 16, 12),
    (541, 2, 0, 0, 16, 16),
    (800, 2, 0, 0, 16, 16),
    (801, 2, 208, 296, 24, 16),
    (896, 2, 208, 296, 24, 16),
    (897, 2, 208, 320, 24, 16),
    (1000, 2, 208, 320, 24, 16),
    (1001, 3, 208, 320, 24, 16),
    (1152, 3, 208, 320, 24, 16),
    (1153, 3, 224, 320, 32, 20),
    (1440, 3, 224, 342, 32, 20),
    (1535, 3, 224, 365.75, 32, 20),
    (1536, 4, 224, 366, 32, 20),
    (2047, 4, 224, 400, 32, 20),
    (2048, 5, 224, 400, 32, 20),
]


def near(value, target, note, tolerance=0.15):
    if abs(value - target) > tolerance:
        raise AssertionError(f"{note}: expected {target}, got {value}")


def type_check(page, selectors):
    roles = design()["typography"]
    for selector, role in selectors.items():
        t = roles[role]
        size = float(t["fontSize"][:-2])
        actual = page.locator(selector).first.evaluate("""el => {
          const style = getComputedStyle(el);
          return [style.fontSize, style.lineHeight, style.fontWeight, style.letterSpacing]
            .map(value => parseFloat(value) || 0)
        }""")
        targets = [
            size,
            size * t["lineHeight"],
            t["fontWeight"],
            size * float(t["letterSpacing"][:-2]),
        ]
        for val, target in zip(actual, targets, strict=True):
            near(val, target, selector)


def gallery_checks(page):
    type_check(
        page,
        {
            "body": "body",
            ".logo": "wordmark",
            "nav a:not([aria-current])": "caption",
            ".filter:not([aria-pressed=true])": "navigation",
            "#heading": "headline",
            ".caption h2": "title",
            ".caption span": "label",
            "#mcp": "caption",
            ".engine": "caption",
        },
    )
    assert page.locator(".logo span").text_content() == "Foldline"
    assert "层迹 Foldline" in page.title()
    page.locator(".logo img").evaluate("el => el.decode()")
    assert page.locator(".logo img").evaluate("el => el.naturalWidth === 1254")
    page.keyboard.press("Tab")
    focus = page.evaluate("""() => {
      const el = document.activeElement
      const s = getComputedStyle(el)
      return [el.matches('.skip:focus-visible'), s.outlineWidth, s.outlineStyle, s.outlineOffset]
    }""")
    assert focus == [True, "2px", "solid", "2px"], focus
    page.keyboard.press("Shift+Tab")
    for w, cols, rail, _, pad, gap in WIDTHS:
        page.set_viewport_size({"width": w, "height": 900})
        dims = page.evaluate("""() => {
          const $ = sel => document.querySelector(sel)
          const box = sel => $(sel).getBoundingClientRect()
          const css = sel => getComputedStyle($(sel))
          const logo = box('.logo img')
          return {
            overflow: document.documentElement.scrollWidth - innerWidth,
            conflicts: innerWidth > 800 ? box('.connections').top < box('nav').bottom :
              box('.connections').left < box('nav').right - .1,
            dock: box('.library').left,
            search: box('.logo').right <= box('.searchbox').left &&
              box('.searchbox').right <= box('#csv').left,
            brand: [logo.width, logo.height, parseFloat(css('.logo').gap)],
            top: box('#top').height, rail: box('.catalog').x - box('.library').x,
            columns: css('#results').gridTemplateColumns.split(' ').length,
            gap: parseFloat(css('#results').gap), edge: box('#results').x - box('.catalog').x,
            card: box('.figure-item').width, available: box('.library').width,
            ratio: box('.thumb').width / box('.thumb').height,
            fit: css('.thumb img').objectFit,
            filter: box('.filter').height,
            heading: parseFloat(css('#heading').fontSize),
            nav: parseFloat(css('nav a').fontSize),
            radius: parseFloat(css('.figure-item').borderRadius)
          }
        }""")
        assert dims["overflow"] <= 0 and not dims["conflicts"], (w, dims)
        assert dims["columns"] == cols and dims["fit"] == "contain", (w, dims)
        assert dims["brand"] == ([36, 36, 8] if rail else [32, 32, 8]), (w, dims)
        assert dims["search"], (w, dims)
        near(dims["dock"], 72 if rail else 0, w)
        near(dims["top"], 64 if rail else 60, w)
        near(dims["heading"], 24 if rail else 20, w)
        near(dims["nav"], 12, w)
        near(dims["radius"], 12, w)
        near(dims["filter"], 40 if rail else 44, w)
        near(dims["rail"], rail, w)
        near(dims["gap"], gap, w)
        near(dims["edge"], pad, w)
        near(dims["card"], (dims["available"] - rail - pad * 2 - (cols - 1) * gap) / cols, w)
        near(dims["ratio"], 1.7, w, 0.001)
    page.set_viewport_size({"width": 1440, "height": 900})
    page.evaluate("document.documentElement.style.fontSize = '125%'")
    try:
        near(
            page.locator("body").evaluate("el => parseFloat(getComputedStyle(el).fontSize)"),
            17.5,
            "base text scale",
        )
        near(page.locator(".rail").bounding_box()["width"], 280, "scaled rail")
        near(page.locator("#dock").bounding_box()["width"], 90, "scaled navigation")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    finally:
        page.evaluate("document.documentElement.style.removeProperty('font-size')")


def workbench_checks(page):
    page.locator("#tab-style").click()
    type_check(
        page,
        {
            ".plot-header h1": "plot-title",
            "#settings h2": "title",
            "input[name=title]": "body",
            ".metric-table td": "label",
            ".metric-table th": "action",
        },
    )
    page.locator("#paper img").evaluate("img => img.decode()")
    for w, _, _, panel, _, _ in WIDTHS:
        page.set_viewport_size({"width": w, "height": 900})
        dims = page.evaluate("""() => {
          const $ = sel => document.querySelector(sel)
          const box = sel => $(sel).getBoundingClientRect()
          const img = $('#paper img'), bounds = box('#paper img'), region = box('#paper')
          return {
            overflow: document.documentElement.scrollWidth - innerWidth,
            settings: box('#inspector').width, drawing: box('#drawing').width,
            dock: box('.desk').x, bar: box('#top').height,
            tools: box('#edits').right <= box('#document-head').left + .1 &&
              box('#document-head').right <= box('#commands').left + .1 &&
              box('.zoom').right <= box('#drawing').right + .1 &&
              box('.zoom').bottom <= box('.paperbar').bottom + .1 &&
              (box('#summary').right <= box('.zoom').left + .1 ||
              box('#summary').top >= box('.zoom').bottom - .1),
            heading: parseFloat(getComputedStyle($('.plot-header h1')).fontSize),
            height: box('.desk').height, width: box('.desk').width,
            stacked: box('#settings').top >= box('#drawing').bottom - 0.1,
            visible: bounds.width > 0 && bounds.height > 0 &&
              bounds.width <= region.width + .1 && bounds.height <= region.height + .1,
            ratio: bounds.width/bounds.height, original: img.naturalWidth/img.naturalHeight,
            numbers: getComputedStyle($('td:nth-child(2)')).fontVariantNumeric,
            field: box('input[name=title]').height, button: box('#export').height,
            visiblePane: document.querySelectorAll('#settings [role=tabpanel]:not([hidden])').length
          }
        }""")
        assert dims["overflow"] <= 0 and dims["visible"], (w, dims)
        assert dims["stacked"] == (panel == 0), (w, dims)
        assert "tabular-nums" in dims["numbers"]
        near(dims["settings"], panel or dims["width"], w)
        near(dims["drawing"], dims["width"] - panel, w)
        near(dims["ratio"], dims["original"], w, 0.001)
        near(dims["heading"], 20 if panel else 16, w)
        assert dims["tools"] and dims["visiblePane"] == 1, (w, dims)
        near(dims["dock"], 72 if panel else 0, w)
        near(dims["bar"], 64 if panel else 60, w)
        near(dims["field"], 36 if panel else 44, w)
        near(dims["button"], 36 if panel else 44, w)
        page.locator("#tab-data").evaluate("el => el.click()")
        sources = page.locator(".source button").evaluate_all(
            "els => els.map(el => el.getBoundingClientRect().width)"
        )
        assert min(sources) > 0
        near(*sources, w)
        page.locator("#tab-style").evaluate("el => el.click()")
        if panel:
            near(dims["height"], 836, w)
            near(dims["width"], w - 72, w)
    page.set_viewport_size({"width": 1440, "height": 900})
    print(f"Design: type, brand and panel proportions checked at {len(WIDTHS)} viewport widths")
