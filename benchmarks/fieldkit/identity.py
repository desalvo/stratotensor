# SPDX-License-Identifier: EUPL-1.2
"""Root entry point in the immutable installed kit. No model or plugin imports."""
import os
import pwd
import socket
import subprocess
import sys

KIT = "/usr/libexec/stratotensor-rc20/benchmarks/fieldkit/"
PYTHON = "/usr/bin/python3"


def account(name):
    try:
        user = pwd.getpwnam(name)
    except KeyError:
        return None
    if not user.pw_uid or not user.pw_gid:
        raise SystemExit("Unsafe service identity")
    return user


def launch():
    if os.getuid() != 0 or os.geteuid() != 0 or not sys.flags.isolated:
        raise SystemExit("Use the installed launcher")
    user = account("stratostudio") or account("nobody")
    if user is None:
        raise SystemExit("Missing unprivileged user")
    env = dict(PATH="/usr/bin:/bin", LC_ALL="C.UTF-8", HOME=user.pw_dir)
    service = account("lemonade")
    # Only the read-only sampler runs as lemonade. It has no supplementary
    # groups, no writable log and no interface to select a PID or command.
    if service and service.pw_uid != user.pw_uid and "--self-test" not in sys.argv:
        client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with server:
            subprocess.Popen([PYTHON, "-ISB", KIT + "meter.py"], stdin=server,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             user=service.pw_uid, group=service.pw_gid, extra_groups=[],
                             env=dict(env, HOME="/"), close_fds=True)
        client.set_inheritable(True)
        env["STRATO_SERVICE_METER"] = str(client.fileno())
    # No privileged controller survives into argument processing or inference.
    os.initgroups(user.pw_name, user.pw_gid)
    os.setgid(user.pw_gid)
    os.setuid(user.pw_uid)
    if os.getuid() != user.pw_uid or os.geteuid() != user.pw_uid:
        raise SystemExit("Could not drop privileges")
    os.execve(PYTHON, [PYTHON, "-IB", KIT + "campaign.py", *sys.argv[1:]], env)


if __name__ == "__main__":
    launch()
