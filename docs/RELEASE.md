# Reproducing a numbered release

Use application v1.2.0 with operations v1.1.2. The components have independent
version numbers. The original study used the paired v1.1.1 releases.
Release assets contain exact commit
identifiers, commands, dependency versions, JUnit records and file checksums.
Historical controller reports remain separate from this source verification.

From the ops checkout, using the application environment with ops dependencies:

```sh
python -m scripts.research_check --app-path ../nyc311-forecasting --output ../release-checks --mongo-uri mongodb://127.0.0.1:27017 --mongod /absolute/path/to/mongod --event-example ../nyc311-forecasting/examples/github_issues_v1 --strict-release
```

Both checkouts must be clean. The output must be new and outside tracked source.
The runner uses only reserved, random test databases. Production jobs and the
application database are not modified. The second example uses archived public
records and makes no live API requests. Each input and output has a checksum.

The application also has its own Linux CI. It downloads a pinned MongoDB binary
after checking its SHA256 digest, starts an isolated service and runs native
integration, process restart, CLI, Python, frontend and synthetic example checks.
The ops CI runs independently on Linux and Windows and retains JUnit records.
Release assets preserve evidence beyond the CI artifact retention period.

## Citation and archival DOI

The paired v1.1.1 source archives are published in Zenodo as
[application DOI 10.5281/zenodo.24713711](https://doi.org/10.5281/zenodo.24713711)
and [operations DOI 10.5281/zenodo.24713716](https://doi.org/10.5281/zenodo.24713716).
Their contents were compared with the released source. Verification reports and
the paired source manifest are assets of both GitHub releases. Later DOI badge
and citation updates on main do not move the published release tags.

CITATION.cff and the GitHub versioned releases identify the software. A DOI is not
assigned by GitHub. Connect the repository to an authenticated Zenodo account,
enable its GitHub integration and archive the release using the
[Zenodo instructions](https://help.zenodo.org/docs/github/enable-repository/).
Review the creator, affiliation, MIT code license and external data terms before
publishing the archive. Add the actual DOI to citation metadata only after the
record exists. Versioned release notes link the archive when registration completes.

The production demo is an illustrative service and has no long term hosting
guarantee. The source archives, offline inputs and reports are the reproduction
route. Release notes do not imply that the public Jenkins service has deployed
the new source automatically.
