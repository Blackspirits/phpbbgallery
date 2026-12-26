"""Contract checks with synthetic results. No credentials or network needed."""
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

    def test_no_caller_parameters(self):
        with patch.object(server, 'execute') as execute, self.assertRaises(ValueError):
            server.handle({'method': 'tools/call', 'params': {'name': 'run_tests', 'arguments': {'x': 'y'}}})
        execute.assert_not_called()


if __name__ == '__main__':
    unittest.main()
