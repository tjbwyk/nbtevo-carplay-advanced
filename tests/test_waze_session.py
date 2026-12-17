"""Run the foreground Waze test with temporary paths and a dummy process, never a vehicle."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/waze_6wa_test.sh'


class WazeSession(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = d = Path(tmp.name)
        self.script = d / 'test.sh'
        self.script.write_text(SCRIPT.read_text().replace('/dev/shmem', str(d))
                               .replace('/var/opt/hmi/data/rw/carplaymenu', str(d))
                               .replace('/var/opt/aa-cp', str(d)).replace('left=90', 'left=1'))
        self.child = d / 'sidecar'
        self.child.write_text('''#!/bin/sh
set -eu
test "$*" = "--hz 3 --log /dev/null"
read flag owner < cphud_waze.ctl
test "$flag" = 1 && kill -0 "$owner"
trap 'rm -f cphud_waze.pid; exit 0' TERM
echo $$ > cphud_waze.pid
echo sample > cphud_waze.state
while kill -0 "$owner" 2>/dev/null; do
  if test -f cpa-waze-6wa.enabled; then touch observed; fi
  sleep 0.05
done
''')
        self.child.chmod(0o700)
        (d / 'hud_car').write_text('6wa\n')
        (d / 'hud_guidance').touch()

    def run_session(self, shell='/bin/sh'):
        return subprocess.run([shell, str(self.script), '--parked', str(self.child)],
                              cwd=self.d, timeout=8, capture_output=True, text=True)

    def test_removes_own_files(self):
        for shell in filter(None, ['/bin/sh', shutil.which('ksh')]):
            result = self.run_session(shell)
            self.assertEqual(result.returncode, 0, result.stderr)
            (self.d / 'observed').unlink()
            self.assertFalse(list(self.d.glob('cphud*')))
            self.assertFalse((self.d / 'cpa-waze-6wa.enabled').exists())

    def test_refuses_existing_session_recording_or_wrong_car(self):
        for name in ['cphud_waze.pid', 'cpa-waze-6wa.enabled', 'cphud_waze.state', 'cphud_waze.ctl', 'waze_rec']:
            p = self.d / name
            p.write_text('keep')
            self.assertNotEqual(self.run_session().returncode, 0)
            self.assertEqual(p.read_text(), 'keep')
            p.unlink()
        (self.d / 'hud_car').write_text('6wb')
        self.assertNotEqual(self.run_session().returncode, 0)
        self.assertFalse((self.d / 'observed').exists())

    def test_failed_launch(self):
        self.child.write_text('#!/bin/sh\nexit 1\n')
        self.assertNotEqual(self.run_session().returncode, 0)
        self.assertFalse((self.d / 'cphud_waze.ctl').exists())
        self.assertFalse((self.d / 'cpa-waze-6wa.enabled').exists())
