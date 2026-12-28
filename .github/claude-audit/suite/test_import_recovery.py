"""Simulate request termination after SQLite commits, before Gallery can clean up."""
from pathlib import Path
import tempfile
import unittest

from lab import fresh, image, install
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
        f.request(link).read()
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
        link = self.interrupt(names, signal='lost-reply')
        saved = [f.source / row[0] for row in f.sql('SELECT image_filename FROM g_gallery_images')]
        self.assertTrue(all(path.is_file() for path in saved))
        self.assertEqual(len(list(f.inbox.glob('*.json'))), 2)
        second = redirect(f.visit(link))
        self.counts(10)
        self.assertTrue(second)
        f.visit(second)
        self.counts(11)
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
                 WHEN NEW.config_name LIKE 'phpbbgallery_import_%'
                 BEGIN SELECT RAISE(FAIL, 'refuse'); END""")
        doc = f.visit(link)
        self.assertTrue(doc.xpath('//*[contains(@class,"errorbox")]'))
        self.counts(0)
        self.assertTrue(original.exists())
        self.assertEqual(set(f.source.iterdir()), before)
        f.sql('DROP TRIGGER reject_receipt')
        f.visit(link)
        self.counts(1)
