# SPDX-License-Identifier: EUPL-1.2
"""Exercise the systemd decision independently of the build container's PID 1."""
from pathlib import Path
import runpy
import subprocess
from unittest.mock import call, patch

activate = runpy.run_path(str(Path(__file__).with_name("initialize.py")))["activate"]
reload_units = call(["/usr/bin/systemctl", "daemon-reload"], check=True)
enable = call(["/usr/bin/systemctl", "--no-block", "enable", "--now",
               "stratotensor-studio.service"], check=True)
for created, count, live, expected in (
    (True, "1", True, [reload_units, enable]),
    (True, "1", False, []),
    (False, "1", True, [reload_units]),
    (False, "2", True, [reload_units]),
    (True, "2", True, [reload_units]),
):
    with patch.object(subprocess, "run") as run:
        activate(created, count, live)
        assert run.call_args_list == expected
print("Verified first install, offline install, existing store and upgrade policy")

from types import SimpleNamespace
import contextlib
import io

check_render = runpy.run_path(str(Path(__file__).with_name("initialize.py")))["check_render"]
for groups in ([991], [991, 105]):
    errors = io.StringIO()
    with contextlib.redirect_stderr(errors), patch("os.getgrouplist", return_value=groups), \
         patch("grp.getgrnam", return_value=SimpleNamespace(gr_gid=105)), \
         patch("pwd.getpwnam", return_value=SimpleNamespace(pw_name="stratostudio", pw_gid=991)):
        check_render()
    assert ("usermod" in errors.getvalue()) == (105 not in groups)
with contextlib.redirect_stderr(io.StringIO()) as errors, patch("grp.getgrnam", side_effect=KeyError):
    check_render()
assert "missing render" in errors.getvalue()
print("Verified render group checks without changing permissions")
