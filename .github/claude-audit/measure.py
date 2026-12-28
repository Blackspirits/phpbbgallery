"""One fixed MCP test run per review segment. No tool arguments or raw logs."""
import json
from pathlib import Path
import re
import subprocess
import sys
import time

HEAD = 'b38f360ab1812f9073627200f4eb7feab2f74998'
GROUPS = {
    'importacao': ['test_import_recovery'],
    'testes-importacao': [
        'test_import',
        'test_import_recovery.RecoveryTest.test_lost_commit_reply_preserves_the_saved_photos_and_next_batch',
    ],
    'integracao': [
        'test_gallery',
        'test_cleanup.CleanupTest.test_unreadable_source_stays_in_place',
        'test_cleanup.CleanupTest.test_failed_source_removal_undoes_only_our_copy_and_allows_retry',
    ],
    'limpeza': ['test_cleanup'],
    'albuns': ['test_albums'],
    'imagens-entrada': ['test_gallery'],
    'imagens-gestao': [
        'test_albums.AlbumTests.test_stats_repair_resumes_at_last_id_and_stops_at_initial_high_water_mark',
        'test_albums.AlbumTests.test_upgrade_recounts_old_locked_photos_before_removing_one',
        'test_albums.AlbumTests.test_personal_gallery_count_follows_list_permission',
    ],
    'exif': [
        'test_gallery.GalleryTests.test_exif_visibility_and_jpeg_extension',
        'test_gallery.GalleryTests.test_exif_cache_survives_resize_and_reads_legacy_metadata',
    ],
    'ci': [], 'phpunit': [], 'funcionais': [],
}


def measure(part):
    # This function runs only inside the networkless, read-only test container.
    import tempfile
    import unittest
    import xml.etree.ElementTree as ET
    from lab import HERE, SOURCE, php
    tests = {}
    data = {'php': php(HERE, '-r', 'echo PHP_VERSION;').stdout, 'tests': tests}
    if GROUPS[part]:
        suite = unittest.defaultTestLoader.loadTestsFromNames(GROUPS[part])

        class Results(unittest.TestResult):
            def addSuccess(self, case):
                tests[case.id()] = 'pass'

            def addSubTest(self, case, subtest, err):
                if err:
                    self.addFailure(case, err)

        result = suite.run(Results())
        for cases, status in [(result.failures, 'fail'), (result.errors, 'error'), (result.skipped, 'skip')]:
            for case, _ in cases:
                tests[case.id()] = status
        data['executed'] = result.testsRun
    if part in ('testes-importacao', 'ci'):
        fixture = '.github/claude-audit/import_checkpoint.php'
        result = php(SOURCE, fixture, check=False)
        tests[fixture] = 'pass' if result.returncode == 0 and 'checkpoint committed once, replay refused' in result.stdout else 'fail'
        data['executed'] = data.get('executed', 0) + 1
    if part in ('phpunit', 'funcionais'):
        from run import phpunit_board
        with tempfile.TemporaryDirectory() as work, phpunit_board(Path(work)) as (repo, args):
            selection = ['--exclude-group', 'functional,functional1'] if part == 'phpunit' else [
                '--filter', 'phpbbgallery_alpha_test::test_(basic_gallery_access|admin_create_album|acl_set_permissions_personal)$']
            result = php(repo, *args, *selection, '--fail-on-risky', '--fail-on-skipped',
                         '--log-junit', 'measure.xml', check=False, timeout=520)
            cases = ET.parse(repo / 'measure.xml').findall('.//testcase')
            data.update(phpunit_exit=result.returncode, executed=len(cases),
                        assertions=sum(int(c.get('assertions', '0')) for c in cases))
            for n, case in enumerate(cases, 1):
                name = case.get('class', '').split('\\')[-1] + '::' + case.get('name').split(' ')[0]
                key = name if name not in tests else name + '#' + str(n)
                tests[key] = next((status for tag, status in [('error', 'error'), ('failure', 'fail'),
                                   ('skipped', 'skip')] if case.find(tag) is not None), 'pass')
    return data


def execute():
    if server.RESULT.exists():
        return json.loads(server.RESULT.read_text())
    part, image = server.read('part'), server.read('image')
    if part not in GROUPS or not re.fullmatch(r'sha256:[a-f0-9]{64}', image):
        raise ValueError('Invalid review assignment')
    started = time.monotonic()
    run = subprocess.run([*server.RUNTIME, '-i', '--entrypoint', 'python3', image, '-', part],
                         input=Path(__file__).read_bytes(), env=server.ENV, check=True,
                         capture_output=True, timeout=600)
    raw = json.loads(run.stdout)
    tests = raw['tests']
    if (not tests or not re.fullmatch(r'8\.3\.\d+', raw['php']) or not raw['executed'] or
            any(not re.fullmatch(r'[\w.:/#() \-]{1,220}', name) or state not in ('pass', 'fail', 'error', 'skip')
                for name, state in tests.items())):
        raise ValueError('Invalid test report')
    data = dict(head=HEAD, part=part, platform='Linux', phpbb='3.3.19', db='SQLite',
                php=raw['php'], tests=tests, executed=int(raw['executed']),
                seconds=round(time.monotonic() - started, 2))
    if part in ('phpunit', 'funcionais'):
        data.update(phpunit_exit=int(raw['phpunit_exit']), assertions=int(raw['assertions']))
    temporary = server.RESULT.with_suffix('.tmp')
    temporary.write_text(json.dumps(data))
    temporary.replace(server.RESULT)
    return data


if __name__ == '__main__':
    if len(sys.argv) == 2:
        print(json.dumps(measure(sys.argv[1])))
    else:
        # Import only the trusted MCP adapter copied beside us before review.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import server
        server.execute = execute
        for line in sys.stdin:
            request = json.loads(line)
            if 'id' not in request:
                continue
            response = {'jsonrpc': '2.0', 'id': request['id']}
            try:
                response['result'] = server.handle(request)
            except (KeyError, ValueError):
                response['error'] = {'code': -32601, 'message': 'Unsupported request'}
            print(json.dumps(response), flush=True)
