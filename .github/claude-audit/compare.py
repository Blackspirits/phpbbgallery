"""One fixed comparison for PR 3. Runs before Claude receives its credential."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
HEAD = '92d00394fc06f9f35368cc49c9bd2e0940dd0fb4'
OLD = 'dd61f7e737f4aa99abb5c8d4fcc93d84299f9e62'
server = runpy.run_path(str(HERE / 'server.py'))
image = server['read']('image')
if server['read']('base') != HEAD or not re.fullmatch('sha256:[0-9a-f]{64}', image):
    raise SystemExit('Wrong test image or commit')


def run_tests(label, modules):
    proc = subprocess.run([*server['RUNTIME'], '--entrypoint', 'python3', image, '-m', 'unittest', '-v', *modules],
                          capture_output=True, timeout=1200, env=server['ENV'], text=True)
    (HERE / (label + '.txt')).write_text(proc.stdout + proc.stderr)
    tests = re.findall(r'^(test_\w+) \([^)]+\) \.\.\. (ok|FAIL|ERROR|skipped)', proc.stderr, re.M)
    if label == 'phpunit':
        counts = dict(re.findall(r'^(unit|functional): (\d+) tests passed', proc.stdout, re.M))
        if not proc.returncode and counts != {'unit': '251', 'functional': '161'}:
            raise RuntimeError('Missing PHPUnit test groups')
        return dict(passed=proc.returncode == 0, counts=counts, failures=re.findall(r'[\w\\]+::test_\w+', proc.stderr)[:12])
    if len(tests) != 39:
        raise RuntimeError('Missing integration cases')
    return dict(passed=proc.returncode == 0, cases=dict(tests))


def original():
    old_img = server['read']('old-image')
    if not re.fullmatch('sha256:[0-9a-f]{64}', old_img):
        raise RuntimeError('Missing baseline image')
    proc = subprocess.run([*server['RUNTIME'], old_img], capture_output=True, timeout=480, check=True, env=server['ENV'])
    data = json.loads(proc.stdout)
    obs = data['observations']
    obs['batch'] += ' ' + obs.pop('reset')
    obs['recovery'] += ' Em debug, ' + obs.pop('debug_recovery')
    obs['archive'] = server['archive'](OLD)
    obs['syntax'] = server['syntax'](Path('original343'))
    keys = set(filter(None, json.loads((HERE / 'gallery-3.4.3.json').read_text())['tests'].values()))
    if data['errors'] or set(obs) != keys:
        raise RuntimeError('Incomplete measurements on 3.4.3: ' + str(data['errors']))
    return obs


with ThreadPoolExecutor(max_workers=3) as pool:
    old = pool.submit(original)
    unit = pool.submit(run_tests, 'phpunit', ['test_phpunit'])
    forms = pool.submit(run_tests, 'gallery', ['test_gallery', 'test_import', 'test_albums', 'test_cleanup'])
    result = dict(before_sha=OLD, before=old.result(), tested_sha=HEAD, phpunit=unit.result(), integration=forms.result())
(HERE / 'comparison.json').write_text(json.dumps(result, ensure_ascii=False))
print('3.4.3 observations:', len(result['before']))
print('PR #3 integration cases:', len(result['integration']['cases']), result['integration']['passed'])
print('PR #3 PHPUnit:', result['phpunit'])
