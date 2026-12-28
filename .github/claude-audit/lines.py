"""Fixed, read-only review of the before/after lines in Blackspirits/phpbbgallery#3."""
import collections
import json
import os
from pathlib import Path
import re
import subprocess
import sys

BASE = 'd123ada0d5895763506c8fd102e8d5d9d192234c'
HEAD = 'e23a85ccfa7f42671ceeb40c5eb8d539c0733eb8'
REPO = 'Blackspirits/phpbbgallery'
GROUPS = {'funcionais': [117, 118, 119],
 'importacao': [37, 38, 39, 40, 41, 42, 43, 44, 45, 46],
 'testes-importacao': [3, 6, 18, 19],
 'limpeza': [26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36],
 'testes-limpeza': [4, 5, 9, 15],
 'albuns': [12, 13, 47, 49, 52, 53, 51, 58],
 'concursos': [14, 48, 55, 56],
 'envio': [60, 93, 97],
 'rotacao': [8, 57, 61],
 'integracao': [11, 17, 23, 92, 94, 95, 96],
 'imagens-gestao': [54, 59, 62, 87, 88, 98, 89, 90],
 'exif': [16, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110],
 'ci': [1, 2, 10, 20, 24, 25],
 'phpunit': [111, 112, 113, 114, 115, 116],
 'publicacao': [21, 22, 50, 7, 91],
 'idiomas': [63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86]}
