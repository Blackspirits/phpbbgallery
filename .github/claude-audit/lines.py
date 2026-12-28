"""Fixed, read-only review of the before/after lines in Blackspirits/phpbbgallery#3."""
import collections
import json
import os
from pathlib import Path
import re
import subprocess
import sys

BASE = 'd123ada0d5895763506c8fd102e8d5d9d192234c'
HEAD = 'b38f360ab1812f9073627200f4eb7feab2f74998'
REPO = 'Blackspirits/phpbbgallery'
GROUPS = {
    'importacao': range(28,38), 'testes-importacao': [3,4,11,12],
    'integracao': [5,9,10,14], 'limpeza': range(17,28),
    'albuns': [8,*range(38,43),44,45], 'imagens-entrada': [46,47,48,*range(50,58),63],
    'imagens-gestao': [43,49,58,59,60,61,62,64],
    'exif': range(65,77), 'ci': [1,2,6,7,13,15,16],
    'phpunit': range(77,83), 'funcionais': [83,84],
}
# References are to the previous review's B numbers, not to this diff.
OBS = [
 ('importacao','B112','Fila da versão 3.4.3', 'A retoma reconhece a fila PHP antiga e o registo de erros, sem executar PHP, duplicar fotos ou errar a numeração e os totais? Confere nomes ambíguos.'),
 ('importacao','B112','Resposta do COMMIT perdida', 'Uma gravação concluída com retorno false já não exibe uma falsa mensagem de insucesso? Verifica a mensagem, a retoma e as contagens.'),
 ('importacao','B114/B115','Interrupção e concorrência', 'Morte do processo antes de gravar, timeout, nova interrupção na limpeza e dois escritores sem exclusão efetiva. Restam cópias ou progresso órfão? Os ficheiros e contadores estão corretos?'),
 ('testes-importacao','B005','Falha dupla no Windows', 'O teste força falhas simultâneas de ftruncate e unlink? Guarda o recibo e verifica o replay? Distingue a simulação em Linux da validação anterior no Windows.'),
 ('testes-importacao','B033','Numeração após retoma', 'O caso de resposta perdida combina {NUM} e verificação de todos os títulos, inclusive depois da retoma?'),
 ('testes-importacao','B029','Permissões do importador', 'As pastas de progresso e de destino sem escrita verificam se chmod surtiu efeito, sem falsos negativos com privilégios elevados?'),
 ('albuns','B014','Pai inválido ao converter álbum', 'O teste exige HTTP 200 e a mensagem específica de pai inválido além de manter o ficheiro, o tipo e a foto?'),
 ('integracao','B017/B019/B023','Permissões na limpeza e na edição', 'Os três cenários da origem sem escrita, ficheiro ilegível e edição sem escrita verificam o efeito de chmod? O que fica coberto se o processo tiver privilégios?'),
 ('integracao','B024','POST fora de prazo', 'Há POST direto com formulário válido nos dois modos fora da janela do concurso? A recusa é do servidor e não apenas do formulário?'),
 ('limpeza','B076','Origem alterada durante cópia', 'Quando a origem muda ou desaparece, a cópia única está protegida e o administrador pode repetir? Inclui o caso em que não se conseguem criar ligações físicas.'),
 ('limpeza','B077','Envios incompletos', 'Os registos ORPHAN já não aparecem como removíveis na limpeza de autores e origens? Verifica formulários obsoletos, reatribuição e poda sem eliminar envios ativos.'),
 ('albuns','B133','Ressincronização de tamanhos', 'A atualização de tamanhos não nulos em stats tem limite de trabalho por pedido e retoma correta? Examina confirmação, fim de tempo e galerias grandes.'),
 ('imagens-entrada','B163/B164/B165','Comentários após reativação', 'Desativar e voltar a ativar comentários deixa as novas fotos com a preferência correta? Testa envio rápido, normal e a opção individual.'),
 ('imagens-entrada','B158','Limites ao rodar', 'A recusa de rotação que excede as dimensões atuais é intencional ou regressão? Verifica aviso, ficheiro e metadados.'),
 ('imagens-gestao','B187/B181','Fotos bloqueadas na atualização', 'A contagem antiga já descontava fotos bloqueadas. A migração evita novo desconto indevido ao desaprovar ou apagar? Verifica autor, comentários, config e índice.'),
 ('imagens-entrada','B205','Rotação e gravação parcial', 'A falha de ângulo, função, dimensão ou escrita tem mensagem adequada e impede atualização parcial, contagem e notificações? Verifica upload misto, retoma e edição.'),
 ('phpunit','B230','Reposição dos comentários', 'A foto 1 da fixture anterior tinha mesmo zero comentários? Verifica a premissa e se o teste apanha a perda de comentários ao voltar a contar a foto.'),
 ('funcionais','B237','Permissão de listar galerias', 'A asserção de TOTAL_PEGAS_SPRINTF / TOTAL_PGALLERIES em alpha agora controla a_list explicitamente e testa a ligação correta? Confere também test_albums.py.'),
]
FIXES = {group:{f'O{i:02d}':item[1:] for i,item in enumerate(OBS,1) if item[0]==group} for group in GROUPS}
STATES = ['Resolvida', 'Parcial', 'Persiste', 'Intencional', 'Refutada', 'Inconclusiva']

