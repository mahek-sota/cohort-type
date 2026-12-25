# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.64.1"]  # matches the installed Chromium build; see the docstring
# ///
"""Capture the part 3 screenshots and GIF for the article.

Needs the app running (`make dev`), the full or extract data, and ffmpeg. Then, from anywhere:

    uv run scripts/capture_part3_screens.py

Playwright is pinned so it uses an already-installed Chromium. After changing the pin, run
`uv run --with playwright==<version> playwright install chromium` once.

Every number on screen is checked before its shot is taken. All shots go to a temporary folder
first and are moved into article_assets/part3_screens/ only if every check passed, so a mismatch
leaves the existing images untouched.

Shots 1 and 2 and every GIF frame share one clip, measured with the switch off. Turning it on
removes the preset's rationale and shortens the page, so the capture browser adds blank space below
the app (a style injected here, not an app change) to keep that clip inside the page.

The "lowest patient id" picks are computed from the API, not read off the page, and the page is
then checked against them.
"""

import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator, Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "article_assets" / "part3_screens"
URL = "http://localhost:5173"
API = f"{URL}/api"
VIEWPORT = {"width": 1280, "height": 800}
SCALE = 2
TIMEOUT_MS = 5000

COUNT = 'section[aria-label="Cohort"] p[aria-live="polite"]'
COUNT_TITLE = 'section[aria-label="Cohort"] h2'
BUILDER_CARD = 'section[aria-label="Definition"] > div:last-child'
EVIDENCE = 'section[aria-label="Evidence"]'
PATIENTS = 'section[aria-label="Patients"]'
SWITCH_TEXT = "Require a repeat result"

HBA1C_PRESET = "Any HbA1c at or above 6.5"
CODE_AND_LAB_RULE = "A diabetes diagnosis or complication code, and an HbA1c at or above 6.5%"
CODE_ONLY_RULE = "A diabetes diagnosis or complication code, but no HbA1c at or above 6.5%"
DROPOUT_PREFIX = "434130"

GIF_HOLD_MS = 1500
GIF_FPS = 12
GIF_WIDTH = 960
MAX_GIF_BYTES = 8 * 1024 * 1024


class Mismatch(Exception):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise Mismatch(message)


