"""Regression cases for album maintenance and contests on a disposable phpBB board."""
from pathlib import Path
import tempfile
import time
import unittest
from urllib.parse import urlsplit

from lab import fresh, install, php
from web import confirm, new_contest


def album_form(f, action, album=0):
    return f.acp('core', 'manage', f'&action={action}&a={album}').get_element_by_id('acp_gallery')


def setting(f, key):
    return f.value('SELECT config_value FROM g_config WHERE config_name=?', 'phpbb_gallery_' + key)


class AlbumTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.template = install(Path(directory.name))

    def test_invalid_moves_leave_files_rows_permissions_and_tree_intact(self):
        with fresh(self.template) as f:
            parent = f.album('Parent', right=4)
            child = f.album('Child', parent=parent, left=2, right=3)
            other = f.album('Other', left=5, right=6)
            category = f.album('Category', kind=0, left=7, right=8)
            f.role(parent)
            key, path = f.photo(parent)
            f.login(acp=True)
            tree = f.sql('SELECT album_id,parent_id,left_id,right_id FROM g_gallery_albums').fetchall()
            for fields in [
                dict(action_subalbums='move', subalbums_to_id=0),
                dict(action_subalbums='move', subalbums_to_id=999),
                dict(action_subalbums='move', subalbums_to_id=child),
                dict(action_images='move', images_to_id=other, action_subalbums='move', subalbums_to_id=parent),
                dict(action_images='move', images_to_id=child),
                dict(action_images='move', images_to_id=category),
                dict(action_subalbums=''),
                dict(action_images='unknown'),
            ]:
                doc = f.submit(album_form(f, 'delete', parent), update='Submit', **fields)
                self.assertEqual(f.status, 200)
                self.assertTrue(doc.xpath('//*[contains(@class,"errorbox")]'))
                self.assertTrue(path.is_file(), fields)
                self.assertEqual(f.value('SELECT image_album_id FROM g_gallery_images WHERE image_id=?', key), parent)
                self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_permissions WHERE perm_album_id=?', parent), 1)
                self.assertEqual(f.sql('SELECT album_id,parent_id,left_id,right_id FROM g_gallery_albums').fetchall(), tree)

    def test_invalid_parent_on_category_conversion_preserves_photos(self):
        with fresh(self.template) as f:
            parent = f.album('Parent', right=4)
            child = f.album('Child', parent=parent, left=2, right=3)
            key, path = f.photo(parent)
            f.login(acp=True)
            doc = f.submit(album_form(f, 'edit', parent), update='Submit', album_type=0,
                           parent_id=child, type_action='delete')
            self.assertEqual(f.status, 200)
            errors = doc.xpath('//*[contains(@class,"errorbox")]')
            self.assertTrue(any('The album parent you selected is invalid' in e.text_content() for e in errors))
            self.assertTrue(path.is_file())
            self.assertEqual(f.value('SELECT image_album_id FROM g_gallery_images WHERE image_id=?', key), parent)
            self.assertEqual(f.value('SELECT album_type FROM g_gallery_albums WHERE album_id=?', parent), 1)

    def test_delete_moves_children_and_preserves_credit_for_other_images(self):
        with fresh(self.template) as f:
            parent = f.album('Parent', right=4)
            child = f.album('Child', parent=parent, left=2, right=3)
            other = f.album('Other', left=5, right=6)
            _, deleted = f.photo(parent, 'Removed')
            _, kept = f.photo(child, 'Kept')
            f.config('num_images', 2)
            f.login(acp=True)
            f.sql("INSERT OR REPLACE INTO g_gallery_users (user_id,user_permissions,user_images) VALUES(2,'',2)")
            f.submit(album_form(f, 'delete', parent), action_subalbums='move', subalbums_to_id=other, update='Submit')
            self.assertEqual(f.status, 200)
            self.assertEqual(f.sql('SELECT album_id,parent_id,left_id,right_id FROM g_gallery_albums ORDER BY left_id').fetchall(),
                             [(other, 0, 1, 4), (child, other, 2, 3)])
            self.assertFalse(deleted.exists())
            self.assertTrue(kept.is_file())
            self.assertEqual(int(setting(f, 'num_images')), 1)
            self.assertEqual(f.value('SELECT user_images FROM g_gallery_users WHERE user_id=2'), 1)

    def test_category_deletion_clears_album_metadata(self):
        with fresh(self.template) as f:
            category = f.album('Category', kind=0)
            f.role(category)
            for table in ('modscache', 'watch'):
                f.sql(f'INSERT INTO g_gallery_{table} (album_id,user_id) VALUES(?,2)', category)
            f.login(acp=True)
            form = album_form(f, 'delete', category)
            self.assertNotIn('action_images', form.fields)
            f.submit(form, update='Submit')
            for table in ('albums', 'modscache', 'watch', 'permissions'):
                field = 'perm_album_id' if table == 'permissions' else 'album_id'
                self.assertEqual(f.value(f'SELECT COUNT(*) FROM g_gallery_{table} WHERE {field}=?', category), 0, table)

    def test_personal_resync_clears_stale_statistics(self):
        with fresh(self.template, debug=True) as f:
            expected = {'num_pegas': '0', 'newest_pega_user_id': '0', 'newest_pega_username': '',
                        'newest_pega_user_colour': '', 'newest_pega_album_id': '0'}
            for key in expected:
                f.config(key, 123)
            f.login(acp=True)
            form = f.acp('core', 'overview').get_element_by_id('action_personals_form')
            confirm(f, f.submit(form, action_personals='Run'))
            self.assertEqual(f.status, 200)
            self.assertEqual({key: setting(f, key) for key in expected}, expected)

    def test_invalid_dates_are_returned_for_correction(self):
        with fresh(self.template) as f:
            f.login(acp=True)
            for end in ('', '2030-02-31 10:00'):
                with self.subTest(end=end):
                    dates = dict(contest_start='2030-01-01 10:00', contest_rating='2030-01-02 10:00', contest_end=end)
                    doc = f.submit(album_form(f, 'add'), album_name='Contest', album_type=2, update='Submit', **dates)
                    self.assertEqual(f.status, 200)
                    self.assertTrue(doc.xpath('//*[contains(@class,"errorbox")]'))
                    form = doc.get_element_by_id('acp_gallery')
                    self.assertEqual({key: form.fields[key] for key in dates}, dates)
                    self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_albums'), 0)

    def test_each_local_date_uses_its_own_offset(self):
        with fresh(self.template) as f:
            f.sql("UPDATE g_users SET user_timezone='Europe/Lisbon' WHERE user_id=2")
            f.login(acp=True)
            dates = dict(contest_start='2030-03-30 10:00', contest_rating='2030-03-31 10:00',
                         contest_end='2030-04-01 10:00')
            f.submit(album_form(f, 'add'), album_name='Spring', album_type=2, update='Submit', **dates)
            row = f.sql('SELECT contest_album_id,contest_rating,contest_end FROM g_gallery_contests').fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row[1:], (23 * 3600, 47 * 3600))
            form = album_form(f, 'edit', row[0])
            self.assertEqual({key: form.fields[key] for key in dates}, dates)

    def test_contest_upload_link_respects_schedule(self):
        with fresh(self.template) as f:
            now = int(time.time())
            album = new_contest(f, now + 86400)
            f.login()
            for start, can_upload in ((now + 86400, False), (now - 60, True), (now - 90000, False)):
                f.sql('UPDATE g_gallery_contests SET contest_start=?', start)
                doc = f.visit(f'app.php/gallery/album/{album}')
                self.assertEqual(f.status, 200)
                self.assertEqual(bool(doc.xpath('//a[contains(@href,"/upload")]')), can_upload)

    def test_expiry_displays_scores_and_extension_resets_results(self):
        with fresh(self.template) as f:
            now = int(time.time())
            album = new_contest(f, now - 300000)
            winner, _ = f.photo(album, 'Winner', 3, 'Artist')
            for status in (0, 3):
                f.photo(album, f'Hidden{status}', status=status)
            f.sql('UPDATE g_gallery_images SET image_contest=1,image_rate_avg=700,image_rate_points=7,image_rates=1')
            f.config('album_display', 254)
            f.config('allow_rates', 1)
            f.login(acp=True)
            doc = f.visit(f'app.php/gallery/album/{album}')
            self.assertIn('7', doc.xpath('//a[contains(@href,"#rating")]/text()'))
            podium = 'SELECT contest_marked,contest_first,contest_second,contest_third FROM g_gallery_contests'
            self.assertEqual(f.sql(podium).fetchone(), (0, winner, 0, 0))
            f.submit(album_form(f, 'edit', album), update='Submit',
                     contest_end=time.strftime('%Y-%m-%d %H:%M', time.gmtime(now + 86400)))
            self.assertEqual(f.sql(podium).fetchone(), (1, 0, 0, 0))
            self.assertEqual(f.sql('SELECT DISTINCT image_contest,image_contest_rank,image_contest_end FROM g_gallery_images').fetchall(),
                             [(1, 0, 0)])
            self.assertEqual(int(setting(f, 'contests_ended')), 0)

    def test_resync_clears_obsolete_ranks_and_skips_non_contests(self):
        with fresh(self.template) as f:
            now = int(time.time())
            closed = new_contest(f, now - 300000)
            active = new_contest(f, now - 30)
            other = f.album('Ordinary')
            stale, _ = f.photo(closed, 'NoLongerApproved', status=0)
            winner, _ = f.photo(closed, 'Eligible')
            f.photo(closed, 'Unfinished', status=3)
            f.photo(active, 'Contestant')
            f.photo(other, 'Regular')
            f.sql('UPDATE g_gallery_images SET image_contest_rank=1,image_contest_end=123 WHERE image_id=?', stale)
            f.sql('UPDATE g_gallery_contests SET contest_marked=0,contest_first=? WHERE contest_album_id=?',
                  stale, closed)
            php(f.board, '-r', """
                define('IN_PHPBB', true);
                $phpbb_root_path = './';
                $phpEx = 'php';
                require 'common.php';
                $phpbb_container->get('phpbbgallery.core.contest')->resync_albums(array_slice($argv, 1));
            """, str(closed), str(active), str(other))
            self.assertEqual(f.sql("""SELECT contest_marked,contest_first,contest_second,contest_third
                                  FROM g_gallery_contests ORDER BY contest_album_id""").fetchall(),
                             [(0, winner, 0, 0), (1, 0, 0, 0)])
            self.assertEqual(f.sql("""SELECT image_contest,image_contest_rank,image_contest_end
                                  FROM g_gallery_images ORDER BY image_id""").fetchall(),
                             [(0, 0, 0), (0, 1, now - 127200), (0, 0, 0), (1, 0, 0), (0, 0, 0)])

    def test_acp_move_out_of_closed_contest_keeps_photo_and_clears_contest(self):
        with fresh(self.template) as f:
            album = new_contest(f, int(time.time()) - 300000)
            other = f.album('Archive', left=3, right=4)
            key, path = f.photo(album)
            f.login(acp=True)
            f.visit(f'app.php/gallery/album/{album}')
            self.assertEqual(int(setting(f, 'contests_ended')), 1)
            f.submit(album_form(f, 'delete', album), action_images='move', images_to_id=other, update='Submit')
            self.assertEqual(f.status, 200)
            self.assertTrue(path.is_file())
            row = f.sql("""SELECT image_id,image_album_id,image_contest,image_contest_rank,image_contest_end
                        FROM g_gallery_images""").fetchone()
            self.assertEqual(row, (key, other, 0, 0, 0))
            self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_contests'), 0)
            self.assertEqual(int(setting(f, 'contests_ended')), 0)

    def test_category_with_unexpected_photos_is_not_silently_emptied(self):
        with fresh(self.template) as f:
            category = f.album('Category', kind=0)
            key, path = f.photo(category)
            f.login(acp=True)
            doc = f.submit(album_form(f, 'delete', category), update='Submit')
            self.assertTrue(doc.xpath('//*[contains(@class,"errorbox")]'))
            self.assertTrue(path.is_file())
            self.assertEqual(f.value('SELECT image_album_id FROM g_gallery_images WHERE image_id=?', key), category)
            self.assertEqual(f.value('SELECT COUNT(*) FROM g_gallery_albums WHERE album_id=?', category), 1)

    def test_stats_repair_resumes_at_last_id_and_stops_at_initial_high_water_mark(self):
        def next_page(doc):
            url = doc.xpath('//meta[@http-equiv="refresh"]/@content')[0].split('url=', 1)[1]
            self.assertIn(url, doc.xpath('//a/@href'))
            # phpBB builds absolute links using the configured host, not the test server's port.
            self.assertTrue(urlsplit(url).path.endswith('/adm/index.php'))
            return 'adm/index.php?' + urlsplit(url).query

        with fresh(self.template) as f:
            album = f.album('Large')
            for n in range(501):
                _, path = f.photo(album, f'Photo{n}')
            size = path.stat().st_size
            f.sql('UPDATE g_gallery_images SET filesize_upload=17')
            f.login(acp=True)
            form = f.acp('core', 'overview').get_element_by_id('action_stats_form')
            doc = confirm(f, f.submit(form, action_stats='Run'))
            repaired = 'SELECT COUNT(*) FROM g_gallery_images WHERE filesize_upload=?'
            self.assertEqual(f.status, 200)
            self.assertEqual(f.value(repaired, size), 250)
            resume = next_page(doc)
            # A changed cursor requires fresh confirmation.
            invalid = f.visit(resume.replace('after=250', 'after=251'))
            self.assertTrue(invalid.xpath('//input[@name="confirm"]'))
            self.assertEqual(f.value(repaired, size), 250)
            later, _ = f.photo(album, 'New')
            f.sql('UPDATE g_gallery_images SET filesize_upload=20 WHERE image_id=1')
            doc = f.visit(resume)
            self.assertEqual(f.value(repaired, size), 499)
            doc = f.visit(next_page(doc))
            self.assertEqual(f.status, 200)
            self.assertTrue(doc.xpath('//form[@id="action_stats_form"]'))
            self.assertEqual(f.value(repaired, size), 500)
            self.assertEqual(f.value('SELECT filesize_upload FROM g_gallery_images WHERE image_id=1'), 20)
            self.assertEqual(f.value('SELECT filesize_upload FROM g_gallery_images WHERE image_id=?', later), 0)

    def test_upgrade_recounts_old_locked_photos_before_removing_one(self):
        with fresh(self.template) as f:
            php(f.board, 'bin/phpbbcli.php', 'extension:disable', '-n', 'phpbbgallery/core')
            # Model a board upgraded from the last migration before the counter fix.
            f.sql("DELETE FROM g_migrations WHERE migration_name LIKE '%recount_visible_images'")
            f.sql('DROP INDEX g_gallery_images_uid')
            album = f.album('Existing')
            f.photo(album, 'Approved')
            locked, path = f.photo(album, 'Locked', status=2)
            f.photo(album, 'Pending', status=0)
            f.photo(album, 'Unfinished', status=3)
            f.photo(album, 'Other', author=3, status=2)
            f.sql('UPDATE g_gallery_images SET image_comments=2')
            f.sql("""INSERT OR REPLACE INTO g_gallery_users(user_id,user_permissions,user_images,watch_own)
                     VALUES(2,'',1,1)""")
            f.config('num_images', 1)
            f.config('num_comments', 2)
            php(f.board, 'bin/phpbbcli.php', 'extension:enable', '-n', 'phpbbgallery/core')
            self.assertEqual(f.value("SELECT COUNT(*) FROM sqlite_master WHERE name='g_gallery_images_uid'"), 1)
            credits = 'SELECT user_images,watch_own FROM g_gallery_users WHERE user_id=?'
            self.assertEqual(f.sql(credits, 2).fetchone(), (2, 1))
            self.assertEqual(f.value(credits, 3), 1)
            self.assertEqual((setting(f, 'num_images'), setting(f, 'num_comments')), ('3', '6'))
            php(f.board, '-r', """
                define('IN_PHPBB', true);
                $phpbb_root_path = './';
                $phpEx = 'php';
                require 'common.php';
                $phpbb_container->get('phpbbgallery.core.image')->delete_images(array((int) $argv[1]), array(), false);
            """, str(locked))
            self.assertFalse(path.exists())
            self.assertEqual(f.sql(credits, 2).fetchone(), (1, 1))
            self.assertEqual((setting(f, 'num_images'), setting(f, 'num_comments')), ('2', '4'))

    def test_personal_gallery_count_follows_list_permission(self):
        with fresh(self.template) as f:
            f.config('pegas_index_album', 0)
            f.role(system=-3)
            f.login()
            for allowed in (0, 1, 0):
                f.sql('UPDATE g_gallery_roles SET a_list=?', allowed)
                f.sql("UPDATE g_gallery_users SET user_permissions='' WHERE user_id=2")
                f.purge()
                doc = f.visit('app.php/gallery')
                self.assertEqual(f.status, 200)
                links = doc.xpath('//a[@class="forumtitle" and contains(@href,"gallery/users")]')
                self.assertEqual([link.text_content() for link in links], ['Total personal galleries: 0'] if allowed else [])
