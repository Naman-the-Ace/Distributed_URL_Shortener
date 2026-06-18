"""Small Prometheus registry with low-cardinality application metrics."""

from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter("lattice_http_requests_total", "HTTP requests", ["method", "route", "status", "instance"])
HTTP_LATENCY = Histogram(
    "lattice_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "route", "instance"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5),
)
CACHE_OPERATIONS = Counter("lattice_cache_operations_total", "Cache operations", ["operation", "result"])
RATE_LIMIT_DECISIONS = Counter("lattice_rate_limit_decisions_total", "Rate-limit decisions", ["policy", "decision"])
ANALYTICS_EVENTS = Counter("lattice_analytics_events_total", "Analytics pipeline events", ["stage", "result"])
