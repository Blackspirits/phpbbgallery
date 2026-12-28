"""Regression checks using the actual upload, edit, UCP and EXIF pages."""

import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from lxml import html
from PIL import Image

import lab
from lab import denied_access, fresh, install, jpeg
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

        for angle, values in ((180, {'image_name[0]': ''}), (90, {}), (45, {'image_name[0]': 'Changed'})):
            with self.subTest(angle=angle):
                doc = edit(angle, **values)
                self.assertEqual(data, original.read_bytes())
                self.assertTrue(doc.xpath('//form[@id="postform"]'))
                if angle == 90:
                    self.assertIn('dimension size is too large', doc.text_content())
                if angle == 45:
                    self.assertIn('rotation angle', doc.text_content())
                self.assertEqual(f.sql(
                    'SELECT image_name,filesize_upload FROM g_gallery_images WHERE image_id=?', key
                ).fetchone(), (title, size))
        # A previously accepted photo can also be above the current limits.
        f.config('max_height', 700)
        f.purge()
        self.assertIn('dimension size is too large', edit(270).text_content())
        self.assertEqual(data, original.read_bytes())
        f.config('max_height', 1024)
        f.purge()
        edit(180)
        self.assertNotEqual(data, original.read_bytes())
        with Image.open(original) as photo:
            self.assertEqual(photo.size, (1200, 900))
        self.assertEqual(f.value('SELECT filesize_upload FROM g_gallery_images WHERE image_id=?', key),
                         original.stat().st_size)

    def upload_edit_form(self, f, album, photos):
        form = f.visit(f'app.php/gallery/album/{album}/upload').get_element_by_id('postform')
        response = f.post_upload(form, photos)
        doc = html.fromstring(response.read(), base_url=response.geturl())
        edit = doc.get_element_by_id('postform')
        self.assertEqual(edit.fields.get('mode'), 'upload_edit')
        return edit

    def test_failed_rotation_keeps_only_the_failed_upload_pending(self):
        f, album = self.forum()
        f.config('allow_rotate', 1)
        f.config('max_height', 1024)
        f.login()
        edit = self.upload_edit_form(f, album, [('wide.jpg', jpeg((1200, 900))), ('small.jpg', jpeg())])
        first = f.value("SELECT image_id FROM g_gallery_images WHERE image_name='wide'")
        original = f.source / f.value('SELECT image_filename FROM g_gallery_images WHERE image_id=?', first)
        data = original.read_bytes()
        row = 'SELECT * FROM g_gallery_images WHERE image_id=?'
        before = f.sql(row, first).fetchone()
        doc = f.submit(edit, **{'rotate[0]': '90', 'image_name[0]': 'New name', 'message[0]': 'New description',
                                'rotate[1]': '90', 'image_name[1]': 'Ready', 'submit': 'Submit'})
        self.assertEqual(f.status, 200)
        self.assertIn('dimension size is too large', doc.text_content())
        self.assertEqual(f.sql(row, first).fetchone(), before)
        self.assertEqual(original.read_bytes(), data)
        self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_watch WHERE image_id=?', first), 0)
        saved = f.value("SELECT image_filename FROM g_gallery_images WHERE image_status=1 AND image_name='Ready'")
        with Image.open(f.source / saved) as photo:
            self.assertEqual(photo.size, (320, 480))
        self.assertEqual(f.value('SELECT album_images FROM g_gallery_albums'), 1)
        retry = doc.get_element_by_id('postform')
        self.assertEqual(retry.fields.get('image_name[0]'), 'New name')
        self.assertEqual(retry.fields.get('message[0]'), 'New description')
        self.assertNotIn('image_name[1]', retry.fields)
        for angle in ('-90', '45'):
            doc = f.submit(retry, **{'rotate[0]': angle, 'submit': 'Submit'})
            self.assertIn('rotation angle', doc.text_content())
            self.assertEqual(f.sql(row, first).fetchone(), before)
            self.assertEqual(original.read_bytes(), data)
            retry = doc.get_element_by_id('postform')
        f.config('max_filesize', 1)
        f.purge()
        doc = f.submit(retry, **{'rotate[0]': '180', 'submit': 'Submit'})
        self.assertIn('uploaded file is too large', doc.text_content())
        self.assertEqual(f.sql(row, first).fetchone(), before)
        self.assertEqual(original.read_bytes(), data)
        retry = doc.get_element_by_id('postform')
        f.config('max_filesize', 1048576)
        f.purge()
        f.submit(retry, **{'rotate[0]': '180', 'submit': 'Submit'})
        self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_images WHERE image_status=1'), 2)
        self.assertEqual(f.value('SELECT album_images FROM g_gallery_albums'), 2)
        self.assertEqual(f.value('SELECT user_images FROM g_gallery_users WHERE user_id=2'), 2)
        self.assertEqual(f.value('SELECT image_name FROM g_gallery_images WHERE image_id=?', first), 'New name')
        self.assertNotEqual(original.read_bytes(), data)

    def test_rotation_unavailable_does_not_publish_upload(self):
        with patch.object(lab, 'PHP', [*lab.PHP, '-d', 'disable_functions=imagerotate']):
            f, album = self.forum()
        f.config('allow_rotate', 1)
        f.login()
        edit = self.upload_edit_form(f, album, [('photo.jpg', jpeg())])
        self.assertNotIn('rotate[0]', edit.fields)
        before = f.sql('SELECT * FROM g_gallery_images').fetchone()
        doc = f.submit(edit, **{'rotate[0]': '90', 'image_name[0]': 'Changed', 'submit': 'Submit'})
        self.assertEqual(f.status, 200)
        self.assertIn('rotation is unavailable', doc.text_content())
        self.assertEqual(f.sql('SELECT * FROM g_gallery_images').fetchone(), before)
        self.assertEqual(f.value('SELECT album_images FROM g_gallery_albums'), 0)
        f.submit(doc.get_element_by_id('postform'), submit='Submit')
        self.assertEqual(f.sql('SELECT image_status,image_name FROM g_gallery_images').fetchone(), (1, 'Changed'))

    def test_failed_write_preserves_the_original_and_title(self):
        f, album = self.forum()
        f.config('allow_rotate', 1)
        key, path = f.photo(album, 'Original')
        original = path.read_bytes()
        files = set(f.source.iterdir())
        f.login()
        form = f.visit(f'app.php/gallery/image/{key}/edit').get_element_by_id('postform')
        with denied_access(f.source):
            doc = f.submit(form, **{'rotate[0]': '180', 'image_name[0]': 'Changed', 'submit': 'Submit'})
            self.assertEqual(f.status, 200)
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

    def test_comments_after_global_switch_is_reenabled(self):
        f, album = self.forum()
        f.sql('UPDATE g_gallery_roles SET c_post=1')
        f.config('allow_comments', 0)
        f.config('comment_user_control', 1)
        f.login()
        for quick in (False, True):
            f.upload(album, 'default.jpg', jpeg(), quick=quick)
        f.sql('UPDATE g_gallery_users SET user_allow_comments=0 WHERE user_id=2')
        for quick in (False, True):
            f.upload(album, 'optout.jpg', jpeg(), quick=quick)
        keys = [r[0] for r in f.sql('SELECT image_id FROM g_gallery_images ORDER BY image_id')]
        self.assertEqual(len(keys), 4)

        def forms():
            return [bool(f.visit(f'app.php/gallery/image/{key}').xpath('//form[@id="qr_postform"]')) for key in keys]

        self.assertEqual(forms(), [False] * 4)
        f.config('allow_comments', 1)
        f.purge()
        self.assertEqual(forms(), [True, True, False, False])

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
        route = f'app.php/gallery/album/{album}/upload'

        def start(offset):
            f.sql('UPDATE g_gallery_contests SET contest_start=?', int(time.time()) + offset)
            f.purge()

        # Keep an actual upload form and its valid token when the dates change.
        start(-60)
        form = f.visit(route).get_element_by_id('postform')
        for offset in (86400, -90000):
            start(offset)
            self.assertFalse(f.visit(route).xpath('//form[@id="postform"]'))
            for quick in (False, True):
                with self.subTest(offset=offset, quick=quick):
                    response = f.post_upload(form, [('outside.jpg', jpeg())], quick)
                    self.assertEqual(f.status, 200)
                    self.assertIn(b'You are not authorised to access this area.', response.read())
                    self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_images'), 0)
        start(-60)
        response = f.post_upload(form, [('open.jpg', jpeg())], quick=True)
        self.assertTrue(json.load(response)['files'][0].get('url'))
        self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_images WHERE image_status=1'), 1)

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
