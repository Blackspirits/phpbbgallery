"""Submit real phpBB forms. Only fixtures and observations use SQLite directly."""
import os
import re
import time
from urllib.parse import urljoin, urlsplit

from lxml import html
from PIL import Image

from lab import image, jpeg


def yes(value):
    return 'sim' if value else 'não'


def require(condition):
    if not condition:
        raise RuntimeError('Missing precondition for observation')


def colour(path):
    with Image.open(path) as im:
        r, g, b = im.getpixel((5, 5))
    return max(zip((r, g, b), ('vermelho', 'verde', 'azul')))[1]


def choices(form, key):
    return form.xpath(f'.//select[@id="{key}"]/option/@value')


def confirm(f, doc, accept=True):
    form = next(x for x in doc.forms if x.xpath('.//input[@name="confirm"]'))
    name = 'confirm' if accept else 'cancel'
    value = form.xpath(f'.//input[@name="{name}"]/@value')[0]
    return f.submit(form, **{name: value})


def import_form(f):
    return f.acp('acpimport', 'import_images').get_element_by_id('acp_gallery')


def queue(f, form, files, username='admin', wait=True):
    require(set(files) <= set(choices(form, 'images')))
    values = {'images[]': files, 'username': username, 'users_pega': '1',
              'filename': 'filename', 'submit': 'Submit'}
    if wait:
        time.sleep(1.05)
    doc = f.visit(form.action, {**dict(form.form_values()), **values})
    refresh = doc.xpath('//meta[translate(@http-equiv,"REFSH","refsh")="refresh"]/@content')
    link = None
    if refresh:
        loc = urlsplit(urljoin(doc.base_url, re.split('url=', refresh[0], flags=re.I)[1].strip()))
        require(loc.path.endswith("/adm/index.php") and "import_schema=" in loc.query)
        link = "adm/index.php?" + loc.query
    return link, 'successfully created' in doc.text_content()


def batch(f):
    f.role(system=-2)
    f.login(acp=True)
    names = ['a-red.jpg', 'b-blue.jpg', 'férias.jpg']
    for name, color in zip(names, ('red', 'blue', 'green')):
        image(f.inbox / name, color, (1500, 800))
    link, _ = queue(f, import_form(f), names)
    require(link)
    f.visit(link)
    rows = f.sql('SELECT image_id,image_filename,image_user_id FROM g_gallery_images ORDER BY image_id').fetchall()
    require(len(rows) >= 2)
    paths = [f.source / row[1] for row in rows]
    colours = [colour(p) for p in paths]
    kept = [n for n in names if (f.inbox / n).exists()]
    yield 'batch', f'ACP com redução, vermelho e azul. Cores gravadas {colours[:2]}, originais ASCII restantes {len(set(kept) & set(names[:2]))}.'
    yield 'utf8', f'Importação de férias.jpg selecionada no ACP. Permaneceu na pasta de entrada? {yes(names[2] in kept)}. Cores gravadas {colours}.'
    key, path = rows[0][0], paths[0]
    before = Image.open(path).size
    form = next(x for x in f.visit(f'app.php/gallery/image/{key}/edit').forms if 'rotate[0]' in x.fields)
    require('rotate[0]' in form.fields)
    doc = f.submit(form, **{'image_name[0]': '', 'rotate[0]': '90', 'submit': 'Submit'})
    error = bool(doc.xpath('//*[contains(@class,"error")]//text()'))
    saved = f.value('SELECT image_name FROM g_gallery_images WHERE image_id=?', key)
    yield 'invalid_edit', f'Título vazio, rotação de 90°. Erro visível? {yes(error)}. Título anterior mantido? {yes(saved)}. Dimensões {before} → {Image.open(path).size}.'
    for name in ('foo.jpg', 'Foo.jpg'):
        image(f.inbox / name)
    offered = choices(import_form(f), 'images')
    yield 'case', f'foo.jpg e Foo.jpg no disco. Opções no ACP {len(set(offered) & {"foo.jpg", "Foo.jpg"})} de 2.'


def mixed(f):
    f.role(system=-2)
    f.login(acp=True)
    names = ['available.jpg', 'missing.jpg', 'another.jpg']
    for name in names:
        image(f.inbox / name)
    link, _ = queue(f, import_form(f), names)
    require(link)
    (f.inbox / 'missing.jpg').unlink()
    f.visit(link)
    require(f.status == 200)
    saved = f.value('SELECT COUNT(*) FROM g_gallery_images')
    total = f.value("SELECT config_value FROM g_config WHERE config_name='phpbb_gallery_num_images'")
    member = f.value('SELECT user_images FROM g_gallery_users WHERE user_id=2')
    yield 'attempts', f'3 selecionadas, 1 removida antes da execução, {saved} gravadas, contador global {total}, do administrador {member}.'


