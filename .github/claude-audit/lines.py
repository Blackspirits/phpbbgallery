"""Fixed, read-only review of the before/after lines in Blackspirits/phpbbgallery#3."""
import collections
import json
import os
from pathlib import Path
import re
import subprocess
import sys

BASE = 'd123ada0d5895763506c8fd102e8d5d9d192234c'
HEAD = '6c2710d838ef32c7b7ba54b2b487cd183d0699b9'
REPO = 'Blackspirits/phpbbgallery'
GROUPS = {'funcionais': [119, 120, 121],
 'importacao': [39, 40, 41, 42, 45],
 'testes-importacao': [3, 6, 18, 19],
 'limpeza': [28, 29, 30, 31, 32, 35],
 'testes-limpeza': [4, 5, 9, 15],
 'albuns': [12, 13, 49, 51, 53, 54, 55, 60],
 'concursos': [14, 50, 57, 58],
 'envio': [62, 95, 99],
 'rotacao': [8, 59, 63],
 'imagens-gestao': [56, 61, 64, 89, 90, 91, 92, 100],
 'exif': [16, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112],
 'ci': [1, 2, 10, 20, 24, 25, 26, 27],
 'phpunit': [113, 114, 115, 116, 117, 118],
 'publicacao': [7, 21, 22, 52, 93],
 'galeria-testes': [11, 17],
 'galeria-envios': [23],
 'subscricoes': [94, 96, 97],
 'painel': [98],
 'idiomas-limpeza': [33, 34, 36, 37, 38],
 'idiomas-importacao': [43, 44, 46, 47, 48],
 'idiomas-core': [65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76],
 'idiomas-galeria': [77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88]}
