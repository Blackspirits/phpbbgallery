"""Interrupt real SQLite imports at the transaction and filesystem boundaries."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import RemoteDisconnected
from pathlib import Path
import socket
import tempfile
import unittest

from lab import Forum, fresh, image, install, server
from test_import import redirect
from web import import_form, queue


class RecoveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.template = install(Path(temp.name))
        # Change only the disposable board's DB driver. The first commit with
        # an imported photo succeeds, then the request exits without returning.
        driver = cls.template / 'phpbb/db/driver/sqlite3.php'
        source = driver.read_text()
        marker = "return $this->dbo->exec('COMMIT');"
        if source.count(marker) != 1:
            raise RuntimeError('Unexpected phpBB SQLite commit implementation')
        driver.write_text(source.replace(marker, """
            $ok = $this->dbo->exec('COMMIT');
            $stop = dirname(__DIR__, 3) . '/stop-after-commit';
            if ($ok && is_file($stop) && $this->dbo->querySingle('SELECT COUNT(*) FROM g_gallery_images'))
            {
                $signal = file_get_contents($stop);
                unlink($stop);
                if ($signal === 'lost-reply')
                {
                    return false;
                }
                exit;
            }
            return $ok;
        """))

    def setUp(self):
        self.f = self.enterContext(fresh(self.template, debug=True))
        self.f.role(system=-2)
        self.f.login(acp=True)

    def counts(self, total):
        f = self.f
        self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_images'), total)
        self.assertEqual(f.value('SELECT user_images FROM g_gallery_users WHERE user_id=2'), total)
        self.assertEqual(f.value('SELECT album_images FROM g_gallery_albums'), total)
        self.assertEqual(int(f.value("SELECT config_value FROM g_config WHERE config_name='phpbb_gallery_num_images'")), total)

    def interrupt(self, names, signal='exit', numbered=False):
        f = self.f
        for name in names:
            image(f.inbox / name)
        if numbered:
            doc = f.submit(import_form(f), **{'images[]': names, 'users_pega': '1',
                           'image_name': 'Photo {NUM}', 'image_num': '7', 'submit': 'Submit'})
            link = redirect(doc)
        else:
            link, _ = queue(f, import_form(f), names)
        progress, = f.inbox.glob('*.json')
        initial = progress.read_bytes()
        stop = f.board / 'stop-after-commit'
        stop.write_text(signal)
        response = f.request(link).read()
        if signal == 'lost-reply':
            self.assertIn(b'Reload this page', response)
            self.assertNotIn(b'Could not save the import', response)
        self.assertFalse(stop.exists())
        self.assertEqual(progress.read_bytes(), initial)
        self.assertTrue(all((f.inbox / name).is_file() for name in names))
        self.counts(min(10, len(names)))
        return link

    def test_completed_batch_is_not_inserted_twice(self):
        f = self.f
        link = self.interrupt(['single.jpg'])
        saved = set(f.source.iterdir())
        doc = f.visit(link)
        self.counts(1)
        self.assertEqual(set(f.source.iterdir()), saved)
        self.assertEqual(f.status, 200)
        self.assertIsNone(redirect(doc))
        self.assertFalse(doc.xpath('//*[contains(@class,"errorbox")]'))
        self.assertFalse((f.inbox / 'single.jpg').exists())
        self.assertEqual(list(f.inbox.glob('*.json')), [])
        self.assertIn('could not be found', f.visit(link).text_content())
        self.counts(1)
        self.assertEqual(f.value("SELECT COUNT(*) FROM g_config_text WHERE config_name LIKE 'phpbbgallery_import_%'"), 0)

    def test_resume_uses_existing_next_batch_and_preserves_a_replacement(self):
        f = self.f
        names = [f'photo{i}.jpg' for i in range(11)]
        link = self.interrupt(names, numbered=True)
        pending = set(f.inbox.glob('*.json'))
        self.assertEqual(len(pending), 2)
        replaced = f.inbox / names[0]
        image(replaced, 'blue')
        replacement = replaced.read_bytes()
        second = redirect(f.visit(link))
        self.counts(10)
        self.assertIsNotNone(second)
        remaining, = f.inbox.glob('*.json')
        self.assertIn(remaining, pending)
        self.assertIn(remaining.stem, second)
        self.assertEqual(replaced.read_bytes(), replacement)
        self.assertFalse(any((f.inbox / name).exists() for name in names[1:10]))
        f.visit(second)
        self.counts(11)
        titles = [r[0] for r in f.sql('SELECT image_name FROM g_gallery_images ORDER BY image_id')]
        self.assertEqual(titles, [f'Photo {n}' for n in range(7, 18)])
        self.assertEqual(replaced.read_bytes(), replacement)
        self.assertEqual(list(f.inbox.glob('*.json')), [])
        self.assertEqual(f.value("SELECT COUNT(*) FROM g_config_text WHERE config_name LIKE 'phpbbgallery_import_%'"), 0)

    def test_lost_commit_reply_preserves_the_saved_photos_and_next_batch(self):
        f = self.f
        names = [f'photo{i}.jpg' for i in range(11)]
        link = self.interrupt(names, signal='lost-reply', numbered=True)
        saved = [f.source / row[0] for row in f.sql('SELECT image_filename FROM g_gallery_images')]
        self.assertTrue(all(path.is_file() for path in saved))
        self.assertEqual(len(list(f.inbox.glob('*.json'))), 2)
        second = redirect(f.visit(link))
        self.counts(10)
        self.assertTrue(second)
        f.visit(second)
        self.counts(11)
        titles = [r[0] for r in f.sql('SELECT image_name FROM g_gallery_images ORDER BY image_id')]
        self.assertEqual(titles, [f'Photo {n}' for n in range(7, 18)])
        self.assertTrue(all(path.is_file() for path in saved))
        self.assertEqual(list(f.inbox.glob('*.json')), [])
        self.assertFalse(any((f.inbox / name).exists() for name in names))

    def test_unavailable_receipt_rolls_back_before_consuming_files(self):
        f = self.f
        original = f.inbox / 'photo.jpg'
        image(original)
        before = set(f.source.iterdir())
        link, _ = queue(f, import_form(f), [original.name])
        f.sql("""CREATE TRIGGER reject_receipt BEFORE INSERT ON g_config_text
                 WHEN NEW.config_name LIKE 'phpbbgallery_import_%' AND NEW.config_value NOT LIKE 'pending:%'
                 BEGIN SELECT RAISE(FAIL, 'refuse'); END""")
        doc = f.visit(link)
        self.assertTrue(doc.xpath('//*[contains(@class,"errorbox")]'))
        self.counts(0)
        self.assertTrue(original.exists())
        self.assertEqual(set(f.source.iterdir()), before)
        f.sql('DROP TRIGGER reject_receipt')
        f.visit(link)
        self.counts(1)

    def test_resume_legacy_batch_as_data(self):
        f = self.f
        names = ["Tom's & friends.jpg", 'café.jpg'] + [f'old{i}.jpg' for i in range(9)]
        for name in names:
            image(f.inbox / name)
        link, _ = queue(f, import_form(f), names)
        progress, = f.inbox.glob('*.json')
        album = f.value('SELECT album_id FROM g_gallery_albums')
        token = hashlib.md5(b'1700000000').hexdigest()
        link = link.replace(progress.stem, token)
        progress.unlink()
        progress = f.inbox / (token + '.php')
        errors = f.inbox / (token + '_errors.php')
        errors.write_text('Previous error <sample>')
        legacy_name = f.inbox / 'caf\udce9.jpg'
        image(legacy_name)
        entries = ''.join("\t'" + name.replace("'", '{' + token + '}') + "',\n" for name in names)
        legacy = """<?php