FIXES = {'funcionais': {'F-037': ('3.4.3',
                          'Mensagem de ativação das extensões',
                          'No phpBB 3.3.19, o teste de ativação verifica o sucesso real? Identifica a origem da '
                          'mensagem usada pelo fórum e pelos três módulos adicionais. Lê phpbb-host/ e '
                          'test_review_followup.py. Distingue os testes funcionais dos ensaios HTTP no grupo '
                          'integracao.'),
                'O18': ('B237',
                        'Permissão de listar galerias',
                        'A asserção de TOTAL_PEGAS_SPRINTF / TOTAL_PGALLERIES em alpha agora controla a_list '
                        'explicitamente e testa a ligação correta? Confere também test_albums.py. Confere os dois '
                        'sentidos, com e sem permissão.'),
                'R14': ('B287/266–353',
                        'Cobertura funcional',
                        'Verifica os casos alpha/beta. Os dois sentidos de a_list são conceder e revogar a permissão '
                        'de mostrar o total de galerias pessoais, com zero e com quatro álbuns. O diretório tem ordem '
                        'alfabética fixa. Ver test_review_followup.py e test_albums.py.')},
 'importacao': {'F-001': ('3.4.3',
                          'Cores e conteúdo das fotos importadas',
                          'Ao reduzir dois JPEG de 1500 × 800, um vermelho e um azul, no mesmo lote do ACP, os '
                          'ficheiros finais conservam as cores e o conteúdo de cada original?'),
                'F-008': ('3.4.3',
                          'Nomes de ficheiros com acentos',
                          'Num sistema UTF-8, a seleção de férias.jpg no ACP permite importar a foto correta '
                          'juntamente com nomes ASCII sem deixar o original por processar?'),
                'F-034': ('3.4.3',
                          'Nomes que só diferem entre maiúsculas e minúsculas',
                          'Num sistema que distingue maiúsculas de minúsculas, foo.jpg e Foo.jpg aparecem como '
                          'escolhas independentes e podem ser importadas separadamente?'),
                'O01': ('B112',
                        'Fila da versão 3.4.3',
                        'A retoma reconhece a fila PHP antiga e o registo de erros, sem executar PHP, duplicar fotos '
                        'ou errar a numeração e os totais? Confere nomes ambíguos.'),
                'O02': ('B112',
                        'Resposta do COMMIT perdida',
                        'Uma gravação concluída com retorno false já não exibe uma falsa mensagem de insucesso? '
                        'Verifica a mensagem, a retoma e as contagens.'),
                'O03': ('B114/B115',
                        'Interrupção e concorrência',
                        'Morte do processo antes de gravar, timeout, nova interrupção na limpeza e dois escritores sem '
                        'exclusão efetiva. Restam cópias ou progresso órfão? Os ficheiros e contadores estão corretos? '
                        'Verifica ainda interrupção entre truncar/apagar progresso e remover recibo, totais e erros '
                        'sem repetições.'),
                'R01': ('B111',
                        'Fila antiga e nomes ambíguos',
                        'Como termina a recuperação em caso de nomes ambíguos e links simbólicos?'),
                'A01': ('B128',
                        'Retoma de registos antigos',
                        'Uma foto com dois erros no registo do 3.4.3 pode alterar a numeração e os totais? Distingue '
                        'os casos recuperáveis e o aviso sobre dados ambíguos. Confere a retoma real.'),
                'H01': ('B163',
                        'Diretório de importação indisponível',
                        'Testa a listagem, formulário antigo e retoma quando falta a pasta ou deixa de ser legível. '
                        'Confere o aviso, originais, lote e recuperação do acesso.')},
 'testes-importacao': {'F-025': ('3.4.3',
                                 'Pasta de progresso sem acesso de escrita',
                                 'Sem permissão para escrever o ficheiro de progresso, o ACP comunica a falha e evita '
                                 'anunciar a criação do lote ou redirecionar para uma fila inexistente?'),
                       'F-026': ('3.4.3',
                                 'Créditos num lote parcialmente importado',
                                 'Num lote de três fotos com duas inserções bem-sucedidas, o total da galeria e o '
                                 'crédito do autor aumentam apenas pelas fotos guardadas?'),
                       'F-035': ('3.4.3',
                                 'Autor inexistente na importação',
                                 'O que acontece ao indicar um autor inexistente na importação? Compara com o campo em '
                                 'branco e confirma a atribuição das fotos e a criação de álbuns.'),
                       'F-042': ('3.4.3',
                                 'Lotes iniciados no mesmo segundo',
                                 'Dois pedidos da mesma sessão no mesmo segundo, antes de concluir qualquer lote, '
                                 'mantêm ficheiros de progresso, redirecionamentos e seleções independentes?'),
                       'F-046': ('3.4.3',
                                 'Ficheiro com extensão diferente do formato real',
                                 'Ao rejeitar um PNG chamado sample.jpg, a importação preserva o original sem criar '
                                 'nenhuma cópia na pasta de fotos nem registo na base de dados?'),
                       'O04': ('B005',
                               'Falha dupla no Windows',
                               'O teste força falhas simultâneas de ftruncate e unlink? Guarda o recibo e verifica o '
                               'replay? Distingue a simulação em Linux da validação anterior no Windows.'),
                       'O05': ('B033',
                               'Numeração após retoma',
                               'O caso de resposta perdida combina {NUM} e verificação de todos os títulos, inclusive '
                               'depois da retoma?'),
                       'O06': ('B029',
                               'Permissões do importador',
                               'As pastas de progresso e de destino sem escrita verificam se chmod surtiu efeito, sem '
                               'falsos negativos com privilégios elevados?'),
                       'R02': ('B118/125/042–047/006',
                               'Receção de lotes',
                               'O que provam os casos do lote final, lote intermédio, resposta perdida e progresso '
                               'ausente? Confere o ensaio duplo de I/O.'),
                       'H02': ('B158',
                               'Retoma e rótulos antigos',
                               'Lê e testa colisões entre nomes com espaços finais ou com U+FEFF e nomes sem marca no '
                               '3.4.3, bem como o caso único e a retoma posterior.'),
                       'H03': ('B068',
                               'Aviso do ACP sem escrita',
                               'Verifica se a criação e a retoma sem permissão de escrita mostram um erro e evitam '
                               'sucesso, criação e redirecionamento incorretos.')},
 'limpeza': {'F-002': ('3.4.3',
                       'Recuperação de fotos sem perda de originais',
                       'Ao recuperar fotos sem registo, uma pasta ou outra foto já ocupa o destino. Confirmar ou '
                       'cancelar mantém os originais e os destinos intactos em modo normal e de depuração?'),
             'F-005': ('3.4.3',
                       'Quatro operações de limpeza do ACP',
                       'A limpeza de fotos sem ficheiro ou autor, álbuns pessoais com fotos e poda funciona sem erros '
                       'de argumentos? A eliminação só ocorre após confirmação?'),
             'F-006': ('3.4.3',
                       'Referências ao álbum pessoal mais recente',
                       'Ao apagar o mais recente de três álbuns pessoais vazios, a limpeza atualiza a referência ao '
                       'anterior e o estado do proprietário sem interromper a operação?'),
             'F-013': ('3.4.3',
                       'Identidade apresentada após reatribuir fotos',
                       'Ao reatribuir ao administrador uma foto de um membro removido, o identificador, os nomes '
                       'apresentado e normalizado e o perfil nas subscrições correspondem ao novo autor?'),
             'O10': ('B076',
                     'Origem alterada durante cópia',
                     'Quando a origem muda ou desaparece, a cópia única está protegida e o administrador pode repetir? '
                     'Inclui o caso em que não se conseguem criar ligações físicas.'),
             'O11': ('B077',
                     'Envios incompletos',
                     'Os registos ORPHAN já não aparecem como removíveis na limpeza de autores e origens? Verifica '
                     'formulários obsoletos, reatribuição e poda sem eliminar envios ativos.'),
             'R03': ('B074/108',
                     'Seleções sobrepostas e idioma',
                     'A mesma foto sem origem e sem autor é processada apenas uma vez? Os textos russos ficaram '
                     'traduzidos?'),
             'H05': ('B049',
                     'Reposição sem ligações físicas',
                     'Confere a substituição tardia do original com e sem link ativo, conteúdos preservados, aviso e '
                     'nome recuperado.')},
 'testes-limpeza': {'F-007': ('3.4.3',
                              'Compatibilidade do módulo de limpeza',
                              'O módulo de limpeza é sintaticamente compatível com PHP 7.2 e 7.3, tendo em conta as '
                              'versões mínimas indicadas nos manifestos?'),
                    'F-028': ('3.4.3',
                              'Deteção e reposição de ficheiros em falta',
                              'Na primeira verificação após apagar e depois repor uma foto, a lista e o indicador de '
                              'ficheiro em falta refletem imediatamente o estado no disco?'),
                    'F-044': ('3.4.3',
                              'Mensagem de confirmação do novo autor',
                              'Ao reatribuir uma foto ao administrador, a mensagem de confirmação em inglês identifica '
                              'a conta selecionada e coincide com o autor guardado? Verifica também a lista de '
                              'subscrições no UCP.'),
                    'O08': ('B017/B019/B023',
                            'Permissões na limpeza e na edição',
                            'Os três cenários da origem sem escrita, ficheiro ilegível e edição sem escrita verificam '
                            'o efeito de chmod? O que fica coberto se o processo tiver privilégios? Compara '
                            'GALLERY_REQUIRE_PERMISSIONS com o ensaio Windows NTFS no CI.'),
                    'R04': ('B089/090/010/024–030',
                            'Substituição da origem',
                            'Existe ainda intervalo em que a limpeza possa perder a origem? Há cenários reais sem '
                            'hardlinks e com permissões restritas?'),
                    'H04': ('B111/B115',
                            'Poda e dados inválidos',
                            'Testa o formulário sem chave válida, data impossível, sufixos, ano 0030 e data bissexta. '
                            'Alguma foto pode ser apagada indevidamente?')},
 'albuns': {'F-003': ('3.4.3',
                      'Destino dos subálbuns antes da eliminação',
                      'Ao eliminar um álbum com fotos e mover os subálbuns sem destino válido, o aviso mantém a '
                      'árvore, os registos e os ficheiros intactos?'),
            'F-014': ('3.4.3',
                      'Ressincronização sem álbuns pessoais',
                      'Sem galerias pessoais, a ressincronização no ACP em modo de depuração termina sem erros HTTP ou '
                      'avisos e limpa valores antigos?'),
            'F-027': ('3.4.3',
                      'Limpeza das permissões de uma categoria',
                      'Ao eliminar uma categoria vazia com uma permissão atribuída, desaparecem a categoria e a '
                      'respetiva associação ao papel de acesso?'),
            'O07': ('B014',
                    'Pai inválido ao converter álbum',
                    'O teste exige HTTP 200 e a mensagem específica de pai inválido além de manter o ficheiro, o tipo '
                    'e a foto?'),
            'R06': ('B156',
                    'Transação de eliminação',
                    'Um erro na BD pode deixar alterações parciais no álbum, subálbuns ou fotos? Quando são removidos '
                    'os ficheiros?'),
            'A02': ('B177',
                    'Falha de eliminação depois do commit',
                    'Verifica se falhas de remoção no disco continuam silenciosas. Avalia prevenção, aviso no ACP, '
                    'registo e falhas ao mover, confirmar ou reverter um álbum.'),
            'T08': ('R14 de cd1148f',
                    'Diretório e paginação',
                    'As letras e # em gallery/users filtram corretamente? Confere o filtro ao avançar e voltar uma '
                    'página no ensaio do grupo integracao em test_review_followup.py. Verifica as permissões e '
                    'regressões na listagem.'),
            'H07': ('B212',
                    'Falha tardia com subálbuns',
                    'Confere se a eliminação de um álbum após mover o filho preserva as fotos do filho, avisa e '
                    'regista os ficheiros não eliminados.'),
            'H08': ('B197',
                    'Retoma vazia na ressincronização',
                    'Testa a última linha parcial e a eliminação do maior ID. Confere também os limites de página.'),
            'H18': ('B282',
                    'Eliminação no painel do utilizador',
                    'Inspeciona core/ucp/main_module.php e a transação do ACP. Confere falha de eliminação de fotos ou '
                    'álbuns, perfil, subscrições, ficheiros e êxito parcial.'),
            'H26': ('B306',
                    'Cache durante a revalidação',
                    'Verifica a janela entre put e verificação do escritor e os percursos de invalidação no ACP, '
                    'limpeza e UCP. Lê e testa os quatro casos de concorrência.')},
 'concursos': {'F-015': ('3.4.3',
                         'Data de fim de concurso em branco',
                         'Ao criar um concurso com início e votação válidos mas sem data final, o formulário em PHP 8 '
                         'permite corrigir a data sem erro de tipo?'),
               'F-016': ('3.4.3',
                         'Envios antes da abertura do concurso',
                         'Um concurso com início amanhã recusa envios rápidos e normais antes da abertura e permite '
                         'ambos durante o período de participação?'),
               'F-017': ('3.4.3',
                         'Elegibilidade dos vencedores',
                         'Ao fechar e ressincronizar um concurso com fotos aprovadas, pendentes e temporárias, quais '
                         'podem integrar o pódio? Verifica com e sem votos.'),
               'F-018': ('3.4.3',
                         'Reabertura de um concurso',
                         'Prolongar no ACP a data de fim de um concurso já encerrado reabre o concurso e remove '
                         'classificações e referências a vencedores anteriores?'),
               'F-019': ('3.4.3',
                         'Transferência de uma foto premiada',
                         'Ao mover uma foto premiada para um álbum normal via moderação ou ACP, o destino fica sem '
                         'classificação e o concurso de origem é atualizado?'),
               'F-031': ('3.4.3',
                         'Hora de Lisboa nas datas dos concursos',
                         'Com o fuso Europe/Lisbon, ao programar no inverno um concurso para o verão, cada data usa o '
                         'desvio horário respetivo e mantém a hora local?'),
               'F-032': ('3.4.3',
                         'Notas apresentadas na primeira visita após o fecho',
                         'Na primeira visita após o fim do concurso, a página mostra as mesmas pontuações e '
                         'classificações que a segunda visita?'),
               'O12': ('B133',
                       'Ressincronização de tamanhos',
                       'A atualização de tamanhos não nulos em stats tem limite de trabalho por pedido e retoma '
                       'correta? Examina confirmação, fim de tempo e galerias grandes.'),
               'R05': ('B145/022',
                       'Tamanho e continuação',
                       'Tamanhos antigos de fotos em falta, diretórios inacessíveis, limite de tempo e integridade da '
                       'continuação de stats estão tratados?'),
               'A04': ('B188',
                       'Alterar o fim de um concurso fechado',
                       'Alterar o fim de um concurso mantendo a data no passado mantém prémios ou datas '
                       'desatualizados? Verifica também a mudança de foto premiada pela moderação.'),
               'H09': ('B032–B044',
                       'Envios em concursos',
                       'Lê e executa test_gallery.py::test_upload_window para ambos os POST antes da abertura, durante '
                       'e depois do prazo.')},
 'envio': {'F-021': ('3.4.3',
                     'Resposta a um envio rápido',
                     'No envio rápido de uma foto, o número de resultados e URLs na resposta corresponde ao número de '
                     'fotos e registos efetivamente guardados?'),
           'F-023': ('3.4.3',
                     'Preferência de comentários',
                     'Com controlo individual ativo e comentários desligados nas preferências, o formulário e a foto '
                     'enviada pelo modo rápido respeitam a opção guardada?'),
           'F-030': ('3.4.3',
                     'Espaço ocupado pelas fotos redimensionadas',
                     'Depois de um envio rápido com redução, o tamanho registado na base de dados e usado nas '
                     'estatísticas do ACP corresponde ao ficheiro final guardado?'),
           'O13': ('B163/B164/B165',
                   'Comentários após reativação',
                   'Desativar e voltar a ativar comentários deixa as novas fotos com a preferência correta? Testa '
                   'envio rápido, normal e a opção individual.'),
           'R07': ('B182/179',
                   'Quota e lote',
                   'Se a quota diminui entre passos, inclusive para zero, há falsos sucessos, títulos perdidos, '
                   'duplicações ou ficheiros órfãos? Verifica a escolha de comentários.'),
           'T04': ('B325',
                   'Ficheiro perdido antes da inserção',
                   'Se o ficheiro desaparecer entre o movimento e o registo, há mensagem com o nome, sem registo ou '
                   'crédito?'),
           'H25': ('B010',
                   'Fluxo de envio rápido',
                   'Confere o cliente em quick_upload_client.cjs e test_gallery.py, incluindo quota HTTP real, files '
                   'vazio, 503 e ZIP sem imagens. Distingue o teste de navegador externo.')},
 'rotacao': {'F-004': ('3.4.3',
                       'Rotação numa edição recusada',
                       'Editar uma foto com título vazio e rotação de 90° preserva o título anterior, as dimensões e '
                       'os bytes do original quando há erro?'),
             'F-029': ('3.4.3',
                       'Limites de tamanho após rotação',
                       'Com altura máxima de 1024, que regra se aplica à edição que roda uma foto de 1200 × 900 em '
                       '90°? Verifica o aviso, as dimensões e o original.'),
             'O14': ('B158',
                     'Limites ao rodar',
                     'A recusa de rotação que excede as dimensões atuais é intencional ou regressão? Verifica aviso, '
                     'ficheiro e metadados.'),
             'O16': ('B205',
                     'Rotação e gravação parcial',
                     'A falha de ângulo, função, dimensão ou escrita tem mensagem adequada e impede atualização '
                     'parcial, contagem e notificações? Verifica upload misto, retoma e edição.'),
             'R08': ('B171/188',
                     'Edição atómica e formatos',
                     'Confere UPDATE falhado, resposta a COMMIT perdida, aliases, Windows, GIF e PNG. Há ficheiros e '
                     'BD inconsistentes?'),
             'R17': ('Novo formulário',
                     'Preservação da rotação',
                     'Depois de diminuir a quota entre passos, o formulário de repetição repõe também ângulos válidos '
                     'de 90 e 270 graus? O que acontece ao repetir?'),
             'A05': ('B192',
                     'Mover e rodar na mesma edição',
                     'Pedir rotação e mudança de álbum simultâneas pode deixar a foto rodada após uma recusa? Verifica '
                     'integridade, metadados e mensagem para o utilizador.'),
             'T05': ('B256 e B321',
                     'Erros de rotação e redução',
                     'A recusa de rotação por dimensões informa o limite? A redução falhada identifica o nome do '
                     'ficheiro? Lê os testes reais.'),
             'H10': ('B235',
                     'Rotação de 90 graus recusada',
                     'Confere título vazio com 90 e 180 graus. Verifica bytes, metadados e ausência de alterações '
                     'indevidas.'),
             'H11': ('B272',
                     'Campo nulo após commit',
                     'Confere GD e extensão com campo NULL e resposta de commit perdida. Verifica se o ficheiro se '
                     'mantém consistente com a BD, incluindo coluna ausente e valor vazio.')},
 'integracao': {'F-012': ('3.4.3',
                          'Contagem de fotos ao apagar um álbum pessoal',
                          'Com uma foto publicada noutro álbum, apagar um álbum pessoal vazio ou com um envio '
                          'inacabado mantém a contagem da foto publicada?'),
                'F-033': ('3.4.3',
                          'Segunda página das subscrições',
                          'Com 16 subscrições e 15 por página, a navegação do UCP permite chegar à última foto em '
                          'ecrãs largos e estreitos? A ordem é estável entre páginas?'),
                'F-043': ('3.4.3',
                          'Nomes acessíveis nas caixas de seleção',
                          'Cada caixa de seleção das subscrições tem um nome acessível que identifica a foto '
                          'correspondente? Distingue a inspeção do HTML do uso de tecnologias de apoio.'),
                'O09': ('B024',
                        'POST fora de prazo',
                        'Há POST direto com formulário válido nos dois modos fora da janela do concurso? A recusa é do '
                        'servidor e não apenas do formulário?'),
                'R13': ('B035/052',
                        'Testes de recusa de envio',
                        'Confere ficheiros deixados após recusa e se o teste de extensão incorreta admite que a fila '
                        'não seja criada indevidamente.'),
                'R18': ('Pedido AJAX',
                        'Envio misto',
                        'Com um JPEG válido seguido por ficheiro vazio num único pedido AJAX, o primeiro fica '
                        'acessível? Confere a resposta, BD, disco e fluxo normal do cliente. Confere a ordem inversa, '
                        'os ZIP mistos e os limites de quota.'),
                'H06': ('B203/B238',
                        'Filtro do diretório',
                        'Confere ab e % em first_char e a passagem à página seguinte. Lê test_review_followup.py.'),
                'H13': ('B336/B337',
                        'Nomes acessíveis com aspas',
                        'Testa nomes com aspas e ampersand, em bruto e codificados, para os dois tipos de subscrição.'),
                'H14': ('B057',
                        'Paginação e leitor de ecrã',
                        'Distingue HTML da execução em ecrã estreito/tecnologia de apoio. Verifica o que está testado '
                        'na suite e declara o limite da ferramenta.')},
 'imagens-gestao': {'F-009': ('3.4.3',
                              'Total de fotos após eliminação pela moderação',
                              'Ao eliminar a única foto contabilizada através da moderação, os contadores do álbum e '
                              'da galeria passam a zero? Verifica também o fluxo na interface.'),
                    'F-010': ('3.4.3',
                              'Bloqueio e nova aprovação',
                              'Como variam os totais públicos ao bloquear uma foto aprovada e voltar a aprová-la? '
                              'Confere o estado e o número de fotos visíveis em cada etapa.'),
                    'F-011': ('3.4.3',
                              'Comentários de vários autores',
                              'Ao retirar duas fotos de autores diferentes com três e cinco comentários, os totais '
                              'diminuem em duas fotos e oito comentários e os créditos de ambos são atualizados?'),
                    'F-022': ('3.4.3',
                              'Destinatários na recusa de várias fotos',
                              'Ao recusar fotos de dois autores, ambos são destinatários das notificações no mesmo '
                              'álbum e em álbuns diferentes? Distingue a chamada ao serviço da entrega.'),
                    'O15': ('B187/B181',
                            'Fotos bloqueadas na atualização',
                            'A contagem antiga já descontava fotos bloqueadas. A migração evita novo desconto indevido '
                            'ao desaprovar ou apagar? Verifica autor, comentários, config e índice.'),
                    'R09': ('B198/196–205',
                            'Moderação em simultâneo',
                            'Os contadores e créditos são corretos após duas aprovações concorrentes, sessão antiga ou '
                            'erro de crédito?'),
                    'A06': ('B226',
                            'Dois moderadores eliminam a mesma foto',
                            'Verifica duas eliminações concorrentes, rollback, dependências, crédito dos autores, '
                            'comentários e contadores. Distingue efeitos na BD, notificações e disco.'),
                    'T01': ('B301',
                            'Registo efetivo das eliminações',
                            'Com dois pedidos simultâneos para a mesma foto os utilizadores recebem resultados '
                            'corretos, sem falsos sucessos ou duplicação de registos? Inclui controller/image.php.'),
                    'T02': ('B269',
                            'Aprovação repetida com uma vaga',
                            'O segundo moderador recebe um erro de quota incorreto quando o primeiro já aprovou ou '
                            'bloqueou a foto? Confere crédito e resultado.'),
                    'T03': ('B264',
                            'Notificação e rollback',
                            'Uma notificação de recusa pode sobreviver ao rollback do álbum? Verifica a BD e se há '
                            'email no phpBB padrão.'),
                    'T07': ('B230 de cd1148f',
                            'Aprovação em vários álbuns',
                            'Confere que a quota de um álbum não oculta aprovações nem impede processar o outro, em '
                            'ambas as ordens, incluindo logs, mensagens, duplicação e totais.'),
                    'T10': ('B241 de b5370f8',
                            'Recusa com falha posterior no disco',
                            'Confere que o moderador recebe um aviso e que a recusa confirmada pela BD fica registada '
                            'uma única vez mesmo quando unlink falha. Distingue pré-validação, falha depois do commit, '
                            'reversão e concorrência. Lê '
                            'test_disapproval_logs_committed_removal_even_when_unlink_fails.'),
                    'H12': ('B236',
                            'Falha na mudança de álbum',
                            'Confere a atualização ignorada ou recusada ao editar, falha ao transferir denúncias, '
                            'transação, mensagem e registo no êxito.'),
                    'H15': ('B243/B244',
                            'Recusa parcial entre álbuns',
                            'Confere ambas as ordens, recusa parcial, erro de BD ou de disco, contagem, registo e '
                            'processamento dos outros álbuns.'),
                    'H16': ('B290',
                            'Erro de bloqueio na moderação',
                            'Falhar o bloqueio ainda aparece como zero imagens ou quota? Distingue a ausência legítima '
                            'de mudança e a falha no serviço e na interface.'),
                    'H17': ('B285a',
                            'Eliminação individual após commit',
                            'Testa um moderador a eliminar uma foto alheia e falha de unlink depois do commit. Compara '
                            'com falha de permissões antes do commit.'),
                    'H19': ('B285b',
                            'ID da notificação por autor',
                            'Confere que o autor só recebe o ID da sua última fotografia no álbum, com uma notificação '
                            'por destinatário e álbum.'),
                    'H20': ('B287',
                            'Créditos de cada autor',
                            'Verifica user_images, fotos e comentários dos dois autores antes e depois da aprovação e '
                            'eliminação. Ver test_albums.py.')},
 'exif': {'F-024': ('3.4.3',
                    'Visibilidade inicial dos dados EXIF',
                    'Na mesma foto JPG, alterar user_viewexif alterna o estado inicial do painel EXIF no prosilver? '
                    'Verifica o HTML e a influência de JavaScript.'),
          'F-040': ('3.4.3',
                    'Cópias de segurança no pacote',
                    'O ZIP de distribuição documentado e o git archive incluem o modelo EXIF correto e excluem a cópia '
                    '.bkp? Que resultado dá o validador de extensões do phpBB?'),
          'F-045': ('3.4.3',
                    'Leitura de EXIF em ficheiros JPEG',
                    'Com o mesmo JPEG enviado como .jpg e .jpeg, ambas as extensões permitem guardar e apresentar os '
                    'dados EXIF e o modelo da câmara?'),
          'R10': ('B244–246',
                  'Cache e formatos',
                  'Com cache truncada, apenas campos desconhecidos, .JPEG maiúsculo ou texto fora de UTF-8 o resultado '
                  'é adequado?')},
 'ci': {'F-039': ('3.4.3',
                  'Origem dos indicadores do README',
                  'Os indicadores do README identificam corretamente se os resultados apresentados pertencem a este '
                  'repositório ou ao projeto de origem?'),
        'F-041': ('3.4.3',
                  'Versão do servidor PostgreSQL nos testes',
                  'Cada tarefa da matriz PostgreSQL usa a versão pedida, sobretudo da 14 à 17? Distingue os nomes das '
                  'tarefas das versões verificadas no servidor.'),
        'R11': ('B054/055/058/048',
                'Provas em CI',
                'Como é validado EPV? O teste verifica a versão do PostgreSQL via TCP? Distingue o que correram outros '
                'jobs.')},
 'phpunit': {'F-038': ('3.4.3',
                       'Asserções e cobertura dos testes unitários',
                       'Os testes de permissões, avaliações e eventos incluem asserções úteis? O teste de URL corre ou '
                       'depende das permissões do ambiente? Distingue falhas, omissões e testes ignorados.'),
             'O17': ('B230',
                     'Reposição dos comentários',
                     'A foto 1 da fixture anterior tinha mesmo zero comentários? Verifica a premissa e se o teste '
                     'apanha a perda de comentários ao voltar a contar a foto. Inclui a migração '
                     'test_upgrade_recounts_comments_only_on_visible_images.'),
             'R12': ('B260/262',
                     'Contagem de comentários e traduções',
                     'Confere migração, várias fotos visíveis do mesmo autor e asserções do mock de idioma.'),
             'H21': ('B283',
                     'Bloqueio entre processos',
                     'Lê os testes de concorrência e a ordem de aquisição dos bloqueios. O autor executou processos em '
                     'instalações isoladas MySQL 8 e PostgreSQL 16, em separado.'),
             'H22': ('B390',
                     'Índice e migração de recontagem',
                     'Confere o índice uid, recontagem repetida, linhas em falta, autoria apagada e portabilidade. As '
                     'instalações MySQL e PostgreSQL foram uma medição externa.')},
 'publicacao': {'R15': ('Concorrência',
                        'Dois envios com uma vaga',
                        'Dois envios normais do mesmo membro com uma única vaga podem ambos gravar? Verifica também '
                        'moderação e falha do UPDATE da segunda foto sem rotação após a primeira ter rodado. Confere '
                        'contagens, resposta e retoma. Distingue testes e leitura. Verifica também a reserva de vagas '
                        'na fila de moderação e a redução de quota a zero.'),
                'R16': ('Repetição',
                        'Envio duplo',
                        'O que acontece se dois processos concluírem o mesmo formulário sem rotação? Confere o estado '
                        'exigido no UPDATE e créditos.'),
                'T06': ('R18',
                        'Cliente de envio rápido e ZIP',
                        'Verifica que o widget mostra todas as entradas do ZIP misto e todos os links, incluindo '
                        'pedidos concluídos em ordem inversa. Confere o plugin em '
                        'core/styles/all/template/js/jquery.fileupload-ui.js:163, jquery.ui.widget.js, o template, os '
                        'testes de publicação e quick_upload_client.cjs. O teste de navegador é externo à ferramenta.'),
                'T09': ('B082 de ebb33d5',
                        'Ficheiro perdido entre pedidos',
                        'Verifica se a imagem desaparecida ou vazia entre o envio e a confirmação pode ainda ser '
                        'publicada ou creditada. Inspeciona core/image/image.php::publish_upload sob o bloqueio, '
                        'core/upload.php, o formulário, as notificações, a reposição do ficheiro e o lote misto. Corre '
                        'os dois casos novos de test_publication.py.'),
                'T11': ('B247 de b5370f8',
                        'Avisos de quota no cliente',
                        'O phpBB emite JSON com MESSAGE_TEXT nas recusas por quota do álbum ou do membro. Confere se o '
                        'cliente continua a mostrar Empty file upload result ou se apresenta a explicação ao '
                        'utilizador. Verifica o formato HTML, ordem e erros de ZIP. O teste Chromium é externo à tua '
                        'execução.'),
                'H23': ('B332',
                        'Avisos HTML no cliente',
                        'Verifica entidades e ligações no MESSAGE_TEXT e apresentação como texto. O teste em Chromium '
                        'usa pedidos XHR com respostas controladas.'),
                'H24': ('B082',
                        'Ficheiro perdido antes do commit',
                        'Verifica remoção da foto durante o UPDATE, antes do commit, dados, crédito, repetição e '
                        'limite das garantias com agentes externos.')},
 'idiomas': {'A03': ('B177',
                     'Cache de álbuns e avisos',
                     'Uma leitura concorrente pode repor a árvore antiga depois do commit? Lê core/cache.php e '
                     'core/album/manage.php. Confere os avisos nos seis idiomas.')}}