FIXES = {'funcionais': {'P03': ('P3, 18bee00',
                        'Reposição da opção no teste funcional',
                        'P3 NOVO hipótese B527 phpbbgallery_beta_test.php:2386-2392: o ciclo 0,1 deixa '
                        'rrc_gindex_pegas=1 no fim; poderia afetar testes seguintes. Não demonstrado: delta '
                        'passou 4/4.')},
 'importacao': {'P04': ('P3, 18bee00',
                        'Falhas na abertura e na escrita dos pontos de controlo',
                        'P3 COBERTURA B077 test_import.py ~l.262-276: denied_access só exercita is_writable '
                        "(main_module.php:76,273). Falha de fopen 'xb'/fwrite (202-211) e do checkpoint seguinte "
                        '(439,452) sem teste. Lacuna, não falha demonstrada.'),
                'O03': ('18bee00',
                        'Interrupção e concorrência',
                        'Morte do processo antes de gravar, timeout, nova interrupção na limpeza e dois '
                        'escritores sem exclusão efetiva. Restam cópias ou progresso órfão? Os ficheiros e '
                        'contadores estão corretos? Verifica ainda interrupção entre truncar/apagar progresso e '
                        'remover recibo, totais e erros sem repetições. Limite anterior: Testes de exit na '
                        'transação, após truncar, remover o ponto de controlo e dois escritores passaram. '
                        'Timeout e interrupção dupla na limpeza: não vi teste dedicado, só leitura de '
                        'main_module.php:340-398.')},
 'testes-importacao': {'P05': ('P3, 18bee00',
                               'Falha de truncagem e remoção em Windows',
                               'P3 COBERTURA B006-B009: a dupla falha ftruncate/unlink é simulada em Linux '
                               '(checkpoint_io.php). A validação em Windows é externa e não foi provada aqui. '
                               'Hipótese não demonstrada.'),
                       'P06': ('P3, 18bee00',
                               'Proprietário da galeria pessoal criada',
                               'P3 COBERTURA B073 test_select_independent_files_and_default_author: com autor em '
                               'branco afirma image_user_id=2 e contadores, mas não a criação nem o dono do '
                               'álbum pessoal. Lacuna de F-035.'),
                       'P36': ('P3, 18bee00',
                               'Recusa MIME e resíduos do envio',
                               'P3 COBERTURA B065 test_import.py:117 (R13): o teste só confirma que o nome do '
                               'ficheiro aparece na página após a recusa; não verifica a mensagem de rejeição '
                               'nem diretórios fora de source/inbox (cache, tmp). Hipótese, não demonstrada '
                               'falha.')},
 'limpeza': {'P07': ('P3, 18bee00',
                     'Registo da limpeza parcial de galerias pessoais',
                     'P3 COBERTURA B152/B153 acpcleanup/cleanup.php ~492-551: delete_pegas não regista no log de '
                     'administração; fotos já removidas antes de uma falha ficam sem registo. Hipótese, BASE '
                     '(sem log antes). Nenhum teste verifica o log.'),
             'P10': ('P3, 18bee00',
                     'Registo da eliminação parcial',
                     'P3 COBERTURA B149 cleanup.php ~288-300: o log clean_deletefiles de eliminação parcial de '
                     'ficheiros não é afirmado; os testes de log (test_cleanup.py:469-501) cobrem só prune, '
                     'autor e origem. Lacuna, não falha.'),
             'P11': ('P3, 18bee00',
                     'Verificação de originais sem gravação por GET',
                     'P3 BASE B136 main_module.php:322-330: check_mode=source via GET atualiza image_filemissing '
                     'sem token de formulário. Hipótese de baixo impacto, não demonstrada; já existia na base.')},
 'testes-limpeza': {'P08': ('P3, 18bee00',
                            'Três galerias pessoais vazias',
                            'P3 COBERTURA B130/B153 test_cleanup.py:503-547 (F-006): usa dois álbuns pessoais '
                            'com fotos, não três vazios, e não verifica num_pegas. A lógica de resync_personals '
                            '(album.php:589-611) é correta por leitura; lacuna de teste.'),
                    'P09': ('P3, 18bee00',
                            'Destino ocupado em produção e em depuração',
                            'P3 COBERTURA test_cleanup.py:25 (F-002): setUp usa sempre fresh(debug=True), por '
                            'isso o modo normal não é testado de forma independente nos casos de destino '
                            'ocupado. Não há falha demonstrada.'),
                    'P12': ('P3, 18bee00',
                            'Registo da movimentação parcial',
                            'P3 COBERTURA B051/B053: o log LOG_CLEANUP_DELETE_FILES '
                            '(acpcleanup/cleanup.php:293-296) numa movida parcial (um ficheiro movido, outros a '
                            'falhar) não é afirmado; só prune, autor e origem têm logs verificados em B058. '
                            'Hipótese: regressão não detetada; testes verdes.'),
                    'O08': ('18bee00',
                            'Permissões na limpeza e na edição',
                            'Os três cenários da origem sem escrita, ficheiro ilegível e edição sem escrita '
                            'verificam o efeito de chmod? O que fica coberto se o processo tiver privilégios? '
                            'Compara GALLERY_REQUIRE_PERMISSIONS com o ensaio Windows NTFS no CI. Limite '
                            'anterior: lab.py:35-47 exige chmod efetivo: skip ou falha com '
                            'GALLERY_REQUIRE_PERMISSIONS=1. Testes de origem sem escrita e ilegível passaram '
                            '(não saltados). Edição não lida; ps1 Windows não corrido.')},
 'albuns': {'P13': ('P3, 18bee00',
                    'Segunda tentativa de rollback',
                    'P3 COBERTURA B228 core/album/manage.php ~725: se o 2.º rollback confirma, devolve ainda '
                    "'rollback' (aviso conservador, sem perda de dados). Hipótese; os 4 modos testados não "
                    'distinguem.'),
            'P14': ('P3, 18bee00',
                    'Retoma sem o ID máximo e último lote parcial',
                    'P3 COBERTURA H08: test_albums.py:238 adiciona foto nova mas não apaga o maior ID nem testa '
                    'a última linha parcial na retoma. Lacuna de teste, não falha demonstrada.'),
            'P30': ('P3, 18bee00',
                    'Criação efetiva do índice uid',
                    'P3 COBERTURA B431 tests/core/core_image_test.php (diff linha 149): só se compara o array de '
                    'update_schema(); o índice uid nunca é criado nem consultado. Se add_index falhasse o teste '
                    'passava. Hipótese; só SQLite executado.'),
            'H08': ('18bee00',
                    'Retoma vazia na ressincronização',
                    'Testa a última linha parcial e a eliminação do maior ID. Confere também os limites de '
                    'página. Limite anterior: test_stats_repair_resumes_at_last_id... passou (albums:238-274): '
                    'cursor, high-water mark, 250/499/500. Não apaga maior ID nem testa linha parcial; método '
                    'ACP não lido.'),
            'H22': ('18bee00',
                    'Índice e migração de recontagem',
                    'Confere o índice uid, recontagem repetida, linhas em falta, autoria apagada e '
                    'portabilidade. As instalações MySQL e PostgreSQL foram uma medição externa. Limite '
                    'anterior: core_image_test diff 137-164 cobre repetição, linha em falta e autor apagado '
                    '(verde, SQLite). Falta provar a criação do índice uid (só array, '
                    'recount_visible_images.php:28-34). MySQL/PG externos.')},
 'concursos': {'P15': ('P3, 18bee00',
                       'Fotografias inelegíveis com as notas mais altas',
                       'P3 COBERTURA B036 test_albums.py ~l.165: test_expiry_displays_scores aplica avg=700 a '
                       'todas as fotos sem WHERE; o vencedor é o de menor id, por isso não prova excluir '
                       'pendentes/temporárias com mais votos em contontest.php:175-179. Hipótese, sem falha de '
                       'produção.'),
               'P16': ('P3, 18bee00',
                       'Movimentação da vencedora',
                       'P3 COBERTURA B250 image.php:923: mover foto premiada por moderação para álbum normal não '
                       'tem teste verde com asserções; só o ensaio services.php:151-158 observa o resultado, sem '
                       'assert. Leitura mostra comportamento correto; não demonstrado por teste.'),
               'F-017': ('18bee00',
                         'Elegibilidade dos vencedores',
                         'Ao fechar e ressincronizar um concurso com fotos aprovadas, pendentes e temporárias, '
                         'quais podem integrar o pódio? Verifica com e sem votos. Limite anterior: '
                         'contest.php:175-179 só image_status=1; test_resync (sem votos) exclui '
                         'pendente/temporária e passou. Com votos o teste usa notas iguais (test_albums:165) e '
                         'não discrimina; lacuna P3.')},
 'envio': {'P17': ('P3, 18bee00',
                   'Limite zero por envio',
                   'P3 COBERTURA/hipótese | B283 | core/controller/upload.php:506-536 e core/upload.php:448 | '
                   'num_uploads=0 (ACP int, legado: sem limite) dá limit 0 → QUOTA_REACHED, bloqueia membros '
                   'ilimitados. Não testado; já existia em e23a85c (ANTERIOR).'),
           'P34': ('P3, 18bee00',
                   'Apresentação de mensagens de erro',
                   'P3 BASE · B364 · overall_footer_after.html:58 · Os erros do servidor entram via '
                   '.html(file.error) e UPLOAD_ERROR inclui o nome do ficheiro (core/upload.php:266) sem escape '
                   'visível. Cenário: nome com HTML no próprio envio. Impacto: injeção no navegador do próprio '
                   'autor. Hipótese, não testada.'),
           'H25': ('18bee00',
                   'Fluxo de envio rápido',
                   'Confere o cliente em quick_upload_client.cjs e test_gallery.py, incluindo quota HTTP real, '
                   'files vazio, 503 e ZIP sem imagens. Distingue o teste de navegador externo. Limite anterior: '
                   'HTTP real: test_empty_zip, mixed_quick, quota_changed (files vazio, ZIP sem imagens) '
                   'passaram. Não li quick_upload_client.cjs; 503 e navegador externo não verificados.')},
 'rotacao': {'P19': ('P3, 18bee00',
                     'Valores ausentes e vazios na confirmação',
                     'P3 COBERTURA B294 core/file/file.php:515-552: rotation_matches separa NULL, coluna ausente '
                     "e '' mas só NULL é exercitado (test_gallery.py:263-324). Lacuna de teste, falha não "
                     'demonstrada.'),
             'P20': ('P3, 18bee00',
                     'Sentido da rotação',
                     'P3 COBERTURA B300 core/file/file.php:726: test_publication.py:74-76 e '
                     'test_gallery.py:319-323 usam 90 e 270 e esperam 320×480 nos dois. Um sentido de rotação '
                     'invertido passaria nos testes. Hipótese.'),
             'P21': ('P3, 18bee00',
                     'Permissões e caminhos no Windows',
                     'P3 COBERTURA B013 rotation_checkpoint.php:61-115: alias com maiúsculas, atributo '
                     "só-leitura e modo denied só se aplicam no Windows/NTFS. No Linux só se provou o alias './' "
                     'e a recusa por tamanho. Prova externa.')},
 'imagens-gestao': {'P22': ('P3, 18bee00',
                            'Erros SQL após criar a linha do autor',
                            'P3 BASE hipótese, B405 core/user.php:356: insert() chama sql_return_on_error(false) '
                            'sem restaurar o valor anterior. Dentro de change_status/remove_images, que ativam '
                            'return_on_error, criar a linha do autor desativa-o. Um erro SQL posterior daria '
                            'trigger_error em vez de false. Não demonstrado.'),
                    'P23': ('P3, 18bee00',
                            'Cache partilhada dos totais',
                            'P3 ANTERIOR hipótese, B311 core/image/image.php:598-604: config->increment dentro '
                            'de transação aberta. Se o phpBB destruir a cache de config antes do commit, outro '
                            'pedido pode voltar a guardar o valor antigo. Não verifiquei o código do phpBB nem '
                            'há teste. Hipótese.'),
                    'P24': ('P3, 18bee00',
                            'Moderação individual e contagem do álbum',
                            'P3 COBERTURA, B265/B266/B268 core/controller/moderate.php:855-1025: não encontrei '
                            'teste de UI das rotas individuais de aprovar, desaprovar e bloquear (só o serviço e '
                            'o overview). B268 passou a chamar update_info. A lógica foi lida, não executada.'),
                    'P25': ('P3, 18bee00',
                            'Eliminações individuais simultâneas',
                            'P3 COBERTURA, controller/image.php:1172-1184 (relacionado com B306): duas '
                            'eliminações individuais em simultâneo da mesma foto não têm teste HTTP. O serviço '
                            '(test_concurrent_deletion) e a recusa (two_confirmed_disapprovals) estão cobertos. '
                            'O ramo !$deleted foi só lido.')},
 'exif': {'P26': ('P3, 18bee00',
                  'Envio de JPEG com extensão em maiúsculas',
                  'P3 COBERTURA B406 exif/event/exif_listener.php:156: nenhum teste envia um .JPEG/.JPG em '
                  'maiúsculas; os testes só cobrem a apresentação. A passagem para minúsculas no envio está só '
                  'lida, não demonstrada. Hipótese, sem falha demonstrada.')},
 'ci': {'P27': ('P3, 18bee00',
                'Validação dos quatro módulos',
                'P3 COBERTURA B425: os testes verificam o ZIP e o git archive, mas o validador de extensões do '
                'phpBB não foi executado neste segmento. O resultado do validador fica por provar. Lacuna de '
                'prova, não falha.'),
        'P28': ('P3, 18bee00',
                'Formato e estado do validador EPV',
                'P3 COBERTURA B112 tests.yml:193-211: o regex de aprovação do EPV e o pipefail só correm no '
                'GitHub; a ferramenta local não os executou. Se o formato da saída mudar, o passo falha ou '
                'aprova em falso. Hipótese, não demonstrada.'),
        'P29': ('P3, 18bee00',
                'Versão do servidor PostgreSQL',
                'P3 COBERTURA B117 tests.yml:418-429: a sonda de versão do PostgreSQL 9.5–17 só corre no Actions '
                "e não foi executada aqui. Verifiquei só a lógica por leitura (prefixo 'X.' ou igualdade). "
                'Hipótese.'),
        'R11': ('18bee00',
                'Provas em CI',
                'Como é validado EPV? O teste verifica a versão do PostgreSQL via TCP? Distingue o que correram '
                'outros jobs. Limite anterior: tests.yml:193-211 corre EPV nos 4 módulos com commit fixo e '
                'regex; 418-429 verifica o PostgreSQL via TCP. Só lido: esta execução correu 4 testes (ZIP, '
                'import) e nenhum de EPV ou PG.')},
 'phpunit': {'P31': ('P3, 18bee00',
                     'Votos e ordenação dos resultados',
                     'P3 COBERTURA B435 tests/core/core_rating_test.php (diff 266-270): o comentário diz que a '
                     'foto 2 tem dois votos, mas a tabela rates só tem votos da foto 1. Vence por ser a única '
                     'foto aprovada no álbum 5, logo a ordenação não é provada. Lacuna demonstrada por leitura.'),
             'P32': ('P3, 18bee00',
                     'Número de fotos no perfil',
                     'P3 COBERTURA B438 tests/event/main_event_test.php:242-246: U_GALLERY_IMAGES esperado 0 '
                     'coincide com o valor da fixture e com a ausência de dados, logo não distingue a leitura do '
                     'número real de fotos. Lacuna de teste.')},
 'publicacao': {'P35': ('P3, 18bee00',
                        'Publicações simultâneas em MySQL e PostgreSQL',
                        'P3 COBERTURA · B097 · test_publication.py:304 · As corridas só correm em SQLite, que '
                        'serializa todas as escritas. O bloqueio de linha por UPDATE no-op em MySQL/PostgreSQL '
                        'não é provado por esta execução. Hipótese de lacuna; testes noutras bases foram feitos '
                        'à parte.'),
                'H21': ('18bee00',
                        'Bloqueio entre processos',
                        'Lê os testes de concorrência e a ordem de aquisição dos bloqueios. O autor executou '
                        'processos em instalações isoladas MySQL 8 e PostgreSQL 16, em separado. Limite '
                        'anterior: Por leitura, image.php:262-273 e 744 bloqueiam álbuns antes das fotos, em '
                        'ordem crescente. Neste segmento phpunit com SQLite num só processo não há teste '
                        'multiprocesso. MySQL/PG são externos.'),
                'H24': ('18bee00',
                        'Ficheiro perdido antes do commit',
                        'Verifica remoção da foto durante o UPDATE, antes do commit, dados, crédito, repetição e '
                        'limite das garantias com agentes externos. Limite anterior: file.php:465-473 reverte se '
                        'o ficheiro sumiu após os UPDATE; test_file_removed_during_publication passou. Janela '
                        'entre a verificação e o commit (l.476) fica aberta a agentes externos.')},
 'galeria-testes': {'P18': ('P3, 18bee00',
                            'Nome do visitante na repetição',
                            'P3 COBERTURA | B281 | core/controller/upload.php:465-466 | Repopulação de username '
                            'na repetição do passo 2 não tem asserção própria nos testes lidos; sem falha '
                            'demonstrada.'),
                    'R13': ('18bee00',
                            'Testes de recusa de envio',
                            'Confere ficheiros deixados após recusa e se o teste de extensão incorreta admite '
                            'que a fila não seja criada indevidamente. Limite anterior: test_import.py:107-121 '
                            'passou: ficheiro, inbox, source e contagens 0 intactos; assertTrue(link) exige fila '
                            'criada. Só confere o nome na página, não o motivo da recusa.')},
 'galeria-envios': {'P33': ('P3, 18bee00',
                            'Ordem do resultado do ZIP',
                            "P3 COBERTURA · B010/B011 · quick_upload_client.cjs:36 · O log diz 'original ZIP "
                            "order', mas o servidor devolve primeiro todos os erros e depois os guardados "
                            '(core/controller/upload.php:236-251). O cliente só prova a ordem de um payload '
                            'sintético. Impacto: ordem de apresentação não garantida. Demonstrado por leitura.'),
                    'P37': ('P3, 18bee00',
                            'Encerramento do concurso e envio vazio',
                            'P3 COBERTURA B070 test_gallery.py:~510: test_upload_window só prova POST fora de '
                            'prazo com formulário e token válidos; não cobre contest_end nem ZIP/AJAX com '
                            'ficheiro vazio. Lacuna de cobertura; hipótese, sem falha demonstrada.')},
 'subscricoes': {'P38': ('P3, 18bee00',
                         'Data acessível na pesquisa e no álbum',
                         'P3 COBERTURA B365/B367 imageblock_polaroid.html:43, search_results.html:99: texto '
                         'sr-only da data sem teste; .sr-only não existe nos CSS do repositório e depende do '
                         'tema phpBB (hipótese, não demonstrado).'),
                 'P39': ('P3, 18bee00',
                         'Endereços de álbuns e fotos nas subscrições',
                         'P3 COBERTURA B381/B384 core/ucp/main_module.php:966,1021-1022: correções de U_IMAGE e '
                         'image_album_id sem asserção sobre os href; só aria-label e value são verificados.'),
                 'H14': ('18bee00',
                         'Paginação e leitor de ecrã',
                         'Distingue HTML da execução em ecrã estreito/tecnologia de apoio. Verifica o que está '
                         'testado na suite e declara o limite da ferramenta. Limite anterior: '
                         'ucp_gallery.html:301-305 usa pagination.html do phpBB; teste só confirma link start=15 '
                         'no HTML. Sem Chromium/ecrã estreito nem leitor de ecrã na suite: limite da '
                         'ferramenta.')},
 'painel': {'P01': ('P3, 18bee00',
                    'Permissões de listagem',
                    'P3 COBERTURA B461 tests/functional/phpbbgallery_alpha_test.php:731-735: só testa a '
                    'concessão de a_list com 0 álbuns; revogação e 4 álbuns só em test_albums.py:315 e '
                    'test_review_followup.py:251, não executados aqui. Lacuna, não falha.'),
            'P02': ('P3, 18bee00',
                    'Desativação e reativação no ACP',
                    'P3 COBERTURA B439 phpbbgallery_alpha_test.php:86-87: toggle_core removido nunca corria (sem '
                    'prefixo test nem ＠test). Disable/enable só no teste Python (test_review_followup.py:40-44), '
                    'não executado aqui; PHPUnit só confere estado 1.'),
            'P40': ('P3, 18bee00',
                    'Rollback não confirmado no painel do utilizador',
                    'P3 COBERTURA B375 core/ucp/main_module.php:763-769: o ramo de rollback não confirmado '
                    '(resposta 503 + exit_handler) não tem teste no UCP. Impacto: regressão silenciosa possível. '
                    'Lacuna de cobertura, não falha demonstrada.')},
 'idiomas-limpeza': {},
 'idiomas-importacao': {},
 'idiomas-core': {},
 'idiomas-galeria': {}}
