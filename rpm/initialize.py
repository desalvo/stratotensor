# SPDX-License-Identifier: EUPL-1.2
"""RPM bootstrap. Only the unprivileged process accesses the Studio store."""
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys
import tempfile

ROOT = Path("/usr/libexec/stratotensor-studio")
HOME = Path("/var/lib/stratotensor-studio")
SECRET = Path("/etc/stratotensor-studio/initial-admin-password")


def initialize():
    import pwd
    if os.getuid() != pwd.getpwnam("stratostudio").pw_uid or os.getuid() == 0:
        raise PermissionError("Expected stratostudio")
    sys.path.insert(0, str(ROOT))
    from trial import private
    from accounts import bootstrap
    private(HOME)
    state = HOME / ".stratotensor-trial"
    private(state)
    store = state / "studio"
    if os.path.lexists(store):
        private(store)
        db = (store / "knowledge.sqlite3").lstat()
        if not stat.S_ISREG(db.st_mode) or db.st_uid != os.getuid() or not db.st_size:
            raise ValueError("Check existing database before continuing")
        return
    if sys.argv[1:] == ["check"]:
        sys.exit(10)
    if sys.argv[1:] != ["create"]:
        raise ValueError("Expected create")
    password = sys.stdin.readline(128).strip()
    if len(password) != 48:
        raise ValueError("Incomplete bootstrap credential")
    with tempfile.TemporaryDirectory(dir=state) as work:
        new = Path(work) / "store"
        bootstrap(new, "admin", password)
        new.rename(store)


def install():
    command = ["/usr/sbin/runuser", "-u", "stratostudio", "--", "/usr/bin/python3",
               "-IB", str(ROOT / "initialize.py")]
    status = subprocess.run(command + ["check"], stdin=subprocess.DEVNULL).returncode
    if status == 0:
        return False
    if status != 10:
        raise SystemExit("Studio state check failed. Existing data left untouched.")
    directory = SECRET.parent.lstat()
    if not stat.S_ISDIR(directory.st_mode) or directory.st_uid or directory.st_mode & 0o077:
        raise PermissionError("Expected a root-only configuration directory")
    # Never overwrite a credential after a failed transaction or a missing database.
    password = secrets.token_hex(24) + "\n"
    with SECRET.open("x", encoding="ascii") as output:
        output.write(password)
        output.flush()
        os.fsync(output.fileno())
    subprocess.run(command + ["create"], input=password.encode("ascii"), check=True)
    print("Studio admin initialized. See", SECRET, "as root. Change password and remove file.")
    return True


def check_render():
    import grp
    import pwd
    try:
        render = grp.getgrnam("render")
        user = pwd.getpwnam("stratostudio")
        if render.gr_gid not in os.getgrouplist(user.pw_name, user.pw_gid):
            print("Studio GPU: stratostudio is not in render. For a shared GPU run usermod -aG render stratostudio and restart the service.", file=sys.stderr)
        for node in [Path("/dev/kfd"), *Path("/dev/dri").glob("renderD[0-9]*")]:
            if node.exists() and node.stat().st_gid != render.gr_gid:
                print(f"Studio GPU: {node} gid={node.stat().st_gid}, render gid={render.gr_gid}. Check LXC device mapping.", file=sys.stderr)
    except KeyError:
        print("Studio GPU: missing render group. Check group and device mappings before enabling HIP.", file=sys.stderr)
    except OSError as exc:
        print("Studio GPU group check unavailable", exc, file=sys.stderr)


def activate(created, count, live):
    # Image installs must not contact the host service manager. An upgrade
    # or reinstall must not undo the operator's decision to stop a service.
    if not live:
        print("No running systemd. On booted host: systemctl enable --now stratotensor-studio")
        return
    try:
        subprocess.run(["/usr/bin/systemctl", "daemon-reload"], check=True)
        if created and count == "1":
            subprocess.run(["/usr/bin/systemctl", "--no-block", "enable", "--now",
                            "stratotensor-studio.service"], check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        print("Studio installed. Check systemd before starting manually:", error, file=sys.stderr)


if __name__ == "__main__":
    os.umask(0o077)
    if os.getuid() == 0:
        check_render()
        created = install()
        if len(sys.argv) == 2:
            activate(created, sys.argv[1], Path("/run/systemd/system").is_dir())
    else:
        initialize()
