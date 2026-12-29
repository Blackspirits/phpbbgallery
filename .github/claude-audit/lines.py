"""Fixed, read-only review of the before/after lines in Blackspirits/phpbbgallery#3."""
import collections
import json
import os
from pathlib import Path
import re
import subprocess
import sys

BASE = 'd123ada0d5895763506c8fd102e8d5d9d192234c'
HEAD = 'c24587e5bc05aa6eb039b2ee2fe26b257f92fdf0'
REPO = 'Blackspirits/phpbbgallery'
GROUPS = {'funcionais': [121, 122, 123],
 'importacao': [40, 41, 42, 43, 46],
 'testes-importacao': [3, 6, 18, 19],
 'limpeza': [29, 30, 31, 32, 33, 36],
 'testes-limpeza': [4, 5, 9, 15],
 'albuns': [12, 13, 50, 52, 54, 55, 56, 62],
 'concursos': [14, 51, 59, 60],
 'envio': [64, 97, 101],
 'rotacao': [8, 61, 65],
 'imagens-gestao': [57, 58, 63, 66, 91, 92, 93, 94, 102],
 'exif': [16, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114],
 'ci': [1, 2, 10, 21, 25, 26, 27, 28],
 'phpunit': [115, 116, 117, 118, 119, 120],
 'publicacao': [7, 22, 23, 53, 95],
 'galeria-testes': [11, 17],
 'galeria-envios': [24],
 'subscricoes': [96, 98, 99],
 'painel': [100],
 'idiomas-limpeza': [34, 35, 37, 38, 39],
 'idiomas-importacao': [44, 45, 47, 48, 49],
 'idiomas-core': [20, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78],
 'idiomas-galeria': [79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90]}
