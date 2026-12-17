# SPDX-License-Identifier: EUPL-1.2
"""LDAP simple bind over verified TLS. No service account or directory searches."""
import os
import re
import subprocess
import tempfile


def authenticate(config, subject, password):
    if not password or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", subject):
        return False
    if not re.fullmatch(r"ldaps://[A-Za-z0-9.-]+(:[0-9]{1,5})?", config["url"]):
        return False
    env = {"PATH": "/usr/bin:/bin", "LDAPTLS_REQCERT": "demand", "HOME": "/"}
    if config.get("ca"):
        env["LDAPTLS_CACERT"] = config["ca"]
    dn = config["dn"].replace("{uid}", subject)
    try:
        # Unlinked, inherited descriptor. Never put a password in argv or env.
        with tempfile.TemporaryFile() as stream:
            stream.write(password.encode())
            stream.seek(0)
            fd = stream.fileno()
            result = subprocess.run(
                ["/usr/bin/ldapwhoami", "-x", "-H", config["url"], "-D", dn,
                 "-o", "nettimeout=4", "-y", "/dev/fd/" + str(fd)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                env=env, timeout=6, pass_fds=(fd,), cwd="/", check=False)
            return result.returncode == 0 and bool(re.fullmatch(rb"(dn|u):[^\r\n]+", result.stdout.strip()))
    except (OSError, subprocess.TimeoutExpired):
        return False
