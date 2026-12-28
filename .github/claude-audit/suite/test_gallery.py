"""Regression checks using the actual upload, edit, UCP and EXIF pages."""

import json
from pathlib import Path
import tempfile
import time
import unittest

from PIL import Image

from lab import fresh, install, jpeg
from web import confirm, new_contest


class GalleryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.template = install(Path(temp.name))

    def forum(self, contest=False):
        board = fresh(self.template)
        f = board.__enter__()
        self.addCleanup(board.__exit__, None, None, None)
        if contest:
            album = new_contest(f, int(time.time()) + 86400)
        else:
            album = f.album()
            f.role(album)
        return f, album

    def test_edit_validation_and_saved_file(self):
        f, album = self.forum()
        f.config('allow_rotate', 1)
        f.config('max_height', 1024)
        f.login()
        f.upload(album, 'wide.jpg', jpeg((1200, 900)))
        key, filename, title, size = f.sql(
            'SELECT image_id,image_filename,image_name,filesize_upload FROM g_gallery_images').fetchone()
        original = f.source / filename
        data = original.read_bytes()

        def edit(angle, **values):
            page = f.visit(f'app.php/gallery/image/{key}/edit')
            form = next(x for x in page.forms if 'rotate[0]' in x.fields)
            response = f.submit(form, **{'rotate[0]': str(angle), 'submit': 'Submit', **values})
            self.assertEqual(f.status, 200)
            return response

        for angle, values in ((180, {'image_name[0]': ''}), (90, {})):
            with self.subTest(angle=angle):
                doc = edit(angle, **values)
                self.assertEqual(data, original.read_bytes())
                self.assertTrue(doc.xpath('//form[@id="postform"]'))
                self.assertEqual(f.sql(
                    'SELECT image_name,filesize_upload FROM g_gallery_images WHERE image_id=?', key
                ).fetchone(), (title, size))
        edit(180)
        self.assertNotEqual(data, original.read_bytes())
        with Image.open(original) as photo:
            self.assertEqual(photo.size, (1200, 900))
        self.assertEqual(f.value('SELECT filesize_upload FROM g_gallery_images WHERE image_id=?', key),
                         original.stat().st_size)

    def test_failed_write_preserves_the_original_and_title(self):
        f, album = self.forum()
        f.config('allow_rotate', 1)
        key, path = f.photo(album, 'Original')
        original = path.read_bytes()
        files = set(f.source.iterdir())
        f.login()
        mode = f.source.stat().st_mode
        form = f.visit(f'app.php/gallery/image/{key}/edit').get_element_by_id('postform')
        try:
            f.source.chmod(0o555)
            doc = f.submit(form, **{'rotate[0]': '180', 'image_name[0]': 'Changed', 'submit': 'Submit'})
            self.assertEqual(f.status, 200)
        finally:
            f.source.chmod(mode)
        self.assertEqual(f.value('SELECT image_name FROM g_gallery_images WHERE image_id=?', key), 'Original')
        self.assertEqual(original, path.read_bytes())
        self.assertEqual(files, set(f.source.iterdir()))
        self.assertIn('write access', doc.text_content())

    def test_resize_narrow_photo(self):
        f, album = self.forum()
        f.login()
        _, files = f.upload(album, 'narrow.jpg', jpeg((1, 3200)), quick=True)
        self.assertEqual(len(files), 1)
        name = f.value('SELECT image_filename FROM g_gallery_images')
        with Image.open(f.source / name) as saved:
            self.assertEqual(saved.size, (1, 1024))

    def test_quick_upload_preference_and_resized_bytes(self):
        f, album = self.forum()
        f.config('allow_comments', 1)
        f.config('comment_user_control', 1)
        f.login()
        page = f.visit('ucp.php?i=-phpbbgallery-core-ucp-settings_module&mode=manage')
        f.submit(next(x for x in page.forms if 'allow_comments' in x.fields), allow_comments='0', submit='Submit')
        initial, files = f.upload(album, 'quick.jpg', jpeg((1550, 850)), quick=True)
        self.assertEqual(f.value('SELECT count(*) FROM g_gallery_images'), 1)
        name, size, allowed = f.sql(
            'SELECT image_filename,filesize_upload,image_allow_comments FROM g_gallery_images').fetchone()
        with self.subTest('response'):
            self.assertEqual(len(files), 1)
            self.assertTrue(files[0].get('url'))
        with self.subTest('default'):
            self.assertFalse(initial)
            self.assertEqual(allowed, 0)
        with self.subTest('resize'):
            with Image.open(f.source / name) as resized:
                self.assertEqual(resized.size[0], 1280)
            self.assertEqual(size, (f.source / name).stat().st_size)
        f.upload(album, 'normal.jpg', jpeg())
        self.assertEqual(f.value('SELECT count(*) FROM g_gallery_images WHERE image_allow_comments=0'), 2)

    def test_stats_repair_incorrect_nonzero_size(self):
        f, album = self.forum()
        key, path = f.photo(album)
        f.sql('UPDATE g_gallery_images SET filesize_upload=17 WHERE image_id=?', key)
        f.login(acp=True)
        form = f.acp('core', 'overview').get_element_by_id('action_stats_form')
        doc = f.submit(form, action_stats='Run')
        if doc.xpath('//input[@name="confirm"]'):
            confirm(f, doc)
        self.assertEqual(f.status, 200)
        self.assertEqual(f.value('SELECT filesize_upload FROM g_gallery_images WHERE image_id=?', key),
                         path.stat().st_size)

    def test_upload_window(self):
        f, album = self.forum(contest=True)
        f.login()
        for quick in (False, True):
            f.upload(album, 'early.jpg', jpeg(), quick=quick)
            self.assertLess(f.status, 500)
            self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_images'), 0)
        f.sql('UPDATE g_gallery_contests SET contest_start=?', int(time.time()) - 60)
        f.purge()
        f.upload(album, 'open.jpg', jpeg(), quick=True)
        self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_images WHERE image_status=1'), 1)
        f.sql('UPDATE g_gallery_contests SET contest_start=?', int(time.time()) - 90000)
        f.purge()
        f.upload(album, 'late.jpg', jpeg())
        self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_images'), 1)

    def test_accessible_subscription_pages(self):
        f, album = self.forum()
        f.sql('INSERT INTO g_gallery_watch (album_id,user_id) VALUES(?,2)', album)
        ids = []
        for n in range(16):
            key, _ = f.photo(album, f'Photo{n}')
            ids.append(str(key))
            f.sql('INSERT INTO g_gallery_watch (image_id,user_id) VALUES(?,2)', key)
        f.login()
        page = f.visit('ucp.php?i=-phpbbgallery-core-ucp-main_module&mode=manage_subscriptions')
        boxes = '//input[@name="image_id_ary[]"]'
        self.assertEqual(page.xpath(boxes + '/@value'), ids[:15])
        with self.subTest('labels'):
            self.assertTrue(page.xpath('//input[@name="album_id_ary[]"]/@aria-label'))
            labels = page.xpath(boxes + '/@aria-label')
            self.assertEqual(len(set(labels)), 15)
            self.assertTrue(all(f'Photo{n}' in label for n, label in enumerate(labels)))
        links = page.xpath('//a[contains(@href,"start=15")]/@href')
        self.assertTrue(links)
        self.assertEqual(f.visit(links[0]).xpath(boxes + '/@value'), ids[15:])

    def test_exif_visibility_and_jpeg_extension(self):
        f, album = self.forum()
        f.login()
        data = jpeg(exif=True)
        for suffix in ('jpg', 'jpeg'):
            f.upload(album, 'lens.' + suffix, data)
            key = f.value('SELECT MAX(image_id) FROM g_gallery_images')
            for state in (0, 1):
                with self.subTest(suffix=suffix, default=state):
                    f.sql('UPDATE g_gallery_users SET user_viewexif=? WHERE user_id=2', state)
                    page = f.visit(f'app.php/gallery/image/{key}')
                    block = page.get_element_by_id('exif_data_fieldset')
                    self.assertIn('TestLens', block.text_content())
                    self.assertTrue(block.xpath('summary'))
                    self.assertEqual('open' in block.attrib, bool(state))

    def test_exif_cache_survives_resize_and_reads_legacy_metadata(self):
        f, album = self.forum()
        f.login()
        f.upload(album, 'resized.jpeg', jpeg((1800, 900), exif=True))
        key, status, data = f.sql('SELECT image_id,image_has_exif,image_exif_data FROM g_gallery_images').fetchone()
        self.assertEqual(status, 3)
        with self.subTest('new metadata'):
            self.assertEqual(json.loads(data)['IFD0']['Model'], 'TestLens')

        # On older boards the original EXIF may only exist in the database.
        model = 'Câmara "A"; B'
        legacy = ('a:2:{s:4:"IFD0";a:1:{s:5:"Model";s:%d:"%s";}'
                  's:4:"EXIF";a:2:{s:15:"ISOSpeedRatings";i:400;s:7:"FNumber";s:5:"28/10";}}'
                  % (len(model.encode()), model))
        for value in (legacy, legacy[:-2], legacy + 'trailing', '{"EXIF":{"FNumber":"invalid"}}', ''):
            with self.subTest(cache=value):
                f.sql('UPDATE g_gallery_images SET image_exif_data=? WHERE image_id=?', value, key)
                page = f.visit(f'app.php/gallery/image/{key}')
                self.assertEqual(f.status, 200)
                if value == legacy:
                    details = page.get_element_by_id('exif_data_fieldset').text_content()
                    self.assertIn(model, details)
                    self.assertIn('400', details)
                    self.assertIn('F/2.8', details)
                else:
                    self.assertFalse(page.xpath('//*[@id="exif_data_fieldset"]'))
                self.assertEqual(f.value('SELECT image_exif_data FROM g_gallery_images'), value)
