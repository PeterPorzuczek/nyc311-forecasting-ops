# Reproducing the software checks

The verification command connects the two public checkouts without operating the
production jobs. It records commands, logs, JUnit counts, dependency versions,
commit identifiers and working tree hashes. Failed checks produce a failing exit
status. Skipped database tests are reported explicitly as passed_with_skips.

This tool is maintained on main. Use exact commit identifiers or a source release
to freeze a research result. For a new source deployment, see
[the adaptation guide](ADAPTING_DEPLOYMENT.md).

## Prepare one environment

Use Python 3.12 and Node 20 or later. Check out the application and operations
repositories beside each other. Start from the application directory:

```sh
python3.12 scripts/bootstrap.py --test
. .venv/bin/activate
python -m pip install -r ../nyc311-forecasting-ops/requirements.lock
python -m pip check
cd ../nyc311-forecasting-ops
python -m scripts.research_check --app-path ../nyc311-forecasting --output ../research-results
```

The output directory must not exist. An existing result is never overwritten.
On Windows, call the same modules with the application's .venv/Scripts/python.exe.
There are no platform specific research script files.

The default command executes both complete Python test suites. Tests requiring
native MongoDB are skipped and counted in the report. Node tests use local
fixtures. No Jenkins job, production import, training run or deployment is started.
The default offline example fits synthetic data. --event-example accepts a
directory containing events.csv and coverage.json and also runs that archived
input. It does not fetch another source or write its results to MongoDB.

## Include native database tests

Start a local MongoDB test service. The command accepts only a loopback Mongo URI
without a database name or credentials. Run:

```sh
python -m scripts.research_check --app-path ../nyc311-forecasting --output ../research-results-native --mongo-uri mongodb://127.0.0.1:27017 --mongod /absolute/path/to/mongod
```

The runner generates a fresh reserved nyc311_test_research database prefix.
Each application test creates and removes only its own random database under that
prefix. The application database is not selected. The restart test starts and
stops its own mongod process with a separate port and temporary storage directory.
The supplied service remains running. A missing required database or executable
causes a test failure rather than a silent success.

The native CLI smoke test uses a local fixture API and the real application CLIs.
It checks ingestion, preparation, model selection, MongoDB publication, lineage,
integer forecasts, diagnostics, resume and persistent artifacts. The separate
offline example exports inspectable CSV and HTML files. Neither dataset is a
measurement of real NYC predictive accuracy.

## Read the report

report.json contains one record per check. Each record includes the command,
duration, exit status and log filename. Python suites also have JUnit files with
test, failure, error and skip counts. The example directory contains input hashes,
selection and holdout dates, predictions and a static result table.

Run from clean, fixed revisions when preparing an archival result. A working tree
hash detects local file changes, but it is not an archive and cannot reconstruct
unpublished edits. Keep the source release or patch alongside the report.
The environment package list records the interpreter used for the checks.
Repository identities are checked again after execution. A source change during
the checks fails the report. A timed out check terminates its captured process
tree before the next check starts. Timeout and JUnit errors are recorded separately.
An inherited random ownership token also identifies detached fixture processes
whose launchers have exited. This cleanup depends on descendants retaining that
token and the current account having permission to inspect its processes.
Place result directories outside the checkouts or in their ignored artifacts
directories. Generated reports are research artifacts, not source files.

The report is a collection of local execution evidence. It does not claim to
validate the live Jenkins controller, cron execution or a thirty day deployment.
The repository's VERIFICATION.md contains separate dated controller evidence.

## Workspace evidence and persistent artifacts

Each production Jenkins job clears its disposable evidence directory before
validating inputs or checking out code. This prevents a failed checkout or an
ingest run from archiving an earlier verification result. Fetch and model clear
app/artifacts. Front clears artifacts. These directories must never contain the
persistent model store, run archive or database files.
Archival is enabled only after cleanup succeeds. A cleanup failure cannot archive
the surviving files as evidence from the new build.

The local runtime also removes known result and handoff files before environment
preparation. A setup failure therefore cannot leave a previous successful result
under the same expected filename. Unrelated local files are retained by this
runtime cleanup. Persistent models and run records remain under NYC311_HOME.

## Reproduce scheduled operation separately

Follow SETUP.md and pin both repository revisions. The application commit is
passed through the fetch, model, verification and frontend chain. The default
job definitions still follow the main operations branch. For a frozen experiment,
use a separate Jenkins configuration fixed to the recorded operations revision.
Do not interpret a pinned application revision as a fully pinned controller.

Only ingest fetch is scheduled. Successful phases queue the next job without
holding an executor. Collect evidence from every phase and match snapshot and run
identities. A green initial fetch does not establish success of downstream jobs.
The workflow has three jobs and four phases. Verification gates the scheduled
frontend deployment, not every read from the already running viewer.

## Software publication checklist

Record the application and operations release identifiers together. Preserve
dependency locks, configuration hashes, the tested data fixture and generated
reports. Separate newly executed checks from historical reports. The original
code and documentation are available under the [MIT License](../LICENSE).
Piotr Porzuczek maintains the project. Software questions can be sent to
piotr.porzuczek@ug.edu.pl. Dependencies and external data retain their own terms.
The author's production database is not publicly distributed. The original NYC
records remain available from NYC Open Data.
The current SoftwareX guide also asks for a source directory named src. This
change preserves existing package paths and deployment commands. Any packaging
migration should be validated separately before the submission release.

The highest value next measurements are a fresh installation by another person,
repeated daily cycles, storage growth and a second live source deployment. The
application includes a real GitHub Issues export and offline comparison. It is
separate from the production NYC chain. Those measurements should be reported only after execution.
