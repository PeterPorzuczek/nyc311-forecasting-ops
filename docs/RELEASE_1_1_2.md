# Operations release 1.1.2

This release is archived at
[DOI 10.5281/zenodo.25151157](https://doi.org/10.5281/zenodo.25151157).
Its 38 files match the tested source. Later citation updates do not move the tag.

Use this release with application 1.2.0. It records the recovery behavior
already deployed in December. The three NYC jobs and their dependency chain
remain unchanged. The optional GitHub workflow remains separate.

## Recover the same acquisition

A temporary source outage should not require discarding pages already saved.
When the application reports exit status 75 with a valid failure identity,
operations retries the same acquisition after 120 seconds and then 300 seconds.
There are at most three process attempts. The identity also survives forced
refreshes, so retrying does not create an unrelated run or redownload committed
pages. A missing, malformed or changed identity stops recovery.

This policy does not retry every failure. Invalid data, configuration errors,
permanent source responses and failure after the retry budget stop the chain.
Failed attempts do not emit success markers or start modeling. Tests exercise
those boundaries and checkpoint identity across resumed attempts.

## Refresh deliberately and verify separately

The `FORCE_REFRESH` parameter allows an explicit same day source reread when
repairing admission. Verification rejects forced ingestion. Its purpose is to
check the relationship among source, snapshot, forecast and diagnostics, not to
silently replace the model inputs. Completed runs remain immutable.

The frontend job deploys a committed application revision and verifies the
requested forecast run. It can publish an interface correction without
collecting new data or fitting a model. The successful header deployment in
frontend build 40 is an example of that separation.

## What this contributes to MLOps

The application owns the scientific decisions about data and models. Operations
owns when tasks run, how failures stop or resume work, and which result reaches
the viewer. Their recorded handoff makes an operational failure distinguishable
from an unsuitable model or incomplete observations. A green build confirms
the configured checks passed. It does not establish future forecast accuracy.

Continuous integration checks these scripts on Linux and Windows. The native
MongoDB application workflow separately verifies storage and forecasting
behavior. Release attachments retain evidence for the exact commits. No new
fetch or training is required merely to create this release.

The DOI `10.5281/zenodo.24713716` identifies the retained 1.1.1 archive. It must
not be cited as the archive of 1.1.2. Use the new DOI above or the versioned
GitHub release for this code.