STATES = ['Resolvida', 'Parcial', 'Persiste', 'Intencional', 'Refutada', 'Inconclusiva']
EXPECTED = {'funcionais': 162,
 'importacao': 32,
 'testes-importacao': 33,
 'limpeza': 22,
 'testes-limpeza': 23,
 'albuns': 46,
 'concursos': 42,
 'envio': 36,
 'rotacao': 46,
 'integracao': 45,
 'imagens-gestao': 44,
 'exif': 9,
 'ci': 4,
 'phpunit': 256,
 'publicacao': 23,
 'idiomas': 9}

def check(ok, error):
    if not ok:
        raise ValueError(error)


# Only the incomplete group changes. Keep every previously reviewed range and test.
SPLIT = {'galeria-testes': ([24, 25, 61, 62, 63, 64, 65, 66], ['R13']),
 'galeria-envios': ([67, 68, 69, 102, 103, 104, 105, 106], ['O09', 'R18']),
 'subscricoes': ([70,
                  71,
                  363,
                  365,
                  366,
                  367,
                  368,
                  377,
                  378,
                  379,
                  380,
                  381,
                  382,
                  383],
                 ['F-033', 'F-043', 'H13', 'H14']),
 'painel': ([369, 370, 371, 372, 373, 374, 375, 376], ['F-012', 'H06'])}
