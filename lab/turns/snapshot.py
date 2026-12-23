"""Read the two #122 originals from an already-authorized head unit. No restore path."""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile

from rc1 import need, plain, sha, Stop

NAMES = ("pers_NBTCarHUSwt", "SWT")
LIMIT = 16 * 1024 * 1024
# Fixed source paths. Length framing keeps binary data out of PowerShell's text pipeline.
_FIRST = "/var/opt/sys/persistence/early/pers_NBTCarHUSwt"
_SECOND = "/var/opt/sys/persistence/kiss/SWT"
_PAIR = (f"on -f hu-omap /bin/ksh -c 'wc -c < {_FIRST} && /bin/cat {_FIRST}' && "
         f"wc -c < {_SECOND} && /bin/cat {_SECOND}")
READ_TWICE = _PAIR + " && " + _PAIR


def decode(raw):
    pos = 0

    def frame():
        nonlocal pos
        end = raw.find(b"\n", pos, pos + 32)
        need(end >= 0 and re.fullmatch(rb"[ \t]*[0-9]{1,9}[ \t]*\r?", raw[pos:end]),
             "snapshot_invalid_frame")
        size = int(raw[pos:end])
        pos = end + 1
        need(0 < size <= LIMIT and pos + size <= len(raw), "snapshot_invalid_size")
        pos += size
        return raw[pos - size:pos]

    data = {name: frame() for name in NAMES}
    for name in NAMES:
        need(frame() == data[name], "snapshot_not_stable")
    need(pos == len(raw), "snapshot_trailing_output")
    return data


def capture(local):
    need(os.name == "nt" and not os.getenv("CI"), "local_windows_only")
    if local:
        need(sys.stdin.isatty() and sys.stderr.isatty(), "owner_console_required")
    ssh = Path(os.environ["SystemRoot"]) / "System32" / "OpenSSH" / "ssh.exe"
    need(ssh.is_file(), "windows_openssh_missing")
    # Only the owner's terminal may display an authentication prompt. No passwords in input or logs.
    args = [str(ssh), "-T", "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no",
            "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no", "-o", "PermitLocalCommand=no",
            "-o", "ConnectTimeout=10", "-o", "NumberOfPasswordPrompts=1",
            "-o", "BatchMode=" + ("no" if local else "yes"), "root@169.254.199.99", READ_TWICE]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("SSH_ASKPASS")}
    with subprocess.Popen(args, stdin=None if local else subprocess.DEVNULL, env=env,
                          stdout=subprocess.PIPE, stderr=None if local else subprocess.DEVNULL) as proc:
        raw = proc.stdout.read(4 * LIMIT + 129)
        if len(raw) > 4 * LIMIT + 128:
            proc.stdout.close()
            raise Stop("snapshot_oversize")
        code = proc.wait()
    need(code == 0, "snapshot_ssh_failed")
    return decode(raw)


def manifest(pair):
    return json.dumps({k: {"bytes": len(pair[k]), "sha256": sha(pair[k])} for k in NAMES},
                      sort_keys=True, indent=2).encode("ascii")


def verify(home, info):
    name = info["folder"]
    need(re.fullmatch(r"snapshot-[0-9a-f]{24}", name), "snapshot_invalid_folder")
    folder = home / name
    need(folder.is_dir() and plain(folder), "snapshot_missing")
    for item in (*NAMES, "manifest.json"):
        path = folder / item
        need(path.is_file() and plain(path) and 0 < path.stat().st_size <= LIMIT, "snapshot_missing_file")
    stored = (folder / "manifest.json").read_bytes()
    need(sha(stored) == info["digest"] and
         stored == manifest({n: (folder / n).read_bytes() for n in NAMES}), "snapshot_changed")


def save_pair(home, pair):
    need(set(pair) == set(NAMES) and all(0 < len(b) <= LIMIT for b in pair.values()), "snapshot_invalid_pair")
    doc = manifest(pair)
    name = "snapshot-" + secrets.token_hex(12)
    with tempfile.TemporaryDirectory(dir=home) as tmp:
        folder = Path(tmp) / "pending"
        folder.mkdir(mode=0o700)
        for key, raw in {**pair, "manifest.json": doc}.items():
            with (folder / key).open("xb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            need((folder / key).read_bytes() == raw, "snapshot_write_failure")
        folder.rename(home / name)
    info = {"folder": name, "digest": sha(doc)}
    verify(home, info)
    return info
