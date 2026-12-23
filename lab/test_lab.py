"""Offline flow and fault injection. No operation here calls an actual head unit."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import lab


def response(op):
    body = '\n'.join(lab.EXPECTED[op])
    if op == 'check':
        body += 'ABC\nmm-ipod     sha256 ' + '1' * 64 + '\n'
    elif op in ('plan', 'install'):
        body += '\nHead unit: iDrive 6, NBTevo_ABC'
    return 0, body


class Flow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'state.json'
        self.calls = []
        self.overrides = {}
        self.open()

    def run_op(self, op):
        self.calls.append(op)
        if self.overrides.get(op) == 'crash':
            raise KeyboardInterrupt
        return self.overrides.get(op, response(op))

    def open(self):
        self.session = lab.Session(self.path, self.run_op, 'SIMULATION')

    def action(self, names):
        for name in names.split('/'):
            self.session.step([self.session.s['ticket'], *name.split()])
            self.open()
        return self.session.s['phase']

    def installed(self):
        self.assertEqual(self.action('begin/plan/rehearse/stock pass/install'), 'apple')

    def test_roundtrip(self):
        self.installed()
        self.assertEqual(self.action('apple pass/test/observe pass pass pass pass/remove/normal pass'), 'done')
        self.assertEqual(self.calls, 'check plan install rollback verify plan install test rollback verify'.split())
        self.assertTrue(self.session.report()['passed'])

    def test_tickets_and_order(self):
        old = self.session.s['ticket']
        with self.assertRaises(lab.Stop):
            self.action('install')
        self.action('begin')
        with self.assertRaises(lab.Stop):
            self.session.step([old, 'plan'])
        self.assertEqual(self.calls, ['check'])

    def test_simulation_state_incompatible(self):
        self.action('begin')
        with self.assertRaises(lab.Stop):
            lab.Session(self.path, self.run_op, 'VEHICLE')

    def test_missing_driver(self):
        self.overrides['check'] = (0, 'Head unit: iDrive 6, NBTevo_ABC')
        self.assertEqual(self.action('begin'), 'begin')

    def test_most_not_detected(self):
        self.action('begin')
        self.assertIn('MOST-selected-not-detected', self.session.s['notices'])
        self.assertIn('driver-unconfirmed', self.session.s['notices'])

    def test_changed_hmi(self):
        self.overrides['plan'] = (0, response('plan')[1].replace('ABC', 'other'))
        self.assertEqual(self.action('begin/plan'), 'review')
        self.assertNotIn('install', self.calls)

    def test_wrong_cluster(self):
        self.overrides['plan'] = (0, response('plan')[1].replace('most', 'kombi'))
        self.assertEqual(self.action('begin/plan'), 'review')

    def test_failed_install_must_not_repeat(self):
        self.overrides['install'] = (1, 'secret detail not to log')
        self.assertEqual(self.action('begin/plan/rehearse'), 'inspect')
        self.assertNotIn('secret', self.path.read_text())
        self.assertEqual(self.calls.count('install'), 1)
        self.assertEqual(self.action('stop'), 'review')

    def test_interrupt_and_ambiguous_link(self):
        self.overrides['install'] = 'crash'
        with self.assertRaises(KeyboardInterrupt):
            self.action('begin/plan/rehearse')
        self.open()
        self.assertEqual(self.session.s['phase'], 'inspect')
        self.overrides['verify'] = (1, 'Trial files or links still present, or connection lost.')
        self.assertEqual(self.action('inspect'), 'recover')
        self.assertNotIn('rollback', self.calls)
        del self.overrides['verify']
        self.assertEqual(self.action('recover/normal pass'), 'done')
        self.assertFalse(self.session.report()['passed'])

    def test_bad_rollback(self):
        self.overrides['rollback'] = (1, lab.VERIFIED)
        self.assertEqual(self.action('begin/plan/rehearse'), 'inspect')
        self.assertNotIn('verify', self.calls)

    def test_verify_requires_positive_marker(self):
        self.overrides['verify'] = (0, 'not verified')
        self.assertEqual(self.action('begin/plan/rehearse'), 'review')
        self.assertFalse(self.session.report()['passed'])

    def test_apple_failure_blocks_test(self):
        self.installed()
        self.assertEqual(self.action('apple fail'), 'remove')
        with self.assertRaises(lab.Stop):
            self.action('test')
        self.action('remove/normal pass')
        self.assertFalse(self.session.report()['passed'])

    def test_no_assumed_results(self):
        self.installed()
        self.action('apple pass/test')
        self.assertNotIn('visual', self.session.s)
        with self.assertRaises(lab.Stop):
            self.action('observe pass')
        self.action('observe pass pass unknown pass/remove/normal pass')
        self.assertFalse(self.session.report()['passed'])

    def test_stop_active(self):
        self.installed()
        self.assertEqual(self.action('stop'), 'remove')
        self.assertEqual(self.calls.count('rollback'), 1)
        self.action('remove/normal pass')
        self.assertFalse(self.session.report()['passed'])

    def test_state_file_is_insufficient(self):
        self.installed()
        self.overrides['test'] = (0, 'State file observed.')
        self.assertEqual(self.action('apple pass/test'), 'inspect')

    def test_recovery_independent_of_reader(self):
        with patch.object(lab, 'FILES', {'tools/ocr/reader': 'changed', 'script': lab.digest(b'ok')}):
            (self.root / 'script').write_bytes(b'ok')
            lab.validate(self.root, recovery=True)
            with self.assertRaises(lab.Stop):
                lab.validate(self.root)
            (self.root / 'script').write_bytes(b'changed')
            with self.assertRaises(lab.Stop):
                lab.validate(self.root, recovery=True)

    def test_lock(self):
        with patch.object(lab, 'HOME', self.root), lab.locked():
            with self.assertRaises(lab.Stop), lab.locked():
                self.fail('acquired twice')

    def test_reject_unexpected_zip_paths(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as archive:
            archive.writestr('../outside', 'x')
        with self.assertRaises(lab.Stop):
            lab.extract(buf.getvalue(), self.root / 'out')
        self.assertFalse((self.root / 'outside').exists())

    def test_only_allowlisted_feedback_is_printed(self):
        import contextlib
        out = io.StringIO()
        folder = self.root / 'tools'
        folder.mkdir()
        (folder / 'waze_6wa.sh').write_text("""read token
