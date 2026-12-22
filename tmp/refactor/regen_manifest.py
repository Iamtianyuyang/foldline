import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.release.screenshot_manifest import source_digest  # noqa: E402

targets = {
    ROOT / "docs/screenshots/manifest.json": "verify/verify_browser.py",
    ROOT / "docs/demos/manifest.json": "release/record_demo.py",
}
for path, scenario in targets.items():
    record = json.loads(path.read_text("utf-8"))
    before = record["ui_and_scenario_sha256"]
    after = source_digest(ROOT, scenario)
    record["ui_and_scenario_sha256"] = after
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(path.name, before[:12], "->", after[:12])