def unknown(f):
    # A rejected username must not suppress independent import and edit checks.
    f.role(system=-2)
    f.login(acp=True)
    name = 'unknown.jpg'
    image(f.inbox / name)
    link, _ = queue(f, import_form(f), [name], 'unknown-gallery-member')
    if link:
        f.visit(link)
    ids = [row[0] for row in f.sql('SELECT image_user_id FROM g_gallery_images')]
    yield 'unknown', f'Autor inexistente. HTTP {f.status}, fila criada? {yes(link)}. IDs gravados {ids} (admin = 2). Original presente? {yes((f.inbox / name).is_file())}.'


def recover(f):
    for name in ('ok.jpg', 'fail.jpg', 'existing.jpg'):
        image(f.source / name)
    (f.inbox / 'fail.jpg').mkdir()
    target = f.inbox / 'existing.jpg'
    image(target, 'blue')
    results = []
    for accept in (False, True):
        form = f.acp('acpcleanup', 'cleanup', '&check_mode=entry').get_element_by_id('acp_gallery')
        files = choices(form, 'entry')
        require({'ok.jpg', 'fail.jpg', 'existing.jpg'} <= set(files))
        doc = f.submit(form, **{'entry[]': files, 'move_to_import': '1', 'delete': 'Delete'})
        confirm(f, doc, accept)
        results.append(f'HTTP {f.status}, origem da cópia falhada existe? {yes((f.source / "fail.jpg").is_file())}, destino {colour(target)}')
    return 'Cancelar ' + results[0] + '. Confirmar ' + results[1] + '.'


def cleanup(f):
    f.login(acp=True)
    yield 'recovery', recover(f)
    parent = f.album('Parent', right=4)
    f.album('Child', parent=parent, left=2, right=3)
    key, path = f.photo(parent, 'ParentPhoto')
    f.purge()
    form = f.acp('core', 'manage', f'&action=delete&a={parent}').get_element_by_id('acp_gallery')
    require(path.exists() and not form.xpath('.//select[@name="subalbums_to_id"]/option[not(@disabled)]'))
    values = dict(form.form_values())
    require(values.get('action_images') == 'delete')
    for keyname in ('images_to_id', 'subalbums_to_id'):
        values.pop(keyname, None)
    time.sleep(1.05)
    doc = f.visit(form.action, {**values, 'action_subalbums': 'move', 'update': 'Submit'})
    error = bool(doc.xpath('//*[contains(@class,"errorbox")]'))
    album = f.value('SELECT COUNT(*) FROM g_gallery_albums WHERE album_id=?', parent)
    row = f.value('SELECT COUNT(*) FROM g_gallery_images WHERE image_id=?', key)
    yield 'parent', f'Mover filhos sem destino, apagar fotos por omissão. Erro? {yes(error)}. Restam {album} álbum pai e {row} registo de foto. Ficheiro presente? {yes(path.exists())}.'


def debug(f):
    f.login(acp=True)
    require(f.value('SELECT COUNT(*) FROM g_gallery_albums') == 0)
    form = f.acp('core', 'overview').get_element_by_id('action_personals_form')
    doc = f.submit(form, action_personals='Run')
    if doc.xpath('//input[@name="confirm"]'):
        doc = confirm(f, doc)
    diagnostic = 'array offset' in doc.text_content().lower()
    yield 'empty_sync', f'Ressincronização sem álbuns pessoais em debug, HTTP {f.status}. Aviso de acesso a índice? {yes(diagnostic)}.'
    yield 'debug_recovery', recover(f)