def api(path: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        f"{API}{path}", data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def expect_text(locator: Locator, expected: str, what: str) -> None:
    try:
        expect(locator).to_have_text(expected, timeout=TIMEOUT_MS)
    except AssertionError:
        shown = locator.inner_text()
        raise Mismatch(f"{what}: expected {expected!r}, the app shows {shown!r}") from None


def union_clip(*locators: Locator, pad: int = 16) -> dict:
    """A page-coordinate clip around several elements, for full-page screenshots."""
    scroll_y = locators[0].page.evaluate("window.scrollY")
    boxes = [loc.bounding_box() for loc in locators]
    left = min(b["x"] for b in boxes) - pad
    top = min(b["y"] for b in boxes) + scroll_y - pad
    right = max(b["x"] + b["width"] for b in boxes) + pad
    bottom = max(b["y"] + b["height"] for b in boxes) + scroll_y + pad
    return {"x": max(0, left), "y": max(0, top), "width": right - left, "height": bottom - top}


def shoot(page: Page, path: Path, clip: dict) -> None:
    page.mouse.move(0, 0)  # no hover styles in the shot
    page.wait_for_timeout(300)  # let the count marker's transition finish
    page.screenshot(path=path, clip=clip, full_page=True)
    print(f"  saved {path.name}")


def switch(page: Page) -> Locator:
    return page.locator("label", has_text=SWITCH_TEXT)


def switch_input(page: Page) -> Locator:
    return switch(page).locator("input")


def set_switch(page: Page, on: bool, expected_count: str, expected_title: str) -> None:
    if switch_input(page).is_checked() != on:
        switch(page).click()
    check(switch_input(page).is_checked() == on, f"switch should be {'on' if on else 'off'}")
    expect_text(page.locator(COUNT), expected_count, f"count with switch {'on' if on else 'off'}")
    expect_text(page.locator(COUNT_TITLE), expected_title, "count title")
    # Clicking scrolls the switch into view, and the count card is sticky, so it would be drawn
    # wherever the scroll left it. Every builder shot is taken from the top of the page.
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(100)


def open_tab(page: Page, label: str) -> None:
    page.get_by_role("tab", name=re.compile(rf"^{re.escape(label)}")).click()


def evidence_rows(page: Page) -> list[dict]:
    """Each row's table, date, value and CSV line, read from the evidence timeline."""
    rows = []
    for item in page.locator(f"{EVIDENCE} ol > li").all():
        text = item.inner_text()
        match = re.search(r"(\w+)\.csv line (\d+)", text)
        value = re.search(r"([\d.]+)%", text)
        rows.append(
            {
                "table": match.group(1),
                "line": int(match.group(2)),
                "date": text.split("\n")[0].strip(),
                "value": float(value.group(1)) if value else None,
            }
        )
    return rows


def wait_for_panel(page: Page, short_id: str) -> None:
    panel = page.locator(EVIDENCE)
    expect(panel.locator("h2")).to_contain_text(short_id, timeout=TIMEOUT_MS)
    expect(panel.get_by_text("Loading the records.")).to_have_count(0, timeout=TIMEOUT_MS)


def open_patient(page: Page, patient_id: str) -> None:
    """Page through the list until the patient's button shows, then open them."""
    short = patient_id[:6]
    for _ in range(200):
        button = page.locator(f"{PATIENTS} li button", has_text=short)
        if button.count():
            button.click()
            wait_for_panel(page, short)
            return
        nxt = page.locator(PATIENTS).get_by_role("button", name="Next")
        check(nxt.is_enabled(), f"patient {short} isn't in the list")
        nxt.click()
    raise Mismatch(f"patient {short} not found after paging")


def select_tier(page: Page, label: str, expected_count: int) -> None:
    card = page.locator("button[aria-pressed]", has_text=label).first
    card.click()
    expect(card).to_have_attribute("aria-pressed", "true")
    expect_text(card.locator("span.font-serif"), f"{expected_count:,}", f"{label} card count")


def open_builder(page: Page) -> None:
    page.goto(URL)
    page.get_by_role("button", name=HBA1C_PRESET).click()
    expect_text(page.locator(COUNT_TITLE), HBA1C_PRESET, "count title after picking the preset")
    expect_text(page.locator(COUNT), "41", "HbA1c preset count")
    switch(page).scroll_into_view_if_needed()
    page.evaluate("window.scrollTo(0, 0)")


def png_size(path: Path) -> tuple[int, int]:
    return struct.unpack(">II", path.read_bytes()[16:24])


def builder_clip(page: Page) -> dict:
    return union_clip(page.locator('section[aria-label="Cohort"]'), page.locator(BUILDER_CARD))


def record_gif(page: Page, temp: Path, clip: dict) -> Path:
    """Off → on → off, from timed 2x screenshots of the same clip, so it matches the PNGs."""
    frames: list[tuple[Path, float]] = []

    def hold(ms: int) -> None:
        end = time.monotonic() + ms / 1000
        while time.monotonic() < end:
            frame = temp / f"frame{len(frames):04d}.png"
            page.screenshot(path=frame, clip=clip, full_page=True)
            frames.append((frame, time.monotonic()))

    page.mouse.move(0, 0)
    hold(GIF_HOLD_MS)
    set_switch(page, True, "35", "Custom definition")
    page.mouse.move(0, 0)
    hold(GIF_HOLD_MS)
    set_switch(page, False, "41", HBA1C_PRESET)
    page.mouse.move(0, 0)
    hold(GIF_HOLD_MS)

    sizes = {png_size(frame) for frame, _ in frames}
    check(len(sizes) == 1, f"GIF frames differ in size: {sizes}")

    # Each frame lasts until the next was taken, so pauses keep their real length.
    listing = temp / "frames.txt"
    lines = []
    for (frame, at), (_, nxt) in zip(
        frames, [*frames[1:], (None, frames[-1][1] + 0.1)], strict=True
    ):
        lines += [f"file '{frame.name}'", f"duration {nxt - at:.3f}"]
    lines.append(f"file '{frames[-1][0].name}'")
    listing.write_text("\n".join(lines) + "\n")

    gif = temp / "03_switch_toggle.gif"
    filters = (
        f"fps={GIF_FPS},scale={GIF_WIDTH}:-1:flags=lanczos,split[a][b];"
        "[a]palettegen=stats_mode=diff[palette];"
        "[b][palette]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(listing), "-filter_complex", filters, "-loop", "0", str(gif)],
        check=True,
    )  # fmt: skip
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "frame=duration_time", "-of", "csv=p=0",
         str(gif)],
        check=True, capture_output=True, text=True,
    ).stdout.split()  # fmt: skip
    seconds = sum(float(d) for d in probe)
    check(seconds >= 3 * GIF_HOLD_MS / 1000 * 0.9, f"GIF lasts {seconds:.1f}s, frames were lost")
    size = gif.stat().st_size
    check(size <= MAX_GIF_BYTES, f"GIF is {size / 1024 / 1024:.1f} MB, over 8 MB")
    print(f"  saved {gif.name} ({size / 1024 / 1024:.2f} MB, {seconds:.1f}s)")
    return gif


