```mermaid
flowchart LR
  Dev-->GitHub-->Jenkins-->SonarQube
  Jenkins-->Ansible-->Nginx-->App-->MySQL
  Prometheus-->App & Exporter
  Prometheus-->Alertmanager-->Discord
  Prometheus-->Grafana
  Filebeat-->Logstash-->Elasticsearch-->Kibana
```
