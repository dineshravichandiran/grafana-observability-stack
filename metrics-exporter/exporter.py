"""Synthetic Prometheus exporter simulating a small services fleet.

Generates realistic-looking request rate, error rate, latency, and memory
metrics for each service, with periodic injected incidents (a service spikes
error rate / latency / memory for a few minutes) — so the Grafana dashboards
and alert rules built on top of this have something real to show and
actually fire, not just sit there configured but never triggered.

Not connected to any real infrastructure — purely synthetic, for
demonstrating the observability stack itself.
"""
import random
import threading
import time

from prometheus_client import Gauge, start_http_server

random.seed(20221201)

SERVICES = [
    "App Gateway", "Auth Service", "Billing API", "Order Processing",
    "Search Index", "Notification Service", "Database Cluster", "CDN Edge",
]

request_rate = Gauge("service_request_rate", "Requests per second", ["service"])
error_rate_pct = Gauge("service_error_rate_percent", "Error rate percentage", ["service"])
latency_ms = Gauge("service_latency_ms", "p95 latency in milliseconds", ["service"])
memory_pct = Gauge("service_memory_usage_percent", "Memory usage percentage", ["service"])

# Per-service running state so metrics random-walk instead of jumping randomly every tick.
state = {
    svc: {"rps": random.uniform(20, 200), "error_pct": random.uniform(0.1, 1.0),
          "latency": random.uniform(40, 150), "memory": random.uniform(30, 55),
          "incident_until": 0, "incident_kind": None}
    for svc in SERVICES
}


def walk(value, low, high, step):
    value += random.uniform(-step, step)
    return max(low, min(high, value))


def maybe_start_incident(svc):
    s = state[svc]
    if s["incident_until"] > time.time():
        return
    # Roughly a 1-in-400 chance per tick (~2s ticks) to start a new incident on this service.
    if random.random() < 1 / 400:
        s["incident_kind"] = random.choice(["errors", "latency", "memory"])
        s["incident_until"] = time.time() + random.uniform(90, 240)  # 1.5-4 minutes


def update_metrics():
    while True:
        for svc in SERVICES:
            s = state[svc]
            maybe_start_incident(svc)
            in_incident = s["incident_until"] > time.time()

            s["rps"] = walk(s["rps"], 5, 400, 8)
            s["error_pct"] = walk(s["error_pct"], 0.05, 3.0, 0.3)
            s["latency"] = walk(s["latency"], 20, 250, 10)
            s["memory"] = walk(s["memory"], 25, 65, 2)

            error_boost = s["error_pct"]
            latency_boost = s["latency"]
            memory_boost = s["memory"]
            if in_incident:
                if s["incident_kind"] == "errors":
                    error_boost = s["error_pct"] + random.uniform(15, 35)
                elif s["incident_kind"] == "latency":
                    latency_boost = s["latency"] + random.uniform(400, 900)
                elif s["incident_kind"] == "memory":
                    memory_boost = min(98, s["memory"] + random.uniform(25, 40))
            else:
                s["incident_kind"] = None

            request_rate.labels(service=svc).set(round(s["rps"], 1))
            error_rate_pct.labels(service=svc).set(round(error_boost, 2))
            latency_ms.labels(service=svc).set(round(latency_boost, 1))
            memory_pct.labels(service=svc).set(round(memory_boost, 1))

        time.sleep(2)


if __name__ == "__main__":
    start_http_server(9105)
    thread = threading.Thread(target=update_metrics, daemon=True)
    thread.start()
    print("Synthetic metrics exporter running on :9105/metrics")
    while True:
        time.sleep(60)
