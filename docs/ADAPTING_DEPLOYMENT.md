# From an offline experiment to a separate deployment

Use the [application adaptation guide](https://github.com/PeterPorzuczek/nyc311-forecasting/blob/main/docs/ADAPTING_DATA.md)
to establish the event, panel and model contracts first. The offline comparison
does not need Jenkins or a database. Keep that first step small.

## Reuse the verification command

The [research verification instructions](RESEARCH.md) explain how to run checks
against a pair of local checkouts and write a new report directory. This command
is maintained on main alongside the deployment scripts. It is not an extra
scheduled pipeline and is not called by the three production jobs.

Its test fixtures prove specific software behavior. They do not automatically
validate a new source adapter. Add tests for the new source's pagination, identity,
date admission and revision behavior in the application repository.

## Isolate the new deployment

Do not point the current NYC jobs at unrelated input data. The current deployment
has explicit NYC assumptions that need review:

| Setting or boundary | Current behavior | Separate deployment action |
| --- | --- | --- |
| Application revision | APP_REPO_URL and APP_BRANCH select code, then the exact commit travels through the chain | Select the adapted application revision |
| Application config | CONFIG_PATH is resolved inside the application checkout | Add a distinct config for the source |
| Database | scripts/runtime.py uses local MongoDB and requires a nyc311_ database prefix | Choose an isolated permitted name or deliberately change and test the naming rule |
| Artifact home | NYC311_HOME contains models, reports, runtime and frontend releases | Use a new persistent directory outside workspaces |
| Jenkins jobs | jobs/nyc311.groovy creates three fixed job names | Give the new chain distinct job names and update every downstream reference |
| Worker | All phases use the nyc311 node label and shared local storage | Select a suitable shared node and consistent storage |
| Schedule | Only ingest is scheduled, at 10:00 America/New_York | Choose the new business timezone and source availability boundary |
| Frontend | The launcher uses main.py front and checks the NYC result contract | Adapt the viewer and verify its health and publication contract |
| Listener | scripts/frontend.py fixes the port at 30130 and allows a loopback or public bind address | Change and test the launcher port or deploy on another host, with a separate process record |

These are current extension points, not a generic deployment profile system.
The present Job DSL has no dataset selector. Reusing the seed unchanged would
manage the existing job names. Do not use it to create a second domain instance.
The launcher has no port environment variable. A different artifact home alone
does not let two frontends share port 30130 on the same host.

## Preserve the stage handoff contract

The application must expose compatible fetch, model and verify commands to reuse
the existing runtime wrapper. Fetch supplies a completed snapshot identifier.
Model receives that identifier and returns a forecast run identifier. Verification
checks the same snapshot and run before frontend deployment is queued.

Keep the chain asynchronous so it also works with one executor. Do not add a
separate model cron that can race the fetch. A new date admission policy belongs
in the application. Jenkins should coordinate successful stages rather than
decide whether missing observations count as zero.

Keep persistent artifacts out of app/artifacts and artifacts in the Jenkins
workspaces. Those directories hold disposable evidence and are cleared before
each build. Match the embedded run and snapshot identifiers when reading reports.

## Freeze an experiment without a permanent research branch

Use main for maintained source and short lived branches for changes. Record the
exact application and ops commits in every research report. For archived work,
preserve the reviewed source release and its input artifacts together.

The current job definitions read ops from main. Application commit handoff alone
does not freeze the complete orchestration. Use a separate controller or job
configuration pinned to the ops commit when testing an archived configuration.
Do not change the running NYC jobs merely to reproduce an old experiment.

## Checks before scheduling the adapted source

1. Run the local example and source specific unit tests.
2. Exercise ingestion and restart against an isolated database and fixture API.
3. Check no duplicate publication on resume and rejection of incompatible snapshots.
4. Validate the adapted Jenkinsfiles on the target controller.
5. Run one manually started complete chain and inspect all four phases.
6. Confirm source timezone, publication cutoff and later observation handling.
7. Enable a single ingest schedule and begin collecting prospective measurements.

The production NYC system is one implemented application of these contracts.
Another live domain remains a new integration project until these checks and
measurements have actually been performed.


## Real offline reuse and its boundary

The application release now includes checked public GitHub Issues exports and a
neutral event_forecast interface. The combined verification command can run this
archive with --event-example. This proves reuse of preparation, features, model
selection and output on a different domain. It does not prove that the three NYC
jobs can operate an arbitrary API unchanged. Their database schema, stage IDs,
publication checks and geographic frontend remain part of the NYC integration.
Use the isolated release command in RELEASE.md before adapting scheduled jobs.
