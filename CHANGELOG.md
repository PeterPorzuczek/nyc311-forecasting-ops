# Changes

## 1.1.2

This release makes interrupted acquisition recoverable without changing data
admission or model selection. `docs/RELEASE_1_1_2.md` explains the handoff and
the compatible application release.

* Resume a fetch after an explicitly reported temporary source failure, with pauses of 120 and 300 seconds and at most three process attempts. Reuse the reported ingestion identity, including forced refreshes, so committed pages are not downloaded again.
* Reject missing, malformed or changed failure identities. Quality and configuration failures stop the chain immediately. Failed attempts never emit downstream success markers.
* Expose an explicit FORCE_REFRESH option for repairing source admission within the same day.
* Reject forced ingestion during verification and preserve immutable completed runs.

## 1.1.1

* Forecast GitHub repository totals independently of mutable triage labels.
* Reject label based input in the scheduled path and retain failed run evidence.
* Declare full window extraction without claiming NYC style revision admission.
* Prepare citation metadata for the Zenodo archive of the numbered release.

## 1.1.0

* Add a separate optional scheduled GitHub event study and persistent result publication.
* Verify source, events, coverage and label identities before replacing the latest result.
* Preserve completed results when extraction, modeling or identity checks fail.
* Refuse publication after the forecast target day starts or if target dates disagree.
* Archive HTML and machine readable results from the current successful Jenkins build.
* Keep the three NYC jobs and their database configuration unchanged.
* Supply LICENSE.txt alongside the existing MIT LICENSE file.

## 1.0.0

The first numbered research release preserves the three production jobs and
the successful fetch, model, verification and frontend handoff sequence.

* Add strict release verification that rejects dirty trees and skipped checks.
* Accept a separate event export in the combined reproduction command.
* Retain a checksum manifest of the generated verification artifacts.
* Archive JUnit evidence in the Linux and Windows CI jobs.
* Document the trusted Job DSL approval boundary and release citation workflow.

The offline second source does not change the production database, schedule,
viewer, node label or frontend port.
