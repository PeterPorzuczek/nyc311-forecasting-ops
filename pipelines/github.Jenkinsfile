def evidenceReady = false

pipeline {
    agent { label 'nyc311' }
    options { timestamps(); disableConcurrentBuilds(); skipDefaultCheckout(true); timeout(time: 150, unit: 'MINUTES') }
    stages {
        stage('Clear workspace evidence') {
            steps { dir('artifacts/github') { deleteDir() } }
        }
        stage('Checkout') {
            steps {
                checkout scm
                dir('app') { checkout([$class: 'GitSCM', branches: [[name: params.APP_BRANCH]], userRemoteConfigs: [[url: params.APP_REPO_URL]]]) }
            }
        }
        stage('Install locked dependencies') {
            steps { script { load('scripts/steps.groovy').runPython('app/scripts/bootstrap.py') } }
        }
        stage('Fetch and evaluate GitHub events') {
            steps { script {
                load('scripts/steps.groovy').runPython('-m scripts.github_cycle --app-path app --evidence-dir artifacts/github')
                evidenceReady = true
            } }
        }
    }
    post {
        always { script {
            if (evidenceReady) { archiveArtifacts artifacts: 'artifacts/github/**', allowEmptyArchive: false }
        } }
    }
}