if (!defined('IN_PHPBB'))
{
	exit;
}

$album_id = %d;
$start_time = 1700000000;
$num_offset = 7;
$done_images = 10;
$todo_images = 11;
$image_name = 'Photo {NUM} ';
$filename = false;
$user_data = array(
	'user_id'		=> 2,
	'username'		=> 'admin ',
	'user_colour'	=> '',
);
$images = array(
%s);

?>""" % (album, entries)
        # Reject anything outside the 3.4.3 writer's literal format.
        progress.write_text(legacy.replace('$album_id', 'exit; $album_id'))
        self.assertTrue(f.visit(link).xpath('//*[contains(@class,"errorbox")]'))
        self.counts(0)
        self.assertTrue(errors.exists())
        progress.write_text(legacy)
        # Ambiguous labels must not lead to either variant being removed.
        self.assertTrue(f.visit(link).xpath('//*[contains(@class,"errorbox")]'))
        self.counts(0)
        self.assertTrue(legacy_name.exists())
        (f.inbox / 'café.jpg').unlink()
        second = redirect(f.visit(link))
        self.assertTrue(second)
        self.counts(10)
        self.assertFalse(progress.exists() or errors.exists())
        doc = f.visit(second)
        self.assertIn('Previous error <sample>', doc.text_content())
        self.assertIn('20 images', doc.text_content())
        self.assertFalse(legacy_name.exists())
        self.counts(11)
        self.assertEqual([r[0] for r in f.sql('SELECT image_name FROM g_gallery_images ORDER BY image_id')],
                         [f'Photo {n}' for n in range(17, 28)])
        self.assertFalse(list(f.inbox.glob('*.json')))
        self.assertFalse(any((f.inbox / name).exists() for name in names))

    def test_exit_during_transaction_reclaims_staged_files_on_retry(self):
        f = self.f
        names = [f'photo{i}.jpg' for i in range(11)]
        for name in names:
            image(f.inbox / name)
        link, _ = queue(f, import_form(f), names)
        first, = f.inbox.glob('*.json')
        existing = set(f.source.iterdir())
        driver = f.board / 'phpbb/db/driver/sqlite3.php'
        source = driver.read_text()
        marker = '$this->last_query_text = $query;'
        driver.write_text(source.replace(marker, marker + """
            if (str_contains($query, 'gallery_images') && str_starts_with($query, 'INSERT')) {
                posix_kill(getmypid(), 9);
            }
        """))
        # SIGKILL the extra disposable PHP process. Even a shutdown handler
        # cannot run, so SQLite rolls back the transaction on connection loss.
        def interrupted_request():
            with server(f.board, debug=True) as (base, logs):
                other = Forum(f.board, base, logs)
                self.addCleanup(other.db.close)
                for cookie in f.cookies.cookiejar:
                    other.cookies.cookiejar.set_cookie(cookie)
                with self.assertRaises(RemoteDisconnected):
                    other.request(link)

        interrupted_request()
        driver.write_text(source)
        self.counts(0)
        self.assertEqual(len(set(f.source.iterdir()) - existing), 10)
        self.assertEqual(len(list(f.inbox.glob('*.json'))), 2)
        self.assertTrue(first.exists())
        self.assertTrue(all((f.inbox / name).is_file() for name in names))
        # Kill a second worker during recovery itself. The pending marker
        # must still identify the first worker's photos and next checkpoint.
        module = f.board / 'ext/phpbbgallery/acpimport/acp/main_module.php'
        code = module.read_text()
        module.write_text(code + """
            function unlink($path) {
                if (str_ends_with($path, '.json')) {
                    posix_kill(getmypid(), 9);
                }
                return \\unlink($path);
            }
        """)
        interrupted_request()
        module.write_text(code)
        self.counts(0)
        self.assertTrue(first.exists())
        second = redirect(f.visit(link))
        self.assertTrue(second)
        f.visit(second)
        self.counts(11)
        self.assertFalse(list(f.inbox.glob('*.json')))
        saved = {f.source / r[0] for r in f.sql('SELECT image_filename FROM g_gallery_images')}
        self.assertEqual(set(f.source.iterdir()) - existing, saved)
        self.assertEqual(f.value("SELECT COUNT(*) FROM g_config_text WHERE config_name LIKE 'phpbbgallery_import_%'"), 0)

    def test_open_handle_after_another_request_consumes_the_file(self):
        self.overlapping_requests('before-lock')

    def test_database_fences_two_writers_when_file_lock_is_ineffective(self):
        self.overlapping_requests('before-transaction')

    def overlapping_requests(self, pause_at):
        f = self.f
        names = [f'photo{i}.jpg' for i in range(11)]
        for name in names:
            image(f.inbox / name)
        link, _ = queue(f, import_form(f), names)
        existing = set(f.source.iterdir())
        # Instrument only this disposable board. Pause the first request with
        # an open handle, or after all ten files are staged without a lock.
        module = f.board / 'ext/phpbbgallery/acpimport/acp/main_module.php'
        driver = f.board / 'phpbb/db/driver/sqlite3.php'
        with socket.socket() as gate:
            gate.bind(('127.0.0.1', 0))
            gate.listen()
            gate.settimeout(15)
            wait = f"""
                $gate = stream_socket_client('tcp://127.0.0.1:{gate.getsockname()[1]}');
                stream_set_timeout($gate, 20);
                fread($gate, 1);
                fclose($gate);
            """
            marker = f.board / 'pause-once'
            marker.write_text(pause_at)
            module.write_text(module.read_text() + f"""
                function flock($fp, $op, &$busy) {{
                    $marker = '{marker}';
                    if (is_file($marker)) {{
                        $pause = file_get_contents($marker);
                        unlink($marker);
                        if ($pause === 'before-transaction') {{
                            $GLOBALS['pause_import'] = true;
                            return true;
                        }}
                        {wait}
                    }}
                    return \\flock($fp, $op, $busy);
                }}
            """)
            begin = "return $this->dbo->exec('BEGIN IMMEDIATE');"
            driver.write_text(driver.read_text().replace(begin, f"""
                if (!empty($GLOBALS['pause_import'])) {{
                    unset($GLOBALS['pause_import']);
                    {wait}
                }}
            """ + begin))
            with server(f.board, debug=True) as (base, logs), ThreadPoolExecutor(max_workers=1) as pool:
                other = Forum(f.board, base, logs)
                self.addCleanup(other.db.close)
                for cookie in f.cookies.cookiejar:
                    other.cookies.cookiejar.set_cookie(cookie)
                first = pool.submit(other.visit, link)
                channel, _ = gate.accept()
                with channel:
                    self.counts(0)
                    staged = 10 if pause_at == 'before-transaction' else 0
                    self.assertEqual(len(set(f.source.iterdir()) - existing), staged)
                    second = redirect(f.visit(link))
                    self.assertTrue(second)
                    self.assertFalse(first.done())
                stale = first.result()
                self.assertEqual(other.status, 200)
                self.assertTrue(stale.xpath('//*[contains(@class,"errorbox")]'))
                if pause_at == 'before-lock':
                    self.assertIn('could not be found', stale.text_content())
        self.counts(10)
        self.assertEqual(len(list(f.inbox.glob('*.json'))), 1)
        f.visit(second)
        self.counts(11)
        saved = {f.source / row[0] for row in f.sql('SELECT image_filename FROM g_gallery_images')}
        self.assertEqual(set(f.source.iterdir()) - existing, saved)
        self.assertFalse(list(f.inbox.glob('*.json')))
        self.assertEqual(f.value("SELECT COUNT(*) FROM g_config_text WHERE config_name LIKE 'phpbbgallery_import_%'"), 0)
