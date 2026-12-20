"""Browser checks against the real server and built UI. Skipped when Chrome or frontend/dist is missing.

Screenshots and a results file are written to docs/verification/. Nothing here uses fixtures for data:
the page talks to a live uvicorn process with an empty temporary database.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"
SHOTS = ROOT / "docs" / "verification" / "screenshots"
CHROME = os.environ.get("FLOWMIND_CHROME") or shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
pytestmark = [pytest.mark.browser, pytest.mark.skipif(not CHROME or not (DIST / "index.html").is_file(), reason="needs Chrome and a built frontend")]
PRESETS = ["Neural Nexus", "Porcelain", "Blueprint", "Copper Atelier", "Orchid", "Field Notes"]
REPORT: dict = {}

AUDIT = """() => {
  const parse = (s) => { let m = s.match(/rgba?\\(([^)]+)\\)/); if (m) { const p = m[1].split(/[ ,/]+/).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; }
    m = s.match(/color\\(srgb ([^)]+)\\)/); if (m) { const p = m[1].split(/[ /]+/).map(Number); return [p[0]*255, p[1]*255, p[2]*255, p.length > 3 ? p[3] : 1]; } return [0,0,0,0]; };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126*f(c[0]) + 0.7152*f(c[1]) + 0.0722*f(c[2]); };
  const over = (top, bot) => { const a = top[3]; return [top[0]*a + bot[0]*(1-a), top[1]*a + bot[1]*(1-a), top[2]*a + bot[2]*(1-a), 1]; };
  const bgOf = (el) => { const stack = []; for (let e = el; e; e = e.parentElement) { const cs = getComputedStyle(e); if (cs.backgroundImage !== 'none' && e !== document.body) return null; const c = parse(cs.backgroundColor); if (c[3] > 0) { stack.push(c); if (c[3] >= 1) break; } }
    let base = parse(getComputedStyle(document.documentElement).backgroundColor); for (let i = stack.length - 1; i >= 0; i--) base = over(stack[i], base); return base; };
  let worst = 99, bad = [], n = 0;
  for (const el of document.querySelectorAll('main *, header.top *, nav *')) {
    if (el.closest('svg') || el.closest('.toast') || !el.offsetParent) continue;
    if (![...el.childNodes].some((c) => c.nodeType === 3 && c.textContent.trim())) continue;
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || Number(cs.opacity) < 1 || el.closest(':disabled')) continue;
    const bg = bgOf(el); if (!bg) continue; const fg = over(parse(cs.color), bg);
    const a = lum(fg), b = lum(bg), r = (Math.max(a,b) + 0.05) / (Math.min(a,b) + 0.05); n++;
    if (r < worst) worst = r; if (r < 4.5) bad.push(el.tagName + '.' + el.className + ' "' + el.textContent.trim().slice(0, 24) + '" ' + r.toFixed(2));
  }
  return { worst: Number(worst.toFixed(2)), below: bad.slice(0, 8), checked: n };
}"""
OVERLAP = """() => { const out = []; const els = [...document.querySelectorAll('main .kpi, main .card, header.top > *, main .page-h > *')].filter(e => e.offsetParent);
  for (let i = 0; i < els.length; i++) for (let j = i + 1; j < els.length; j++) { const a = els[i], b = els[j]; if (a.contains(b) || b.contains(a) || !!a.closest('header.top') !== !!b.closest('header.top')) continue;  /* the sticky header sits over scrolled content by design */ const x = a.getBoundingClientRect(), y = b.getBoundingClientRect();
    const w = Math.min(x.right, y.right) - Math.max(x.left, y.left), h = Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top); if (w > 2 && h > 2) out.push(a.className + ' x ' + b.className); }
  return { overlaps: out.slice(0, 5), hscroll: document.documentElement.scrollWidth - window.innerWidth }; }"""


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("srv")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    env = {**os.environ, "FLOWMIND_DATABASE_URL": f"sqlite:///{tmp}/b.db", "FLOWMIND_DATA_DIR": str(tmp / "data"), "FLOWMIND_FRONTEND_DIST": str(DIST), "FLOWMIND_LLM_PROVIDER": "offline", "FLOWMIND_SYNC_RUNS": "0", "FLOWMIND_DEMO_RATE_LIMIT": "500"}
    for k in list(env):
        if k.lower() in ("http_proxy", "https_proxy", "all_proxy"):
            env.pop(k)
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "flowmind.api:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT / "backend", env=env)
    url = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            if httpx.get(url + "/api/health", timeout=1, trust_env=False).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.25)
    else:
        p.kill()
        pytest.fail("server did not start")
    yield url
    p.terminate()
    p.wait(5)
    (ROOT / "docs" / "verification" / "browser_results.json").write_text(json.dumps(REPORT, indent=1))


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox", "--no-proxy-server"])
        yield b
        b.close()


def enter_demo(browser, server, width=1440, height=900, **kw):
    ctx = browser.new_context(viewport={"width": width, "height": height}, accept_downloads=True, **kw)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(server)
    page.get_by_role("button", name="Open the demo").click()
    page.get_by_role("heading", name="Is the repeat-Approve loop worth a trial change?").wait_for(timeout=20000)
    page.errors = errors
    return ctx, page


def api_of(page, server):
    tok = page.evaluate("sessionStorage.getItem('fm.token')")
    ws = page.evaluate("sessionStorage.getItem('fm.ws')")
    return httpx.Client(base_url=f"{server}/api/ws/{ws}", headers={"Authorization": f"Bearer {tok}"}, trust_env=False), tok


def kpi(page, label):
    return page.locator(".kpi", has_text=label).locator(".kpi-value").inner_text().replace("\n", " ")


def test_first_viewport_labels_match_api(browser, server):
    SHOTS.mkdir(parents=True, exist_ok=True)
    ctx, page = enter_demo(browser, server)
    c, _ = api_of(page, server)
    rid = page.evaluate("sessionStorage.getItem('fm.run')")
    run = c.get(f"/runs/{rid}").json()["result"]
    assert kpi(page, "Completed cases").startswith("100") and run["analysis"]["cases"]["completed"]["value"] == 100
    assert kpi(page, "Cases repeating Approve").startswith("20%") and "20 of 100" in page.locator(".kpi", has_text="Cases repeating Approve").inner_text()
    assert kpi(page, "Approve events").startswith("120")
    assert kpi(page, "Extra case-hours in the loop").startswith("960")
    est = page.locator(".kpi.est")
    assert est.locator(".kpi-value").inner_text().startswith("480") and "ESTIMATED" in est.inner_text().upper()
    # key interaction inside the first viewport: assumption slider, run button, export
    for loc in [page.get_by_label("Share of extra wait removed"), page.get_by_role("button", name="Run again"), page.get_by_role("button", name="Meeting brief"), est]:
        box = loc.bounding_box()
        assert box and box["y"] + box["height"] <= 900, loc
    with page.expect_download() as d:
        page.get_by_role("button", name="Meeting brief").click()
    brief = Path(d.value.path()).read_text()
    assert "960" in brief and "480" in brief and "ESTIMATED" in brief
    shutil.copy(d.value.path(), ROOT / "docs" / "verification" / "sample_brief.html")
    assert page.errors == []
    REPORT["first_viewport"] = "pass"
    ctx.close()


def test_editable_assumption_runs_live_and_changes_result(browser, server):
    ctx, page = enter_demo(browser, server)
    sl = page.get_by_label("Share of extra wait removed")
    sl.focus()
    for _ in range(5):
        page.keyboard.press("ArrowLeft")  # 50% -> 25%, by keyboard
    page.get_by_role("button", name="Run with this assumption").click()
    page.locator(".kpi.est .kpi-value", has_text="240").wait_for(timeout=20000)
    assert kpi(page, "Extra case-hours in the loop").startswith("960")  # observation unchanged
    page.get_by_role("button", name="Load a synthetic later period and compare").click()
    page.locator(".pvo").wait_for(timeout=20000)
    t = page.locator(".pvo").inner_text()
    assert "36" in t and "30" in t  # projected 48*(1-0.25)=36 h, later observed 30 h
    page.screenshot(path=str(SHOTS / "decision_followup_1440.png"), full_page=True)
    REPORT["live_run"] = "pass"
    ctx.close()


def test_map_selection_trace_and_graph_data_agreement(browser, server):
    ctx, page = enter_demo(browser, server)
    c, _ = api_of(page, server)
    rid = page.evaluate("sessionStorage.getItem('fm.run')")
    res = c.get(f"/runs/{rid}").json()["result"]["analysis"]
    page.get_by_role("link", name="Process map").click()
    page.locator(".pedge").first.wait_for()
    labels = page.locator(".pedge").evaluate_all("els => els.map(e => e.getAttribute('aria-label'))")
    want = sorted(f"{e['source']} to {e['target']}: {e['count']['value']} transitions" for e in res["edges"])
    assert sorted(x.split(",")[0] for x in labels) == want
    rows = page.locator("table.sel").first.locator("tbody tr")
    assert "80" in rows.nth(0).inner_text() and "20" in rows.nth(1).inner_text() and "100" in rows.nth(2).inner_text()
    loop = page.get_by_role("button", name="Approve to Verify: 20 transitions")
    loop.focus()
    page.keyboard.press("Enter")  # keyboard operation of the graph
    page.get_by_text("20 cases in transition Approve → Verify").wait_for()
    trace = page.locator(".card", has_text="Case trace").inner_text()
    assert trace.count("Approve") >= 2 and "ORD-" not in trace and "48" in trace
    page.get_by_role("button", name="Next case").click()
    page.get_by_text("2 / 20").wait_for()
    th = page.locator("th", has_text="Mean wait")
    th.get_by_role("button").click()
    assert th.get_attribute("aria-sort") == "descending"
    assert page.locator(".card", has_text="Sortable").locator("tbody tr").first.inner_text().startswith("Approve\tVerify")  # longest mean wait first
    page.get_by_label("Delay shading").check()
    assert " h" in page.locator(".pedge.loop text").text_content()  # delay shown as text as well as line strength
    page.screenshot(path=str(SHOTS / "map_1440.png"), full_page=True)
    REPORT["graph_data_agreement"] = {"edges_checked": len(want), "result": "pass"}
    ctx.close()


def test_six_presets_light_dark_contrast_and_state_preserved(browser, server):
    ctx, page = enter_demo(browser, server)
    # unsaved edit + selection + step-mode run in progress
    page.get_by_label("Step through one agent at a time").check()
    page.get_by_role("button", name="Run again").click()
    page.get_by_role("button", name="Next step").wait_for(timeout=15000)
    page.get_by_role("button", name="Next step").click()
    page.locator(".agents li.done").first.wait_for()
    page.get_by_role("link", name="Process map").click()
    page.get_by_text("This run is paused").wait_for()  # partial state is stated, not faked
    page.get_by_role("link", name="Saved runs").click()
    page.locator(".runb").nth(1).click()  # open the finished run
    page.get_by_role("link", name="Process map").click()
    page.locator(".pedge.loop text").click()  # the loop label; there must be exactly one loop edge
    page.get_by_label("Loops only").check()
    page.evaluate("window.scrollTo(0, 260)")
    y0 = page.evaluate("window.scrollY")
    page.get_by_role("button", name="Appearance").click()
    matrix = {}
    for name in PRESETS:
        page.get_by_role("radio", name=name).click()
        for scheme in ("Light", "Dark"):
            page.get_by_role("radio", name=scheme, exact=True).click()
            page.wait_for_timeout(260)
            key = f"{name} / {scheme}"
            assert page.locator("html").get_attribute("data-scheme") == scheme.lower()
            assert page.get_by_role("button", name="Approve to Verify: 20 transitions").get_attribute("aria-pressed") == "true", key
            assert page.get_by_label("Loops only").is_checked() and abs(page.evaluate("window.scrollY") - y0) < 2, key
            a = page.evaluate(AUDIT)
            o = page.evaluate(OVERLAP)
            matrix[key] = {**a, **o}
            page.screenshot(path=str(SHOTS / f"theme_{name.lower().replace(' ', '-')}_{scheme.lower()}_1440.png"))
    REPORT["theme_matrix"] = matrix
    assert len(matrix) == 12
    assert all(m["worst"] >= 4.5 for m in matrix.values()), {k: v["below"] for k, v in matrix.items() if v["worst"] < 4.5}
    assert all(not m["overlaps"] for m in matrix.values())
    # high contrast, density, type size, motion
    page.get_by_role("radio", name="High").click()
    page.wait_for_timeout(300)  # colour transition
    assert page.evaluate(AUDIT)["worst"] >= 7
    page.get_by_role("radio", name="Compact").click()
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--row')").strip() == "30px"
    page.get_by_role("radio", name="Off", exact=True).click()
    assert page.evaluate("getComputedStyle(document.querySelector('.btn')).transitionDuration").startswith("0s")
    # the paused run is still paused and can finish after all that switching
    page.get_by_role("button", name="Keep").click()
    page.get_by_role("button", name="Close Appearance studio").click()
    page.get_by_role("link", name="Saved runs").click()
    page.locator(".runb").first.click()
    page.get_by_role("button", name="Run the rest").click()
    page.get_by_role("button", name="Open result").wait_for(timeout=20000)
    assert page.locator(".checks li.bad").count() == 0 and page.locator(".checks li.ok").count() >= 10
    page.screenshot(path=str(SHOTS / "runs_monitor_1440.png"), full_page=True)
    # reload: saved appearance is applied before the app script runs (no flash)
    page.route("**/assets/*.js", lambda r: r.abort())
    page.reload()
    assert page.locator("html").get_attribute("data-preset") == "field-notes" and page.locator("html").get_attribute("data-scheme") == "dark"
    assert page.evaluate("getComputedStyle(document.documentElement).backgroundColor") != "rgb(255, 255, 255)"
    REPORT["state_preserved_during_theme_switch"] = "pass"
    REPORT["no_flash_on_reload"] = "pass"
    ctx.close()


@pytest.mark.parametrize("width,height", [(390, 844), (768, 1024), (1440, 900)])
def test_responsive_no_overflow_and_touch_targets(browser, server, width, height):
    ctx, page = enter_demo(browser, server, width, height)
    out = {}
    for link, slug in [("Decision lab", "decision"), ("Investigate", "investigate"), ("Process map", "map"), ("Conformance", "conformance"), ("Import & connect", "sources"), ("Evidence & review", "evidence"), ("Settings", "settings")]:
        page.get_by_role("link", name=link).click()
        page.wait_for_timeout(350)
        o = page.evaluate(OVERLAP)
        if o["hscroll"] > 1:
            o["widest"] = page.evaluate("() => [...document.querySelectorAll('main *')].filter(e => e.getBoundingClientRect().right > innerWidth + 2 && !e.closest('.scroll-x') && !e.closest('.pmap')).slice(0, 4).map(e => e.tagName + '.' + e.className)")
        small = page.evaluate("() => [...document.querySelectorAll('main button, nav a, header.top button, main select, main input:not([type=checkbox]):not([type=range])')].filter(e => e.offsetParent && !e.classList.contains('link') && !e.classList.contains('sr') && !e.closest('table')).filter(e => { const r = e.getBoundingClientRect(); return r.height < 30 || r.width < 24; }).map(e => e.className + ':' + e.textContent.slice(0, 16))")
        out[slug] = {**o, "small_targets": small[:5]}
        page.screenshot(path=str(SHOTS / f"{slug}_{width}.png"), full_page=True)
        assert o["hscroll"] <= 1, (slug, width, o)
        assert not o["overlaps"], (slug, width, o)
        assert not small, (slug, width, small)
    REPORT[f"responsive_{width}"] = out
    assert page.errors == []
    ctx.close()


def test_keyboard_focus_presenter_ask_and_states(browser, server):
    ctx, page = enter_demo(browser, server)
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.className") == "skip"
    page.keyboard.press("Tab")
    ring = page.evaluate("getComputedStyle(document.activeElement).boxShadow")
    assert ring and ring != "none"  # visible focus
    # Ask panel: evidence-linked answer; proposals unavailable in offline mode, stated plainly
    page.get_by_role("button", name="Ask").click()
    page.get_by_role("button", name="Why does this loop matter?").click()
    page.locator(".qa", has_text="20 of 100").wait_for()
    assert page.locator(".qa .ev button").count() >= 1
    page.get_by_role("button", name="Save this assumption as a scenario").click()
    page.get_by_text("off in offline mode").wait_for()
    page.get_by_role("button", name="Close Ask panel").click()
    # switch to assisted: preview first, nothing changes until created and approved
    page.get_by_role("link", name="Settings").click()
    page.get_by_role("radio", name="Assisted").click()
    page.get_by_text("Mode is now assisted").wait_for()
    page.get_by_role("link", name="Decision lab").click()
    page.get_by_role("button", name="Ask").click()
    page.get_by_role("button", name="Save this assumption as a scenario").click()
    page.get_by_text("Preview of the change").wait_for()
    page.get_by_role("button", name="Create proposal").click()
    page.get_by_role("button", name="Close Ask panel").click()
    page.get_by_role("link", name="Evidence & review").click()
    acts = page.locator(".acts")  # scoped and exact: "Approve" is also a step name elsewhere on the page (audit finding F-06)
    acts.get_by_role("button", name="Approve", exact=True).click()
    acts.get_by_role("button", name="Apply", exact=True).click()
    page.locator(".acts .st.ok", has_text="applied").wait_for()
    page.get_by_text("Approval bound to input").wait_for()
    page.screenshot(path=str(SHOTS / "evidence_approval_1440.png"), full_page=True)
    # presenter view: identifiers and timestamps are gone from the payload the browser receives
    page.get_by_role("link", name="Process map").click()
    page.locator(".card", has_text="Case trace").get_by_text("Time (UTC)").wait_for()
    page.get_by_role("button", name="Presenter view").click()
    page.locator(".card", has_text="Case trace").get_by_text("Offset").wait_for()
    assert "hidden in presenter view" in page.locator(".card", has_text="Case trace").inner_text()
    page.get_by_role("button", name="Presenter view").click()
    # empty workspace state, offline banner
    page.once("dialog", lambda d: d.accept("Fresh ops"))
    page.locator(".wsw select").select_option("__new")
    page.get_by_text("No analysis yet").wait_for()
    page.get_by_role("link", name="Import & connect").click()
    page.get_by_text("This workspace starts empty").wait_for()
    page.screenshot(path=str(SHOTS / "empty_workspace_1440.png"))
    ctx.set_offline(True)
    page.get_by_text("You are offline").wait_for()
    ctx.set_offline(False)
    assert page.errors == []
    REPORT["keyboard_presenter_ask_states"] = "pass"
    ctx.close()


def test_reduced_motion_and_theme_import_validation(browser, server, tmp_path):
    ctx, page = enter_demo(browser, server, reduced_motion="reduce", color_scheme="dark")
    assert page.locator("html").get_attribute("data-scheme") == "dark"  # system mode follows the OS
    assert page.locator("html").get_attribute("data-motion") == "reduced"
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--dur')").strip() == "80ms"
    page.get_by_role("button", name="Appearance").click()
    page.get_by_label("Text size").fill("1.2")
    assert page.evaluate("document.documentElement.style.fontSize") == "19.2px"
    page.get_by_role("button", name="Undo").click()
    assert page.evaluate("document.documentElement.style.fontSize") == "16px"
    with page.expect_download() as d:
        page.get_by_role("button", name="Export JSON").click()
    assert json.loads(Path(d.value.path()).read_text())["version"] == 1
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"version": 1, "preset": "orchid", "scheme": "dark", "contrast": "normal", "density": "compact", "motion": "off", "typeScale": 1, "accent": "url(javascript:1)"}))
    page.locator("input[type=file]").set_input_files(str(bad))
    page.get_by_text("Import refused").wait_for()
    assert page.locator("html").get_attribute("data-preset") == "field-notes"
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"version": 1, "preset": "orchid", "scheme": "dark", "contrast": "normal", "density": "compact", "motion": "off", "typeScale": 1.1, "accent": "#ffcc00"}))
    page.locator("input[type=file]").set_input_files(str(good))
    page.get_by_text("Imported as a preview").wait_for()
    assert page.locator("html").get_attribute("data-preset") == "orchid"
    assert page.evaluate(AUDIT)["worst"] >= 4.5  # custom accent is still legible
    page.get_by_role("button", name="Discard preview").click()
    assert page.locator("html").get_attribute("data-preset") == "field-notes"
    REPORT["reduced_motion_and_import_validation"] = "pass"
    ctx.close()


def test_investigation_maps_boxplot_case_table_and_model_views(browser, server):
    ctx, page = enter_demo(browser, server)
    c, _ = api_of(page, server)
    # side-by-side maps: the modelled map differs only on the return transition, and by the API's own figure
    card = page.locator(".card", has_text="Before and after, side by side")
    assert card.locator("svg[aria-label='Observed process map']").count() == 1 and card.locator("svg[aria-label='Modelled process map']").count() == 1
    rid = page.evaluate("sessionStorage.getItem('fm.run')")
    sim = c.get(f"/runs/{rid}").json()["result"]["simulation"]
    (eid, e), = sim["modeled_edges"].items()
    changed = card.locator("svg[aria-label='Modelled process map'] .pedge.changed")
    assert changed.count() == 1 and f"{e['mean_wait_h']['value']:.1f}".rstrip("0").rstrip(".") in changed.locator("text").text_content()
    box = card.locator("g[role=img]").first.get_attribute("aria-label")
    assert f"median {sim['boxplot']['observed']['median']:.1f}".rstrip("0").rstrip(".") in box
    # per-case table -> evidence drilldown
    tbl = page.locator(".card", has_text="Case by case")
    assert "20 cases" in tbl.inner_text() and tbl.locator("tbody tr").first.locator("td").nth(1).inner_text() == "48"
    tbl.locator("tbody tr").first.get_by_role("button").click()
    page.get_by_text("1 cases in selected case").wait_for()
    # adaptive investigation, offline planner, real steps from the server
    page.get_by_role("link", name="Investigate").click()
    page.get_by_role("button", name="Investigate", exact=True).click()
    page.locator(".card", has_text="Recommendation").get_by_text("trial change", exact=True).wait_for(timeout=20000)
    steps = page.locator(".card", has_text="Read as a").locator("ol.agents > li")
    inv = c.get("/investigations").json()[0]
    assert steps.count() == inv["steps"] >= 10 and inv["planner"] == "rules"
    hyp = page.locator(".card", has_text="Competing explanations").inner_text()
    assert "supported" in hyp and "refuted" in hyp
    assert "none" in page.locator(".card", has_text="Usage").inner_text()  # no model call in offline mode, stated
    page.screenshot(path=str(SHOTS / "investigate_1440.png"), full_page=True)
    # a different objective takes a different route
    page.get_by_role("button", name="Are we following the mandatory approval process?").click()
    page.get_by_role("button", name="Investigate", exact=True).click()
    page.locator(".card", has_text="Recommendation").get_by_text("review deviations", exact=True).wait_for(timeout=20000)
    assert page.locator(".card", has_text="Competing explanations").count() == 0
    # model views
    page.get_by_role("link", name="Conformance").click()
    mined = page.locator(".card", has_text="Mined from the log")
    assert "repeat" in mined.inner_text().lower() and "fitness 1" in mined.inner_text()
    page.get_by_text("Version history (1)").click()
    page.screenshot(path=str(SHOTS / "conformance_models_1440.png"), full_page=True)
    page.get_by_role("link", name="Decision lab").click()
    page.screenshot(path=str(SHOTS / "decision_full_1440.png"), full_page=True)
    page.get_by_role("link", name="Settings").click()
    page.get_by_text("Audit log (").click()
    assert page.locator(".card", has_text="Access and audit").locator("tbody tr").count() >= 2
    assert page.errors == []
    REPORT["investigation_and_model_views"] = "pass"
    ctx.close()
