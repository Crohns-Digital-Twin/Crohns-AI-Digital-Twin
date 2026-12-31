"""Opt-in offline parity test. Requires Python Playwright and Chromium.

python verify_browser.py PRIVATE_HTML PRIVATE_REFERENCE_JSON [CHROMIUM_PATH] [--fast | --small]

Use trusted private exports, never public CI inputs. The supplied JSON comes from
the V3 Python engine, not from parsing the browser's copy of the data. No case
identifiers, individual values, traces, or screen captures are written to disk.

The default sweep runs WebGL as supplied. Clicks within a case are synchronous,
so the browser may coalesce animation frames. --fast suppresses only the timeline
draw calls during the exhaustive value sweep. All control handlers, geometry
calculations and score assignments still run. Both modes include real WebGL
rendering at native resolution for representative cases before the sweep.
--small keeps all drawing calls, reducing device scale for the bulk sweep only.
"""
import argparse
import json
import math
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright, Error as BrowserError


def check(condition, message):
    if not condition:
        raise SystemExit("FAIL " + message)


def reference(path):
    cases = json.loads(path.read_text(encoding="utf-8"))
    check(len(cases) == len({r["id"] for r in cases}) == 196, "Expected 196 distinct case codes")
    check(Counter(r["split"] for r in cases) == {"train": 156, "test": 40}, "Unexpected split")
    for r in cases:
        for model in ("mixed", "clinical"):
            for path in ("updated", "forecast"):
                values = r["models"][model][path]
                check(len(values) == 5 and all(math.isfinite(v) and 0 <= v <= 1
                      and v == round(v, 4) for v in values), "Invalid score or visit count")
        clinical = r["models"]["clinical"]
        check(len(set(clinical["updated"] + clinical["forecast"])) == 1,
              "Clinical model changed with fixed inputs")
        if not r["sample"]:
            mixed = r["models"]["mixed"]
            check(mixed["forecast"] == mixed["updated"], "Paths differ without a biopsy")
    return cases


# Only return a fixed diagnostic if a browser assertion fails. Never log case data.
TEST = r"""
({rows, representative}) => {
  const el = name => document.getElementById(name);
  const txt = name => el(name).textContent.trim();
  const control = el('patient');
  let total = 0;
  for (const row of rows) {
    control.value = row.id;
    control.dispatchEvent(new Event('change', {bubbles: true}));
    for (const model of representative ? ['mixed'] : ['mixed', 'clinical']) {
      if (el(model).getAttribute('aria-pressed') !== 'true') el(model).click();
      for (const lane of representative ? ['updated'] : ['updated', 'forecast']) {
        if (el(lane).getAttribute('aria-pressed') !== 'true') el(lane).click();
        for (const i of representative ? [1] : [0, 1, 2, 3, 4]) {
          document.querySelector('button[data-step="' + i + '"]').click();
          const score = row.models[model][lane][i];
          const shown = score.toFixed(4);
          const month = String(i * 6);
          const source = !i ? 'Surgery sample' : model === 'clinical' ? 'Fixed inputs' :
            i === 1 && lane === 'updated' && row.sample ? 'Biopsy update' : 'Simulation';
          const chart = document.querySelector('#chart circle[data-visit="' + i + '"]');
          const gut = el('gut'), ring = el('gl');
          if (control.value !== row.id || txt('caseName') !== row.id) return 'case selector';
          if (el('root').dataset.ready !== 'yes') return 'case readiness';
          if ([model, lane].some(id => el(id).getAttribute('aria-pressed') !== 'true') ||
              !document.querySelector('button[data-step="' + i + '"][aria-pressed="true"]'))
            return 'selected model, path or visit';
          if (['score','gutValue','ringValue'].some(id => txt(id) !== shown))
            return 'visible score';
          if (txt('align') !== 'All three views agree') return 'alignment status';
          if (txt('source') !== source) return 'visit source';
          if (!chart || chart.dataset.score !== shown) return 'SVG point';
          const box = chart.ownerSVGElement.viewBox.baseVal;
          if (!(Math.abs((+chart.getAttribute('cx') - 31) / (box.width - 54) * 4 - i) < 1e-6 &&
                Math.abs(1 - (+chart.getAttribute('cy') - 10) / (box.height - 34) - score) < 1e-6))
            return 'SVG coordinates';
          const cells = document.querySelector('#rows tr.active')?.cells;
          if (!cells || cells[0].textContent !== (i ? 'Month ' + month : 'Surgery') ||
              cells[1].textContent !== row.models[model].updated[i].toFixed(4) ||
              cells[2].textContent !== row.models[model].forecast[i].toFixed(4))
            return 'visit table';
          const delta = i ? score - row.models[model][lane][i - 1] : null;
          if (cells[3].textContent !== txt('delta') ||
              (i ? !(Math.abs(+txt('delta') - delta) < 1e-6) : txt('delta') !== '—'))
            return 'change since previous visit';
          if (gut.dataset.score !== shown || gut.dataset.month !== month) return 'anatomy inputs';
          if (ring.dataset.score !== shown || ring.dataset.month !== month) return 'timeline inputs';
          if (!(Math.abs(+ring.dataset.y - (0.95 + 1.15 * score)) <= 1e-6)) return 'timeline vertex';
          const label = gut.querySelector('canvas').getAttribute('aria-label') || '';
          if (!label.includes(shown) || !label.includes('month ' + month + ',')) return 'anatomy label';
          total++;
        }
      }
    }
  }
  return total;
}
"""