def progress(f):
    f.role(system=-2)
    f.login(acp=True)
    for name, color in [('a-red.jpg', 'red'), ('b-blue.jpg', 'blue')]:
        image(f.inbox / name, color)
    mode = f.inbox.stat().st_mode
    before = set(f.inbox.iterdir())
    try:
        f.inbox.chmod(0o555)
        require(not os.access(f.inbox, os.W_OK))
        link, success = queue(f, import_form(f), ['a-red.jpg'])
        count = len(set(f.inbox.iterdir()) - before)
        yield 'readonly', f'Pasta sem escrita. Sucesso anunciado? {yes(success)}. Redirecionamento? {yes(link)}. Novos ficheiros {count}.'
    finally:
        f.inbox.chmod(mode)
    first, second = import_form(f), import_form(f)
    time.sleep(1.05)
    time.sleep(1.02 - time.time() % 1)
    start = int(time.time())
    one, _ = queue(f, first, ['a-red.jpg'], wait=False)
    two, _ = queue(f, second, ['b-blue.jpg'], wait=False)
    same_second = int(time.time()) == start
    require(one and two)
    created = len(set(f.inbox.iterdir()) - before)
    f.visit(one)
    actual = [colour(f.source / r[0]) for r in f.sql('SELECT image_filename FROM g_gallery_images')]
    yield 'progress', f'Lotes vermelho e azul no mesmo segundo? {yes(same_second)}. {created} ficheiro(s) de progresso. Mesmo URL? {yes(one == two)}. Primeiro URL gravou {actual}.'


def invalid_file(f):
    f.role(system=-2)
    f.login(acp=True)
    image(f.inbox / 'sample.jpg', fmt='PNG')
    before = set(f.source.iterdir())
    link, _ = queue(f, import_form(f), ['sample.jpg'])
    require(link)
    f.visit(link)
    require(f.status == 200)
    extra = [Image.open(p).format for p in set(f.source.iterdir()) - before if p.is_file()]
    count = f.value('SELECT COUNT(*) FROM g_gallery_images')
    yield 'rejected', f'PNG com nome sample.jpg. Entrada preservada? {yes((f.inbox / "sample.jpg").exists())}. Novos ficheiros {extra}, registos {count}.'


def personal(f, orphan):
    f.role(system=-2)
    f.login()
    url = 'ucp.php?i=-phpbbgallery-core-ucp-main_module&mode=manage_albums'
    form = next(x for x in f.visit(url).forms if 'initialise' in x.action)
    f.submit(form, submit=form.xpath('.//input[@name="submit"]/@value')[0])
    album = f.value('SELECT album_id FROM g_gallery_albums WHERE album_user_id=2')
    public, _ = f.photo(f.album(), 'Public')
    f.sql('UPDATE g_gallery_users SET user_images=1 WHERE user_id=2')
    f.config('num_images', 1)
    if orphan:
        f.photo(album, 'Unfinished', status=3)
    link = f.visit(url).xpath('//a[contains(@href,"action=delete")]/@href')[0]
    confirm(f, f.visit(link))
    require(f.value('SELECT COUNT(*) FROM g_gallery_albums WHERE album_id=?', album) == 0)
    count = f.value('SELECT user_images FROM g_gallery_users WHERE user_id=2')
    present = f.value('SELECT COUNT(*) FROM g_gallery_images WHERE image_id=?', public)
    return f'contador 1 → {count}, publicadas fora do álbum {present}'


def administration(f):
    album = f.album()
    f.role(album)
    cat = f.album('Category', kind=0, left=3, right=4)
    f.role(cat)
    key, path = f.photo(album, 'Lost', 99999, 'PastAuthor')
    f.sql('INSERT INTO g_gallery_watch (image_id,user_id) VALUES(?,2)', key)
    f.login(acp=True)
    path.unlink()
    scans = []
    for idx in range(4):
        if idx == 2:
            image(path)
        doc = f.acp('acpcleanup', 'cleanup', '&check_mode=source')
        form = doc.get_element_by_id('acp_gallery')
        flag = f.value('SELECT image_filemissing FROM g_gallery_images WHERE image_id=?', key)
        scans.append(f'{flag}/{int(str(key) in choices(form, "source"))}')
    yield 'missing', f'Indicador na BD/presença na lista em duas pesquisas sem o ficheiro e duas após reposição {scans}.'
    require(str(key) in choices(form, 'author'))
    doc = f.submit(form, **{'author[]': [str(key)], 'new_author': 'admin', 'submit': 'Submit'})
    row = f.sql('SELECT image_user_id,image_username,image_username_clean FROM g_gallery_images WHERE image_id=?', key).fetchone()
    yield 'guest', f'Alteração para admin. ID gravado {row[0]}. Mensagem em inglês indica Guest? {yes("Guest" in doc.text_content())}.'
    doc = f.visit('ucp.php?i=-phpbbgallery-core-ucp-main_module&mode=manage_subscriptions')
    old = doc.xpath('//a[contains(@href,"u=2") and contains(.,"PastAuthor")]')
    yield 'author', f'ID/nome/nome normalizado após mudança para admin {row}. Nome anterior ligado ao novo perfil? {yes(old)}.'
    form = f.acp('core', 'manage', f'&action=delete&a={cat}').get_element_by_id('acp_gallery')
    f.submit(form, update='Submit')
    albums = f.value('SELECT COUNT(*) FROM g_gallery_albums WHERE album_id=?', cat)
    perms = f.value('SELECT COUNT(*) FROM g_gallery_permissions WHERE perm_album_id=?', cat)
    yield 'category', f'Apagar categoria vazia com uma permissão. Restam {albums} categoria(s) e {perms} permissão(ões).'


