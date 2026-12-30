# Nadi (Flask + MySQL)
Pemantau endpoint `/`, `/health`, `/metrics` dengan pipeline DevSecOps.

## Arsitektur
```mermaid
flowchart LR
  Dev-->GitHub-->Jenkins-->SonarQube
  Jenkins-->Ansible-->Nginx-->App-->MySQL
  Prometheus-->App & Exporter
  Prometheus-->Alertmanager-->Discord
  Prometheus-->Grafana
  Filebeat-->Logstash-->Elasticsearch-->Kibana
```

## Menjalankan (Linux / WSL2 Ubuntu, RAM 16 GB disarankan)
1. `cp .env.example .env` dan `cp monitoring/discord_url.example monitoring/discord_url`, lalu isi.
2. `sudo sysctl -w vm.max_map_count=262144`
3. App + monitoring + log: `docker compose up -d --build --wait`
4. CI: `sudo mkdir -p /var/jenkins_home && cd ci && docker compose up -d --build`
5. Vault per env: salin `vault.yml.example` ke `vault.yml`, isi, `ansible-vault encrypt vault.yml`.
6. Jenkins: Multibranch Pipeline; credential `vault-pass` (file) dan `discord-url` (text); tool `sonar-scanner`; server SonarQube bernama `sonar` (URL `http://sonarqube:9000`).
7. SonarQube: webhook `http://jenkins:8080/sonarqube-webhook/`; Quality Gate: blocker/critical baru = 0, coverage >= 70, duplikasi < 15.
8. GitHub webhook: `https://<url-ngrok>/github-webhook/` (push + pull request).
9. Kibana: setelah ada log, `python3 scripts/kibana_setup.py`. Cek `curl localhost:9200/_cat/indices`.
10. Demo gagal: `docker compose stop app` (ServiceDown) atau `stop db` (error log).
11. Sebelum pipeline deploy production, matikan stack lokal: `docker compose down` (port bentrok).

## Test
`docker build -f docker/Dockerfile --target test -t nadi-test . && docker run --rm nadi-test`

## Trigger pipeline
Push ke `develop` (deploy staging) atau merge ke `main` (ada approval production). PR ke `main` menjalankan CI.

## Lisensi aset
Ikon Lucide; font Inter dan Plus Jakarta Sans. Teks lisensi di `app/static/`.
