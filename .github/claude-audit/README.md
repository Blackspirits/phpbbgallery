# Claude Code audit

On an open, same-repository audit PR from the owner, add a comment starting
with `@claude audit` or run **Claude Code audit** with the PR number. The PR
must add only a `review-<version>.md` checklist with one `- **F-001**` style
entry per finding. The owner is the only permitted initiator.

The workflow checks out the PR **base** and uses the harness from the workflow
commit. It takes only the checklist text from the PR. It prepares the phpBB
3.3.19 dependencies before using the Claude credential. Claude calls one
argument-free MCP tool, `gallery.run_tests`. Its child processes get a clean
environment. The test image has a read-only root, no mounts from the runner,
no external network, no credentials and temporary storage. Each group uses
a fresh SQLite database and synthetic files. The PHP server only listens on
loopback inside the container.

The harness records behavior independently of the verdict. The functional
activation check can, for example, reproduce a failing assertion even when
the modules activate. Workflow success means evidence and verdicts were
validated and published. See the run summary for observations. For the
3.4.3 checklist, 42 tests are mandatory and two items use code inspection.
The checks cover the specific scenarios, not every platform or browser.

For a new checklist, the same suite runs. Claude cites an observation by name
or marks a report as code-only. To require a specific coverage plan, add a
`gallery-<version>.json` profile keyed by the exact Git blob of the checklist.
Use `git hash-object review-<version>.md` to get its identifier. Map every ID
to a test name or `null` for inspection. Add new form scenarios in `suite/web.py`
and register them in `suite/run.py`. Service probes live in `suite/services.php`.
An incomplete profile, missing measurement or changed PR prevents publication.
Only the separate publication job has permission to write a comment.

Run the lightweight validation checks from this directory with
`python3 -B -m unittest test_review.py`.

## Regression tests

The Tests workflow builds a separate image from the proposed changes on each
pull request. This job has read-only access and does not use Claude credentials.
The image includes a pinned phpBB 3.3.19 checkout, four Gallery extensions and
synthetic fixtures. The Composer dependencies come from `dependencies.sh`.

Run `python3 -m unittest discover -v` inside the image from `/opt/audit`.
The gallery cases submit actual forms using a fresh SQLite forum for each test.
The PHPUnit case runs both unit and functional groups, fails on risky or skipped
tests and checks that neither group is empty. The functional group shares its
board and creates albums, permissions and users in order. Run that group in full.

The import tests use two PHP server processes to send overlapping requests for
one batch. A separate disposable SQLite driver exits immediately after a real
commit so the same URL can be retried before Gallery has removed the originals.
The tests cover an interrupted cleanup after checkpoint deletion, a lost
commit reply, a refused commit and a replacement file at an old path. Other
cases exercise concurrent moderation, rollback during album deletion and
rotation, quota changes between upload steps and EXIF cache recovery.

The publication tests pause one of two PHP processes before the final write.
The second request can take the last place in an album or publish the same
photo. The suite also checks a quota of zero, pending moderation, rotation on
retry, mixed ZIP uploads, and SQL errors in a batch. Pending uploads submitted
for moderation reserve space. Unfinished forms do not reserve space. If an
album limit is reduced, approving or locking a pending photo still requires
room for it. The album deletion tests use separate readers to check the cache
and simulate a permission change at commit time.

The Linux job also renders two ZIP responses in headless Chrome with the
bundled jQuery File Upload widget and phpBB's jQuery. This test runs offline
after installing playwright-core. To run it locally with that Node module
available, set CHROME_BIN to your Chrome or Chromium executable and run
`node .github/claude-audit/quick_upload_client.cjs /path/to/phpbb` from the
Gallery root. The optional second argument is an extracted Gallery archive.

The Linux CI job requires effective permission denials. Use an unprivileged
account and set `GALLERY_REQUIRE_PERMISSIONS=1` to enforce this locally.
The Windows job tests locking, replay and file moves on PHP 7.2, 7.3 and
8.3 with an empty batch and SQLite. It also exercises Cleanup with NTFS
access restrictions and GD rotation through a differently cased path.

The Claude audit still checks the exact release under review. Its probes record
observations even when a defect is present. For example, the import test that
rejects an unknown author runs separately from image resizing and counting.