FIXES = {'funcionais': {'P10': ('P3, b2164e1',
                        'Execução dos testes PHPUnit e funcionais',
                        'P3 COBERTURA B101 test_phpunit.py:126-136: o teste PHPUnit unit+functional com '
                        '--fail-on-risky/--fail-on-skipped não está entre os 5 casos de run_tests; não foi '
                        'executado. Lacuna de prova, não falha.')},
 'importacao': {},
 'testes-importacao': {},
 'limpeza': {},
 'testes-limpeza': {'P02': ('P3, b2164e1',
                            'Remoção da pasta temporária do ensaio NTFS',
                            'P3 COBERTURA B005 .github/claude-audit/cleanup_permissions.ps1:4-5 — cenário: o job '
                            'Windows cria $root em RUNNER_TEMP e nunca o apaga; impacto: só lixo temporário num '
                            'runner descartável. Hipótese de higiene, não demonstrada.')},
 'albuns': {},
 'concursos': {'P03': ('P3, b2164e1',
                       'Envios antes, durante e depois do concurso',
                       'P3 COBERTURA/hipótese · B291 · core/controller/upload.php:167 (+core/contest.php:110): '
                       "is_step('upload') exige contest_start < agora < start+rating; antes só bloqueava após o "
                       'fim. Uploads antes do início passam a ser recusados e não há teste da janela. Não '
                       'demonstrado.')},
 'envio': {'P04': ('P3, b2164e1',
                   'Quota com uma foto pendente de aprovação',
                   'P3 ANTERIOR · B307 · core/controller/upload.php:514-518: a quota do álbum passa a usar '
                   'album_images_real (aprovadas e pendentes), não album_images como na base. Mais estrito e '
                   'provavelmente correto, mas sem teste que o fixe para fotos por aprovar. Não demonstrado.'),
           'P05': ('P3, b2164e1',
                   'Desaparecimento da pasta ou de uma entrada do ZIP',
                   'P3 ANTERIOR · B426 · core/upload.php:394: se o diretório temporário faltar, scandir() '
                   'devolve false e o foreach emite aviso (opendir também falhava). Caminho raro, sem teste. '
                   'Hipótese.')},
 'rotacao': {'P07': ('P3, b2164e1',
                     'Proteção de fotos só de leitura em NTFS',
                     'P3 COBERTURA B326 core/file/file.php:883-884: ramos Windows de can_delete (is_writable do '
                     'ficheiro NTFS só-leitura) não correm em Linux; sem prova local, falha não demonstrada, '
                     'hipótese. Cobertura só externa.'),
             'P08': ('P3, b2164e1',
                     'Parâmetros anuláveis em PHP 8.4',
                     "P3 BASE B316 core/file/file.php:~397: 'callable $publish = null' é nulo implícito, "
                     'depreciado no PHP 8.4. O PR suporta 7.2–8.3, logo sem impacto atual; hipótese futura, não '
                     'demonstrada.')},
 'imagens-gestao': {'P09': ('P3, b2164e1',
                            'Modo de erro SQL ao mover e eliminar fotos',
                            'P3 ANTERIOR (hipótese, não demonstrada) B342 core/image/image.php:940,957: '
                            'move_image liga return_on_error e repõe false sempre, mesmo com modo ou transação '
                            'do chamador; remove_images (256,367) repõe false se delete_related. User.php já '
                            'preserva; estes não.')},
 'exif': {},
 'ci': {'P11': ('P3, b2164e1',
                'Extensões de cópias de segurança em maiúsculas e minúsculas',
                'P3 ANTERIOR B001 .gitattributes:37: *.bkp export-ignore é sensível a maiúsculas, mas o teste do '
                'ZIP (tests.yml:~79) usa lower(); um ficheiro .BKP entraria no ZIP. Hipótese, não demonstrada.')},
 'phpunit': {},
 'publicacao': {'P12': ('P3, b2164e1',
                        'Concorrência na última vaga em MySQL e PostgreSQL',
                        'P3 | COBERTURA | B109 | test_publication.py:425-468 (race) e album.php:376-379 | As '
                        'corridas correm só em SQLite, que serializa as escritas; o UPDATE no-op não é provado '
                        'em MySQL/PG por esta execução. Hipótese de lacuna, não falha provada.'),
                'P13': ('P3, b2164e1',
                        'Falha de recontagem das galerias pessoais',
                        'P3 | ANTERIOR | B238 | core/album/album.php:595-607 (resync_personals) | As consultas '
                        'não são verificadas. Dentro da transação partilhada de ucp/main_module.php:759, uma '
                        'falha gravaria num_pegas=0 sem erro. Hipótese, não demonstrada.'),
                'P14': ('P3, b2164e1',
                        'Envio rápido em Chromium',
                        'P3 | COBERTURA | B010 | .github/claude-audit/quick_upload_client.cjs e '
                        'overall_footer_after.html:7-114 | O run_tests só lista testes Python; o cliente '
                        'Chromium (B391-B394) não foi executado por esta ferramenta. Lacuna de prova, não '
                        'erro.')},
 'galeria-testes': {'P06': ('P3, b2164e1',
                            'Quota reduzida entre os dois passos do envio',
                            'P3 COBERTURA · B430 · core/upload.php:460: no 2.º passo, loaded_files > limite '
                            'recusa todas as pendentes com QUOTA_REACHED, não só as que excedem. Os testes '
                            'cobrem o caso e a conduta é aceitável; o comportamento não está documentado. Não '
                            'demonstrado.'),
                    'P16': ('P3, b2164e1',
                            'Mudança de autor pelo formulário de edição',
                            'P3 COBERTURA B078-B080 test_gallery.py (~711-745): '
                            'test_change_author_preserves_dbal_error_mode não consta dos 6 casos de run_tests; '
                            'só li o código, não ficou provado nesta execução. Lacuna de verificação, não falha '
                            'do código.')},
 'galeria-envios': {'P15': ('P3, b2164e1',
                            'Importações Python e ordem dos ficheiros do ZIP',
                            'P3 COBERTURA · B068 · .github/claude-audit/suite/test_gallery.py:3-9,16 · `io`, '
                            '`zipfile` e `confirm` importados e não usados nas linhas deste segmento. Nenhum '
                            'teste aqui prova seleção/ordem dentro de ZIP. Impacto: ruído e cobertura ZIP '
                            'ausente. Demonstrado por leitura.')},
 'subscricoes': {'P17': ('P3, b2164e1',
                         'Data acessível no álbum e nos resultados de pesquisa',
                         'P3 COBERTURA B395/B399 imageblock_polaroid.html:43, search_results.html:99: o teste '
                         'prova só o HTML (span.sr-only, aria-hidden). Não encontrei .sr-only no CSS do '
                         'repositório nem no tema instalado. Hipótese, não demonstrado.')},
 'painel': {'P01': ('P3, b2164e1',
                    'Desativação e reativação dos quatro módulos no ACP',
                    'P3 COBERTURA B483 tests/functional/phpbbgallery_alpha_test.php:~91-132: removido '
                    'toggle_core (sem prefixo test_, nunca corria) sem substituto; ciclo desativar/ativar de '
                    'core, exif, acpcleanup e acpimport sem teste. Lacuna, não falha de produção.')},
 'idiomas-limpeza': {'P18': ('P3, b2164e1',
                             'Chaves e nome do autor nas traduções da limpeza',
                             'P3 COBERTURA: acpcleanup/language/{bg,de,fr,it,ru}/info_acp_gallery_cleanup.php '
                             '(B178–B189) — nenhum teste valida paridade de chaves nem o %s de CLEAN_CHANGED '
                             'fora do inglês; lacuna, não falha. Verificado só por leitura: 53 chaves em cada '
                             'ficheiro.')},
 'idiomas-importacao': {'P19': ('P3, b2164e1',
                                'Mensagem russa de falha ao guardar a importação',
                                'P3 NOVO B218 acpimport/language/ru/info_acp_gallery_import.php:~43 '
                                "(IMPORT_SCHEMA_FAILED): diz 'сохранить результаты импорта' (guardar "
                                "resultados), enquanto en diz 'guardar a importação'. Desvio de sentido menor, "
                                'sem impacto funcional. Demonstrado por leitura.')},
 'idiomas-core': {'P20': ('P3, b2164e1',
                          'Parâmetros nas mensagens e nos registos de moderação',
                          'P3 COBERTURA B364/B353/B360/B365: test_translated_album_removal_log só verifica '
                          'LOG_ALBUM_DEL_MOVE_IMAGES_MOVE_ALBUMS (test_album_operations.py:49); '
                          'PLUGIN_CLASS_MISSING, LOG_GALLERY_MOVED e as chaves novas não têm teste de '
                          'placeholders. Lacuna, não falha provada.')},
 'idiomas-galeria': {}}
