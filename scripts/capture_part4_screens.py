# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.64.1"]  # same pin as capture_part3_screens.py; see its docstring
# ///
"""Capture the part 4 screenshots for the article, all from the Published algorithm tab.

Needs the app running (`make dev`). Then, from anywhere:

    uv run scripts/capture_part4_screens.py

It works like capture_part3_screens.py and uses its helpers: every number on screen is checked
before its shot, and nothing is saved to article_assets/part4_screens/ unless every check passed.
The patients are the ones named in part4_article_brief.md, except the last, which is the lowest id
that fails only the glucose rule.
"""

import re
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

from capture_part3_screens import (
    API,
    EVIDENCE,
    PATIENTS,
    ROOT,
    SCALE,
    TIMEOUT_MS,
    URL,
    VIEWPORT,
    Mismatch,
    api,
    check,
    evidence_rows,
    expect_text,
    open_patient,
    open_tab,
    select_tier,
    shoot,
    union_clip,
)
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator, Page, expect, sync_playwright

OUT_DIR = ROOT / "article_assets" / "part4_screens"
RULES = 'section[aria-label="Rules"]'
COUNTS = {"Case": 115, "Control": 58, "Neither": 980}
PATHS = [5, 33, 19, 0, 58]


def cards(page: Page) -> Locator:
    return page.locator("button[aria-pressed]", has_text="Neither").first.locator("..")


def select_rule(page: Page, name: str) -> None:
    button = page.locator(RULES).get_by_role("button", name=re.compile(rf"^{name}\b"))
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")


def open_named(page: Page, results: dict, prefix: str) -> dict:
    found = [p for p in results["patients"] if p["id"].startswith(prefix)]
    check(len(found) == 1, f"{len(found)} patients start with {prefix}")
    open_patient(page, found[0]["id"])
    records = found[0]["evidence_rows"]
    if records:
        expect(page.locator(EVIDENCE)).to_contain_text(f"Decided by {records} record")
    return found[0]


def shown(page: Page, name: str) -> list[str]:
    """Return the dates of the visible records whose name contains `name`."""
    items = page.locator(f"{EVIDENCE} ol > li", has_text=name).all_inner_texts()
    return [text.split("\n")[0].strip() for text in items]


def capture(page: Page, temp: Path) -> None:
    results = api("/emerge")
    counts = [results["counts"][key.lower()] for key in COUNTS]
    check(counts == list(COUNTS.values()), f"API: counts are {counts}")
    check([p["count"] for p in results["paths"]] == PATHS, "API: path counts differ")

    page.goto(URL)
    open_tab(page, "Published algorithm")
    expect(page.locator(RULES)).to_be_visible(timeout=TIMEOUT_MS)
    panel = page.locator(EVIDENCE)

    # 1: the overview.
    for label, count in COUNTS.items():
        card = page.locator("button[aria-pressed]", has_text=label).first
        expect_text(card.locator("span.font-serif"), f"{count:,}", f"{label} card")
    lines = page.locator(f"{RULES} li").all_inner_texts()
    ends = [int(re.search(r"(\d+) patients?$", line.strip()).group(1)) for line in lines]
    check(ends == PATHS, f"path counts on screen are {ends}")
    heading = page.get_by_role("heading", name="Published algorithm")
    shoot(page, temp / "01_overview.png", union_clip(heading, cards(page), page.locator(RULES)))

    # 2: a path 5 case with no diagnosis code.
    select_rule(page, "Path 5")
    patient = open_named(page, results, "4f2248")
    check(patient["path"] == "path_5", f"4f2248 is {patient['path']}")
    codes = [r for r in evidence_rows(page) if r["table"] == "conditions"]
    check(len(codes) == 3, f"4f2248 shows {len(codes)} condition rows")
    check(not shown(page, "Diabetes mellitus type 2"), "4f2248 shows a diagnosis code")
    check(len(shown(page, "insulin isophane")) == 2, "4f2248 insulin rows aren't folded to 2")
    shoot(page, temp / "02_path5_no_diagnosis.png", union_clip(panel))

    # 3: the patient it leaves out, with every HbA1c result unfolded.
    select_tier(page, "Neither", COUNTS["Neither"])
    select_rule(page, "C4")
    open_named(page, results, "a0f6ff")
    expect(panel).to_contain_text("Has a type 2 code, but fits no case path.")
    a1c = panel.locator("ol > li", has_text="HbA1c result")
    a1c.get_by_role("button", name=re.compile("more like this")).click()
    high = [r for r in evidence_rows(page) if r["value"] is not None and r["value"] >= 6.5]
    check(len(high) == 13, f"a0f6ff shows {len(high)} HbA1c results at or above 6.5%")
    check(len(shown(page, "Diabetes mellitus type 2")) == 1, "a0f6ff has no diagnosis code")
    shoot(page, temp / "03_left_out.png", union_clip(panel))

    # 4: metformin before insulin.
    select_tier(page, "Case", COUNTS["Case"])
    select_rule(page, "Path 1")
    patient = open_named(page, results, "539bfb")
    check(patient["path"] == "path_1", f"539bfb is {patient['path']}")
    first = shown(page, "Metformin")[0], shown(page, "insulin isophane")[0]
    check(first == ("2018-11-24", "2020-11-14"), f"539bfb first drug dates are {first}")
    shoot(page, temp / "04_date_order.png", union_clip(panel))

    # 5: a patient with nothing to show, because only a glucose test is missing.
    select_tier(page, "Neither", COUNTS["Neither"])
    select_rule(page, "C2")
    missing = min(p["id"] for p in results["patients"] if p["failed_controls"] == ["C2"])
    open_named(page, results, missing[:6])
    check(evidence_rows(page) == [], f"{missing[:6]} shows records")
    expect(panel).to_contain_text("the result comes from what's missing")
    shoot(page, temp / "05_no_glucose_test.png",
          union_clip(cards(page), page.locator(RULES), page.locator(PATIENTS), panel))  # fmt: skip


def main() -> int:
    try:
        urllib.request.urlopen(f"{API}/health", timeout=5)
    except OSError:
        print(f"The app isn't reachable at {URL}. Start it with `make dev`.", file=sys.stderr)
        return 1

    with sync_playwright() as playwright, tempfile.TemporaryDirectory() as temp_name:
        temp = Path(temp_name)
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport=VIEWPORT, device_scale_factor=SCALE)
            capture(page, temp)
        except (Mismatch, AssertionError) as mismatch:
            print(f"\nStopped, nothing was saved. {mismatch}", file=sys.stderr)
            return 1
        except PlaywrightError as error:
            print(f"\nCouldn't drive the app.\n{error}", file=sys.stderr)
            return 1
        finally:
            browser.close()

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        for shot in sorted(temp.glob("0*_*.png")):
            shutil.move(shot, OUT_DIR / shot.name)
    print(f"Saved to {OUT_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
