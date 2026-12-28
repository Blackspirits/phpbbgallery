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
These tests also check that a refused commit remains retryable and that a new
file at an old path survives recovery. The Windows job tests locking, replay
and file moves on PHP 7.2, 7.3 and 8.3 using an empty batch and SQLite.

The Claude audit still checks the exact release under review. Its probes record
observations even when a defect is present. For example, the import test that
rejects an unknown author runs separately from image resizing and counting.