STATES = ['Resolvida', 'Parcial', 'Persiste', 'Intencional', 'Refutada', 'Inconclusiva']
EXPECTED = {'funcionais': 162,
 'importacao': 32,
 'testes-importacao': 33,
 'limpeza': 25,
 'testes-limpeza': 27,
 'albuns': 48,
 'concursos': 44,
 'envio': 39,
 'rotacao': 49,
 'imagens-gestao': 47,
 'exif': 9,
 'ci': 5,
 'phpunit': 257,
 'publicacao': 26,
 'galeria-testes': 10,
 'galeria-envios': 26,
 'subscricoes': 6,
 'painel': 43,
 'idiomas-limpeza': 25,
 'idiomas-importacao': 14,
 'idiomas-core': 9,
 'idiomas-galeria': 9}

def check(ok, error):
    if not ok:
        raise ValueError(error)


def guard():
    data = json.loads(subprocess.check_output(['gh','api',f'repos/{REPO}/pulls/3']))
    check(data['head']['repo']['full_name']==REPO and data['user']['login']=='Blackspirits' and
          data['state']=='open' and not data['merged'] and not data.get('auto_merge') and data['base']['sha']==BASE and
          data['head']['sha']==HEAD and (data['changed_files'],data['additions'],data['deletions'])==(121, 10105, 2366),
          'The review target changed')