STATES = ['Resolvida', 'Parcial', 'Persiste', 'Intencional', 'Refutada', 'Inconclusiva']
EXPECTED = {'funcionais': 162,
 'importacao': 32,
 'testes-importacao': 33,
 'limpeza': 25,
 'testes-limpeza': 27,
 'albuns': 50,
 'concursos': 46,
 'envio': 42,
 'rotacao': 53,
 'imagens-gestao': 50,
 'exif': 9,
 'ci': 5,
 'phpunit': 257,
 'publicacao': 29,
 'galeria-testes': 11,
 'galeria-envios': 28,
 'subscricoes': 7,
 'painel': 46,
 'idiomas-limpeza': 28,
 'idiomas-importacao': 17,
 'idiomas-core': 13,
 'idiomas-galeria': 13}

def check(ok, error):
    if not ok:
        raise ValueError(error)


def guard():
    data = json.loads(subprocess.check_output(['gh','api',f'repos/{REPO}/pulls/3']))
    check(data['head']['repo']['full_name']==REPO and data['user']['login']=='Blackspirits' and
          data['state']=='open' and not data['merged'] and not data.get('auto_merge') and data['base']['sha']==BASE and
          data['head']['sha']==HEAD and (data['changed_files'],data['additions'],data['deletions'])==(123, 10834, 2402),
          'The review target changed')

def git(*args):
    return subprocess.check_output(['git', *args]).decode('utf-8')

