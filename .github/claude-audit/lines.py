"""Fixed, read-only review of the before/after lines in Blackspirits/phpbbgallery#3."""
import collections
import json
import os
from pathlib import Path
import re
import subprocess
import sys

BASE = 'd123ada0d5895763506c8fd102e8d5d9d192234c'
HEAD = '92d00394fc06f9f35368cc49c9bd2e0940dd0fb4'
REPO = 'Blackspirits/phpbbgallery'
GROUPS = {
    'integracao': range(5, 10), 'limpeza': range(13, 24),
    'importacao': range(24, 33), 'albuns': range(33, 40),
    'imagens': range(40, 50), 'exif-ci': [1,2,3,4,10,11,12,*range(50,62)],
    'phpunit': range(62, 69), 'funcionais': [69],
}

def check(ok, error):
    if not ok:
        raise ValueError(error)

def guard():
    data = json.loads(subprocess.check_output(['gh','api',f'repos/{REPO}/pulls/3']))
    check(data['head']['repo']['full_name']==REPO and data['user']['login']=='Blackspirits' and
          data['state']=='open' and not data['merged'] and data['base']['sha']==BASE and
          data['head']['sha']==HEAD and (data['changed_files'],data['additions'],data['deletions'])==(69,2670,1556),
          'The review target changed')

def git(*args):
    return subprocess.check_output(['git', *args]).decode('utf-8')

def manifest():
    check(sorted(i for group in GROUPS.values() for i in group)==list(range(1,70)), 'Group partition')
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
    check(counts==expected and len(counts)==69 and len(changes)==4226 and hunks==278,'Incomplete diff')
    result=[]
    for j,(group,path,(minus,plus),lines) in enumerate(blocks,1):
        span=lambda nums: '-' if not nums else str(nums[0]) if len(nums)==1 else str(nums[0])+'–'+str(nums[-1])
        result.append(dict(id=f'B{j:03}',group=group,path=path,removed=len(minus),added=len(plus),
                           old=span(minus),new=span(plus),diff='\n'.join(lines)))
    check(sum(b['removed'] for b in result)==1556 and sum(b['added'] for b in result)==2670,'Invalid totals')
    return result

def clean(t):
    check(isinstance(t,str) and t.strip() and len(t)<2500, 'Invalid text field')
    check('sk-ant-' not in t and 'github_pat_' not in t and 'ghs_' not in t, 'Non-report material')
    return ' '.join(t.split()).replace('@','＠').replace('<','&lt;').replace('>','&gt;')

def prepare(blocks):
    fields={b['id']:{'type':'string'} for b in blocks}
    fields.update(cobertura={'type':'string','enum':['integral','incompleta']},problemas={'type':'array','items':{'type':'string'}},limites={'type':'string'})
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

def validate(blocks,response):
    ids=set(b['id'] for b in blocks)
    check(set(response)==ids|{'cobertura','limites','problemas'},'Missing or extra blocks')
    check(response['cobertura']=='integral', 'Claude explicitly marked partial coverage')
    check(isinstance(response['problemas'],list), 'Expected a problem list')
    for b in blocks:
        note=clean(response[b['id']])
        check(len(note)>=8,'Missing technical detail: '+b['id'])
        b['note']=note
        b.pop('diff',None)
    return dict(blocks=blocks,issues=[clean(v) for v in response['problemas']],limits=clean(response['limites']),sha=HEAD)

def finish(response):
    part=os.environ['PART']
    blocks=[b for b in manifest() if b['group']==part]
    data=validate(blocks,response)
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
        print('## Claude Code · '+part+' · '+HEAD[:7]+'\n',file=f)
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
    for part in GROUPS:
        data=json.loads((folder/('report-'+part+'.json')).read_text())
        check(data['sha']==HEAD,'Wrong target')
        expected=[b for b in blocks if b['group']==part]
        check(len(data['blocks'])==len(expected),'Missing report entries')
        for b,entry in zip(expected,data['blocks']):
            check(all(b[k]==entry[k] for k in b if k!='diff') and b['id'] not in notes, 'Unexpected coverage')
            notes[b['id']]=clean(entry['note'])
        issues.extend(clean(t) for t in data['issues'])
        limits.append('- **'+part+'** · '+clean(data['limits']))
    check(len(notes)==len(blocks),'Missing review notes')
    run=f"https://github.com/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    lines=[f'### [Claude Code · revisão linha a linha]({run}) · PR #3 · \x60{HEAD[:7]}\x60',
           f'Foram entregues a Claude Code **69 ficheiros, 2 670 linhas adicionadas e 1 556 removidas**. Os 278 trechos do diff entre \x60{BASE[:7]}\x60 e \x60{HEAD[:7]}\x60 foram divididos em {len(blocks)} blocos. Todos têm uma conclusão e os oito grupos declararam cobertura integral. A validação verifica a correspondência das linhas e das respostas. Não garante a ausência de erros.',
           'Esta revisão é por inspeção. [Testes reais anteriores sobre o mesmo código](https://github.com/Blackspirits/phpbbgallery/pull/3#issuecomment-8143663274).',
           '### Observações a confirmar']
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
        appendix='\n\nAs conclusões individuais estão nos resumos de cada grupo na [execução]('+run+').\n\n'+'\n'.join(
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
        body=publish(Path(os.environ['RUNNER_TEMP'])/'responses',blocks)
        guard()
        subprocess.run(['gh','api',f'repos/{REPO}/issues/3/comments','--method','POST','--input','-','--jq','.html_url'],
                       input=json.dumps({'body':body}),text=True,check=True)
