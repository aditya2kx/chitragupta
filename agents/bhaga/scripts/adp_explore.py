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


def refused(label: str) -> bool:
    return bool(FORBIDDEN.search(label or ""))


def _click(page, label: str) -> bool:
    for role in ("button", "link", "menuitem", "tab"):
        loc = page.get_by_role(role, name=label, exact=True)
        if loc.count():
            loc.first.click(timeout=8_000)
            return True
    loc = page.get_by_text(label, exact=True)
    if loc.count():
        loc.first.click(timeout=8_000)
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


def run(store: str, steps: list[dict], *, headless: bool = True) -> int:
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
    a = ap.parse_args(argv)
    return run(a.store, decode_steps(a.steps), headless=not a.headed)


if __name__ == "__main__":
    sys.exit(main())