def manifest():
    check(sorted(i for group in GROUPS.values() for i in group)==list(range(1,124)), 'Group partition')
    ns=git('diff','--no-renames','--numstat',BASE,HEAD)
    expected={f:[int(a),int(d)] for a,d,f in (s.split('\t',2) for s in ns.splitlines())}
    diff=git('diff','--no-ext-diff','--no-renames','--no-color','--diff-algorithm=myers','--unified=3',BASE,HEAD)
    changes={}
    counts={}
    blocks=[]
    hunks=0
    for i, patch in enumerate(re.split(r'(?m)^diff --git a/', diff)[1:],1):
        path=patch.split(' b/',1)[0]
        group=next(k for k,v in GROUPS.items() if i in v)
        counts[path]=[0,0]
        # Verify the exact text at every line number against its respective tree.
        blobs=[]
        for sha,side in [(BASE,'---'),(HEAD,'+++')]:
            absent=('\n'+side+' /dev/null\n') in patch
            blobs.append([] if absent else git('show',sha+':'+path).split('\n'))
        for hunk in re.split(r'(?m)^@@ ',patch)[1:]:
            hunks+=1
            header,body=hunk.split('\n',1)
            match=re.match(r'-(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@',header)
            old,new=map(int,match.groups())
            lines=[]
            ranges=[[],[]]
            for line in body.split('\n'):
                if not line or line.startswith('\\'):continue
                kind=line[0]
                check(kind in ('+','-',' '),'Unexpected diff marker')
                if kind in ('-','+'):
                    side=0 if kind=='-' else 1
                    num=old if side==0 else new
                    key=(path,kind,num)
                    check(key not in changes and blobs[side][num-1]==line[1:], 'Omission, duplicate or wrong line')
                    changes[key]=True
                    counts[path][1-side]+=1
                    ranges[side].append(num)
                lines.append(line)
                old+=kind!='+'
                new+=kind!='-'
                if sum(map(len,ranges))==60:
                    blocks.append((group,path,ranges,lines))
                    lines=[]
                    ranges=[[],[]]
            if any(ranges):
                blocks.append((group,path,ranges,lines))
            elif lines:
                blocks[-1][3].extend(lines)
    check(counts==expected and len(counts)==123 and len(changes)==13236 and hunks==427,'Incomplete diff')
    result=[]
    for j,(group,path,(minus,plus),lines) in enumerate(blocks,1):
        if path.endswith('/test_albums.py') and plus and plus[0]>420:
            group='imagens-gestao' if plus[0]<=660 or plus[0]>=1119 else 'painel'
        if path.endswith('/test_gallery.py') and plus:
            group = 'galeria-testes' if plus[0] <= 420 or 708<=plus[0]<742 else 'galeria-envios' if plus[0] <= 600 or plus[0]>=742 else 'subscricoes'
        if path=='core/ucp/main_module.php' and plus and plus[0] >= 880:
            group='subscricoes'
        span=lambda nums: '-' if not nums else str(nums[0]) if len(nums)==1 else str(nums[0])+'–'+str(nums[-1])
        result.append(dict(id=f'B{j:03}',group=group,path=path,removed=len(minus),added=len(plus),
                           old=span(minus),new=span(plus),diff='\n'.join(lines)))
    check(sum(b['removed'] for b in result)==2402 and sum(b['added'] for b in result)==10834,'Invalid totals')
    return result

def clean(t):
    check(isinstance(t,str) and t.strip() and len(t)<2500, 'Invalid text field')
    check('sk-ant-' not in t and 'github_pat_' not in t and 'ghs_' not in t, 'Non-report material')
    return ' '.join(t.split()).replace('@','＠').replace('<','&lt;').replace('>','&gt;')

def prepare(blocks):
    fields={b['id']:{'type':'string'} for b in blocks}
    fields.update(leitura_das_linhas={'type':'string','enum':['li_e_avaliei_todas_as_linhas_do_segmento','faltam_linhas_por_avaliar']},problemas={'type':'array','items':{'type':'string'}},limites={'type':'string'})
    wanted=FIXES[blocks[0]['group']]
    verdict={'type':'object','properties':{'estado':{'type':'string','enum':STATES},'prova':{'type':'string'}},
             'required':['estado','prova'],'additionalProperties':False}
    fields.update({key:verdict for key in wanted})
    observations='\n'.join(f'{key} · referência anterior {old} · {title} · {question}' for key,(old,title,question) in wanted.items())
    if not observations: observations='Sem veredictos atribuídos. Executa os testes e revê todas as linhas do segmento.'
    spec={'type':'object','required':list(fields),'properties':fields,'additionalProperties':False}
    chunks=[]
    for b in blocks:
        chunks.append('{id} | {path} | antes {old}, depois {new} | -{removed} +{added}\n{diff}'.format(**b))
    lines='\n\n'.join(chunks)
    check(len(lines.encode()) < 80000, 'Partition too large')
    Path('segmento.diff').write_text(lines)
    with open(os.environ['GITHUB_OUTPUT'],'a') as f:
        print('schema='+json.dumps(spec,separators=(',',':')),file=f)
        print('patch='+json.dumps(lines,ensure_ascii=False),file=f)
        print('count='+str(len(blocks)),file=f)
        print('length='+str(len(lines.splitlines())),file=f)
        print('last='+blocks[-1]['id'],file=f)
        print('questions='+json.dumps(observations,ensure_ascii=False),file=f)

