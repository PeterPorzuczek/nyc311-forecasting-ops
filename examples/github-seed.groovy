pipelineJob('github-events') {
    description('Separate public GitHub event study. Persistent inputs and reports are isolated from NYC storage.')
    logRotator { numToKeep(30) }
    parameters {
        stringParam('APP_REPO_URL', 'https://github.com/PeterPorzuczek/nyc311-forecasting.git', 'Public application repository')
        stringParam('APP_BRANCH', 'main', 'Reviewed application revision')
        stringParam('GITHUB_EVENT_HOME', '', 'Persistent directory outside both repositories')
        stringParam('PYTHON_BIN', '', 'Python 3.12 executable')
    }
    triggers { cron('TZ=UTC\n20 11 * * *') }
    definition {
        cpsScm {
            scm { git { remote { url('https://github.com/PeterPorzuczek/nyc311-forecasting-ops.git') }; branch('*/main') } }
            scriptPath('pipelines/github.Jenkinsfile')
            lightweight(true)
        }
    }
}
