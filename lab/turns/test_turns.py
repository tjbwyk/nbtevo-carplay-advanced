"""Synthetic fixtures only. No real executable, network, evidence or local session access."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rc1
import snapshot
import turns

BUILD = "NBTEvo_ID5_2403_Release-ID5_2403-525-2403A-Build-1"
HEADER = "CarPlay Advanced Settings installer 2.0.0-rc.1"
REPORT = HEADER + ": check (read only)\nHMI          " + BUILD + "\nGeneration   iDrive 6\n" + "".join(
    k.ljust(13) + "sha256 " + value + (" (libconn_carplay.so)" if k == "libconn" else "") + "\n"
    for k, value in rc1.REFERENCE.items())
CLEAN = """Plugin: not installed (/mock)
Boot hook: not installed
Settings: none (/mock)
Install record: none (update refuses until an install from a computer)
clusterhud service: not installed (/mock); apps: none
/mock/mm-ipod: original
/mock/Connectivity: original"""
IDENT = "20261223-180500-2491-install"
INSTALLED = """Plugin: installed in /mock
Boot hook: installed in /mock
CarPlay directions (recorded at install): chs
Install record: version 2.0.0-rc.1, mode hud, kind id6, hmi none, cluster automatic
clusterhud service: version 0.5.21 in /mock; apps: carplay
""" + IDENT
PLAN = """  ✓ Head unit: iDrive 6, mock
  ✓ Install mode: hud (chosen)
  ✓ mm-ipod is a known one (mock).
    Cluster: chs (the default: mock)."""
DRY = "DRY RUN: all checks passed. Nothing was written, linked, remounted or restarted."


def seed(home):
    for group in turns.GROUPS:
        folder = home / "evidence" / group
        folder.mkdir(parents=True)
        (folder / "test.fsc").write_bytes(b"synthetic-" + group.encode())
    turns.save(home, turns.initial())


class Fake:
    def __init__(self):
        self.calls = []
        self.inventory = CLEAN
        self.fail = None
        self.report = REPORT

    def __call__(self, home, action):
        self.calls.append(action)
        if self.fail == action:
            raise OSError("private information")
        if action == "check":
            return rc1.check_report(self.report)
        if action == "inventory":
            return self.inventory
        work = home / "release"
        out = HEADER + "  (" + rc1.COMMANDS[action][0] + ", hidden)\n"
        if action == "plan":
            out += PLAN + "\n" + DRY
        else:
            install = action == "install"
            verb = "install" if install else "uninstall"
            self.inventory = INSTALLED if install else CLEAN
            pre = "20261223-180400-" + verb + "-before"
            post = IDENT if install else "20261223-190000-123-uninstall"
            for rel in (pre + "/manifest.txt", post + "/COMMITTED", post + "/installer-output.log",
                        post + "/start_screen.sh", "originals/start_screen.sh"):
                p = work / "BACKUP" / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"mock")
            if install:
                out += PLAN + "\n"
            out += "Copied to BACKUP/" + pre + " (mock)\nBackup copied to BACKUP/" + post + " (mock)\n"
            out += "==> Done: CarPlay Advanced Settings is " + verb + "ed"
        return rc1.validate_output(action, 0, out.encode(), work, set())


def advance(home, fake, action, *answers):
    state = turns.load(home)
    if action in turns.FIELDS and not answers:
        answers = ("pass",) * len(turns.FIELDS[action])
    if action == "backup" and not answers:
        answers = ("1",)
    turns.step(home, state, [state["ticket"], action, *answers], fake)
    return turns.load(home)


def demo(home, fake):
    for phase in ("baseline", "check", "backup", "plan"):
        s = advance(home, fake, phase)
    rc1.need(s["phase"] == "hold" and "install" not in fake.calls, "failed_hold")
    kept = advance(home, fake, "install-rc1", "ACCEPT-FSC-RISK")
    rc1.need(kept["phase"] == "kept" and "remove" not in fake.calls, "failed_keep")
    for phase in ("test", "apple", "google", "yield", "wake", "keep", "remove", "verify", "normal"):
        s = advance(home, fake, phase)
    rc1.need(s["phase"] == "done" and s["plugin"] == "removed_and_original_functions_confirmed",
             "demo_incomplete")
    return {"mode": "SIMULATION", "connected_to_car": False, "simulation": turns.public(s, True)}


class TestTurns(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        seed(self.home)
        self.fake = Fake()

    def go(self, action, *args):
        return advance(self.home, self.fake, action, *args)

    def plan(self):
        for action in ("baseline", "check", "backup", "plan"):
            state = self.go(action)
        return state

    def install(self):
        self.plan()
        return self.go("install-rc1", "ACCEPT-FSC-RISK")

    def test_roundtrip(self):
        with patch.object(rc1, "execute", side_effect=AssertionError), patch("urllib.request.urlopen", side_effect=AssertionError):
            data = demo(self.home, self.fake)
        self.assertEqual(data["mode"], "SIMULATION")
        self.assertEqual(self.fake.calls.count("install"), 1)
        self.assertEqual(self.fake.calls.count("remove"), 1)

    def test_status_is_local(self):
        with patch.object(rc1, "execute", side_effect=AssertionError):
            for args in ([], ["status"], ["report"]):
                self.assertEqual(turns.dispatch(self.home, args)[0]["phase"], "baseline")

    def test_no_skipping(self):
        for action in ("remove", "install-rc1", "verify", "plan", "restart"):
            with self.assertRaises(rc1.Stop):
                self.go(action, "ACCEPT-FSC-RISK")
        self.assertFalse(self.fake.calls)

    def test_hold_and_expiry(self):
        state = self.plan()
        self.assertEqual(state["phase"], "hold")
        with self.assertRaises(rc1.Stop):
            self.go("install-rc1")
        with patch("time.time", return_value=state["planned"] + 1800), self.assertRaises(rc1.Stop):
            self.go("install-rc1", "ACCEPT-FSC-RISK")
        self.assertNotIn("install", self.fake.calls)

    def test_replay(self):
        prev = turns.load(self.home)
        self.go("baseline")
        with self.assertRaises(rc1.Stop):
            turns.step(self.home, turns.load(self.home), [prev["ticket"], "check"], self.fake)
        self.assertFalse(self.fake.calls)

    def test_check_new_and_exact(self):
        path = self.home / "CHECK-20261223-123456.txt"
        path.write_bytes(REPORT.replace("\n", "\r\n").encode())
        raw = (HEADER + "  (check, mock)\n  ✓ Report written: " + path.name + " (mock)").encode()
        self.assertTrue(all(rc1.validate_output("check", 0, raw, self.home, set())["issue63"].values()))
        with self.assertRaises(rc1.Stop):
            rc1.validate_output("check", 0, raw, self.home, {path.name})
        for bad in (REPORT.replace("iDrive 6", "iDrive 5"), REPORT + REPORT, "missing"):
            with self.assertRaises(rc1.Stop):
                rc1.check_report(bad)

    def test_mismatch(self):
        self.fake.report = REPORT.replace(rc1.REFERENCE["HmiMain3D"], "a" * 64)
        self.go("baseline")
        s = self.go("check")
        self.assertEqual(s["phase"], "review")
        self.assertFalse(s["comparison"]["issue63"]["HmiMain3D"])
        self.assertEqual(self.fake.calls, ["check"])

    def test_invalid_export(self):
        self.go("baseline")
        self.go("check")
        with self.assertRaises(rc1.Stop):
            self.go("backup", "2")
        (self.home / "evidence/fa/test.fsc").write_bytes(b"")
        with self.assertRaises(rc1.Stop):
            self.go("backup")
        self.assertEqual(self.fake.calls, ["check"])

    def test_backup_change(self):
        self.plan()
        (self.home / "evidence/fsc/test.fsc").write_bytes(b"changed")
        with self.assertRaises(rc1.Stop):
            self.go("install-rc1", "ACCEPT-FSC-RISK")
        self.assertNotIn("install", self.fake.calls)

    def test_preexisting(self):
        self.fake.inventory = INSTALLED
        self.assertEqual(self.plan()["phase"], "review")
        self.assertNotIn("plan", self.fake.calls)

    def test_status_requires_original_driver(self):
        for bad in (CLEAN.replace("mm-ipod: original", "mm-ipod: absent"), CLEAN + "\nPlugin: installed in /mock"):
            with self.assertRaises(rc1.Stop):
                rc1.inventory(bad, False)

    def test_partial_dry_run(self):
        body = HEADER + "  (install, mock)\n" + PLAN + "\n"
        for code, extra in ((1, DRY), (0, "OK"), (0, DRY + "\nERROR: x")):
            with self.assertRaises(rc1.Stop):
                rc1.validate_output("plan", code, (body + extra).encode(), self.home, set())

    def test_interruption_blocks_new(self):
        s = self.plan()
        s["running"] = "install-rc1"
        turns.save(self.home, s)
        self.assertEqual(turns.load(self.home)["phase"], "review")
        with self.assertRaises(rc1.Stop):
            turns.dispatch(self.home, ["new"])

    def test_unconfirmed_write(self):
        self.fake.fail = "install"
        s = self.install()
        self.assertEqual(s["phase"], "review")
        self.assertEqual(s["plugin"], "installation_unconfirmed")
        with self.assertRaises(rc1.Stop):
            turns.dispatch(self.home, ["new"])
        self.assertNotIn("private information", json.dumps(turns.public(s)))

    def test_unknown_stops(self):
        self.install()
        self.go("test")
        self.assertEqual(self.go("apple", "pass", "unknown", "pass", "pass")["phase"], "remove")
        self.assertNotIn("remove", self.fake.calls)
        with self.assertRaises(rc1.Stop):
            self.go("google")
        self.go("remove")
        self.go("verify")
        self.assertEqual(self.go("normal")["result"], "incomplete")

    def test_foreign_install(self):
        self.install()
        self.fake.inventory = INSTALLED + "\n20261223-201200-7766-install"
        self.assertEqual(self.go("remove")["phase"], "review")
        self.assertNotIn("remove", self.fake.calls)

    def test_backup_transaction_changed(self):
        self.install()
        (self.home / "release/BACKUP" / IDENT / "start_screen.sh").write_bytes(b"bad")
        self.assertEqual(self.go("remove")["phase"], "review")
        self.assertNotIn("remove", self.fake.calls)

    def test_verify_requires_human(self):
        self.install()
        self.go("stop")
        self.go("remove")
        self.assertEqual(self.go("verify")["phase"], "normal")
        s = self.go("normal", "pass", "pass", "pass", "pass", "unknown")
        self.assertEqual(s["phase"], "review")
        self.assertNotIn("confirmed", s["plugin"])

    def test_report_redacted(self):
        self.install()
        out = json.dumps(turns.public(turns.load(self.home), True))
        for word in ("ticket", '"transaction":', "test.fsc", IDENT, rc1.REFERENCE["libconn"], str(self.home)):
            self.assertNotIn(word, out)

    def test_wrong_archive(self):
        with self.assertRaises(rc1.Stop):
            rc1.package(b"wrong")

    def test_pinned_zip_and_extras(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            for name in (rc1.EXE, rc1.SCRIPT, "plugin/boot.sh", "plugin/librghook-chs.so", "plugin/libclusterhud-svc.so"):
                archive.writestr("release/" + name, b"fixture")
        raw = buf.getvalue()
        (self.home / rc1.NAME).write_bytes(raw)
        with patch.object(rc1, "SIZE", len(raw)), patch.object(rc1, "SHA", rc1.sha(raw)):
            rc1.prepare(self.home)
            path = self.home / "release/plugin/extra"
            path.write_bytes(b"extra")
            with self.assertRaises(rc1.Stop):
                rc1.validate(self.home)
            path.unlink()
            (self.home / "release" / rc1.SCRIPT).write_bytes(b"changed")
            with self.assertRaises(rc1.Stop):
                rc1.validate(self.home)

    def make_pair(self):
        return dict(zip(snapshot.NAMES, (b"\x00\xff\n\rOK\x01", b"\xff\nSWT\x00\r\n\x1a")))

    def raw_plan(self):
        self.go("baseline")
        self.go("check")
        with patch.object(snapshot, "capture", return_value=self.make_pair()) as read:
            self.go("snapshot")
            read.assert_called_once_with(False)
        return self.go("plan")

    def test_snapshot_preserves_binary(self):
        pair = self.make_pair()
        framed = b"".join(b"  " + str(len(x)).encode() + b"\r\n" + x for x in pair.values())
        self.assertEqual(snapshot.decode(framed * 2), pair)
        for invalid in (b"", b"0\n", b"99999999\n", framed, framed * 2 + b"extra", b"banner\n" + framed * 2,
                        framed + framed[:-1], framed + framed[:-1] + b"Z"):
            with self.assertRaises(rc1.Stop):
                snapshot.decode(invalid)

    def test_snapshot_immutable(self):
        pair = self.make_pair()
        a = snapshot.save_pair(self.home, pair)
        b = snapshot.save_pair(self.home, pair)
        self.assertNotEqual(a["folder"], b["folder"])
        for name, value in pair.items():
            self.assertEqual((self.home / a["folder"] / name).read_bytes(), value)
        (self.home / b["folder"] / "manifest.json").write_bytes(b"edited")
        with self.assertRaises(rc1.Stop):
            snapshot.verify(self.home, b)
        snapshot.verify(self.home, a)

    def test_snapshot_failure_and_esys_fallback(self):
        self.go("baseline")
        old = self.go("check")
        with patch.object(snapshot, "capture", side_effect=OSError("private test error")):
            with self.assertRaises(rc1.Stop):
                self.go("snapshot")
        now = turns.load(self.home)
        self.assertNotEqual(old["ticket"], now["ticket"])
        self.assertEqual(now["phase"], "backup")
        self.assertNotIn("snapshot", now)
        self.assertNotIn("private test error", json.dumps(turns.public(now)))
        self.assertEqual(self.fake.calls, ["check"])
        self.assertEqual(self.go("backup")["backup_type"], "esys")

    def test_cannot_read_at_other_stage(self):
        with patch.object(snapshot, "capture", side_effect=AssertionError):
            for phase in ("snapshot", "snapshot-local"):
                with self.assertRaises(rc1.Stop):
                    self.go(phase)

    def test_failed_or_changed_snapshot_prevents_install(self):
        s = self.raw_plan()
        self.assertEqual(s["phase"], "hold")
        (self.home / s["snapshot"]["folder"] / "SWT").write_bytes(b"altered")
        with self.assertRaises(rc1.Stop):
            self.go("install-rc1", "ACCEPT-FSC-RISK")
        self.assertNotIn("install", self.fake.calls)

    def test_install_can_be_retained(self):
        s = self.install()
        self.assertEqual(s["phase"], "kept")
        self.assertEqual(s["result"], "not_tested")
        self.assertEqual(self.go("stop")["phase"], "kept")
        self.assertNotIn("remove", self.fake.calls)
        self.assertEqual(self.go("test")["phase"], "apple")
        self.assertEqual(self.go("apple")["phase"], "google")
        self.assertEqual(self.go("keep")["phase"], "kept")
        self.assertNotIn("remove", self.fake.calls)

    def test_no_esys_roundtrip(self):
        for p in (self.home / "evidence").glob("*/*"):
            p.unlink()
        state = self.raw_plan()
        self.assertEqual(state["backup_type"], "raw_pair_only")
        with self.assertRaises(rc1.Stop):
            self.go("install-rc1")
        s = self.go("install-rc1", "ACCEPT-FSC-RISK")
        self.assertEqual(s["phase"], "kept")
        report = turns.public(s, True)
        self.assertNotIn("fsc_count", report)
        self.assertFalse(report["fsc_restore_verified"])
        self.assertFalse(report["coding_in_snapshot"])
        self.assertNotIn(state["snapshot"]["digest"], json.dumps(report))
        self.assertNotIn("remove", self.fake.calls)
        self.go("remove")
        s = self.go("verify")
        self.assertEqual(turns.public(s)["fields"], turns.BASIC)
        s = self.go("normal", *["pass"] * 4)
        self.assertEqual(s["phase"], "done")
        self.assertEqual(s["plugin"], "removed_functions_confirmed_fsc_unverified")
        self.assertNotIn("fsc_status", s["observations"]["normal"])

    def test_updates_are_advisory(self):
        def query(tags):
            data = [{"tag_name": tag} for tag in tags] + [{"tag_name": "v99.0.0", "draft": True}]
            with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(data).encode())), \
                 patch.object(rc1, "execute", side_effect=AssertionError):
                return turns.dispatch(self.home, ["updates"])[0]
        self.assertFalse(query(["v2.0.0-rc.1", "v2.0.0-beta.19", "v2.0.0-rc.2?"])["newer"])
        self.assertTrue(query(["v2.0.0-rc.10", "v2.0.0-rc.2"])["newer"])
        newer = query(["v2.0.0-rc.100", "v2.0.0", "v1.5.8"])
        self.assertEqual(newer["latest_seen"], "v2.0.0")
        self.assertFalse(newer["installed_update"])
        self.assertEqual(turns.load(self.home)["phase"], "baseline")

    def test_lock(self):
        with turns.lock(self.home), self.assertRaises(OSError):
            with turns.lock(self.home):
                self.fail("concurrent lock")


if __name__ == "__main__":
    if sys.argv[1:] == ["demo"]:
        with tempfile.TemporaryDirectory() as folder:
            seed(Path(folder))
            print(json.dumps(demo(Path(folder), Fake()), indent=2))
    else:
        unittest.main(argv=[sys.argv[0]], verbosity=2)
