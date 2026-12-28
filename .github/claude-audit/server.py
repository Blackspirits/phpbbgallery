"""Small stdio MCP server. Claude can start one fixed, offline test run.

No tool parameter becomes a command, a filename, an environment variable
or a test fixture. Do not copy the host environment to any subprocess.
"""
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
RESULT = HERE / 'measured.json'
RUNTIME = ['docker', 'run', '--pull=never', '--rm', '--network=none', '--read-only',
           '--tmpfs', '/tmp:rw,size=1800m,mode=1777', '--user=10001:10001',
           '--cap-drop=ALL', '--security-opt=no-new-privileges', '--pids-limit=96',
           '--memory=3g', '--cpus=2']
LINT = {'7.2': '42ffbc0798e4449bbd1e14fc4dcb87774aa1ad1900a09ef6a965bc0880aa2161',
        '7.3': 'bd6f2dc7a4e4537e927355c94a74c3022911aa504278f5f0fd94016c90dfaecc'}
ENV = {'PATH': '/usr/bin:/bin:/usr/local/bin', 'HOME': '/nonexistent'}
TOOL = {'name': 'run_tests', 'description': 'Execute the phpBB Gallery suite on the checked-out release. '
        'Returns real measurements for this review. Further calls return this run only.',
        'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False}}


def read(name):
    return (HERE / name).read_text().strip()


def syntax(root=HERE / "context/gallery"):
    code = (root / 'acpcleanup/acp/main_module.php').read_bytes()
    reports = []
    for version, digest in LINT.items():
        cmd = [*RUNTIME, '-i', f'php:{version}-cli@sha256:{digest}', 'php', '-l']
        p = subprocess.run(cmd, input=code, env=ENV, capture_output=True, timeout=30)
        match = re.search(rb'Parse error:.*?on line ([0-9]+)', p.stdout + p.stderr)
        if p.returncode and not match:
            raise RuntimeError('Syntax checker failed to run')
        result = 'erro de sintaxe na linha ' + match[1].decode() if match else 'sintaxe válida'
        reports.append(f'PHP {version} {result}')
    return 'php -l do módulo ACP Cleanup. ' + ', '.join(reports) + '.'


def archive(base):
    # Archive the exact tree, not the staging directory used to build the lab.
    target = 'exif/styles/prosilver/template/event/gallery_viewimage_details.bkp'
    path = HERE / 'release.tar'
    subprocess.run(['git', 'archive', '--format=tar', '-o', str(path), base],
                   check=True, env=ENV, timeout=30, capture_output=True)
    with tarfile.open(path) as output:
        present = target in output.getnames()
    return 'git archive da versão ' + ('inclui' if present else 'exclui') + ' gallery_viewimage_details.bkp. Pacote oficial por verificar.'


def execute():
    if RESULT.exists():
        return json.loads(RESULT.read_text())
    base, blob, image = read('base'), read('blob'), read('image')
    if not re.fullmatch('sha256:[0-9a-f]{64}', image) or not re.fullmatch('[0-9a-f]{40}', base):
        raise ValueError('Invalid release or image')
    output = subprocess.run([*RUNTIME, image], env=ENV, check=True, capture_output=True, timeout=220)
    data = json.loads(output.stdout)
    obs = data['observations']
    if 'batch' in obs and 'reset' in obs:
        obs['batch'] += ' ' + obs.pop('reset')
    if 'recovery' in obs and 'debug_recovery' in obs:
        obs['recovery'] += ' Em debug, ' + obs.pop('debug_recovery')
    obs['archive'] = archive(base)
    if (HERE / 'context/gallery/acpcleanup/acp/main_module.php').is_file():
        obs['syntax'] = syntax()
    comparison = json.loads(read('comparison.json'))
    if comparison['tested_sha'] != base:
        raise ValueError('Mismatched PR revision')
    data.update(base=base, blob=blob, **comparison)
    # A checklist can reuse an ID for a different question. Bind only by Git blob.
    for path in HERE.glob('gallery-*.json'):
        profile = json.loads(path.read_text())
        if profile['checklist_blob'] == blob:
            data['mapping'] = profile['tests']
            break
    temporary = RESULT.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False))
    temporary.replace(RESULT)
    return data


def handle(message):
    method = message['method']
    params = message.get('params', {})
    if method == 'initialize':
        version = params.get('protocolVersion')
        if version not in ('2024-11-05', '2025-03-26', '2025-06-18', '2025-11-25'):
            version = '2025-06-18'
        return {'protocolVersion': version, 'capabilities': {'tools': {}},
                'serverInfo': {'name': 'gallery', 'version': '1.0.0'}}
    if method == 'ping':
        return {}
    if method == 'tools/list':
        return {'tools': [TOOL]}
    if method == 'tools/call' and params.get('name') == TOOL['name'] and not params.get('arguments'):
        try:
            output = json.dumps(execute(), ensure_ascii=False)
            return {'content': [{'type': 'text', 'text': output}]}
        except Exception as exc:
            code = type(exc).__name__
            (HERE / 'failed').write_text(code)
            return {'isError': True, 'content': [{'type': 'text', 'text': 'Test lab failed (' + code + ')'}]}
    raise ValueError('Invalid request')


if __name__ == '__main__':
    for line in sys.stdin:
        request = json.loads(line)
        if 'id' not in request:
            continue
        response = {'jsonrpc': '2.0', 'id': request['id']}
        try:
            response['result'] = handle(request)
        except (KeyError, ValueError):
            response['error'] = {'code': -32601, 'message': 'Unsupported request'}
        print(json.dumps(response), flush=True)
