"""One parked 6WA trial per WSL user. Only explicit steps can touch the vehicle."""
import contextlib
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / 'build.json').read_text(encoding='utf-8'))
SHA = LOCK['commit']
FILES = LOCK['files']
URL = 'https://codeload.github.com/tjbwyk/nbtevo-carplay-advanced/zip/' + SHA
HOME = Path.home() / '.local/state/bmw-6wa-agent'
PAYLOAD = HOME / 'payload'
GUIDE = 'tools/waze_6wa.sh'
VERIFIED = 'ROLLBACK VERIFIED: startup and original driver match the backup.'
PROMPTS = {
    'begin': '确认停车、稳定供电、ENET 已接通、授权连接到本车，原厂导航已经显示并清除，CarPlay 已断开。允许只读检查吗？',
    'plan': '确认本车是 F20 原厂 6WA、无其他插件，已了解驱动和 HMI 提示。允许临时上传并预检吗？MOST 是指定配置，预检不能识别仪表型号。',
    'rehearse': '保持停车、稳定供电、CarPlay 断开。允许首次临时安装并立即卸载、独立核验吗？全程不要连接手机。',
    'stock': '请连接手机确认正常 CarPlay 和 BMW 导航显示及清除，再断开 CarPlay。是否全部正常？',
    'install': '确认仍是同一辆车、稳定供电、停车且 CarPlay 断开。允许重新预检并临时安装功能测试版吗？',
    'apple': '连接 CarPlay，启动 Apple Maps 再结束路线。仪表是否出现并清除正确的转向指示，且无异常？',
    'test': '保持停车，Apple Maps 已结束，Waze 公制转向卡已可见。允许开始 90 秒测试吗？比对箭头、距离和单位、路名，结束前取消路线并观察清除。',
    'observe': '请逐项回答箭头、距离含单位、路名、取消后清除是否正确。每项用 pass、fail 或 unknown。若有异常另行说明并停止。',
    'remove': '确认测试已结束、手机已断开、仍停车且供电稳定。允许卸载本次试验并核验吗？',
    'inspect': '操作结果未确认。保留电源和备份，等待所有事务与 90 秒计时结束。确认无操作进行、同车、CarPlay 已断开后，允许只读核验吗？',
    'recover': '核验未通过。先人工确认备份完整、无锁或活动事务、同一辆车且仍有本次试验标记。允许仅用原脚本回滚并核验吗？否则停止。',
    'normal': '文件已核验。请重新连接并检查正常 CarPlay、BMW 导航显示和清除。是否全部正常？',
    'review': '停止，需人工检查。保留原目录、电源和备份，不要强制安装、删除锁或自动重试。',
    'done': '本轮已结束。请查看 report。'
}
END = {'review', 'done'}
EXPECTED = {
    'prepare': ['European Waze reader verified', 'MOST sender and probe verified.'],
    'check': ['Head unit: iDrive 6, NBTevo_'],
    'plan': ['6WA trial for this boot only.', 'Cluster: most (--cluster)',
             'most: CarPlay directions on the MOST HUDTerminal (librghook-most.so).',
             'DRY RUN: all checks passed.'],
    'install': ['Verified local baseline in ', 'Cluster: most (--cluster)',
                'Trial staged without startup changes.'],
    'test': ['Stationary 6WA test active for up to 90 seconds.', 'State file observed.'],
    'rollback': [VERIFIED], 'verify': [VERIFIED]
}


