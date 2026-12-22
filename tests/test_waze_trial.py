"""Rehearse the Windows launcher's POSIX leg against the existing simulated QNX unit."""
import hashlib
import shutil
import subprocess
import unittest
from test_installer import Base, HERE, START_SCREEN, elf


class Trial(Base, unittest.TestCase):
    def setUp(self):
        super().setUp()
        # Base simulates the upstream password helper. Exercise the fork's normal OpenSSH prompt path.
        self.script.write_text(self.script.read_text().replace("SSH_PASSWORD='pw & for tests'", "SSH_PASSWORD=''"))
        d = self.root / 'tools'
        d.mkdir()
        for name in ('waze_6wa_host.sh', 'waze_6wa.sh', 'waze_6wa_test.sh'):
            shutil.copyfile(HERE / 'tools' / name, d / name)
        # The simulated installer uses mock ARM payloads. Keep real checksums in the shipped helper.
        host = d / 'waze_6wa_host.sh'
        for name in ('librghook-most.so', 'libcpprobe.so'):
            actual = hashlib.sha256((HERE / 'plugin' / name).read_bytes()).hexdigest()
            mock = hashlib.sha256((self.root / 'plugin' / name).read_bytes()).hexdigest()
            self.assertIn(actual, host.read_text())
            host.write_text(host.read_text().replace(actual, mock))
        self.reader = d / 'ocr' / 'cphud-waze-eu'
        self.reader.parent.mkdir()
        shutil.copyfile(HERE / 'tools' / 'ocr' / self.reader.name, self.reader)
        sig = bytes.fromhex('711c09e308009015003090e50c3093e533ff2fe1000050e30150a013')
        self.p['HMI_BIN'].write_bytes(elf(b'iDrive 6 HMI ' + sig, etype=2))
        self.stock = self.p['MMIPOD'].read_bytes()
        # Emulate QNX path-manager overlays. Unlink reveals the underlying original.
        self.stub('ln', '''[ "$1" = -sP ] || exec /bin/ln "$@"
[ -z "${FAIL_LINK:-}" ] || exit 1
mv "$3" "$3.stock" && /bin/ln -s "$2" "$3"''')
        self.stub('rm', '''if [ "$1" = -f ] && [ -L "$2" ] && [ -f "$2.stock" ]; then
    /bin/rm -f "$2" && mv "$2.stock" "$2"
else exec /bin/rm "$@"; fi''')

    def op(self, action, ok=True, reply=None, **env):
        out = subprocess.run(['/bin/sh', str(self.root / 'tools/waze_6wa.sh'), action], timeout=40,
                             input=(action.upper() if reply is None else reply) + '\n', text=True,
                             capture_output=True, env=dict(self.env, TEST_SYSNAME='Linux', **env))
        self.assertEqual(out.returncode == 0, ok, out.stdout + out.stderr)
        self.assertEqual(self.p['START_SCREEN'].read_bytes(), START_SCREEN)
        self.assertFalse(any('appreset' in c or 'mount ' in c for c in self.calls()))
        return out.stdout + out.stderr

    def clean(self):
        self.assertFalse(self.p['PLUGIN'].exists() or self.p['SETTINGS'].exists())
        self.assertFalse(self.p['MMIPOD'].is_symlink())
        self.assertEqual(self.p['MMIPOD'].read_bytes(), self.stock)

    def test_prepare_ignores_legacy_reader(self):
        old = self.root / 'cphud-waze'
        old.write_bytes(b'old reader')
        self.assertIn('European Waze reader verified', self.op('prepare'))
        self.assertEqual(old.read_bytes(), b'old reader')
        self.reader.write_bytes(b'tampered')
        self.assertIn('checksum', self.op('prepare', False))
        self.reader.unlink()
        self.assertIn('Missing', self.op('prepare', False))
        self.assertFalse(self.calls())

    def test_mixed_sender_refused_before_install(self):
        sender = self.root / 'plugin' / 'librghook-most.so'
        sender.write_bytes(sender.read_bytes() + b'mixed release')
        for action in ('prepare', 'plan', 'install'):
            self.assertIn('checksum', self.op(action, False))
            self.clean()

    def test_verify_detects_boot_change(self):
        self.op('install')
        self.op('rollback')
        self.p['START_SCREEN'].write_bytes(START_SCREEN + b'# changed externally\n')
        out = self.run_script('status', '--trial-6wa', TEST_SYSNAME='Linux', rc=1)
        self.assertIn('Verification failed', out)
        self.assertNotIn('ROLLBACK VERIFIED', out)
        self.assertTrue(self.p['START_SCREEN'].read_bytes().endswith(b'# changed externally\n'))

    def test_round_trip(self):
        self.op('check')
        self.assertFalse(any(c.startswith('askpass:') for c in self.calls()))
        self.op('plan')
        self.clean()
        self.assertIn('without startup changes', self.op('install'))
        self.assertFalse((self.p['PLUGIN'] / 'CarPlayMenu.manifest').exists())
        self.assertEqual((self.p['SETTINGS'] / 'hud_car').read_text().strip(), '6wa')
        self.op('verify', False)
        self.op('install', False)
        self.assertIn('ROLLBACK VERIFIED', self.op('rollback'))
        self.assertIn('ROLLBACK VERIFIED', self.op('verify'))
        self.clean()
        self.p['MMIPOD'].write_bytes(b'changed')
        self.op('verify', False)

    def test_abort_before_write(self):
        self.op('install', False, reply='')
        self.p['HMI_BIN'].write_bytes(b'ID5')
        self.op('install', False)
        self.assertFalse(self.p['STAGE'].exists())
        self.clean()

    def test_refuse_active_carplay(self):
        (self.root / 'processes').write_text('173 /opt/conn/bin/carplay/mm-ipod\n')
        self.assertIn('Disconnect CarPlay', self.op('install', False))
        self.clean()

    def test_host_reader_session(self):
        self.op('install')
        shmem = self.p['SHMEM']
        shmem.mkdir()
        runner = self.root / 'tools/waze_6wa_test.sh'
        runner.write_text(runner.read_text().replace('/dev/shmem', str(shmem))
                          .replace('/var/opt/aa-cp', str(self.root / 'aa-cp'))
                          .replace('/var/opt/hmi/data/rw/carplaymenu', str(self.p['SETTINGS']))
                          .replace('left=90', 'left=1'))
        fake = self.reader
        original_sha = hashlib.sha256(fake.read_bytes()).hexdigest()
        fake.write_text(f"""#!/bin/sh
cd {shmem} || exit 1
trap 'rm -f cphud_waze.pid; exit 0' TERM
echo $$ > cphud_waze.pid
echo yes > cphud_waze.state
while :; do sleep 0.1; done
""")
        host = self.root / 'tools/waze_6wa_host.sh'
        host.write_text(host.read_text().replace(original_sha,
                                                 hashlib.sha256(fake.read_bytes()).hexdigest()))
        self.assertIn('State file observed', self.op('test'))
        self.assertFalse(any(shmem.iterdir()))
        self.assertFalse((self.root / 'stage-waze').exists())
        self.op('rollback')
        self.clean()

    def test_rollback_interruption(self):
        self.op('install')
        self.op('rollback', False, TEST_SYNC_RC='1')
        self.assertTrue(self.p['MMIPOD'].is_symlink())
        self.assertTrue((self.p['PLUGIN'] / 'trial-6wa').is_file())
        self.op('rollback')
        self.clean()

    def test_refuse_existing_install(self):
        self.p['PLUGIN'].mkdir()
        f = self.p['PLUGIN'] / 'CarPlayMenu.manifest'
        f.write_bytes(b'preserve')
        self.op('install', False)
        self.op('rollback', False)
        self.assertEqual(f.read_bytes(), b'preserve')

    def test_failed_backup(self):
        (self.root / 'BACKUP').write_text('unwritable')
        self.op('install', False)
        self.clean()

    def test_link_failure(self):
        self.op('install', False, FAIL_LINK='1')
        self.clean()
        self.assertTrue((self.backups('install')[0] / 'ROLLED_BACK').exists())

    def test_sync_failure(self):
        self.op('install', False, TEST_SYNC_RC='1')
        self.clean()

    def test_after_power_cycle_and_invalid_reader(self):
        self.op('install')
        self.reader.write_bytes(b'wrong binary')
        self.assertIn('checksum', self.op('test', False))
        self.p['MMIPOD'].unlink()
        self.p['MMIPOD'].with_suffix('.stock').rename(self.p['MMIPOD'])
        self.op('rollback')
        self.clean()

    def test_corrupted_backup_never_reports_success(self):
        self.op('install')
        next((self.root / 'BACKUP').glob('*-install-before/manifest.txt')).write_text('tampered')
        self.assertNotIn('ROLLBACK VERIFIED', self.op('rollback', False))
        self.clean()


@unittest.skipUnless(shutil.which('ksh'), 'requires ksh')
class TrialKsh(Trial):
    SHELL = shutil.which('ksh')
