"""Measure live outcomes without using the checklist or its suggested verdicts."""
import concurrent.futures
from contextlib import contextmanager
import json
from pathlib import Path
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET

from lab import HERE, HOST, extension, fresh, install, php, server
import web


@contextmanager
def phpunit_board(root):
    # Keep both the forum's bootstrap and the extension's test files unmodified.
    repo = root / 'unit'
    shutil.copytree(HOST, repo, ignore=shutil.ignore_patterns('vendor', '.git'))
    board = repo / 'phpBB'
    (board / 'vendor').symlink_to(HOST / 'phpBB/vendor')
    target = extension(board, tests=True)
    (target / '.github').mkdir()
    config = '.github/phpunit-sqlite3-github.xml'
    xml = ET.parse(repo / config)
    with server(board) as (base, _):
        values = {'PHPBB_TEST_DBHOST': str(repo / 'tests.sqlite'),
                  'PHPBB_TEST_DBMS': r'phpbb\db\driver\sqlite3', 'PHPBB_FUNCTIONAL_URL': base}
        for key, value in values.items():
            field = xml.find(f"./php/server[@name='{key}']")
            if field is None:
                field = ET.SubElement(xml.find('php'), 'server', name=key)
            field.set('value', value)
        xml.write(target / config)
        args = ['phpBB/vendor/bin/phpunit', '--configuration', target / config,
                '--bootstrap', './tests/bootstrap.php', '--colors=never']
        yield repo, args


def phpunit(root):
    with phpunit_board(root) as (repo, args):
        units = php(repo, *args, '--exclude-group', 'functional,functional1',
                    '--log-junit', 'unit.xml', check=False, timeout=120)
        xml = ET.parse(repo / 'unit.xml')
        total = len(xml.findall('.//testcase'))
        if not total:
            raise RuntimeError('Empty PHPUnit suite')
        summary = re.search(r'^(?:Tests: |OK \()[^\n]+', units.stdout, re.M)
        if not summary:
            raise RuntimeError('No PHPUnit summary')
        version = re.search(r'PHPUnit ([0-9.]+)', units.stdout)[1]
        risky = units.stdout.count('This test did not perform any assertions')
        yield 'unit', f'PHPUnit {version}, código de saída {units.returncode}. {summary[0]} Sem asserções {risky}.'
        smoke = php(repo, *args, '--filter', 'phpbbgallery_alpha_test::test_basic_gallery_access',
                    '--log-junit', 'functional.xml', check=False, timeout=100)
        cases = ET.parse(repo / 'functional.xml').findall('.//testcase')
        if not cases or not any('test_basic_gallery_access' in t.get('name', '') for t in cases):
            raise RuntimeError('No activation test')
        text = smoke.stdout
        if 'has been enabled successfully' in text and 'was enabled successfully' in text:
            outcome = 'Asserção de ativação falhou, esperava “was enabled successfully” e recebeu “has been enabled successfully”.'
        elif not smoke.returncode and not any(len(c) for c in cases):
            outcome = 'Teste funcional de acesso concluído com sucesso.'
        else:
            raise RuntimeError('Unexpected functional test outcome')
        yield 'activation', f'Ativação de quatro módulos por CLI concluída. {outcome}'


def service_checks(board):
    with fresh(board) as site:
        result = php(site.board, HERE / 'services.php')
        return json.loads(result.stdout)


def web_checks(board, check):
    with fresh(board, debug=check is web.debug) as site:
        return dict(check(site))


def personal(board):
    results = []
    for orphan in (False, True):
        with fresh(board) as site:
            count, present = web.personal(site, orphan)
            results.append(f'contador 1 → {count}, publicadas fora do álbum {present}')
    return {'personal': f'UCP, álbum vazio {results[0]}. Com um envio por concluir {results[1]}.'}


def run(root):
    template = install(root)
    observations = {}
    failed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        jobs = {pool.submit(lambda: dict(phpunit(root))): 'phpunit',
                pool.submit(service_checks, template): 'services',
                pool.submit(personal, template): 'personal'}
        for check in [web.batch, web.mixed, web.unknown, web.cleanup, web.debug, web.progress, web.invalid_file, web.administration,
                      web.subscriptions, web.uploads, web.metadata, web.rotate, web.opening, web.contest, web.blank]:
            jobs[pool.submit(web_checks, template, check)] = check.__name__
        for job in concurrent.futures.as_completed(jobs):
            try:
                result = job.result()
            except Exception as exc:
                # The reviewer can report a failed fixture, but cannot count it as evidence.
                failed.append(jobs[job] + '/' + type(exc).__name__)
                continue
            if result.keys() & observations.keys():
                raise RuntimeError('Duplicate observation')
            observations.update(result)
    version = php(HERE, '-r', 'echo PHP_VERSION;').stdout
    return {'php': version, 'observations': observations, 'errors': sorted(failed)}


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(run(Path(tmp)), ensure_ascii=False, sort_keys=True))
