import json

import pytest

from skills.browser import chrome_profile_mcp as m


def _chrome(tmp_path):
    (tmp_path / "Local State").write_text(json.dumps({"profile": {"info_cache": {
        "Default": {"user_name": ""},
        "Profile 2": {"user_name": "adi@example.co"},
        "Profile 3": {"user_name": "other@example.com"},
    }}}))
    return tmp_path


def test_resolves_profile_by_account_case_insensitive(tmp_path):
    assert m.resolve_profile_dir("ADI@example.co", _chrome(tmp_path)) == "Profile 2"


def test_unknown_account_fails_with_breadcrumb(tmp_path):
    with pytest.raises(SystemExit, match="no_profile email=nobody@x.co"):
        m.resolve_profile_dir("nobody@x.co", _chrome(tmp_path))


def test_mcp_command_targets_profile_via_extension():
    cmd = m.mcp_command("Profile 2", "Jarvis")
    assert "--extension" in cmd
    assert cmd[cmd.index("--profile-dir-name") + 1] == "Profile 2"
    assert cmd[cmd.index("--session-name") + 1] == "Jarvis"