def subscriptions(f):
    album = f.album()
    f.role(album)
    for i in range(1, 17):
        key, _ = f.photo(album, f'Photo{i}')
        f.sql('INSERT INTO g_gallery_watch (image_id,user_id) VALUES(?,2)', key)
    f.login()
    url = 'ucp.php?i=-phpbbgallery-core-ucp-main_module&mode=manage_subscriptions'
    doc = f.visit(url)
    selector = '//input[@name="image_id_ary[]"]'
    boxes = doc.xpath(selector)
    links = doc.xpath('//a[contains(@href,"start=")]')
    others = f.visit(url + '&start=15').xpath(selector)
    require(boxes)
    yield 'pages', f'16 subscrições. Página inicial {len(boxes)}, ligações de paginação {len(links)}, com start=15 {len(others)}.'
    named = [b for b in boxes if b.get('aria-label') or b.get('aria-labelledby') or b.get('title')
             or b.xpath('ancestor::label') or (b.get('id') and doc.xpath('//label[@for=$id]', id=b.get('id')))]
    yield 'labels', f'HTML recebido no UCP, {len(named)} de {len(boxes)} caixas com label, título ou nome ARIA. Sem leitor de ecrã.'


def uploads(f):
    album = f.album()
    f.role(album)
    f.config('allow_comments', 1)
    f.config('comment_user_control', 1)
    f.login()
    doc = f.visit('ucp.php?i=-phpbbgallery-core-ucp-settings_module&mode=manage')
    form = next(x for x in doc.forms if 'allow_comments' in x.fields)
    f.submit(form, allow_comments='0', submit='Submit')
    setting = f.value('SELECT user_allow_comments FROM g_gallery_users WHERE user_id=2')
    data = jpeg((1550, 850))
    initial, files = f.upload(album, 'quick.jpg', data, quick=True)
    rows = f.sql('SELECT image_filename,filesize_upload,image_allow_comments FROM g_gallery_images').fetchall()
    require(len(rows) == 1 and files)
    distinct = len({r.get('url') for r in files})
    yield 'quick', f'Envio rápido de 1 JPEG. Resposta com {len(files)} entradas, {distinct} URL distinto(s) e {len(rows)} registo na BD.'
    path, size, allowed = rows[0]
    yield 'comments', f'Comentários desativados no UCP. Preferência guardada {setting}, valor do formulário {initial}, imagem criada {allowed}.'
    disk = f.source / path
    yield 'bytes', f'Envio de {len(data)} bytes. Após redução para {Image.open(disk).size}, BD {size} bytes, disco {disk.stat().st_size} bytes.'


def metadata(f):
    album = f.album()
    f.role(album)
    f.login()
    data = jpeg(exif=True)
    formats, states = [], []
    for suffix in ('jpg', 'jpeg'):
        f.upload(album, 'lens.' + suffix, data)
        key, filename, flag = f.sql('SELECT image_id,image_filename,image_has_exif FROM g_gallery_images ORDER BY image_id DESC LIMIT 1').fetchone()
        require(filename.endswith('.' + suffix))
        doc = f.visit(f'app.php/gallery/image/{key}')
        formats.append(f'.{suffix} indicador {flag}, modelo visível? {yes("TestLens" in doc.text_content())}')
        if suffix == 'jpg':
            for value in (0, 1):
                cur = f.sql('UPDATE g_gallery_users SET user_viewexif=? WHERE user_id=2', value)
                require(cur.rowcount == 1)
                doc = f.visit(f'app.php/gallery/image/{key}')
                block = doc.get_element_by_id('exif_data_fieldset')
                states.append(html.tostring(block))
    yield 'suffix', 'Mesmos bytes, ' + ', '.join(formats) + '.'
    yield 'exif', f'Preferência EXIF 0 e 1 no mesmo JPG. HTML do bloco igual? {yes(states[0] == states[1])}. Modelo nos dois? {yes(all(b"TestLens" in s for s in states))}.'