def validate(blocks,response):
    ids=set(b['id'] for b in blocks)
    fixes=FIXES.get(blocks[0]['group'],{})
    check(set(response)==ids|set(fixes)|{'leitura_das_linhas','limites','problemas'},'Missing or extra blocks')
    if response['leitura_das_linhas']!='li_e_avaliei_todas_as_linhas_do_segmento':
        raise ValueError('Missing line assessment. ' + clean(response['limites'])[:420].replace('%',' '))
    check(isinstance(response['problemas'],list), 'Expected a problem list')
    for b in blocks:
        note=clean(response[b['id']])
        check(len(note)>=8,'Missing technical detail: '+b['id'])
        b['note']=note
        b.pop('diff',None)
    results={}
    for key in fixes:
        v=response[key]
        check(set(v)=={'estado','prova'} and v['estado'] in STATES and len(clean(v['prova']))>=20, 'Missing verdict '+key)
        results[key]={'estado':v['estado'],'prova':clean(v['prova'])}
    return dict(blocks=blocks,fixes=results,issues=[clean(v) for v in response['problemas']],limits=clean(response['limites']),sha=HEAD)


def tests(part,measured):
    check(measured['head']==HEAD and measured['part']==part and measured['platform']=='Linux' and measured['db']=='SQLite','Wrong test environment or target')
    items=measured['tests']
    check(type(items)==dict and items and all(r in ('pass','fail','error','skip') for r in items.values()),'Missing test results')
    expected=EXPECTED
    check(measured['executed']==len(items)==expected[part], 'Incomplete test run for '+part)
    check(measured['phpbb']=='3.3.19' and re.fullmatch(r'8\.3\.[0-9]+',measured['php']),'Unexpected versions')
    for key in items:clean(key)
    return collections.Counter(items.values())

def finish(response):
    part=os.environ['PART']
    blocks=[b for b in manifest() if b['group']==part]
    data=validate(blocks,response)
    measurement=Path(os.environ['RUNNER_TEMP'])/'gallery-audit'/'measured.json'
    check(measurement.is_file(),'Claude did not run the real test tool')
    data['measurement']=json.loads(measurement.read_text())
    tests(part,data['measurement'])
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
        print('## Claude Code · '+part+' · '+HEAD[:7]+'\n',file=f)
        print('### Ensaios iniciados por Claude Code · PHP '+clean(data['measurement']['php']),file=f)
        for key,value in data['measurement']['tests'].items():
            print('- '+clean(key)+' · '+value,file=f)
        for key,v in data['fixes'].items():
            print('\n**'+key+' · '+v['estado']+'** · '+v['prova'],file=f)
        print('\n### Linhas revistas\n',file=f)
        for b in data['blocks']:
            print('- **{id}** · \x60{path}\x60 · −{old} / +{new} · {note}'.format(**b),file=f)
        print('\n'+data['limits'],file=f)
        for issue in data['issues']:
            print('\n- '+issue,file=f)
    out=Path(os.environ['RUNNER_TEMP']) / ('report-'+part+'.json')
    out.write_text(json.dumps(data,ensure_ascii=False))