class Stop(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Stop(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def extract(data, dest):
    """Accept regenerated ZIPs only when all 111 tracked paths and bytes match."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        root = 'nbtevo-carplay-advanced-' + SHA + '/'
        expected = {root + p for p in FILES}
        items = [i for i in archive.infolist() if not i.is_dir()]
        require(len(items) == len(expected) and {i.filename for i in items} == expected,
                'Unexpected ZIP contents. Use the pinned GitHub archive.')
        require(sum(i.file_size for i in items) < 32 * 1024 * 1024, 'Oversized ZIP.')
        for item in items:
            key = item.filename[len(root):]
            path = dest / key
            require(path.resolve().is_relative_to(dest.resolve()), 'Invalid path.')
            raw = archive.read(item)
            require(digest(raw) == FILES[key], 'Modified package. Stop.')
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as f:
                f.write(raw)


def validate(folder, recovery=False):
    for name, value in FILES.items():
        # A broken OCR binary must not block removal. Check all executable scripts
        # and plugin files used by the original uninstaller, even during recovery.
        if recovery and name.startswith(('tools/ocr/', 'tests/', 'docs/')):
            continue
        p = folder / name
        require(not p.is_symlink() and p.resolve() == folder.resolve() / name
                and p.is_file() and digest(p.read_bytes()) == value,
                'Pinned package missing or changed: ' + name)
    require(not folder.is_symlink(), 'Linked trial folder refused.')


def bootstrap():
    if not PAYLOAD.exists():
        require(not (HOME / 'state.json').exists(), 'Missing original folder. Preserve backups and stop.')
        local = HERE / 'build.zip'
        if local.is_file():
            raw = local.read_bytes()
        else:
            with urllib.request.urlopen(URL, timeout=40) as response:
                raw = response.read(8 * 1024 * 1024)
        with tempfile.TemporaryDirectory(dir=HOME) as tmp:
            src = Path(tmp) / 'new'
            extract(raw, src)
            validate(src)
            src.rename(PAYLOAD)
    validate(PAYLOAD)


def call(op, lock_fd=None):
    require(op in EXPECTED, 'Unsupported operation.')
    validate(PAYLOAD, op in ('rollback', 'verify'))
    # Leave interactive SSH prompts on the controlling terminal. Never capture
    # credentials from the user or inherit installer overrides from the caller.
    env = {k: os.environ[k] for k in ('HOME', 'USER', 'SSH_AUTH_SOCK', 'TERM') if k in os.environ}
    env.update(PATH='/usr/local/bin:/usr/bin:/bin', LC_ALL='C', NO_COLOR='1',
               CPA_SSH_OPTS='-o StrictHostKeyChecking=yes')
    if not sys.stdin.isatty():
        env['CPA_SSH_OPTS'] += ' -o BatchMode=yes'
    reply = op.upper() + '\n' if op in ('install', 'test', 'rollback') else ''
    print('Running ' + op + (' (up to 90 s plus connection time)' if op == 'test' else ''), flush=True)
    with subprocess.Popen(['/bin/sh', GUIDE, op], cwd=PAYLOAD, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding='utf-8', errors='replace',
                          pass_fds=(lock_fd,) if lock_fd is not None else ()) as proc:
        if reply:
            proc.stdin.write(reply)
        proc.stdin.close()
        lines = []
        for line in proc.stdout:
            lines.append(line)
            if op == 'test' and EXPECTED['test'][0] in line:
                print('WAZE ACTIVE | Check arrow, distance with unit and road. Cancel route and check clearing.', flush=True)
        return proc.wait(), ''.join(lines)


def evaluate(op, rc, output):
    # Never forward arbitrary strings from the head unit, SSH or installer to Codex.
    error = 'unconfirmed'
    for marker, code in [('Host key verification failed', 'host-key'), ('Permission denied', 'access'),
                         ('Disconnect CarPlay', 'disconnect'), ('checksum', 'checksum'),
                         ('Existing installation', 'existing-install'), ('Trial inactive', 'inactive'),
                         ('No state file', 'no-state'), ('Trial files or links still present', 'residual-or-link'),
                         ('No trial marker', 'no-marker'), ('Cannot verify', 'backup'),
                         ('Backup checksum mismatch', 'backup'), ('Verification failed', 'mismatch'),
                         ('End the Waze session', 'session-active'), ('does not answer on port', 'connection'), ('Cannot connect', 'connection')]:
        if marker in output:
            error = code
            break
    if rc or any(m not in output for m in EXPECTED[op]) or 'ERROR:' in output:
        return error
    if op in ('check', 'plan', 'install'):
        if 'Head unit: iDrive 6, NBTevo_' not in output or 'Head unit: iDrive 5' in output:
            return 'unsupported'
    if op == 'check':
        if not re.search(r'(?m)^\s*mm-ipod\s+sha256 [0-9a-f]{64}\s*$', output):
            return 'missing-driver'
    return 'ok'


def write(path, obj):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Session:
    def __init__(self, path, execute, mode):
        self.path, self.execute = path, execute
        self.s = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {
            'mode': mode, 'commit': SHA, 'events': [], 'phase': 'begin',
            'ticket': secrets.token_hex(4), 'trial': 'none'}
        require(self.s['commit'] == SHA and self.s['mode'] == mode, 'Wrong build or mode. Stop.')
        if self.s.get('pending'):
            op = self.s.pop('pending')
            self.event(op, 'interrupted')
            self.move('inspect' if op in ('install', 'test', 'rollback', 'verify') else 'review')

    def move(self, phase):
        self.s.update(phase=phase, ticket=secrets.token_hex(4))
        write(self.path, self.s)

    def event(self, name, result):
        self.s['events'].append(dict(at=int(time.time()), step=name, result=result))

    def status(self):
        phase = self.s['phase']
        print(json.dumps(dict(mode=self.s['mode'], phase=phase, build=SHA[:12],
                              ticket=self.s['ticket'] if phase not in END else None,
                              trial=self.s['trial'], notices=self.s.get('notices', []),
                              last=self.s['events'][-1:] or None, question=PROMPTS[phase]),
                         ensure_ascii=False))

    def run(self, op):
        if op == 'install':
            self.s['trial'] = 'possible'
        self.s['pending'] = op
        write(self.path, self.s)
        rc, output = self.execute(op)
        code = evaluate(op, rc, output)
        if op in ('plan', 'install') and code == 'ok':
            match = re.search(r'Head unit: iDrive 6, (NBTevo_[^\r\n]+)', output)
            if not match or digest(match[1].strip().encode()) != self.s.get('hmi'):
                code = 'hmi-changed'
        if op == 'check' and code == 'ok':
            match = re.search(r'Head unit: iDrive 6, (NBTevo_[^\r\n]+)', output)
            require(match, 'Missing HMI identifier.')
            self.s['hmi'] = digest(match[1].strip().encode())
            self.s['notices'] = [
                'driver-known' if 'mm-ipod is a known one' in output else 'driver-unconfirmed',
                'hmi-known' if re.search(r'Known build\s+(?!no\b)\S+', output) else 'hmi-unconfirmed',
                'scan-complete' if re.search(r'HMI scan\s+complete', output) else 'scan-incomplete',
                'MOST-selected-not-detected']
        self.event(op, code)
        if code == 'ok':
            if op == 'install':
                self.s['trial'] = 'active'
            if op == 'verify':
                self.s['trial'] = 'files-verified'
        return code

    def complete(self, phase):
        self.s.pop('pending', None)
        self.move(phase)

    def remove(self, target):
        if self.run('rollback') != 'ok':
            self.complete('inspect')
        elif self.run('verify') != 'ok':
            self.complete('review')
        else:
            self.complete(target)

    def step(self, args):
        s = self.s
        phase = s['phase']
        require(phase not in END and len(args) >= 2 and args[0] == s['ticket'], 'Invalid or stale ticket.')
        action, values = args[1], args[2:]
        if action == 'stop' and not values:
            self.event('owner', 'stop')
            if phase in ('inspect', 'recover') or s['trial'] == 'possible':
                self.complete('review')
            elif s['trial'] == 'active':
                self.complete('remove')
            else:
                self.complete('done')
            return
        require(action == phase, 'Out of order. Run status.')
        if phase in ('stock', 'apple', 'normal'):
            require(values in (['pass'], ['fail'], ['unknown']), 'Expected pass, fail or unknown.')
            s[phase] = values[0]
            self.event(phase, values[0])
            self.complete({'stock': 'install', 'apple': 'test', 'normal': 'done'}[phase]
                          if values == ['pass'] else ('remove' if phase == 'apple' else 'review'))
            return
        if phase == 'observe':
            require(len(values) == 4 and all(v in ('pass', 'fail', 'unknown') for v in values),
                    'Expected four values: arrow distance road clear.')
            s['visual'] = dict(zip(('arrow', 'distance', 'road', 'clear'), values))
            self.event('visual', s['visual'])
            self.complete('remove')
            return
        require(not values, 'Unexpected argument.')
        if phase == 'begin':
            self.complete('plan' if self.run('check') == 'ok' else 'begin')
        elif phase == 'plan':
            self.complete('rehearse' if self.run('plan') == 'ok' else 'review')
        elif phase in ('rehearse', 'install'):
            if phase == 'install' and self.run('plan') != 'ok':
                self.complete('review')
            elif self.run('install') != 'ok':
                self.complete('inspect')
            elif phase == 'rehearse':
                self.remove('stock')
            else:
                self.complete('apple')
        elif phase == 'test':
            self.complete('observe' if self.run('test') == 'ok' else 'inspect')
        elif phase in ('remove', 'recover'):
            self.remove('normal')
        elif phase == 'inspect':
            code = self.run('verify')
            self.complete('normal' if code == 'ok' else 'recover' if code == 'residual-or-link' else 'review')

    def report(self):
        s = self.s
        passed = (s['phase'] == 'done' and s['trial'] == 'files-verified'
                  and all(s.get(k) == 'pass' for k in ('apple', 'normal', 'stock'))
                  and list(s.get('visual', {}).values()) == ['pass'] * 4
                  and all(e['result'] == 'ok' for e in s['events'] if e['step'] in EXPECTED)
                  and not any(e['step'] == 'owner' for e in s['events']))
        return dict(mode=s['mode'], commit=SHA, phase=s['phase'], trial=s['trial'],
                    passed=passed, events=s['events'], visual=s.get('visual', {}))


def demo():
    """Exercise the pinned project's SSH stub, temporary files and original installer."""
    validate(PAYLOAD)
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        # Import only verified test sources from a fresh private directory.
        for name in FILES:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((PAYLOAD / name).read_bytes())
        validate(root)
        sys.path.insert(0, str(root / 'tests'))
        from test_waze_trial import Trial
        fixture = Trial('test_round_trip')
        fixture.setUp()
        try:
            # The simulated host only needs the POSIX syntax checker.
            (fixture.bin / 'ksh').symlink_to('/bin/sh')
            require((fixture.bin / 'ssh').is_file(), 'Missing mock SSH.')
            fixture.env['PATH'] = str(fixture.bin) + ':/usr/bin:/bin'
            mem = fixture.p['SHMEM']
            mem.mkdir()
            runner = fixture.root / 'tools/waze_6wa_test.sh'
            runner.write_text(runner.read_text().replace('/dev/shmem', str(mem))
                              .replace('/var/opt/aa-cp', str(fixture.root / 'aa-cp'))
                              .replace('/var/opt/hmi/data/rw/carplaymenu', str(fixture.p['SETTINGS']))
                              .replace('left=90', 'left=1'))
            old = digest(fixture.reader.read_bytes())
            fixture.reader.write_text(f"""#!/bin/sh
cd {mem} || exit 1
trap 'rm -f cphud_waze.pid; exit 0' TERM
echo $$ > cphud_waze.pid
echo synthetic > cphud_waze.state
while :; do sleep 0.1; done
""")
            host = fixture.root / 'tools/waze_6wa_host.sh'
            host.write_text(host.read_text().replace(old, digest(fixture.reader.read_bytes())))
            sim = Session(root / 'mock.json', lambda op: (0, fixture.op(op)), 'SIMULATION')
            for answer in ['begin', 'plan', 'rehearse', 'stock pass', 'install', 'apple pass',
                           'test', 'observe pass pass pass pass', 'remove', 'normal pass']:
                sim.step([sim.s['ticket'], *answer.split()])
            fixture.clean()
            require(not any(mem.iterdir()) and sim.report()['passed'], 'Demo did not complete.')
            print(json.dumps(sim.report()))
        finally:
            fixture.doCleanups()


@contextlib.contextmanager
def locked():
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not HOME.is_symlink() and HOME.stat().st_uid == os.getuid(), 'Unsafe state directory.')
    HOME.chmod(0o700)
    with (HOME / 'lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop('Busy. Do not start a second operation.')
        yield lock.fileno()


def main(args):
    os.umask(0o077)
    require(sys.version_info >= (3, 9), 'Python 3.9 or later required.')
    path = HOME / 'state.json'
    with locked() as fd:
        if args == ['selftest']:
            import unittest
            sys.path.insert(0, str(HERE))
            import test_lab
            result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromModule(test_lab))
            raise SystemExit(0 if result.wasSuccessful() else 1)
        if args == ['demo']:
            demo()
            return
        if args == ['prepare']:
            bootstrap()
            require(evaluate('prepare', *call('prepare')) == 'ok', 'Offline preflight failed.')
            print('Local package verified. No vehicle access.')
            # This is an offline readiness hint, not proof of identity.
            try:
                key = subprocess.run(['ssh-keygen', '-F', '169.254.199.99'],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if key.returncode:
                    print('Host key not found in the default WSL known_hosts. Verify it independently before the vehicle session.')
            except FileNotFoundError:
                print('Cannot check the WSL host key list offline.')
            if not path.exists():
                require(not (PAYLOAD / 'BACKUP').exists(), 'State missing but backups exist. Stop.')
                Session(path, call, 'VEHICLE').move('begin')
        require(path.is_file(), 'Run prepare first.')
        s = Session(path, lambda op: call(op, fd), 'VEHICLE')
        if args == ['report']:
            print(json.dumps(s.report()))
            return
        if args == ['new']:
            require((s.s['phase'] == 'done' and s.s['trial'] in ('none', 'files-verified'))
                    or (s.s['phase'] == 'review' and s.s['trial'] == 'none'
                        and not (PAYLOAD / 'BACKUP/6wa-current').exists()),
                    'Unfinished trial. Do not reset.')
            archive = HOME / ('closed-' + secrets.token_hex(8) + '.json')
            write(archive, s.s)
            s.s = {'mode': 'VEHICLE', 'commit': SHA, 'events': [], 'trial': 'none'}
            s.move('begin')
        elif args[:1] == ['step']:
            s.step(args[1:])
        else:
            require(args in ([], ['prepare'], ['status']), 'Use selftest, prepare, demo, status, step, report or new.')
        s.status()
        if s.s['phase'] in ('inspect', 'review', 'recover') or (
                args[:1] == ['step'] and s.s['phase'] == 'begin'):
            raise SystemExit(2)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except Stop as exc:
        sys.exit(str(exc))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, AssertionError, KeyboardInterrupt,
            subprocess.SubprocessError) as exc:
        sys.exit(type(exc).__name__ + ': stopped. Preserve the private workspace. Check status before continuing.')
