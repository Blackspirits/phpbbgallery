"""Generate the schema and join Claude's reasoning to independent measurements."""
import json
import os
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
VERDICTS = ['resolvido', 'parcial', 'pendente', 'decisão ou teste', 'inconclusivo']
EXTRAS = ('regressoes', 'limites', 'recomendacao')



def profile(blob):
    for path in HERE.glob('gallery-*.json'):
        data = json.loads(path.read_text())
        if data['checklist_blob'] == blob:
            return data['tests']
    return None


def output(key, value):
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        print(key + '=' + value, file=out)


def schema(text, mapping):
    ids = re.findall(r'^- \*\*(F-[0-9]{3})\*\*', text, re.M)
    if not ids or len(ids) != len(set(ids)) or (mapping is not None and set(mapping) != set(ids)):
        raise ValueError('Missing, duplicate or mismatched checklist IDs')
    fields = {'veredicto': {'type': 'string', 'enum': VERDICTS}, 'motivo': {'type': 'string'}}
    if mapping is None:
        fields['prova'] = {'type': 'string'}
    case = {'type': 'object', 'additionalProperties': False, 'required': list(fields), 'properties': fields}
    spec = {'type': 'object', 'additionalProperties': False, 'required': ids, 'properties': dict.fromkeys(ids, case)}
    spec['required'] = ids + list(EXTRAS)
    spec['properties'].update({'regressoes': {'type': 'array', 'items': {'type': 'string'}},
                               'limites': {'type': 'string'}, 'recomendacao': {'type': 'string'}})
    output('ids', ' '.join(ids))
    output('count', str(len(ids)))
    output('schema', json.dumps(spec, separators=(',', ':')))
    output('checklist', json.dumps(text))


def validate(payload, ids, data, base, blob):
    mapping = profile(blob)
    if data['base'] != base or data['blob'] != blob or data.get('mapping') != mapping:
        raise ValueError('The measurements do not belong to this release and checklist')
    obs = data['observations']
    if not obs or not re.fullmatch(r'8\.3\.\d+', data['php']):
        raise ValueError('Missing PHP 8.3 measurements')
    if not isinstance(payload, dict) or not ids or sorted(payload) != sorted(ids):
        raise ValueError('Claude did not return one verdict per requested ID')
    if mapping is not None:
        if set(ids) != set(mapping) or data['errors']:
            raise ValueError('Incomplete test profile. Check the test summary')
        if not set(filter(None, mapping.values())) <= obs.keys():
            raise ValueError('Missing mandatory test observations')
    rows = []
    for key in ids:
        case = payload[key]
        reason, verdict = case['motivo'], case['veredicto']
        if verdict not in VERDICTS or not isinstance(reason, str) or not reason.strip() or len(reason) > 1200:
            raise ValueError('Invalid verdict or explanation')
        # Future checklists must cite an observation from this run or explicitly
        # mark inspection. Never assume that old F numbers retain their meaning.
        slug = mapping[key] if mapping is not None else case['prova']
        if (slug is None and mapping is not None) or slug == 'codigo':
            proof = None
        elif slug in obs and isinstance(obs[slug], str) and 0 < len(obs[slug].strip()) <= 800:
            proof = obs[slug]
        else:
            raise ValueError('Unknown or empty measurement for ' + key)
        rows.append({'id': key, 'veredicto': verdict, 'motivo': reason, 'teste': proof})
    return {'casos': rows, 'php': data['php']}


def finish(payload):
    path = HERE / 'measured.json'
    if not path.is_file():
        cause = 'the isolated test tool failed' if (HERE / 'failed').exists() else 'Claude did not run the test tool'
        raise SystemExit('::error::No measured evidence. ' + cause)
    data = json.loads(path.read_text())
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
        print('### phpBB 3.3.19 · SQLite · PHP ' + data['php'], file=out)
        print('\n'.join('* **' + k + '** — ' + v for k, v in sorted(data['observations'].items())), file=out)
        for err in data['errors']:
            print('* Incompleto — ' + err, file=out)
    try:
        if not isinstance(payload, dict) or not all(k in payload for k in EXTRAS):
            raise ValueError('Missing review conclusions')
        extra = {key: payload.pop(key) for key in EXTRAS}
        if not isinstance(extra['regressoes'], list) or not all(
                isinstance(t, str) and t.strip() for t in [extra['limites'], extra['recomendacao'], *extra['regressoes']]):
            raise ValueError('Invalid review conclusions')
        result = validate(payload, os.environ['IDS'].split(), data, os.environ['BASE'], os.environ['BLOB'])
        if set(data['before']) != set(data['observations']) or data['tested_sha'] != os.environ['BASE']:
            raise ValueError('Missing baseline')
        result.update(extra, phpunit=data['phpunit'], integration=data['integration'])
        for row in result['casos']:
            row['anterior'] = data['before'].get(data['mapping'][row['id']])
    except (ValueError, KeyError, TypeError) as error:
        message = str(error) if type(error) is ValueError else 'Invalid structured response'
        raise SystemExit('::error::' + message) from None
    output('result', json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    schema(Path('review-list.md').read_text(), profile(os.environ['BLOB']))
