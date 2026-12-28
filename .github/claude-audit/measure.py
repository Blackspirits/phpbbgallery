"""One fixed MCP test run per review segment. No tool arguments or raw logs."""
import json
from pathlib import Path
import re
import subprocess
import sys
import time

HEAD = 'e23a85ccfa7f42671ceeb40c5eb8d539c0733eb8'
GROUPS = {'funcionais': [],
 'importacao': ['test_import_recovery', 'test_import'],
 'testes-importacao': ['test_import', 'test_import_recovery'],
 'limpeza': ['test_cleanup'],
 'testes-limpeza': ['test_cleanup', 'test_gallery.GalleryTests.test_failed_write_preserves_the_original_and_title'],
 'albuns': ['test_album_transaction',
            'test_album_operations',
            'test_albums',
            'test_review_followup.ReviewFollowupTest.test_personal_directory_filters_and_pagination',
            'test_review_followup.ReviewFollowupTest.test_personal_album_deletion_keeps_other_public_photos_and_counts',
            'test_review_followup.ReviewFollowupTest.test_personal_deletion_failed_photo_removal_preserves_the_whole_tree',
            'test_review_followup.ReviewFollowupTest.test_personal_subalbum_late_unlink_failure_keeps_parent_and_warns_member'],
 'concursos': ['test_albums', 'test_album_operations', 'test_gallery.GalleryTests.test_upload_window'],
 'envio': ['test_gallery', 'test_publication'],
 'rotacao': ['test_gallery', 'test_album_operations', 'test_publication'],
 'integracao': ['test_gallery',
                'test_review_followup',
                'test_publication',
                'test_import.ImportTest.test_rejected_png_with_jpeg_extension_leaves_no_files_or_rows'],
 'imagens-gestao': ['test_albums', 'test_review_followup'],
 'exif': ['test_exif',
          'test_gallery.GalleryTests.test_exif_visibility_and_jpeg_extension',
          'test_gallery.GalleryTests.test_exif_cache_survives_resize_and_reads_legacy_metadata'],
 'ci': [],
 'phpunit': [],
 'publicacao': ['test_publication', 'test_review_followup'],
 'idiomas': ['test_album_operations']}


GROUPS.update({'galeria-envios': ['test_gallery.GalleryTests.test_failed_write_preserves_the_original_and_title',
                    'test_gallery.GalleryTests.test_resize_failure_identifies_the_file_and_leaves_no_record',
                    'test_gallery.GalleryTests.test_resize_narrow_photo',
                    'test_gallery.GalleryTests.test_quick_upload_preference_and_resized_bytes',
                    'test_gallery.GalleryTests.test_individual_comment_checkbox_overrides_the_member_default',
                    'test_gallery.GalleryTests.test_comments_after_global_switch_is_reenabled',
                    'test_gallery.GalleryTests.test_stats_repair_incorrect_nonzero_size',
                    'test_gallery.GalleryTests.test_upload_window',
                    'test_gallery.GalleryTests.test_empty_zip_reports_the_archive_and_preserves_existing_files',
                    'test_publication.PublicationTest.test_quota_retry_preserves_each_rotation_and_caption',
                    'test_publication.PublicationTest.test_failed_plain_update_does_not_lose_the_first_credit',
                    'test_publication.PublicationTest.test_mixed_quick_upload_returns_successes_and_errors',
                    'test_publication.PublicationTest.test_missing_upload_file_is_not_published_or_credited',
                    'test_publication.PublicationTest.test_missing_source_between_steps_cannot_be_published',
                    'test_publication.PublicationTest.test_file_removed_during_publication_rolls_back_credits_and_draft',
                    'test_publication.PublicationTest.test_missing_source_in_mixed_batch_only_publishes_surviving_photo',
                    'test_publication.PublicationTest.test_quick_zip_publishes_only_valid_entries_that_fit',
                    'test_publication.PublicationTest.test_rejected_quick_update_leaves_no_pending_copy',
                    'test_publication.PublicationTest.test_credit_write_failure_rolls_back_the_claim',
                    'test_publication.PublicationTest.test_moderation_rechecks_a_reduced_album_limit',
                    'test_publication.PublicationTest.test_double_submit_counts_once_even_with_spare_capacity',
                    'test_publication.PublicationTest.test_double_submit_with_rotation_cannot_overwrite_the_winner',
                    'test_publication.PublicationTest.test_last_album_slot',
                    'test_publication.PublicationTest.test_last_member_slot_with_rotation'],
 'galeria-testes': ['test_gallery.GalleryTests.test_edit_validation_and_saved_file',
                    'test_gallery.GalleryTests.test_failed_rotation_keeps_only_the_failed_upload_pending',
                    'test_gallery.GalleryTests.test_rotation_unavailable_does_not_publish_upload',
                    'test_gallery.GalleryTests.test_quota_changed_before_final_submission_preserves_each_caption',
                    'test_gallery.GalleryTests.test_rotation_database_failure_preserves_file_and_cached_preview',
                    'test_gallery.GalleryTests.test_rotation_handles_commit_failure_and_lost_reply',
                    'test_gallery.GalleryTests.test_rotation_of_png_gif_and_webp',
                    'test_gallery.GalleryTests.test_imagerotate_returning_false_keeps_photo_pending',
                    'test_import.ImportTest.test_rejected_png_with_jpeg_extension_leaves_no_files_or_rows'],
 'painel': ['test_review_followup.ReviewFollowupTest.test_acp_reactivation_uses_the_installed_phpbb_success_messages',
            'test_review_followup.ReviewFollowupTest.test_disapproval_delivers_one_notification_per_author_and_album',
            'test_review_followup.ReviewFollowupTest.test_rejected_rotation_can_be_retried_after_restoring_write_access',
            'test_review_followup.ReviewFollowupTest.test_personal_album_deletion_keeps_other_public_photos_and_counts',
            'test_review_followup.ReviewFollowupTest.test_personal_subalbum_late_unlink_failure_keeps_parent_and_warns_member',
            'test_review_followup.ReviewFollowupTest.test_personal_deletion_failed_photo_removal_preserves_the_whole_tree',
            'test_review_followup.ReviewFollowupTest.test_personal_directory_filters_and_pagination'],
 'subscricoes': ['test_gallery.GalleryTests.test_subscription_labels_preserve_quotes_and_entities',
                 'test_gallery.GalleryTests.test_accessible_subscription_pages',
                 'test_gallery.GalleryTests.test_exif_visibility_and_jpeg_extension',
                 'test_gallery.GalleryTests.test_exif_cache_survives_resize_and_reads_legacy_metadata',
                 'test_review_followup.ReviewFollowupTest.test_duplicate_subscription_titles_have_distinct_accessible_names']})

