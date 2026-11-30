# Changes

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
