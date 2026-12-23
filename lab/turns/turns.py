"""Local Codex operator for one parked F20. No network or car access by default."""
import contextlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rc1
from rc1 import Stop, need

GROUPS = ("fsc", "certs", "fa", "svt", "coding")
QUESTIONS = {
    "baseline": "Parked F20 6WA, no HUD, stable power, no previous trials or plugins? Confirm original functions.",
    "check": "Same parked car, known authorized ENET access and CarPlay disconnected? Allow a read-only check?",
    "backup": "Export privately. Confirm all accepted FSCs including CarPlay, certificates, FA, SVT and coding for this car.",
    "plan": "Same car, parked, powered, disconnected, no other session? Allow temporary upload for inventory and dry run?",
    "hold": "STOP at preflight. RC.1 has no automatic FSC backup. Wait for a reviewed release per #122.",
    "apple": "While parked, end BMW guidance. Start and cancel Apple Maps. Check the four fields in order.",
    "google": "While parked, start and cancel Google Maps. Check the four fields in order.",
    "yield": "While parked, verify BMW route priority, clearing and recovery of CarPlay guidance.",
    "wake": "After a normal shutdown and next startup, parked without ENET, verify both apps again. No forced reboot.",
    "decision": "Keep installed or separately request removal? Keeping is not verified rollback.",
    "kept": "Retained on this car. Removal is available with separate permission.",
    "remove": "Stop testing. Confirm same stable car, prior install, backups, CarPlay disconnected and permission to uninstall.",
    "verify": "After a normal restart, confirm same parked car and permission for temporary upload to verify removal.",
    "normal": "Check original functions again, including FSC status in E-Sys, after removal.",
    "review": "Stop. Preserve backups and stable power. No retries, reinstalls, reset, forced restart or automatic writes.",
    "done": "Session closed. Review the report. Never infer FSC recovery from plugin status.",
}
BASIC = ["bmw_guidance_and_clear", "carplay", "camera_and_sensors", "profiles"]
FIELDS = {"baseline": BASIC, "normal": BASIC + ["fsc_status"],
          "apple": ["arrow", "distance_and_unit", "street", "cleared"],
          "google": ["arrow", "distance_and_unit", "street", "cleared"],
          "yield": ["bmw_priority", "cleared", "carplay_resumed"],
          "wake": ["apple_without_pc", "google_without_pc"]}
CHOICES = {"pass", "fail", "unknown"}
ACTIVE = {"apple", "google", "yield", "wake", "decision", "kept", "remove"}


def initial():
    return dict(schema=1, version=rc1.VERSION, phase="baseline", ticket=secrets.token_hex(6),
                history=[], plugin="unchecked", observations={}, result="not_tested")


def move(s, phase, event):
    s.update(phase=phase, ticket=secrets.token_hex(6))
    s["history"].append(event)


def public(s, report=False):
    phase = s["phase"]
    out = {k: s[k] for k in ("version", "phase", "plugin", "result", "observations", "comparison",
                             "fsc_count", "error", "history") if k in s}
    if not report:
        out.update(question=QUESTIONS[phase], fields=FIELDS.get(phase, []))
        if phase not in {"done", "review"}:
            out["ticket"] = s["ticket"]
    return out


def save(home, s):
    with tempfile.NamedTemporaryFile(mode="w", dir=home, encoding="utf-8", delete=False) as f:
        json.dump(s, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, home / "session.json")


@contextlib.contextmanager
def lock(home):
    # The OS releases this lock after an abrupt exit. An outstanding journal stays blocked.
    with (home / "lock").open("a+b") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def load(home):
    s = json.loads((home / "session.json").read_text(encoding="utf-8"))
    need(s["schema"] == 1 and s["version"] == rc1.VERSION, "session_version_changed")
    if s.get("running"):
        s["error"] = "interrupted_" + s.pop("running")
        move(s, "review", "interrupted")
        save(home, s)
    return s


def observe(s, values):
    phase = s["phase"]
    s["observations"][phase] = dict(zip(FIELDS[phase], values))
    if set(values) != {"pass"}:
        s["result"] = "failed" if "fail" in values else "incomplete"
        move(s, "remove" if phase in ACTIVE else "review", phase + "_not_confirmed")
        return
    if phase == "wake":
        s["result"] = "parked_checks_passed"
    if phase == "normal":
        s["plugin"] = "removed_and_original_functions_confirmed"
    move(s, {"baseline": "check", "apple": "google", "google": "yield", "yield": "wake",
             "wake": "decision", "normal": "done"}[phase], phase + "_confirmed")


