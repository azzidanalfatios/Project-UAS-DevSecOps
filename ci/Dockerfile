FROM jenkins/jenkins:lts-jdk21
USER root
RUN apt-get update && apt-get install -y docker.io docker-compose ansible curl && rm -rf /var/lib/apt/lists/*
RUN jenkins-plugin-cli --plugins workflow-aggregator git github-branch-source sonar docker-workflow