test "$token" = TEST || exit 4
echo "private location"
echo "Stationary 6WA test active for up to 90 seconds."
echo "State file observed."
""")
        with patch.object(lab, 'PAYLOAD', self.root), patch.object(lab, 'validate'), contextlib.redirect_stdout(out):
            self.assertEqual(lab.evaluate('test', *lab.call('test')), 'ok')
        self.assertIn('WAZE ACTIVE', out.getvalue())
        self.assertNotIn('private location', out.getvalue())

    def test_closed_run_can_start_again_without_removing_backup(self):
        with patch.object(lab, 'HOME', self.root), patch.object(lab, 'PAYLOAD', self.root / 'payload'):
            live = lab.Session(self.path, self.run_op, 'VEHICLE')
            live.move('apple')
            with self.assertRaises(lab.Stop):
                lab.main(['new'])
            live.s['trial'] = 'files-verified'
            live.move('done')
            backup = lab.PAYLOAD / 'BACKUP'
            backup.mkdir(parents=True)
            (backup / 'original').write_text('keep')
            with patch('builtins.print'):
                lab.main(['new'])
            self.assertEqual(json.loads(self.path.read_text())['phase'], 'begin')
            self.assertEqual((backup / 'original').read_text(), 'keep')
            self.assertEqual(len(list(self.root.glob('closed-*.json'))), 1)
