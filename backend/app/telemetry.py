"""OpenTelemetry spans and Prometheus metrics. Metric labels are bounded (command, status, code, runner)."""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

tracer = trace.get_tracer("p34-execution-sandbox", "1.0.0")
executions = Counter("p34_executions", "Terminal execution outcomes", ["command", "status"])
policy_denials = Counter("p34_policy_denials", "Requests refused before any process started", ["code"])
attempts = Counter("p34_runner_attempts", "Runner attempts by backend and outcome", ["runner", "outcome"])
terminations = Counter("p34_terminations", "Sandbox terminations by class", ["termination"])
concurrency_rejections = Counter("p34_concurrency_rejections", "Requests refused by the concurrency cap")
duration = Histogram(
    "p34_execution_duration_seconds",
    "End-to-end execution latency, including policy, sandbox, capture and audit",
    ["command"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 15),
)


def configure_tracing():
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    provider = TracerProvider(resource=Resource.create({"service.name": "p34-execution-sandbox"}))
    trace.set_tracer_provider(provider)
    if not endpoint:
        return provider
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces")))
    return provider