def capture(page: Page, temp: Path) -> None:
    # Expected values that come from the API rather than the page.
    confirmed_ids = [
        p["id"]
        for p in api(
            "/cohort",
            {"evidence": "labs", "hba1c_threshold": 6.5, "hba1c_confirmation": "two_dates"},
        )["patients"]
    ]
    check(len(confirmed_ids) == 35, f"API: confirmed lab cohort is {len(confirmed_ids)}, not 35")
    lowest_confirmed = min(confirmed_ids)
    tiers = api("/tiers")
    check(
        [t["count"] for t in tiers["tiers"]] == [41, 128, 984],
        f"API: tier counts are {[t['count'] for t in tiers['tiers']]}",
    )
    dropout = [p for p in tiers["patients"] if p["id"].startswith(DROPOUT_PREFIX)]
    check(len(dropout) == 1, f"API: {len(dropout)} patients start with {DROPOUT_PREFIX}")
    dropout = dropout[0]
    check(dropout["id"] not in confirmed_ids, f"{DROPOUT_PREFIX} passes the repeat rule")
    check(dropout["tier"] == "confirmed", f"{DROPOUT_PREFIX} is {dropout['tier']}")
    lowest_probable = min(p["id"] for p in tiers["patients"] if p["tier"] == "probable")

    # 1 and 2: the switch.
    print("Definition tab:")
    open_builder(page)
    page.add_style_tag(content="body { padding-bottom: 1000px; }")
    set_switch(page, False, "41", HBA1C_PRESET)
    clip = builder_clip(page)
    shoot(page, temp / "01_switch_off.png", clip)
    set_switch(page, True, "35", "Custom definition")
    shoot(page, temp / "02_switch_on.png", clip)
    check(
        png_size(temp / "01_switch_off.png") == png_size(temp / "02_switch_on.png"),
        "shots 1 and 2 differ in size",
    )

    # 3: the GIF, from the same view with the switch back off.
    set_switch(page, False, "41", HBA1C_PRESET)
    record_gif(page, temp, clip)

    # 4: a confirmed patient's evidence.
    print("Patients tab:")
    set_switch(page, True, "35", "Custom definition")
    open_tab(page, "Patients")
    expect_text(page.get_by_role("tab", name=re.compile("^Patients")), "Patients (35)", "tab")
    first = page.locator(f"{PATIENTS} li button").first
    expect(first).to_contain_text(lowest_confirmed[:6])
    first.click()
    wait_for_panel(page, lowest_confirmed[:6])
    rows = evidence_rows(page)
    dates = {r["date"] for r in rows if r["table"] == "observations"}
    check(len(dates) >= 2, f"confirmed patient shows {len(dates)} qualifying date(s)")
    check(all(r["value"] >= 6.5 for r in rows), "a shown result is below 6.5")
    shoot(page, temp / "04_confirmed_evidence.png", union_clip(page.locator(EVIDENCE)))

    # 5: the tier overview.
    print("Case tiers tab:")
    open_tab(page, "Case tiers")
    cards = page.locator("button[aria-pressed]", has_text="Not a case").locator("..")
    expect(cards).to_be_visible(timeout=TIMEOUT_MS)
    for label, count in [("Confirmed", 41), ("Probable", 128), ("Not a case", 984)]:
        card = page.locator("button[aria-pressed]", has_text=label).first
        expect_text(card.locator("span.font-serif"), f"{count:,}", f"{label} card")
    heading = page.get_by_role("heading", name="Case tiers")
    rules_box = page.get_by_text("Confirmed if any of these is true").locator("..")
    shoot(page, temp / "05_tiers_overview.png", union_clip(heading, cards, rules_box))

    # 6: the dropout who stays confirmed.
    select_tier(page, "Confirmed", 41)
    open_patient(page, dropout["id"])
    panel = page.locator(EVIDENCE)
    shown_rules = panel.locator("ul > li").all_inner_texts()
    check(shown_rules == [CODE_AND_LAB_RULE], f"{DROPOUT_PREFIX} shows rules {shown_rules}")
    check(panel.get_by_text("Confirmed", exact=True).count() == 1, "tier label isn't Confirmed")
    rows = evidence_rows(page)
    labs = [(r["date"], r["value"]) for r in rows if r["table"] == "observations"]
    codes = [r for r in rows if r["table"] == "conditions"]
    check(labs == [("2004-07-20", 7.6)], f"{DROPOUT_PREFIX} lab rows are {labs}")
    check(len(codes) >= 1, f"{DROPOUT_PREFIX} shows no diabetes code")
    shoot(page, temp / "06_tier_dropout.png", union_clip(panel))

    # 7: a probable patient.
    page.locator(EVIDENCE).get_by_role("button", name="Close").click()
    select_tier(page, "Probable", 128)
    first = page.locator(f"{PATIENTS} li button").first
    expect(first).to_contain_text(lowest_probable[:6])
    first.click()
    wait_for_panel(page, lowest_probable[:6])
    panel = page.locator(EVIDENCE)
    shown_rules = panel.locator("ul > li").all_inner_texts()
    check(shown_rules == [CODE_ONLY_RULE], f"probable patient shows rules {shown_rules}")
    rows = evidence_rows(page)
    check(rows and all(r["table"] == "conditions" for r in rows), "probable patient has lab rows")
    page.evaluate("window.scrollTo(0, 0)")
    # End on a list-row edge at or below the panel, so no row is cut in half.
    clip = union_clip(cards, panel)
    bottom = clip["y"] + clip["height"]
    row_edges = [
        b["y"] + b["height"]
        for b in (r.bounding_box() for r in page.locator(f"{PATIENTS} li").all())
    ]
    clip["height"] = min([e for e in row_edges if e >= bottom - 16] or [bottom]) - clip["y"]
    shoot(page, temp / "07_tier_probable.png", clip)


def main() -> int:
    if shutil.which("ffmpeg") is None:
        print("ffmpeg is not installed.", file=sys.stderr)
        return 1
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
        except Mismatch as mismatch:
            print(f"\nStopped, nothing was saved. {mismatch}", file=sys.stderr)
            return 1
        except PlaywrightError as error:
            print(f"\nCouldn't drive the app.\n{error}", file=sys.stderr)
            return 1
        finally:
            browser.close()

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        for shot in sorted(temp.glob("0*_*.*")):
            shutil.move(shot, OUT_DIR / shot.name)
    print(f"Saved to {OUT_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