def rotate(f):
    album = f.album()
    f.role(album)
    f.config('allow_rotate', 1)
    f.config('max_height', 1024)
    f.login()
    f.upload(album, 'rotate.jpg', jpeg((1200, 900)))
    key, filename = f.sql('SELECT image_id,image_filename FROM g_gallery_images').fetchone()
    path = f.source / filename
    form = next(x for x in f.visit(f'app.php/gallery/image/{key}/edit').forms if 'rotate[0]' in x.fields)
    before = Image.open(path).size
    f.submit(form, **{'rotate[0]': '90', 'submit': 'Submit'})
    yield 'rotate', f'Altura máxima 1024. Edição válida de 90°, dimensões {before} → {Image.open(path).size}.'


def new_contest(f, start):
    album = f.album('Contest', kind=2)
    cid = f.sql("""INSERT INTO g_gallery_contests
        (contest_album_id,contest_start,contest_rating,contest_end,contest_marked)
        VALUES(?,?,86400,172800,1)""", album, start).lastrowid
    f.sql('UPDATE g_gallery_albums SET album_contest=? WHERE album_id=?', cid, album)
    f.role(album)
    return album


def opening(f):
    now = int(time.time())
    album = new_contest(f, now + 86400)
    f.login()
    counts = []
    for name in ('quick', 'normal', 'open'):
        if name == 'open':
            f.sql('UPDATE g_gallery_contests SET contest_start=?', now - 60)
            f.purge()
        f.upload(album, name + '.jpg', jpeg(), quick=name == 'quick')
        counts.append(f.value('SELECT COUNT(*) FROM g_gallery_images WHERE image_status=1'))
    yield 'opening', f'Totais de fotos aprovadas após envio rápido e normal antes da abertura e outro normal com o concurso aberto {counts}.'


def contest(f):
    now = int(time.time())
    album = new_contest(f, now - 300000)
    for name, points in [('Alpha', 3), ('Beta', 9), ('Gamma', 7)]:
        key, _ = f.photo(album, name, 3, 'Artist')
        f.sql("""UPDATE g_gallery_images SET image_contest=1,image_rate_avg=?,image_rate_points=?,
            image_rates=1 WHERE image_id=?""", points * 100, points, key)
    f.config('album_display', 254)
    f.config('allow_rates', 1)
    f.login(acp=True)
    scores = []
    for _ in range(2):
        doc = f.visit(f'app.php/gallery/album/{album}')
        require(all(name in doc.text_content() for name in ('Alpha', 'Beta', 'Gamma')))
        scores.append(doc.xpath('//a[contains(@href,"#rating")]/text()'))
    yield 'scores', f'Fichas das mesmas três fotos após expirar. Notas na primeira visita {scores[0]} e na segunda {scores[1]}.'
    form = f.acp('core', 'manage', f'&action=edit&a={album}').get_element_by_id('acp_gallery')
    def date(delta):
        return time.strftime('%Y-%m-%d %H:%M', time.gmtime(now + delta))
    f.submit(form, contest_start=date(-300000), contest_rating=date(-86400), contest_end=date(86400), update='Submit')
    marked, end = f.sql('SELECT contest_marked,contest_start+contest_end FROM g_gallery_contests').fetchone()
    ranks = [r[0] for r in f.sql('SELECT image_contest_rank FROM g_gallery_images ORDER BY image_id')]
    yield 'extend', f'Prazo futuro gravado? {yes(end > now)}. Estado após prolongamento {marked}, lugares {ranks}.'


def blank(f):
    f.login(acp=True)
    form = f.acp('core', 'manage', '&action=add').get_element_by_id('acp_gallery')
    year = time.gmtime().tm_year + 1
    doc = f.submit(form, album_name='Agenda', album_type='2', update='Submit',
                   contest_start=f'{year}-07-12 10:00', contest_rating=f'{year}-07-15 10:00', contest_end='')
    log = os.pread(f.logs.fileno(), f.logs.tell(), 0).decode(errors='replace')
    error = 'TypeError' in doc.text_content() + log
    returned = bool(doc.xpath('//form[@id="acp_gallery"]'))
    yield "blank", f"Concurso com fim em branco. HTTP {f.status}, TypeError? {yes(error)}, formulário devolvido? {yes(returned)}."
