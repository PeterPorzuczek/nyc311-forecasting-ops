# A separate scheduled GitHub source

The optional `pipelines/github.Jenkinsfile` acquires public issue events, prepares
a panel, selects a model and stores an HTML result. It uses the same event interface
as the offline tutorial. It does not read or write the NYC MongoDB database.

`examples/github-seed.groovy` creates the optional `github-events` job with a daily
11:20 UTC schedule. It is outside `jobs`, so the existing NYC seed does not install
or change it. An administrator can apply this separate reviewed Job DSL, or create
a Pipeline from SCM using `pipelines/github.Jenkinsfile` in the operations repository.
This requires the same administrator trust described in SETUP.md.

Configure the application revision and Python 3.12. GITHUB_EVENT_HOME is an optional
persistent directory outside both repositories. Empty uses `.local/share/github-events`
in the service account home. Public unauthenticated API access is supported. A
separately managed read only GitHub credential can be supplied as GH_TOKEN through
Jenkins credentials binding. Do not put tokens in parameters, source files or logs.

The job exports 184 days ending two days before the current UTC date. The final
forecast targets the following UTC day. Each run has a new directory and retains
input, manifests, model results and logs. A process lock prevents
concurrent publication. `latest.json` changes only after both phases succeed and
the source revisions and input hashes match. All forecast rows must target the
next UTC day fixed at the start of the run. Publication is refused if that target
day has already started. A failed export or model run leaves
the last completed result available. No database or web service is required for
the HTML artifact.

To execute with an already installed application environment:

```text
python -m scripts.github_cycle --app-path ../nyc311-forecasting --home /srv/github-event-study
```

Install the application environment first with `python scripts/bootstrap.py` in
the application checkout. The pipeline performs this step automatically. The
runner requires clean source checkouts and preserves both commit identifiers.

From v1.1.1 the scheduled job groups only by repository, with the fixed category
issue. Recent issues may not yet have triage labels. Two days of elapsed time do
not establish label maturity, so the live job does not use bug, enhancement, docs
or other categories. It rejects category policies and unexpected label files.
The archived categorized example and earlier runs remain retrospective evidence.

Each run fetches the complete 184 day window again. It retains separate exports,
but does not detect per issue revisions or apply the NYC stability admission
rules. Coverage means checked search completeness at extraction time. It does
not prove historical source visibility, final labels or immutable records.
A job definition or a single successful run is not evidence of thirty days of
reliable operation. Independent human reproduction remains a separate study.
