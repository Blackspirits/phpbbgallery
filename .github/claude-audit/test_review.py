"""Contract checks with synthetic results. No credentials or network needed."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import review
import server


class TestReview(unittest.TestCase):
    def setUp(self):
        self.payload = {'F-002': {'motivo': 'Teste local', 'veredicto': 'inconclusivo'}}
        self.data = {'base': 'base', 'blob': 'blob', 'php': '8.3.6', 'errors': [],
                     'mapping': {'F-002': 'example'}, 'observations': {'example': 'measured'}}

    def validate(self):
        with patch.object(review, 'profile', return_value={'F-002': 'example'}):
            return review.validate(self.payload, ['F-002'], self.data, 'base', 'blob')['casos'][0]

    def test_attaches_observation_from_tool(self):
        self.payload['F-002']['teste'] = 'model supplied'
        self.assertEqual(self.validate()['teste'], 'measured')

    def test_fails_closed(self):
        for key, bad in [('errors', ['timeout']), ('observations', {}), ('observations', {'example': ''}),
                         ('mapping', {}), ('base', 'other'), ('blob', 'other')]:
            with self.subTest(key=key), patch.dict(self.data, {key: bad}), self.assertRaises(ValueError):
                self.validate()

    def test_extra_id_rejected(self):
        self.payload['F-003'] = self.payload['F-002']
        with self.assertRaises(ValueError):
            self.validate()

    def test_new_checklist_does_not_inherit_ids(self):
        del self.data['mapping']
        for proof, expected in [('codigo', None), ('example', 'measured'), ('unknown', False)]:
            self.payload['F-002']['prova'] = proof
            def check():
                return review.validate(self.payload, ['F-002'], self.data, 'base', 'blob')
            if expected is False:
                with self.assertRaises(ValueError):
                    check()
            else:
                self.assertEqual(check()['casos'][0]['teste'], expected)

    def test_epv_requires_a_complete_success_summary_and_zero_exit(self):
        script = Path(__file__).resolve().with_name('validate_epv.sh')
        valid = 'PASSED:  Fatal: 0, Error: 0, Warning: 0, Notice: 0'
        with tempfile.TemporaryDirectory() as work:
            for module in ('core', 'acpimport', 'acpcleanup', 'exif'):
                (Path(work) / 'phpBB/ext/phpbbgallery' / module).mkdir(parents=True)
            validator = Path(work) / 'phpBB/vendor/bin/EPV.php'
            validator.parent.mkdir(parents=True)
            # Fail only the second module. Subsequent successes must not mask its result.
            validator.write_text('#!/bin/bash\nif [[ "$2" == *-exif/* ]]; then echo "$SUMMARY"; exit "$RC"; fi\n'
                                 'echo "$VALID"\n')
            validator.chmod(0o700)
            for summary, status, expected in [
                (valid, 0, 0), ('\033[30;42m' + valid + ' \033[39;49m', 0, 0),
                (valid, 2, 1), ('', 0, 1), ('NOT ' + valid, 0, 1), (valid + ' Errors: 3', 0, 1),
                (valid + '\nValidation: FAILED', 0, 1), (valid + '\nWarning: 1', 0, 1),
            ]:
                with self.subTest(summary=summary, status=status):
                    run = subprocess.run(['bash', script], cwd=work, capture_output=True, text=True,
                                         env=dict(os.environ, RUNNER_TEMP=work, VALID=valid,
                                                  SUMMARY=summary, RC=str(status)))
                    self.assertEqual(run.returncode, expected, run.stderr)
                    self.assertEqual(run.stdout.count('::error::EPV failed for exif'), expected)

    def test_no_caller_parameters(self):
        with patch.object(server, 'execute') as execute, self.assertRaises(ValueError):
            server.handle({'method': 'tools/call', 'params': {'name': 'run_tests', 'arguments': {'x': 'y'}}})
        execute.assert_not_called()


if __name__ == '__main__':
    unittest.main()