def git(*args):
    return subprocess.check_output(['git', *args]).decode('utf-8')

def manifest():
    check(sorted(i for group in GROUPS.values() for i in group)==list(range(1,122)), 'Group partition')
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
    check(counts==expected and len(counts)==121 and len(changes)==12471 and hunks==410,'Incomplete diff')
    result=[]
    for j,(group,path,(minus,plus),lines) in enumerate(blocks,1):
        if path.endswith('/test_albums.py') and plus and plus[0]>420:
            group='imagens-gestao' if plus[0]<=660 else 'painel'
        if path.endswith('/test_gallery.py') and plus:
            group = 'galeria-testes' if plus[0] <= 420 else 'galeria-envios' if plus[0] <= 600 else 'subscricoes'
        if path=='core/ucp/main_module.php' and plus and plus[0] >= 880:
            group='subscricoes'
        span=lambda nums: '-' if not nums else str(nums[0]) if len(nums)==1 else str(nums[0])+'–'+str(nums[-1])
        result.append(dict(id=f'B{j:03}',group=group,path=path,removed=len(minus),added=len(plus),
                           old=span(minus),new=span(plus),diff='\n'.join(lines)))
    check(sum(b['removed'] for b in result)==2366 and sum(b['added'] for b in result)==10105,'Invalid totals')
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
    check(len(fixes)==51 and set(fixes)=={k for v in FIXES.values() for k in v},'Incomplete set of verdicts')
    lines=[f'### [Claude Code · revisão e testes]({run}) · PR #3 · \x60{HEAD[:7]}\x60',
           f'**121 ficheiros, 10 105 linhas adicionadas e 2 366 removidas**. Os 410 trechos entre \x60{BASE[:7]}\x60 e \x60{HEAD[:7]}\x60 foram divididos em {len(blocks)} blocos. Cada grupo declarou ter avaliado todas as linhas e deu uma conclusão por bloco. Esta verificação de cobertura não garante ausência de falhas.',
           '### Possíveis regressões e outros pontos a confirmar']
    lines.extend(['- '+s for s in issues] or ['Sem problema adicional assinalado pelos revisores.'])
    for keys,title in [
        ([f'P{i:02}' for i in range(1,41)], '40 observações P3'),
        ('F-017 O03 O08 R11 R13 H14 H22 H24 H25'.split(),'9 pontos antes parciais'),
        (['H08','H21'],'2 pontos antes inconclusivos')]:
        lines.extend(['### ['+title+']('+pr+'3#issuecomment-8162274784)', '\n'.join(fixes[k] for k in keys)])
    lines.extend(['### Ensaios iniciados por Claude Code',
           'Os conjuntos de testes em Linux podem sobrepor-se. Os 22 grupos executaram os ensaios no mesmo commit. Ver [primeiros grupos](https://github.com/Blackspirits/phpbbgallery/actions/runs/52407802092) e [conclusão da revisão]('+run+'). A referência a Windows e a outras bases de dados vem do [CI separado](https://github.com/Blackspirits/phpbbgallery/actions/runs/52407593076).',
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
        appendix='\n\nAs conclusões individuais estão nos [resumos iniciais](https://github.com/Blackspirits/phpbbgallery/actions/runs/52407802092) e nos [resumos dos grupos finais]('+run+').\n\n'+'\n'.join(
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