def measure(part):
    # This function runs only inside the networkless, read-only test container.
    import tempfile
    import unittest
    import xml.etree.ElementTree as ET
    from lab import HERE, SOURCE, php
    tests = {}
    data = {'php': php(HERE, '-r', 'echo PHP_VERSION;').stdout, 'tests': tests, 'executed': 0}
    if GROUPS[part]:
        suite = unittest.defaultTestLoader.loadTestsFromNames(GROUPS[part])

        class Results(unittest.TestResult):
            def addSuccess(self, case):
                tests[case.id()] = 'pass'

            def addSubTest(self, case, subtest, err):
                if err:
                    self.addFailure(case, err)

        result = suite.run(Results())
        for cases, status in [(result.failures, 'fail'), (result.errors, 'error'), (result.skipped, 'skip')]:
            for case, _ in cases:
                tests[case.id()] = status
        data['executed'] = result.testsRun
    if part in ('ci', 'exif'):
        # Both archives were created or downloaded before the review credential
        # was prepared. Inspect them without extracting or running any content.
        from zipfile import ZipFile
        def file_map(filename, prefix):
            with ZipFile(SOURCE / filename) as z:
                if z.comment.decode('ascii') != HEAD or z.testzip() is not None:
                    raise ValueError('Wrong revision or damaged ZIP')
                entries = [f for f in z.infolist() if not f.is_dir()]
                if not all(f.filename.startswith(prefix) for f in entries):
                    raise ValueError('Unexpected archive root')
                files = {f.filename[len(prefix):]: z.read(f) for f in entries}
                if len(files) != len(entries):
                    raise ValueError('Duplicate ZIP entry')
                return files
        local = file_map('git-archive.zip', '')
        github = file_map('github.zip', 'phpbbgallery-' + HEAD + '/')
        path = 'exif/styles/prosilver/template/event/gallery_viewimage_details.html'
        comparisons = {
            'GitHub_ZIP_matches_git_archive': local == github and len(local) == 324,
            'GitHub_ZIP_EXIF_template': github.get(path) == (SOURCE / path).read_bytes() != b'',
            'GitHub_ZIP_no_backups': not any(p.lower().endswith('.bkp') for p in github),
        }
        for key, passed in comparisons.items():
            tests[key] = 'pass' if passed else 'fail'
        data['executed'] += len(comparisons)
    if part == 'imagens-gestao':
        from run import install, service_checks
        with tempfile.TemporaryDirectory() as work:
            observed = service_checks(install(Path(work)))
        checks = {
            'moderate': 'Linhas 0, contador global 1 → 0.',
            'lock': 'Estado final 1, contador 1 → 1 → 1.',
            'grouped': 'fotos/comentários de 2/8 para 0/0.',
            'recipients': 'no mesmo álbum [[2,3]], em dois [[2],[3]].',
        }
        for key, suffix in checks.items():
            tests['services.php::' + key] = 'pass' if observed[key].endswith(suffix) else 'fail'
        data['executed'] += len(checks)
    if part in ('testes-importacao', 'ci'):
        fixture = '.github/claude-audit/import_checkpoint.php'
        result = php(SOURCE, fixture, check=False)
        tests[fixture] = 'pass' if result.returncode == 0 and 'checkpoint committed once, replay refused' in result.stdout else 'fail'
        data['executed'] = data.get('executed', 0) + 1
    if part == 'rotacao':
        fixture = '.github/claude-audit/rotation_checkpoint.php'
        result = php(SOURCE, fixture, check=False)
        success = 'Rotation through directory alias and rejected replacement passed.'
        tests[fixture] = 'pass' if result.returncode == 0 and success in result.stdout else 'fail'
        data['executed'] += 1
    if part in ('phpunit', 'funcionais'):
        from run import phpunit_board
        with tempfile.TemporaryDirectory() as work, phpunit_board(Path(work)) as (repo, args):
            flag = '--exclude-group' if part == 'phpunit' else '--group'
            selection = [flag, 'functional,functional1']
            result = php(repo, *args, *selection, '--fail-on-risky', '--fail-on-skipped',
                         '--log-junit', 'measure.xml', check=False, timeout=850)
            cases = ET.parse(repo / 'measure.xml').findall('.//testcase')
            data.update(phpunit_exit=result.returncode, executed=len(cases),
                        assertions=sum(int(c.get('assertions', '0')) for c in cases))
            for n, case in enumerate(cases, 1):
                name = case.get('class', '').split('\\')[-1] + '::' + case.get('name').split(' ')[0]
                key = name if name not in tests else name + '#' + str(n)
                tests[key] = next((status for tag, status in [('error', 'error'), ('failure', 'fail'),
                                   ('skipped', 'skip')] if case.find(tag) is not None), 'pass')
    return data


