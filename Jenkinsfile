def fail(s) { echo "Stage ${s} gagal" }
def health(port) {
  sh "for i in 1 2 3; do [ \$(curl -s -o /dev/null -w '%{http_code}' http://host.docker.internal:${port}/health) = 200 ] && exit 0; [ \$i -lt 3 ] && sleep 30; done; exit 1"
}
def deploy(env_, version) {
  withCredentials([file(credentialsId: 'vault-pass', variable: 'VP')]) {
    sh "cd ansible && ansible-playbook deploy.yml -i inventory/${env_} -e app_version=${version} --vault-password-file \$VP"
  }
}
def notify(msg) {
  withCredentials([string(credentialsId: 'discord-url', variable: 'URL')]) {
    sh "curl -fs -H 'Content-Type: application/json' -d '{\"content\":\"${msg}\"}' \$URL || true"
  }
}
pipeline {
  agent any
  triggers { githubPush() }
  options { disableConcurrentBuilds() }
  stages {
    stage('Checkout') { steps { checkout scm } post { failure { script { fail('Checkout') } } } }
    stage('Build') {
      steps {
        sh 'docker build -f docker/Dockerfile --target runtime -t nadi:$BUILD_NUMBER .'
        sh 'docker build -f docker/Dockerfile --target test -t nadi-test:$BUILD_NUMBER .'
      }
      post { failure { script { fail('Build') } } }
    }
    stage('Unit Test') {
      steps {
        sh 'docker rm -f t-$BUILD_NUMBER || true'
        sh 'docker run --name t-$BUILD_NUMBER nadi-test:$BUILD_NUMBER /opt/venv/bin/python -m pytest --cov-report=xml'
        sh 'docker cp t-$BUILD_NUMBER:/build/coverage.xml .'
      }
      post {
        always { sh 'docker rm -f t-$BUILD_NUMBER || true' }
        failure { script { fail('Unit Test') } }
      }
    }
    stage('SAST SonarQube') {
      steps {
        withSonarQubeEnv('sonar') { sh "${tool 'sonar-scanner'}/bin/sonar-scanner" }
        timeout(time: 5, unit: 'MINUTES') { waitForQualityGate abortPipeline: true }
      }
      post { failure { script { fail('SAST') } } }
    }
    stage('Archive Artifact') {
      steps {
        sh 'docker save nadi:$BUILD_NUMBER | gzip > nadi-$BUILD_NUMBER.tar.gz'
        archiveArtifacts 'nadi-*.tar.gz, coverage.xml'
      }
      post { failure { script { fail('Archive') } } }
    }
    stage('Deploy Staging') {
      when { anyOf { branch 'develop'; branch 'main' } }
      steps { script { deploy('staging', env.BUILD_NUMBER) } }
      post { failure { script { fail('Deploy Staging') } } }
    }
    stage('Health Check Staging') {
      when { anyOf { branch 'develop'; branch 'main' } }
      steps { script { health(5001) } }
      post { failure { script { fail('Health Check') } } }
    }
    stage('Production Gate') {
      when { branch 'main' }
      steps { input message: 'Deploy ke production?', ok: 'Deploy' }
      post { failure { script { fail('Gate') } } }
    }
    stage('Deploy Production') {
      when { branch 'main' }
      steps {
        script {
          def prev = sh(script: 'cat /var/jenkins_home/deploy/production/version 2>/dev/null || true', returnStdout: true).trim()
          try {
            deploy('production', env.BUILD_NUMBER)
            health(5000)
            sh 'echo $BUILD_NUMBER > /var/jenkins_home/deploy/production/version'
          } catch (e) {
            stage('Rollback') {
              if (prev) { deploy('production', prev); health(5000) } else { echo 'Belum ada versi lama' }
            }
            throw e
          }
        }
      }
      post { failure { script { fail('Deploy Production') } } }
    }
  }
  post {
    success { script { notify("Build ${env.BUILD_NUMBER} SUKSES") } }
    failure { script { notify("Build ${env.BUILD_NUMBER} GAGAL") } }
  }
}