def check(ok, error):
    if not ok:
        raise ValueError(error)

def guard():
    data = json.loads(subprocess.check_output(['gh','api',f'repos/{REPO}/pulls/3']))
    check(data['head']['repo']['full_name']==REPO and data['user']['login']=='Blackspirits' and
          data['state']=='open' and not data['merged'] and not data.get('auto_merge') and data['base']['sha']==BASE and
          data['head']['sha']==HEAD and (data['changed_files'],data['additions'],data['deletions'])==(84,4463,1663),
          'The review target changed')

def git(*args):
    return subprocess.check_output(['git', *args]).decode('utf-8')

def manifest():
    check(sorted(i for group in GROUPS.values() for i in group)==list(range(1,85)), 'Group partition')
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
    check(counts==expected and len(counts)==84 and len(changes)==6126 and hunks==293,'Incomplete diff')
    result=[]
    for j,(group,path,(minus,plus),lines) in enumerate(blocks,1):
        span=lambda nums: '-' if not nums else str(nums[0]) if len(nums)==1 else str(nums[0])+'–'+str(nums[-1])
        result.append(dict(id=f'B{j:03}',group=group,path=path,removed=len(minus),added=len(plus),
                           old=span(minus),new=span(plus),diff='\n'.join(lines)))
    check(sum(b['removed'] for b in result)==1663 and sum(b['added'] for b in result)==4463,'Invalid totals')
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
    if not observations: observations='Sem veredictos O atribuídos. Executa os testes e revê todas as linhas do segmento.'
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
    expected=dict(zip(GROUPS,[8,13,14,17,15,12,3,2,1,251,3]))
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
    first=f'https://github.com/{REPO}/actions/runs/52275030390'
    run=f"https://github.com/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    check(sorted(fixes)==[f'O{i:02}' for i in range(1,19)],'Expected 18 separate verdicts')
    lines=[f'### [Claude Code · revisão e testes]({run}) · PR #3 · `{HEAD[:7]}`',
           f'**84 ficheiros, 4 463 linhas adicionadas e 1 663 removidas**. Os 293 trechos entre `{BASE[:7]}` e `{HEAD[:7]}` foram divididos em {len(blocks)} blocos. Os onze grupos deram uma conclusão por bloco e declararam ter lido todas as linhas. Nove grupos concluíram na [primeira execução]({first}). Os dois restantes, testes-importacao e integracao, completaram a leitura e repetiram os testes na [continuação]({run}). Esta verificação de cobertura não garante ausência de falhas.',
           '### [18 observações anteriores](https://github.com/Blackspirits/phpbbgallery/pull/3#issuecomment-8146133027)',
           '\n'.join(fixes[k] for k in sorted(fixes)),
           '### Ensaios iniciados por Claude Code',
           'Cada grupo executou testes isolados no Linux através da ferramenta da revisão. Os conjuntos podem sobrepor-se. Os nomes e resultados estão nos resumos [dos nove grupos]('+first+') e [dos dois restantes]('+run+'). A referência a Windows e a outras bases de dados vem do [CI separado](https://github.com/Blackspirits/phpbbgallery/actions/runs/52272360423).',
           '| Grupo | Passaram | Falharam ou deram erro | Ignorados |\n|---|---:|---:|---:|\n'+'\n'.join(proof),
           '### Possíveis regressões e outros pontos a confirmar']
    lines.extend(['- '+s for s in issues] or ['Sem problema adicional assinalado pelos revisores.'])
    lines.extend(['### Âmbito e limites','\n'.join(limits)])
    intro='\n\n'.join(lines)
    details=[]
    for path in dict.fromkeys(b['path'] for b in blocks):
        subset=[b for b in blocks if b['path']==path]
        details.append('\n**\x60'+path+'\x60**')
        for b in subset:
            details.append('- {id} −{old} / +{new} · '.format(**b)+notes[b['id']])
    appendix='\n\n<details><summary>Conclusões por bloco · linhas na base (−) e no PR (+)</summary>\n'+'\n'.join(details)+'\n\n</details>'
    if len(intro)+len(appendix)>64000:
        appendix='\n\nAs conclusões individuais estão nos [resumos iniciais]('+first+') e na [continuação]('+run+').\n\n'+'\n'.join(
            '- \x60'+path+'\x60 · '+', '.join(b['id'] for b in blocks if b['path']==path) for path in dict.fromkeys(b['path'] for b in blocks))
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
        prior=Path(os.environ['RUNNER_TEMP'])/'validated'
        resumed={'testes-importacao','integracao'}
        check({f.name for f in prior.glob('*.json')}=={'report-'+p+'.json' for p in set(GROUPS)-resumed}, 'Wrong preceding job set')
        check({f.name for f in root.glob('*.json')}=={'report-'+p+'.json' for p in resumed}, 'Wrong continuation job set')
        for f in prior.glob('report-*.json'):
            f.rename(root/f.name)
        body=publish(Path(os.environ['RUNNER_TEMP'])/'responses',blocks)
        guard()
        subprocess.run(['gh','api',f'repos/{REPO}/issues/3/comments','--method','POST','--input','-','--jq','.html_url'],
                       input=json.dumps({'body':body}),text=True,check=True)
