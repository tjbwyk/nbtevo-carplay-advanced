"""One reversible F20 6WA layout trial for a preinstalled RC.1 / clusterhud 0.5.21."""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time

from rc1 import Stop, need, plain

# Upstream RC.1 carplay-advanced.sh (install_record, HP_LOG), rgchs.c (display 0),
# and clusterhud v0.5.21 most.c box_pref. A leading '6' selects the 6wa preset!
# Fixed scripts only. No path, log line, ticket or user value is inserted into a command.
_CHECK = r"""
set -eu
base=/var/opt/hmi/data/rw
cd "$base/clusterhud"
[ ! -L "$base/clusterhud" ] && [ ! -L prefs ] && [ -d prefs ] && [ -x prefs ] || exit 10
record=$base/carplaymenu/install_record
[ -f "$record" ] && [ ! -L "$record" ] || exit 11
[ "$(grep "^version=" "$record")" = "version=2.0.0-rc.1" ] || exit 12
case "$(grep "^cluster=" "$record")" in cluster=|cluster=chs) ;; *) exit 13 ;; esac
[ "$(cat version)" = "0.5.21" ] && [ -f libclusterhud-svc.so ] || exit 14
set -- users/*
[ "$#" = 1 ] && [ "$1" = users/carplay ] && [ -f users/carplay ] || exit 15
p=prefs/hud_box
absent() { [ ! -L "$p" ] && [ ! -e "$p" ]; }
ours() {
    [ ! -L "$p" ] && [ -f "$p" ] && [ "$(wc -c < "$p")" -eq 10 ] &&
        [ "$(cat "$p")" = "55 20 100" ]
}
state() {
    if absent; then echo default
    elif ours; then echo left15
    else echo custom
    fi
}
"""
_GEOMETRY = r"""
log=/dev/shmem/carplaymenu.log
if [ -f "$base/Plugins/CarPlayMenu/hud_only" ]; then log=/var/iap/rghook.log; fi
box=unknown
if [ -f "$log" ] && [ -r "$log" ] && [ ! -L "$log" ]; then
    last=$(grep "chs: display 0: drawing area " "$log" | tail -n 1)
    case "$last" in
      *"chs: display 0: drawing area "*"arrow box (70,20) 100 x 100,"*) box=default ;;
      *"chs: display 0: drawing area "*"arrow box (55,20) 100 x 100,"*) box=left15 ;;
    esac
fi
"""
_SCRIPTS = {
    "inspect": _CHECK + _GEOMETRY + 'echo "$(state) $box"',
    "left15": _CHECK + _GEOMETRY + r"""
[ "$box" = default ] && absent || exit 16
( set -C; printf "55 20 100\n" > "$p" ) || exit 17
ours || exit 18
echo left15
""",
    "restore": _CHECK + r"""
ours || exit 19
rm "$p" || exit 20
absent || exit 21
echo default
""",
}


def exchange(action, local):
    need(os.name == "nt" and not os.getenv("CI"), "local_windows_only")
    if local:
        need(sys.stdin.isatty() and sys.stderr.isatty(), "owner_console_required")
    ssh = Path(os.environ["SystemRoot"]) / "System32" / "OpenSSH" / "ssh.exe"
    need(ssh.is_file(), "windows_openssh_missing")
    command = "on -f hu-omap /bin/ksh -c '" + _SCRIPTS[action] + "'"
    args = [str(ssh), "-T", "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no",
            "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no", "-o", "PermitLocalCommand=no",
            "-o", "ConnectTimeout=10", "-o", "NumberOfPasswordPrompts=1",
            "-o", "BatchMode=" + ("no" if local else "yes"), "root@169.254.199.99", command]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("SSH_ASKPASS")}
    result = subprocess.run(args, stdin=None if local else subprocess.DEVNULL, env=env,
                            stdout=subprocess.PIPE, stderr=None if local else subprocess.DEVNULL)
    need(result.returncode == 0, "arrow_check_or_connection_failed_inspect_before_any_write")
    return result.stdout


def read(home):
    path = home / "arrow.json"
    if not path.exists():
        return {"trial": "none"}
    need(plain(path), "arrow_journal_invalid")
    journal = json.loads(path.read_text(encoding="utf-8"))
    need(isinstance(journal, dict) and journal.get("trial") in
         ("none", "applying", "left15", "restoring"), "arrow_journal_invalid")
    return journal


def save(home, journal):
    with tempfile.NamedTemporaryFile(mode="w", dir=home, encoding="utf-8", delete=False) as f:
        json.dump(journal, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, home / "arrow.json")


def run(home, args, local):
    journal = read(home)
    if args == ["inspect"]:
        # Invalidate old approval even if this read fails.
        trial = journal["trial"]
        journal = {"trial": trial}
        save(home, journal)
        raw = exchange("inspect", local)
        match = re.fullmatch(rb"(default|left15|custom) (unknown|default|left15)\r?\n", raw)
        need(match, "unexpected_arrow_report")
        pref, logged = (s.decode("ascii") for s in match.groups())
        out = dict(preference=pref, last_logged_box=logged, display_verified=False,
                   version="2.0.0-rc.1", clusterhud="0.5.21")
        if pref == "default":
            journal["trial"] = "none"
            if logged == "default":
                journal["next"] = "left15"
        elif pref == "left15" and trial in ("left15", "restoring"):
            journal["trial"] = "left15"
            journal["next"] = "restore"
        else:
            out["stop"] = "custom_or_unconfirmed_origin_preserve"
        if "next" in journal:
            journal.update(ticket=secrets.token_hex(6), issued=time.time())
        save(home, journal)
        return {**out, **journal}

    need(len(args) == 2 and args[0] in ("left15", "restore"), "arrow_expected_inspect_or_action_ticket")
    action, ticket = args
    before, pending, after, reply = {
        "left15": ("none", "applying", "left15", b"left15"),
        "restore": ("left15", "restoring", "none", b"default")
    }[action]
    need(journal["trial"] == before and journal.get("next") == action and
         journal.get("ticket") == ticket and 0 <= time.time() - journal["issued"] <= 600,
         "arrow_inspect_required_or_ticket_expired")
    save(home, {"trial": pending})
    raw = exchange(action, local)
    need(raw in (reply + b"\n", reply + b"\r\n"), "arrow_write_unconfirmed_inspect_only")
    save(home, {"trial": after})
    return dict(trial=after, preference=reply.decode("ascii"), preference_verified=True,
                display_verified=False, activation="next_service_start")
