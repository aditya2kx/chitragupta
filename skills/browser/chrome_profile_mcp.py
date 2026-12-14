"""Run the Playwright MCP server attached to the Chrome profile signed in as a given account.

    python3 -m skills.browser.chrome_profile_mcp --email adi@mypalmetto.co   # as an MCP command
    python3 -m skills.browser.chrome_profile_mcp --email adi@mypalmetto.co --resolve   # print dir

The profile directory ("Profile 2", ...) is looked up from Chrome's ``Local State`` by the
signed-in account, so the MCP config names an account rather than a directory that changes
from machine to machine. The browser is the operator's real profile — its sessions and Google
Password Manager — reached through the Playwright MCP Bridge extension, which must be
installed in that profile. Its token comes from Keychain (service ``jarvis``, account
``PLAYWRIGHT_MCP_EXTENSION_TOKEN``); the email defaults to ``JARVIS_CHROME_PROFILE_EMAIL``
so neither lands in git.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys

CHROME_ROOT = pathlib.Path.home() / "Library/Application Support/Google/Chrome"
TOKEN_ENV = "PLAYWRIGHT_MCP_EXTENSION_TOKEN"
KEYCHAIN_SERVICE = "jarvis"


def resolve_profile_dir(email: str, chrome_root: pathlib.Path = CHROME_ROOT) -> str:
    """The Chrome profile directory name whose signed-in account is ``email``."""
    state = json.loads((chrome_root / "Local State").read_text())
    for name, info in state.get("profile", {}).get("info_cache", {}).items():
        if (info.get("user_name") or "").lower() == email.lower():
            return name
    known = sorted(i.get("user_name") or name
                   for name, i in state.get("profile", {}).get("info_cache", {}).items())
    raise SystemExit(f"[chrome_profile_mcp] BREADCRUMB no_profile email={email} known={known}")


def keychain_token() -> str:
    r = subprocess.run(
        ["security", "find-generic-password", "-a", TOKEN_ENV, "-s", KEYCHAIN_SERVICE, "-w"],
        capture_output=True, text=True,
    )
    if r.returncode or not r.stdout.strip():
        raise SystemExit(
            f"[chrome_profile_mcp] BREADCRUMB no_token keychain service={KEYCHAIN_SERVICE} "
            f"account={TOKEN_ENV} — copy it from the extension's manage page"
        )
    return r.stdout.strip()


def mcp_command(profile_dir: str, session_name: str) -> list[str]:
    return ["npx", "-y", "@playwright/mcp@latest", "--extension",
            "--profile-dir-name", profile_dir, "--session-name", session_name]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--email", default=os.environ.get("JARVIS_CHROME_PROFILE_EMAIL"))
    ap.add_argument("--session-name", default="Jarvis", help="tab-group title for controlled tabs")
    ap.add_argument("--resolve", action="store_true", help="print the profile directory and exit")
    a = ap.parse_args(argv)
    if not a.email:
        ap.error("--email or JARVIS_CHROME_PROFILE_EMAIL is required")
    profile_dir = resolve_profile_dir(a.email)
    if a.resolve:
        print(profile_dir)
        return 0
    os.environ.setdefault(TOKEN_ENV, keychain_token())
    print(f"[chrome_profile_mcp] {a.email} -> {profile_dir}", file=sys.stderr)
    cmd = mcp_command(profile_dir, a.session_name)
    os.execvp(cmd[0], cmd)


if __name__ == "__main__":
    raise SystemExit(main())
