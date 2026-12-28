"""Cross-layer regression cases on isolated copies of a live phpBB board."""
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from lab import MODULES, denied_access, fresh, install, jpeg, php


class ReviewFollowupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.template = install(Path(temp.name))

    def test_acp_reactivation_uses_the_installed_phpbb_success_messages(self):
        with fresh(self.template) as f:
            f.login(acp=True)
            messages = json.loads(php(f.board, '-r', """
                define('IN_PHPBB', true);
                require 'language/en/acp/extensions.php';
                echo json_encode(['enable' => $lang['EXTENSION_ENABLE_SUCCESS'],
                                  'disable' => $lang['EXTENSION_DISABLE_SUCCESS']]);
            """).stdout)

            def toggle(module, action):
                page = f.visit('adm/index.php?i=acp_extensions&mode=main'
                               f'&action={action}_pre&ext_name=phpbbgallery%2F{module}&sid={f.sid()}')
                page = f.submit(page.get_element_by_id('acp_extensions'), **{action: action.title()})
                self.assertEqual(f.status, 200)
                self.assertIn(messages[action], page.xpath('//div[contains(@class,"successbox")]/p/text()'))

            def states():
                return dict(f.sql("SELECT ext_name,ext_active FROM g_ext WHERE ext_name LIKE 'phpbbgallery/%'"))

            toggle('core', 'disable')
            self.assertEqual(states(), {'phpbbgallery/' + module: 0 for module in MODULES})
            for module in MODULES:
                toggle(module, 'enable')
            self.assertEqual(states(), {'phpbbgallery/' + module: 1 for module in MODULES})

    def test_disapproval_delivers_one_notification_per_author_and_album(self):
        with fresh(self.template) as f:
            first = f.album()
            second = f.album('Second', left=3, right=4)
            bootstrap = """
                define('IN_PHPBB', true);
                $phpbb_root_path = './';
                $phpEx = 'php';
                require 'common.php';
                $user->session_begin();
                $auth->acl($user->data);
                $user->setup();
            """
            member = int(php(f.board, '-r', bootstrap + """
                require_once 'includes/functions_user.php';
                echo user_add(['username' => 'Artist', 'user_type' => USER_NORMAL, 'group_id' => 2,
                    'user_email' => 'artist@example.test', 'user_ip' => '127.0.0.1',
                    'user_password' => '', 'user_lang' => 'en', 'user_regdate' => time()]);
            """).stdout)
            self.assertGreater(member, 2)
            for other in (first, second):
                one, _ = f.photo(first, 'One', status=0)
                two, _ = f.photo(first, 'Two', status=0)
                three, _ = f.photo(other, 'Three', member, 'Artist', status=0)
                php(f.board, '-r', bootstrap + """
                    $phpbb_container->get('phpbbgallery.core.image')->delete_images(
                        array_map('intval', array_slice($argv, 1)), [], false, true);
                """, str(one), str(two), str(three))
                rows = f.sql("""SELECT user_id,item_parent_id,item_id FROM g_notifications n
                            JOIN g_notification_types t ON t.notification_type_id=n.notification_type_id
                            WHERE notification_type_name='phpbbgallery.core.notification.image_not_approved'
                            AND item_id >= ? ORDER BY user_id""", one).fetchall()
                self.assertEqual(rows, [(2, first, three if first == other else two), (member, other, three)])

    def test_duplicate_subscription_titles_have_distinct_accessible_names(self):
        with fresh(self.template) as f:
            album = f.album('City')
            f.role(album)
            f.sql('INSERT INTO g_gallery_watch (album_id,user_id) VALUES(?,2)', album)
            ids = []
            for name in ('One', 'Two'):
                key, _ = f.photo(album, name)
                ids.append(key)
                f.sql('INSERT INTO g_gallery_watch (image_id,user_id) VALUES(?,2)', key)
            f.sql("UPDATE g_gallery_images SET image_name='Sunset'")
            f.login()
            page = f.visit('ucp.php?i=-phpbbgallery-core-ucp-main_module&mode=manage_subscriptions')
            self.assertEqual(f.status, 200)
            for field, title, values in [('album', 'City', [album]), ('image', 'Sunset', ids)]:
                boxes = page.xpath(f'//input[@type="checkbox" and @name="{field}_id_ary[]"]')
                self.assertEqual([(b.get('value'), b.get('aria-label')) for b in boxes],
                                 [(str(key), f'{title} (#{key})') for key in values])

    def test_rejected_rotation_can_be_retried_after_restoring_write_access(self):
        with fresh(self.template) as f:
            album = f.album()
            f.role(album)
            f.config('allow_rotate', 1)
            key, path = f.photo(album, 'Original')
            original = jpeg((480, 320))
            path.write_bytes(original)
            files = set(f.source.iterdir())
            f.login()
            route = f'app.php/gallery/image/{key}/edit'
            form = f.visit(route).get_element_by_id('postform')
            fields = {'rotate[0]': '90', 'image_name[0]': 'Rotated', 'submit': 'Submit'}
            with denied_access(f.source):
                page = f.submit(form, **fields)
                self.assertIn('write access', page.text_content())
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(f.value('SELECT image_name FROM g_gallery_images'), 'Original')
            self.assertEqual(set(f.source.iterdir()), files)
            f.submit(f.visit(route).get_element_by_id('postform'), **fields)
            self.assertEqual(f.status, 200)
            self.assertEqual(f.value('SELECT image_name FROM g_gallery_images'), 'Rotated')
            with Image.open(path) as image:
                self.assertEqual(image.size, (320, 480))
            self.assertEqual(set(f.source.iterdir()), files)
