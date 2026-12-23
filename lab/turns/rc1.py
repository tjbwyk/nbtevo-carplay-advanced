"""Narrow Windows adapter for the tagged upstream release. No shell or SSH implementation."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import urllib.request
import zipfile

VERSION = "2.0.0-rc.1"
NAME = "nbtevo-carplay-advanced.zip"
URL = "https://github.com/st1ng/nbtevo-carplay-advanced/releases/download/v" + VERSION + "/" + NAME
SIZE = 5613262
SHA = "3be915a24421a0f87d3157b3c20f9bdaf0a01fafc2b6ada7f699761a97dee2d5"
EXE = "carplay-advanced.exe"
SCRIPT = "carplay-advanced.sh"
# Issue 63 is evidence from another car, not a hardware identifier or a whitelist of all builds.
REFERENCE = {
    "HmiMain3D": "6e2267a592e8b6b8b7c66a70e1f0d4eedced798ddc90866793d82c89a85a3878",
    "libconn": "0e12c12ee972cf078630cd5689681f71da6e21aff12500e23fe3fd6f51d48490",
    "mm-ipod": "d3f7c8973feff37d512ba92baf42d40ce8a2626fe38fdf17e7da10db320bb36f",
}
COMMANDS = {"check": ["check"], "inventory": ["status"], "plan": ["install", "--hud", "--dry-run"],
            "install": ["install", "--hud"], "remove": ["uninstall"]}
RELEASES = "https://api.github.com/repos/st1ng/nbtevo-carplay-advanced/releases?per_page=30"


class Stop(Exception):
    """Only constant, safe-to-display diagnostics belong here."""


def need(ok, reason):
    if not ok:
        raise Stop(reason)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def version_key(tag):
    match = re.fullmatch(r"v([0-9]{1,6})\.([0-9]{1,6})\.([0-9]{1,6})(?:-(beta|rc)\.([0-9]{1,6}))?", tag)
    if not match:
        return ()
    major, minor, fix, phase, seq = match.groups()
    return int(major), int(minor), int(fix), {"beta": 0, "rc": 1, None: 2}[phase], int(seq or 0)


def updates():
    # Public release metadata only. Never fetch, run, or repin a new asset here.
    with urllib.request.urlopen(RELEASES, timeout=20) as response:
        rows = json.loads(response.read(2 * 1024**2))
    need(isinstance(rows, list), "unexpected_release_response")
    tags = [r["tag_name"] for r in rows if isinstance(r, dict) and not r.get("draft")
            and isinstance(r.get("tag_name"), str) and version_key(r["tag_name"])]
    need(tags, "no_recognized_releases")
    pin = "v" + VERSION
    latest = max(tags, key=version_key)
    return {"pinned": pin, "latest_seen": latest, "newer": version_key(latest) > version_key(pin),
            "release": "https://github.com/st1ng/nbtevo-carplay-advanced/releases/tag/" + latest,
            "installed_update": False}


def plain(path):
    # Reject junctions and reparse points as well as symlinks.
    return not path.is_symlink() and not (getattr(path.lstat(), "st_file_attributes", 0)
                                          & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def package(raw):
    need(len(raw) == SIZE and sha(raw) == SHA, "archive_digest_mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = [e.filename for e in z.infolist() if not e.is_dir()]
        roots = [n[:-len(EXE)] for n in names if n.split("/")[-1] == EXE]
        need(len(roots) == 1, "archive_layout")
        files = {}
        for name in names:
            if not name.startswith(roots[0]):
                continue
            key = name[len(roots[0]):]
            if key not in (EXE, SCRIPT) and not key.startswith("plugin/"):
                continue
            need(re.fullmatch(r"(?:plugin/)?[A-Za-z0-9_][A-Za-z0-9_.-]*", key)
                 and key.lower() not in {k.lower() for k in files}, "unsafe_archive_path")
            files[key] = z.read(name)
    need({EXE, SCRIPT, "plugin/boot.sh", "plugin/librghook-chs.so",
          "plugin/libclusterhud-svc.so"} <= files.keys(), "incomplete_archive")
    return files


def prepare(home):
    archive = home / NAME
    if not archive.exists():
        with urllib.request.urlopen(URL, timeout=60) as response:
            raw = response.read(SIZE + 1)
        package(raw)
        with archive.open("xb") as f:
            f.write(raw)
    files = package(archive.read_bytes())
    work = home / "release"
    if not work.exists():
        (work / "plugin").mkdir(parents=True)
        for key, data in files.items():
            with (work / key).open("xb") as f:
                f.write(data)
    validate(home)


def validate(home):
    work = home / "release"
    files = package((home / NAME).read_bytes())
    need(plain(work) and plain(work / "plugin"), "linked_release")
    for p in work.iterdir():
        need(plain(p) and (p.name in (EXE, SCRIPT, "BACKUP", "plugin")
                           or re.fullmatch(r"CHECK-\d{8}-\d{6}\.txt", p.name)), "unexpected_release_file")
    need({p.name for p in (work / "plugin").iterdir()} ==
         {k.split("/")[1] for k in files if k.startswith("plugin/")}, "plugin_set_changed")
    for key, expected in files.items():
        path = work / key
        need(plain(path) and path.read_bytes() == expected, "release_file_changed")
    return work


def one(text, pattern):
    hits = re.findall(pattern, text, flags=re.MULTILINE)
    need(len(hits) == 1, "missing_or_ambiguous_evidence")
    return hits[0]


def check_report(text):
    text = text.replace("\r", "")
    need(text.startswith("CarPlay Advanced Settings installer " + VERSION + ": check (read only)\n"),
         "wrong_check_version")
    need(one(text, r"^Generation[ \t]+(.+)$").strip() == "iDrive 6", "not_id6")
    hmi = one(text, r"^HMI[ \t]+(NB[Tt][Ee]vo[_A-Za-z0-9 .-]+)$")
    matches = {}
    for name, reference in REFERENCE.items():
        value = one(text, "^" + name + r"[ \t]+sha256 ([a-f0-9]{64})(?: \(libconn_carplay\.so\))?$")
        matches[name] = value == reference
    return {"build_2403": "ID5_2403" in hmi, "issue63": matches}


def evidence(home):
    # Only a structural check and change detector. The owner verifies identity and completeness in E-Sys.
    root = home / "evidence"
    need(root.is_dir() and plain(root), "linked_backup")
    items = []
    for group in ("fsc", "certs", "fa", "svt", "coding"):
        directory = root / group
        need(directory.is_dir() and plain(directory), "missing_backup_folder")
        group_files = sorted(p for p in directory.iterdir() if not p.name.startswith(".")
                             and p.name.lower() not in ("desktop.ini", "thumbs.db"))
        need(group_files, "empty_backup_folder")
        for p in group_files:
            need(plain(p) and p.is_file() and 0 < p.stat().st_size <= 64 * 1024**2, "invalid_backup_file")
            if group == "fsc":
                need(p.suffix.lower() == ".fsc", "expected_fsc_extension")
            items.append([group, p.name, sha(p.read_bytes())])
    return sha(repr(items).encode()), sum(1 for g, _, _ in items if g == "fsc")


def inventory(text, installed):
    if not installed:
        for pattern in (r"^Plugin: not installed \(", r"^Boot hook: not installed$",
                        r"^Settings: none \(", r"^Install record: none ",
                        r"^clusterhud service: not installed .+; apps: *none *$",
                        r"^/.+/mm-ipod: original$", r"^/.+/Connectivity: original$"):
            one(text, pattern)
        need("shadowed by a link" not in text, "unexpected_existing_link")
        need(not re.search(r"^(Plugin: installed|Boot hook: installed|Settings files |Install record: version )",
                           text, re.M), "conflicting_status")
    else:
        for pattern in (r"^Plugin: installed in ", r"^Boot hook: installed in ",
                        r"^CarPlay directions \(recorded at install\): chs$",
                        r"^Install record: version 2\.0\.0-rc\.1, mode hud, kind id6, hmi \S+, cluster (?:automatic|chs)$",
                        r"^clusterhud service: version [0-9.]+ .*; apps: *carplay *$"):
            one(text, pattern)
        need("missing:" not in text and "Plugin: not installed" not in text, "incomplete_install")


def validate_output(action, rc, raw, work, before):
    lines = raw.decode("utf-8", "replace").splitlines()
    text = "\n".join(line.strip() for line in lines)
    need(rc == 0, "upstream_exit_failure")
    need("CarPlay Advanced Settings installer " + VERSION + "  (" + COMMANDS[action][0] + "," in text,
         "unexpected_banner")
    need(not re.search(r"ERROR:|ROLLBACK|Warning:|is left on hu-omap|not enough free space|"
                       r"Restarting the head unit|NBT-AAD is installed|not one we know", text, re.I),
         "upstream_warning")
    if action == "check":
        report = one(text, r"Report written: (CHECK-\d{8}-\d{6}\.txt) ")
        path = work / report
        need(report not in before and plain(path), "stale_check_report")
        return check_report(path.read_text(encoding="utf-8-sig"))
    if action == "inventory":
        return text
    if action in ("plan", "install"):
        for marker in ("Head unit: iDrive 6,", "Install mode: hud (chosen)", "mm-ipod is a known one",
                       "Cluster: chs (the default:"):
            need(marker in text, "unexpected_install_plan")
    if action == "plan":
        one(text, r"^DRY RUN: all checks passed\.")
        need("Done: CarPlay Advanced Settings is installed" not in text, "unexpected_write")
        return
    verb = "install" if action == "install" else "uninstall"
    need("Done: CarPlay Advanced Settings is " + verb + "ed" in text, "missing_completion")
    pre = one(text, r"Copied to BACKUP/([0-9-]+-" + verb + r"-before) ")
    post = one(text, r"Backup copied to BACKUP/([0-9-]+-" + verb + r") ")
    need(pre not in before and post not in before, "stale_transaction")
    base = work / "BACKUP"
    for p in (base / pre / "manifest.txt", base / post / "COMMITTED", base / post / "installer-output.log",
              base / post / "start_screen.sh", base / "originals" / "start_screen.sh"):
        need(plain(p.parent) and plain(p) and p.stat().st_size > 0, "missing_transaction_backup")
    return {"id": post, "startup": sha((base / post / "start_screen.sh").read_bytes())}


def verify_transaction(home, status, txn):
    ident = txn["id"]
    need(re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9]+-install", ident), "invalid_transaction")
    need([line for line in status.splitlines() if re.fullmatch(r"[0-9-]+-(?:install|uninstall|update)", line)][-1:]
         == [ident], "different_installation")
    folder = home / "release" / "BACKUP" / ident
    need((folder / "COMMITTED").stat().st_size and
         sha((folder / "start_screen.sh").read_bytes()) == txn["startup"], "transaction_backup_changed")


def execute(home, action):
    need(os.name == "nt" and not os.getenv("CI"), "local_windows_only")
    work = validate(home)
    before = {p.name for p in work.glob("CHECK-*.txt")} | {p.name for p in (work / "BACKUP").glob("*")}
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CPA_", "SSH_", "GIT_"))}
    env.update(NO_COLOR="1", CPA_NO_CACHE="1")
    # Only the state machine can request a fixed action. No user text is passed to the installer.
    # No TTY: upstream will skip interactive questions, including the default-yes restart prompt.
    result = subprocess.run([str(work / EXE), *COMMANDS[action]], cwd=work, env=env,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return validate_output(action, result.returncode, result.stdout, work, before)