INTEGRATION_TESTS = {'galeria-testes': 9, 'galeria-envios': 24, 'subscricoes': 5, 'painel': 7}
old_files = GROUPS.pop('integracao')
old_fixes = FIXES.pop('integracao')
assert EXPECTED.pop('integracao') == sum(INTEGRATION_TESTS.values())
assert sorted(old_fixes) == sorted(k for ids,keys in SPLIT.values() for k in keys)
for name,(ids,keys) in SPLIT.items():
    GROUPS[name] = old_files if name=='galeria-testes' else []
    FIXES[name] = {k:old_fixes[k] for k in keys}
    EXPECTED[name] = INTEGRATION_TESTS[name]

def guard():
    data = json.loads(subprocess.check_output(['gh','api',f'repos/{REPO}/pulls/3']))
    check(data['head']['repo']['full_name']==REPO and data['user']['login']=='Blackspirits' and
          data['state']=='open' and not data['merged'] and not data.get('auto_merge') and data['base']['sha']==BASE and
          data['head']['sha']==HEAD and (data['changed_files'],data['additions'],data['deletions'])==(119,9136,2349),
          'The review target changed')

def git(*args):
    return subprocess.check_output(['git', *args]).decode('utf-8')

def manifest():
    check(sorted(i for group in GROUPS.values() for i in group)==list(range(1,120)), 'Group partition')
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
    check(counts==expected and len(counts)==119 and len(changes)==11485 and hunks==396,'Incomplete diff')
    result=[]
    for j,(group,path,(minus,plus),lines) in enumerate(blocks,1):
        if group=='galeria-testes':
            parts=[name for name,(ids,keys) in SPLIT.items() if j in ids]
            check(len(parts)==1,'Integration partition')
            group=parts[0]
        span=lambda nums: '-' if not nums else str(nums[0]) if len(nums)==1 else str(nums[0])+'–'+str(nums[-1])
        result.append(dict(id=f'B{j:03}',group=group,path=path,removed=len(minus),added=len(plus),
                           old=span(minus),new=span(plus),diff='\n'.join(lines)))
    check(sum(b['removed'] for b in result)==2349 and sum(b['added'] for b in result)==9136,'Invalid totals')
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
    check(len(fixes)==123 and set(fixes)=={k for v in FIXES.values() for k in v},'Incomplete set of verdicts')
    lines=[f'### [Claude Code · revisão e testes]({run}) · PR #3 · \x60{HEAD[:7]}\x60',
           f'**119 ficheiros, 9 136 linhas adicionadas e 2 349 removidas**. Os 396 trechos entre \x60{BASE[:7]}\x60 e \x60{HEAD[:7]}\x60 foram divididos em {len(blocks)} blocos. Cada grupo declarou ter avaliado todas as linhas e deu uma conclusão por bloco. Esta verificação de cobertura não garante ausência de falhas.',
           '### Possíveis regressões e outros pontos a confirmar']
    lines.extend(['- '+s for s in issues] or ['Sem problema adicional assinalado pelos revisores.'])
    for prefix,title,link in [('F','44 pontos originais','2#issuecomment-8093050260'),('O','18 observações anteriores','3#issuecomment-8146133027'),('R','Riscos anteriores e cenários adicionais','3#issuecomment-8147582819'),('A','Outros pontos de 984139d','3#issuecomment-8148833412'),('T','Verificações adicionais e alterações mais recentes','3#issuecomment-8153077570'),('H','26 hipóteses e lacunas de 3807111','3#issuecomment-8153570502')]:
        lines.extend(['### ['+title+']('+pr+link+')','\n'.join(fixes[k] for k in sorted(fixes) if k.startswith(prefix))])
    lines.extend(['### Ensaios iniciados por Claude Code',
           'Os conjuntos de testes em Linux podem sobrepor-se. Os primeiros [15 grupos validados](https://github.com/Blackspirits/phpbbgallery/actions/runs/52362469956) foram mantidos. Os 38 blocos e 45 testes de integração foram repartidos pelos [quatro grupos finais]('+run+'). A referência a Windows e a outras bases de dados vem do [CI separado](https://github.com/Blackspirits/phpbbgallery/actions/runs/52361653229).',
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
        appendix='\n\nAs conclusões individuais estão nos [15 grupos anteriores](https://github.com/Blackspirits/phpbbgallery/actions/runs/52362469956) e nos [quatro grupos finais]('+run+').\n\n'+'\n'.join(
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