def step(home, s, args, run):
    need(len(args) >= 2 and args[0] == s["ticket"], "missing_or_stale_ticket")
    _, action, *values = args
    phase = s["phase"]
    need(phase not in ("done", "review"), "closed_or_review")
    if action == "stop" and not values:
        move(s, "remove" if phase in ACTIVE else "review" if phase in ("verify", "normal") else "done",
             "stopped_by_owner")
    elif action == "keep" and phase == "decision" and not values:
        move(s, "kept", "retained_by_owner")
    elif phase in FIELDS and action == phase:
        need(len(values) == len(FIELDS[phase]) and set(values) <= CHOICES, "wrong_observation_fields")
        observe(s, values)
    elif phase == "backup" and action == phase:
        need(len(values) == 1 and values[0].isascii() and values[0].isdecimal(), "expected_fsc_count")
        sig, count = rc1.evidence(home)
        need(count == int(values[0]), "accepted_fsc_count_mismatch")
        s.update(backup=sig, fsc_count=count)
        move(s, "plan", "exports_present_owner_confirmed")
    else:
        if action == "install-rc1":
            need(values == ["ACCEPT-FSC-RISK"], "rc1_risk_not_confirmed")
            values = []
        valid = (phase == action and action in ("check", "plan", "verify")
                 or phase == "hold" and action in ("plan", "install-rc1")
                 or phase in ACTIVE and action == "remove")
        need(valid and not values, "wrong_step")
        if action in ("plan", "install-rc1"):
            need(rc1.evidence(home)[0] == s["backup"], "backup_changed")
        if action == "install-rc1":
            need(0 <= time.time() - s["planned"] < 1800, "plan_expired")
        if action == "remove":
            need(s["plugin"] == "installed" and s.get("transaction"), "no_confirmed_install")
        s["running"] = action
        save(home, s)
        try:
            drive(home, s, action, run)
        except (Exception, KeyboardInterrupt) as e:
            s["error"] = str(e) if isinstance(e, Stop) else "operation_failed_or_interrupted"
            move(s, "review", action + "_unconfirmed")
        del s["running"]
    save(home, s)


def drive(home, s, action, run):
    # The live adapter is never used by demo or selftest. Never restart, retry, or select a different transport.
    if action in ("check", "plan", "install-rc1"):
        match = run(home, "check")
        if action == "check":
            s["comparison"] = match
        need(match == s["comparison"] and match["build_2403"] and all(match["issue63"].values()),
             "review_firmware_difference")
        if action == "check":
            move(s, "backup", "check_matches_issue63")
            return
        rc1.inventory(run(home, "inventory"), False)
        s["plugin"] = "absent_before_install"
        run(home, "plan")
        if action == "plan":
            s["planned"] = time.time()
            move(s, "hold", "plan_passed_no_install")
            return
        need(rc1.evidence(home)[0] == s["backup"], "backup_changed")
        s["plugin"] = "installation_unconfirmed"
        save(home, s)
        s["transaction"] = run(home, "install")
        installed_status = run(home, "inventory")
        rc1.inventory(installed_status, True)
        rc1.verify_transaction(home, installed_status, s["transaction"])
        s["plugin"] = "installed"
        move(s, "apple", "install_and_local_transaction_checked")
    elif action == "remove":
        need(run(home, "check") == s["comparison"], "review_firmware_difference")
        installed_status = run(home, "inventory")
        rc1.inventory(installed_status, True)
        rc1.verify_transaction(home, installed_status, s["transaction"])
        s["plugin"] = "removal_unconfirmed"
        save(home, s)
        run(home, "remove")
        s["plugin"] = "removed_pending_restart_and_verification"
        move(s, "verify", "uninstall_transaction_checked")
    elif action == "verify":
        need(run(home, "check") == s["comparison"], "review_firmware_difference")
        rc1.inventory(run(home, "inventory"), False)
        s["plugin"] = "absent_after_removal"
        move(s, "normal", "inventory_clean")


def dispatch(home, args):
    verb, *params = args or ["status"]
    need(verb == "step" or not params, "unexpected_arguments")
    need(verb in {"prepare", "status", "step", "report", "new"}, "unknown_action")
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    with lock(home):
        session = home / "session.json"
        if not session.exists():
            if verb in ("report", "status"):
                return {"phase": "unprepared", "version": rc1.VERSION}, 0
            need(verb == "prepare", "prepare_first")
            need(not (home / "release" / "BACKUP").exists(), "existing_backup_without_session")
            rc1.prepare(home)
            for group in GROUPS:
                (home / "evidence" / group).mkdir(parents=True, exist_ok=True)
            save(home, initial())
        s = load(home)
        if verb == "prepare":
            rc1.validate(home)
        elif verb == "step":
            step(home, s, params, rc1.execute)
        elif verb == "new":
            need(s["phase"] == "done" or (s["phase"] == "review" and
                 s["plugin"] in ("unchecked", "absent_before_install") and
                 s.get("error") not in ("interrupted_install-rc1", "interrupted_remove")), "unresolved_session")
            archive = home / ("closed-" + secrets.token_hex(6) + ".json")
            archive.write_bytes(session.read_bytes())
            s = initial()
            save(home, s)
        return public(s, verb == "report"), (2 if s["phase"] == "review" else 0)


def main(args):
    if args in (["selftest"], ["demo"]):
        return subprocess.call([sys.executable, "-I", "-B", str(HERE / "test_turns.py"), *args])
    if args == ["help"]:
        print("status | report | prepare | selftest | demo | step TICKET PHASE [values] | new")
        return 0
    try:
        need(os.name == "nt" and os.getenv("LOCALAPPDATA") and not os.getenv("CI"), "local_windows_only")
        out, code = dispatch(Path(os.environ["LOCALAPPDATA"]) / "BMW-6WA-Turns", args)
    except Stop as e:
        out, code = {"stopped": str(e)}, 2
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        out, code = {"stopped": "local_io_lock_or_data_error"}, 2
    print(json.dumps(out, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
