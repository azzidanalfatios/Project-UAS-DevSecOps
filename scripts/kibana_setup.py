"""Jalankan sekali setelah ada log: python scripts/kibana_setup.py"""
import json, urllib.request as u
def post(path, body):
    r = u.Request("http://localhost:5601" + path, json.dumps(body).encode(), {"kbn-xsrf": "1", "Content-Type": "application/json"})
    return json.load(u.urlopen(r))
def obj(kind, id, attrs, refs=()):
    post(f"/api/saved_objects/{kind}/{id}?overwrite=true", {"attributes": attrs, "references": list(refs)})
def ref(name, kind, id): return {"name": name, "type": kind, "id": id}
def source(q=""):
    return {"searchSourceJSON": json.dumps({"query": {"query": q, "language": "kuery"}, "filter": [], "indexRefName": "kibanaSavedObjectMeta.searchSourceJSON.index"})}
INDEX = "kibanaSavedObjectMeta.searchSourceJSON.index"
for i in ("nginx-logs", "app-logs"):
    obj("index-pattern", i, {"title": i + "-*", "timeFieldName": "@timestamp"})
count = {"id": "1", "type": "count", "schema": "metric", "params": {}}
def terms(field, size): return {"id": "2", "type": "terms", "schema": "segment", "params": {"field": field, "size": size, "orderBy": "1", "order": "desc"}}
minute = {"id": "2", "type": "date_histogram", "schema": "segment", "params": {"field": "@timestamp", "interval": "1m"}}
panels = []
for id, title, kind, extra in [("status", "Distribusi status", "pie", terms("status", 10)), ("rpm", "Request per menit", "line", minute),
                              ("top", "Top 10 URL", "histogram", terms("url_path.keyword", 10)), ("total", "Total request 24 jam", "metric", None)]:
    a = {"title": title, "visState": json.dumps({"title": title, "type": kind, "params": {}, "aggs": [count] + ([extra] if extra else [])}), "kibanaSavedObjectMeta": source()}
    obj("visualization", id, a, [ref(INDEX, "index-pattern", "nginx-logs")])
    panels.append(("visualization", id))
obj("search", "errors", {"title": "Error log", "columns": ["level", "message"], "sort": [["@timestamp", "desc"]], "kibanaSavedObjectMeta": source("level: (ERROR or WARN or WARNING)")}, [ref(INDEX, "index-pattern", "app-logs")])
panels.append(("search", "errors"))
obj("dashboard", "nadi", {"title": "Nadi Logs", "timeRestore": True, "timeFrom": "now-24h", "timeTo": "now",
    "panelsJSON": json.dumps([{"panelIndex": str(n), "type": t, "panelRefName": f"p{n}", "gridData": {"x": 24 * (n % 2), "y": 15 * (n // 2), "w": 24, "h": 15, "i": str(n)}, "embeddableConfig": {}} for n, (t, _) in enumerate(panels)])},
    [ref(f"p{n}", t, i) for n, (t, i) in enumerate(panels)])
conn = post("/api/actions/connector", {"name": "log", "connector_type_id": ".server-log", "config": {}, "secrets": {}})
post("/api/alerting/rule", {"name": "Error > 10 dalam 5 menit", "rule_type_id": ".es-query", "consumer": "stackAlerts", "schedule": {"interval": "1m"},
    "params": {"searchType": "esQuery", "index": ["app-logs-*", "nginx-logs-*"], "timeField": "@timestamp", "timeWindowSize": 5, "timeWindowUnit": "m", "threshold": [10], "thresholdComparator": ">", "size": 10,
               "esQuery": json.dumps({"query": {"terms": {"level.keyword": ["ERROR"]}}})},
    "actions": [{"id": conn["id"], "group": "query matched", "params": {"message": "Error log lebih dari 10"}}]})
print("Selesai")
