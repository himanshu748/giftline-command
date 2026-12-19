#!/usr/bin/env python3
"""Stand-in for the docker CLI inside the live demo container.

install.py drives SCO through `docker exec`, `docker cp` and `docker compose`.
In the live demo, Giftline runs inside the SCO container itself, so this shim runs
the same commands locally and turns compose calls into no-ops.
"""
import os
import shutil
import subprocess
import sys

args = sys.argv[1:]
if not args:
    sys.exit(0)
cmd, rest = args[0], args[1:]

if cmd == "compose":
    sys.exit(0)

if cmd == "exec":
    i = 0
    while i < len(rest) and rest[i].startswith("-"):
        flag = rest[i]
        i += 2 if flag in ("-u", "--user", "-e", "--env", "-w", "--workdir") else 1
    command = rest[i + 1:]  # drop the container name
    os.execvp(command[0], command)

if cmd == "cp":
    src, dst = rest[-2], rest[-1]
    if ":" in dst:
        dst = dst.split(":", 1)[1]
    if os.path.isdir(src):
        if os.path.exists(dst):
            dst = os.path.join(dst, os.path.basename(src.rstrip("/")))
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy(src, dst)
    sys.exit(0)

sys.exit(0)