GL_OK = """() => {
  const a = document.querySelector('#gut canvas').getContext('webgl2');
  const t = document.querySelector('#gl').getContext('webgl');
  return [a,t].every(gl => gl && !gl.isContextLost() &&
    gl.drawingBufferWidth > 0 && gl.drawingBufferHeight > 0);
}"""


def verify(page, rows, representative=False):
    result = page.evaluate(TEST, {"rows": rows, "representative": representative})
    if isinstance(result, str):
        check(False, "UI comparison rejected " + result)
    check(result == len(rows) * (1 if representative else 20), "Incomplete case sweep")
    return result


def browser_checks(browser, cases, html, fast, small):
    issues = []
    page = browser.new_page(offline=True, viewport={"width": 1440, "height": 960},
                            reduced_motion="reduce")
    page.set_default_timeout(45000)
    page.on("pageerror", lambda _: issues.append("script"))
    page.on("request", lambda req: issues.append("network") if req.url.startswith(("http:", "https:")) else None)
    page.goto(html.resolve().as_uri())
    page.wait_for_selector('#root[data-ready="yes"]')
    codes = page.locator('#patient option').evaluate_all("opts => opts.map(o => o.value)")
    check(len(codes) == 196 and set(codes) == {r["id"] for r in cases}, "Wrong selector contents")
    check(page.evaluate(GL_OK), "Native WebGL canvases unavailable")
    print("PASS 196 distinct case codes in the offline selector and both WebGL contexts active.", flush=True)

    samples = [next(r for r in cases if r["split"] == split and r["sample"] == sample)
               for split in ("train", "test") for sample in (False, True)]
    score_at_followup = lambda r: r["models"]["mixed"]["updated"][1]
    low, high = min(cases, key=score_at_followup), max(cases, key=score_at_followup)
    snapshots = []
    for row in samples + [low, high]:
        verify(page, [row], representative=True)
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))")
        if row is low or row is high:
            snapshots.append([page.locator(selector).screenshot() for selector in ("#gut canvas", "#gl")])
    check(len(snapshots) >= 2 and all(a != b for a, b in zip(*snapshots[-2:])), "Unchanged 3D canvas")
    check(not issues, "Unexpected script error or network request")
    print("PASS real six-month rendering across split and biopsy groups. Both canvases changed between score extremes.", flush=True)
    del snapshots

    if fast:
        page.evaluate("""() => {
          const gl = document.getElementById('gl').getContext('webgl');
          gl.drawElements = gl.drawArrays = () => {};
        }""")
        print("Bulk checks: timeline draw calls suppressed. Checking input values and geometry, not pixels.", flush=True)
    elif small:
        client = page.context.new_cdp_session(page)
        client.send("Emulation.setDeviceMetricsOverride", {
            "width": 1440, "height": 960, "deviceScaleFactor": .25, "mobile": False})
        print("Bulk checks: all WebGL calls active. Device scale 0.25. The browser may coalesce anatomy frames.", flush=True)
    else:
        print("Bulk checks: WebGL enabled. Browser may coalesce successive anatomy frames.", flush=True)

    total = 0
    batch_size = 49 if fast else 7
    for start in range(0, len(cases), batch_size):
        total += verify(page, cases[start:start + batch_size])
        check(page.evaluate(GL_OK), "Lost WebGL context")
        check(not issues, "Unexpected script error or network request")
        if total % 980 == 0:
            print("Checked", total, "of 3920 states.", flush=True)
    check(total == 3920, "Incomplete coverage")
    print("PASS 196 cases × 2 models × 2 paths × 5 visits. Dashboard, SVG, anatomy and timeline agree to 4 decimals.")
    print("PASS case identity, visit month, source, and active timeline vertex within 1e-6.")
    print("PASS table values for both paths, visible score labels, changes and selected SVG coordinates.")
    print("This checks software consistency, not medical accuracy.")


def main():
    cli = argparse.ArgumentParser(description="Check the offline private V3 viewer against engine output.")
    cli.add_argument("html", type=Path)
    cli.add_argument("json", type=Path)
    cli.add_argument("chromium", nargs="?", help="Optional path to a Chromium executable")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--fast", action="store_true", help="Skip only timeline draw calls during the bulk sweep")
    mode.add_argument("--small", action="store_true", help="Keep all draw calls with reduced device scale in the bulk sweep")
    args = cli.parse_args()
    cases = reference(args.json)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium, headless=True, args=[
            "--enable-webgl", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            browser_checks(browser, cases, args.html, args.fast, args.small)
        finally:
            browser.close()


if __name__ == "__main__":
    try:
        main()
    except BrowserError:
        raise SystemExit("FAIL Browser error. Check Chromium, WebGL and the private export.") from None