def publish(folder,blocks):
    notes={}
    issues=[]
    limits=[]
    fixes={}
    proof=[]
    for part in GROUPS:
        data=json.loads((folder/('report-'+part+'.json')).read_text())
        check(data['sha']==HEAD,'Wrong target')
        expected=[b for b in blocks if b['group']==part]
        check(len(data['blocks'])==len(expected),'Missing report entries')
        for b,entry in zip(expected,data['blocks']):
            check(all(b[k]==entry[k] for k in b if k!='diff') and b['id'] not in notes, 'Unexpected coverage')
            notes[b['id']]=clean(entry['note'])
        wanted=FIXES.get(part,{})
        check(set(data['fixes'])==set(wanted),'Missing or unexpected fix')
        for k,(old,title,question) in wanted.items():
            val=data['fixes'][k]
            check(k not in fixes and val['estado'] in STATES,'Repeated or invalid verdict')
            fixes[k]='- **'+k+' · '+title+' · '+val['estado']+'** ('+old+') — '+clean(val['prova'])
        counts=tests(part,data['measurement'])
        proof.append('| '+part+' | '+str(counts['pass'])+' | '+str(counts['fail']+counts['error'])+' | '+str(counts['skip'])+' |')
        issues.extend(clean(t) for t in data['issues'])
        limits.append('- **'+part+'** · '+clean(data['limits']))
    check(len(notes)==len(blocks),'Missing review notes')
    run=f"https://github.com/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    pr=f'https://github.com/{REPO}/pull/'
    check(len(fixes)==20 and set(fixes)=={k for v in FIXES.values() for k in v},'Incomplete set of verdicts')
    lines=[f'### [Claude Code · revisão e testes]({run}) · PR #3 · \x60{HEAD[:7]}\x60',
           f'**123 ficheiros, 10 834 linhas adicionadas e 2 402 removidas**. Os 427 trechos entre \x60{BASE[:7]}\x60 e \x60{HEAD[:7]}\x60 foram divididos em {len(blocks)} blocos. Cada grupo declarou ter avaliado todas as linhas e deu uma conclusão por bloco. Esta verificação de cobertura não garante ausência de falhas.',
           '### Possíveis regressões e outros pontos a confirmar']
    lines.extend(['- '+s for s in issues] or ['Sem problema adicional assinalado pelos revisores.'])
    for keys,title in [
        ([f'P{i:02}' for i in range(1,21)], '20 observações P3')]:
        lines.extend(['### ['+title+']('+pr+'3#issuecomment-8169369607)', '\n'.join(fixes[k] for k in keys)])
    lines.extend(['### Ensaios iniciados por Claude Code',
           'Os conjuntos de testes em Linux podem sobrepor-se. Os 22 grupos executaram os ensaios deste commit. Ver [resumos da revisão]('+run+'). A referência a Windows e a outras bases de dados vem do [CI separado](https://github.com/Blackspirits/phpbbgallery/actions/runs/52470345486).',
           '| Grupo | Passaram | Falharam ou deram erro | Ignorados |\n|---|---:|---:|---:|\n'+'\n'.join(proof),
           '### Âmbito e limites','\n'.join(limits)])
    intro='\n\n'.join(lines)
    details=[]
    for path in dict.fromkeys(b['path'] for b in blocks):
        subset=[b for b in blocks if b['path']==path]
        details.append('\n**\x60'+path+'\x60**')
        for b in subset:
            details.append('- {id} −{old} / +{new} · '.format(**b)+notes[b['id']])
    appendix='\n\n<details><summary>Conclusões por bloco · linhas na base (−) e no PR (+)</summary>\n'+'\n'.join(details)+'\n\n</details>'
    if len(intro)+len(appendix)>64000:
        appendix='\n\nAs conclusões individuais estão nos [resumos dos grupos]('+run+').\n\n'+'\n'.join(
            '- \x60'+path+'\x60 · '+', '.join(b['id'] for b in blocks if b['path']==path) for path in dict.fromkeys(b['path'] for b in blocks))
    if len(intro)+len(appendix)>65000:
        appendix='\n\nNotas individuais nos [resumos dos grupos]('+run+').'
    check(len(intro+appendix)<=65000,'Comment too large')
    return intro+appendix

if __name__=='__main__':
    mode=sys.argv[1]
    guard()
    blocks=manifest()
    if mode=='prepare':
        prepare([b for b in blocks if b['group']==os.environ['PART']])
    if mode=='publish':
        root=Path(os.environ['RUNNER_TEMP'])/'responses'
        body=publish(Path(os.environ['RUNNER_TEMP'])/'responses',blocks)
        guard()
        subprocess.run(['gh','api',f'repos/{REPO}/issues/3/comments','--method','POST','--input','-','--jq','.html_url'],
                       input=json.dumps({'body':body}),text=True,check=True)