def execute():
    if server.RESULT.exists():
        return json.loads(server.RESULT.read_text())
    part, image = server.read('part'), server.read('image')
    if part not in GROUPS or not re.fullmatch(r'sha256:[a-f0-9]{64}', image):
        raise ValueError('Invalid review assignment')
    started = time.monotonic()
    run = subprocess.run([*server.RUNTIME, '-e', 'GALLERY_REQUIRE_PERMISSIONS=1', '-i', '--entrypoint', 'python3', image, '-', part],
                         input=Path(__file__).read_bytes(), env=server.ENV, check=True,
                         capture_output=True, timeout=920)
    raw = json.loads(run.stdout)
    tests = raw['tests']
    if (not tests or not re.fullmatch(r'8\.3\.\d+', raw['php']) or not raw['executed'] or
            any(not re.fullmatch(r'[\w.:/#() \-]{1,220}', name) or state not in ('pass', 'fail', 'error', 'skip')
                for name, state in tests.items())):
        raise ValueError('Invalid test report')
    data = dict(head=HEAD, part=part, platform='Linux', phpbb='3.3.19', db='SQLite',
                php=raw['php'], tests=tests, executed=int(raw['executed']),
                seconds=round(time.monotonic() - started, 2))
    if part in ('phpunit', 'funcionais'):
        data.update(phpunit_exit=int(raw['phpunit_exit']), assertions=int(raw['assertions']))
    temporary = server.RESULT.with_suffix('.tmp')
    temporary.write_text(json.dumps(data))
    temporary.replace(server.RESULT)
    return data


if __name__ == '__main__':
    if len(sys.argv) == 2:
        print(json.dumps(measure(sys.argv[1])))
    else:
        # Import only the trusted MCP adapter copied beside us before review.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import server
        server.execute = execute
        for line in sys.stdin:
            request = json.loads(line)
            if 'id' not in request:
                continue
            response = {'jsonrpc': '2.0', 'id': request['id']}
            try:
                response['result'] = server.handle(request)
            except (KeyError, ValueError):
                response['error'] = {'code': -32601, 'message': 'Unsupported request'}
            print(json.dumps(response), flush=True)
