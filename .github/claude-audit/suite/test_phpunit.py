"""Run both phpBB test groups on CI. The audit tool keeps its shorter activation probe."""
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from lab import php
from run import phpunit_board


class PhpBBTests(unittest.TestCase):
    def test_gallery_suites(self):
        with tempfile.TemporaryDirectory() as work, phpunit_board(Path(work)) as (repo, args):
            for suite, flag in [('unit', '--exclude-group'), ('functional', '--group')]:
                with self.subTest(suite=suite):
                    report = repo / (suite + '.xml')
                    result = php(repo, *args, flag, 'functional,functional1', '--fail-on-risky',
                                 '--fail-on-skipped', '--log-junit', report, check=False, timeout=900)
                    self.assertEqual(result.returncode, 0, result.stdout)
                    cases = ET.parse(report).findall('.//testcase')
                    self.assertTrue(cases, result.stdout)
                    print(f'{suite}: {len(cases)} tests passed', flush=True)
