#!/usr/bin/env python3
"""Read-only ADP RUN screen explorer for one-time setup work (2026-12-15).

Walks a short list of steps in a signed-in ADP session and uploads a screenshot,
the visible text and the clickable labels after each one to the run's GCS evidence
prefix, so an agent with no ADP login can learn a settings screen before a write is
scripted. It never saves: clicks on Save / Submit / Approve / Delete-style controls
are refused.

    BHAGA_ADP_EXPLORE=<base64url JSON steps> (daily_refresh side job)
    python3 -m agents.bhaga.scripts.adp_explore --store houston --steps <b64>

Steps: {"goto": url} {"click": label} {"try_click": label} {"profile": "Last, First"}
       {"payroll_info": true} {"wait": ms} {"shot": name}

One write step, only with --allow-write (BHAGA_ADP_SETUP_WRITE=1):
       {"add_rate": {"employee": "Last, First", "rate": 16.25}} — People → Payroll info →
       Add a new rate → Save rate. Skipped when the rate is already on the profile; fails
       unless the default rate is unchanged afterwards.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import json
import pathlib
import re
import sys
import tempfile

from agents.bhaga.scripts.gcs_cache import upload_evidence
from skills.adp_run_automation import pay_info_backend as pib
from skills.adp_run_automation.runner import adp_session

FORBIDDEN = re.compile(
    r"^\s*(save|submit|approve|delete|remove|confirm|apply|finish|done|update|yes|continue|ok)\b",
    re.I,
)

_CLICKABLES_JS = """() => {
  const out = new Set();
  const walk = (root) => {
    for (const el of root.querySelectorAll(
      'a,button,[role=button],[role=link],[role=menuitem],[role=tab],sdf-button,sdf-link,li'
    )) {
      const t = (el.innerText || el.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim();
      if (t && t.length < 80) out.add(t);
    }
    for (const el of root.querySelectorAll('*')) if (el.shadowRoot) walk(el.shadowRoot);
  };
  walk(document);
  return [...out];
}"""


def decode_steps(b64: str) -> list[dict]:
    pad = "=" * (-len(b64) % 4)
    steps = json.loads(base64.urlsafe_b64decode(b64 + pad).decode())
    if not isinstance(steps, list) or not all(isinstance(s, dict) and len(s) == 1 for s in steps):
        raise ValueError("steps must be a JSON list of one-key objects")
    return steps


def _money(text: str) -> float:
    digits = re.sub(r"[^0-9.]", "", text or "")
    return float(digits) if digits else float("nan")


def rate_cards(cards: list[dict]) -> list[tuple[float, bool]]:
    """(rate, is_default) per Payroll info pay-rate card that has rendered its rate."""
    out = []
    for c in cards:
        m = re.fullmatch(r"\$\s*([0-9,]+(?:\.[0-9]+)?)", (c.get("rate_text") or "").strip())
        if m:
            out.append((float(m.group(1).replace(",", "")), "default" in (c.get("label") or "").lower()))
    return out


def add_rate_outcome(before: list[tuple[float, bool]], after: list[tuple[float, bool]], rate: float) -> str:
    """'ok' only when the new rate is on the profile and the default rate did not move."""
    if not any(abs(r - rate) < 0.005 for r, _ in after):
        return "rate_missing"
    if [r for r, d in before if d] != [r for r, d in after if d]:
        return "default_changed"
    return "ok"


def refused(label: str) -> bool:
    return bool(FORBIDDEN.search(label or ""))


def _click_visible(loc) -> bool:
    for el in loc.all():
        if el.is_visible():
            el.click(timeout=8_000)
            return True
    return False


def _click(page, label: str) -> bool:
    """Visible matches only: ADP keeps a hidden copy of every menu label in the DOM."""
    for role in ("button", "link", "menuitem", "tab"):
        if _click_visible(page.get_by_role(role, name=label, exact=True)):
            return True
    if _click_visible(page.get_by_text(label, exact=True)):
        return True
    return bool(page.evaluate(
        """(label) => {
          const find = (root) => {
            for (const el of root.querySelectorAll('*')) {
              if ((el.innerText || '').trim() === label && !el.children.length) return el;
              if (el.shadowRoot) { const hit = find(el.shadowRoot); if (hit) return hit; }
            }
            return null;
          };
          const el = find(document);
          if (el) { el.click(); return true; }
          return false;
        }""",
        label,
    ))


def _shot(page, name: str, out: pathlib.Path, today: datetime.date, n: int) -> None:
    stem = f"adp-explore-{n:02d}-{re.sub(r'[^a-z0-9]+', '-', name.lower())}"
    png = out / f"{stem}.png"
    txt = out / f"{stem}.txt"
    page.screenshot(path=str(png), full_page=True)
    clickables = page.evaluate(_CLICKABLES_JS) or []
    txt.write_text(
        f"url: {page.url}\n\n--- clickables ---\n" + "\n".join(clickables)
        + "\n\n--- text ---\n" + pib._page_text(page)
    )
    for f in (png, txt):
        print(f"[adp_explore] BREADCRUMB evidence {upload_evidence(f, refresh_date=today)}")


_JS_CLICK_TEXT = """(label) => {
  const walk = (root) => {
    for (const el of root.querySelectorAll('sdf-link,sdf-button,a,button,[role=button],[role=link]')) {
      if ((el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim() === label) {
        el.scrollIntoView(); el.click(); return true;
      }
    }
    for (const el of root.querySelectorAll('*')) if (el.shadowRoot && walk(el.shadowRoot)) return true;
    return false;
  };
  return walk(document);
}"""


_JS_REASON_OPTIONS = """() => {
  const out = [];
  const walk = (root) => {
    for (const el of root.querySelectorAll('option,[role=option],sdf-select-option,li')) {
      const t = (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim();
      if (t && t.length < 60) out.push(t);
    }
    for (const el of root.querySelectorAll('*')) if (el.shadowRoot) walk(el.shadowRoot);
  };
  for (const d of document.querySelectorAll('[role=dialog],sdf-focus-pane,sdf-modal')) walk(d);
  return out.slice(0, 40);
}"""


def _js_click_text(page, label: str, *, budget_ms: int = 10_000) -> bool:
    """ADP's sdf-link hosts report as hidden to Playwright, so click them from the DOM."""
    for _ in range(budget_ms // 500):
        if page.evaluate(_JS_CLICK_TEXT, label):
            return True
        page.wait_for_timeout(500)
    return False


def _cards_on_profile(page, employee: str, dashboard: str) -> list[tuple[float, bool]]:
    """Payroll info sometimes renders blank; reopening from the Directory recovers it."""
    for attempt in range(1, pib.PAYROLL_INFO_ATTEMPTS + 1):
        pib._open_profile(page, employee, dashboard_url=dashboard)
        raw = pib._read_payroll_info(page)["cards"]
        cards = rate_cards(raw)
        if cards:
            return cards
        print(f"[adp_setup] BREADCRUMB payroll_info_blank {employee!r} attempt={attempt} raw={raw}")
    return []


def add_rate(page, employee: str, rate: float, *, dashboard: str, shot) -> int:
    before = _cards_on_profile(page, employee, dashboard)
    print(f"[adp_setup] add_rate {employee!r} rate={rate} before={before}")
    if not before:
        shot("add-rate-no-cards")
        print(f"[adp_setup] BREADCRUMB add_rate_failed {employee!r} why=no_rate_cards")
        return 1
    if any(abs(r - rate) < 0.005 for r, _ in before):
        print(f"[adp_setup] BREADCRUMB add_rate_already {employee!r} rate={rate}")
        return 0
    if not _js_click_text(page, "Add a new rate"):
        print(f"[adp_setup] BREADCRUMB add_rate_failed {employee!r} why=no_add_link")
        return 1
    box = page.get_by_label("Hourly rate")
    for _ in range(40):
        if box.count():
            break
        page.wait_for_timeout(500)
    else:
        shot("add-rate-no-field")
        print(f"[adp_setup] BREADCRUMB add_rate_failed {employee!r} why=no_hourly_rate_field")
        return 1
    box = box.first
    box.click()
    box.press_sequentially(f"{rate:.2f}", delay=80)
    typed = box.input_value()
    shot("add-rate-filled")
    if not abs(_money(typed) - rate) < 0.005:
        print(f"[adp_setup] BREADCRUMB add_rate_failed {employee!r} why=typed_mismatch value={typed!r}")
        return 1
    if not _js_click_text(page, "Save rate"):
        print(f"[adp_setup] BREADCRUMB add_rate_failed {employee!r} why=no_save_button")
        return 1
    page.wait_for_timeout(4000)
    shot("add-rate-staged")
    # Save rate only stages the card; the Payroll info form's own Save persists it.
    if not _js_click_text(page, "Save"):
        print(f"[adp_setup] BREADCRUMB add_rate_failed {employee!r} why=no_profile_save")
        return 1
    page.wait_for_timeout(4000)
    shot("add-rate-profile-save")
    if "Reason for rate change" in pib._page_text(page):
        options = page.evaluate(_JS_REASON_OPTIONS)
        print(f"[adp_setup] BREADCRUMB add_rate_needs_reason {employee!r} options={options}")
        return 1
    after = _cards_on_profile(page, employee, dashboard)
    outcome = add_rate_outcome(before, after, rate)
    print(f"[adp_setup] BREADCRUMB add_rate_{outcome} {employee!r} rate={rate} before={before} after={after}")
    return 0 if outcome == "ok" else 1


def run(store: str, steps: list[dict], *, headless: bool = True, allow_write: bool = False) -> int:
    today = datetime.date.today()
    out = pathlib.Path(tempfile.mkdtemp(prefix="adp-explore-"))
    n = 0
    with adp_session(store=store, headed=not headless) as (_ctx, page):
        dashboard = page.url.split("#")[0]
        _shot(page, "dashboard", out, today, n)
        for step in steps:
            (kind, arg), = step.items()
            n += 1
            try:
                if kind == "goto":
                    page.goto(str(arg), wait_until="domcontentloaded", timeout=60_000)
                elif kind in ("click", "try_click"):
                    if refused(str(arg)):
                        print(f"[adp_explore] BREADCRUMB refused_click {arg!r}")
                        continue
                    hit = _click(page, str(arg))
                    print(f"[adp_explore] click {arg!r} hit={hit}")
                    if not hit and kind == "click":
                        _shot(page, f"missing-{arg}", out, today, n)
                        return 1
                elif kind == "add_rate":
                    if not allow_write:
                        print("[adp_setup] BREADCRUMB add_rate_refused (BHAGA_ADP_SETUP_WRITE unset)")
                        return 1
                    rc = add_rate(
                        page, str(arg["employee"]), float(arg["rate"]), dashboard=dashboard,
                        shot=lambda name, _n=n: _shot(page, name, out, today, _n),
                    )
                    if rc:
                        return rc
                    continue
                elif kind == "profile":
                    pib._open_profile(page, str(arg), dashboard_url=dashboard)
                elif kind == "payroll_info":
                    pib._read_payroll_info(page)
                elif kind == "wait":
                    page.wait_for_timeout(int(arg))
                    continue
                elif kind == "shot":
                    _shot(page, str(arg), out, today, n)
                    continue
                else:
                    raise ValueError(f"unknown step {kind!r}")
            except Exception as exc:  # noqa: BLE001
                print(f"[adp_explore] BREADCRUMB step_failed n={n} {kind}={arg!r} {type(exc).__name__}: {exc}"[:400])
                _shot(page, f"failed-{kind}", out, today, n)
                return 1
            page.wait_for_timeout(2500)
            _shot(page, f"{kind}-{arg}", out, today, n)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--store", required=True)
    ap.add_argument("--steps", required=True, help="base64url JSON list of steps")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--allow-write", action="store_true", help="permit the add_rate step")
    a = ap.parse_args(argv)
    return run(a.store, decode_steps(a.steps), headless=not a.headed, allow_write=a.allow_write)


if __name__ == "__main__":
    sys.exit(main())
