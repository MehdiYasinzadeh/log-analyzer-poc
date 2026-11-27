#!/usr/bin/env python3
"""
OTLP Test Burst Emitter for aiops-orchestrator.
Sends exactly 10 normal INFO logs and 3 diverse ERROR logs interleaved among them
via standard OpenTelemetry OTLP/HTTP JSON (POST /v1/logs), then exits cleanly.
"""

import argparse
import os
import time
import requests


NORMAL_LOGS = [
    ("ir.mehdi.OrderController", "http-nio-8080-exec-1", "Incoming GET /api/v1/orders/1042 completed in 18ms"),
    ("ir.mehdi.CatalogService", "http-nio-8080-exec-2", "Loaded 24 active catalog items from Caffeine cache"),
    ("ir.mehdi.UserSessionFilter", "http-nio-8080-exec-3", "Validated session for user_id=4091"),
    ("ir.mehdi.InventoryService", "http-nio-8080-exec-4", "Stock check passed for sku=SKU-9812 (available=45)"),
    ("ir.mehdi.PricingEngine", "http-nio-8080-exec-5", "Calculated cart total=1250000 IRR with standard tier"),
    ("ir.mehdi.NotificationWorker", "vt-worker-12", "Dispatched order confirmation event to queue"),
    ("ir.mehdi.HealthIndicator", "actuator-1", "Readiness probe check OK (uptime=412s)"),
    ("ir.mehdi.CheckoutController", "http-nio-8080-exec-6", "Created checkout session chk_88219a for cart=551"),
    ("ir.mehdi.AuditLogger", "vt-worker-15", "Recorded audit trail entry for action=ORDER_VIEW"),
    ("ir.mehdi.MetricsExporter", "metrics-1", "Flushed JVM & Tomcat connection metrics snapshot"),
]

ERROR_LOGS = [
    (
        "org.hibernate.engine.jdbc.spi.SqlExceptionHelper",
        "http-nio-8080-exec-7",
        "SQL Error: 0, SQLState: 42601 - ERROR: syntax error at or near \"WHERE\"",
        "java.sql.SQLException: ERROR: syntax error at or near \"WHERE\"\n"
        "\tat org.postgresql.core.v3.QueryExecutorImpl.receiveErrorResponse(QueryExecutorImpl.java:2725)\n"
        "\tat ir.mehdi.OrderRepository.findPendingOrders(OrderRepository.java:64)",
    ),
    (
        "com.zaxxer.hikari.pool.HikariPool",
        "http-nio-8080-exec-8",
        "HikariPool-1 - Connection is not available, request timed out after 30000ms.",
        "java.sql.SQLTransientConnectionException: HikariPool-1 - Connection is not available\n"
        "\tat com.zaxxer.hikari.pool.HikariPool.getConnection(HikariPool.java:213)\n"
        "\tat org.springframework.jdbc.datasource.DataSourceUtils.getConnection(DataSourceUtils.java:141)",
    ),
    (
        "org.springframework.web.client.RestClient",
        "vt-worker-19",
        "I/O error on POST request for \"https://payment-gateway.internal:8443/pay\": Connection refused",
        "java.net.ConnectException: Connection refused\n"
        "\tat java.base/sun.nio.ch.Net.connect0(Native Method)\n"
        "\tat ir.mehdi.PaymentClient.charge(PaymentClient.java:88)",
    ),
]


def build_sequence():
    """Interleave 3 ERROR logs among 10 INFO logs (total 13 logs)."""
    sequence = []
    # 2 normal, 1 error, 3 normal, 1 error, 3 normal, 1 error, 2 normal
    normal_iter = iter(NORMAL_LOGS)
    error_iter = iter(ERROR_LOGS)

    pattern = ["N", "N", "E", "N", "N", "N", "E", "N", "N", "N", "E", "N", "N"]
    for item in pattern:
        if item == "N":
            logger, thread, msg = next(normal_iter)
            sequence.append(("INFO", 9, logger, thread, msg, None))
        else:
            logger, thread, msg, stack = next(error_iter)
            sequence.append(("ERROR", 17, logger, thread, msg, stack))
    return sequence


def to_otlp_payload(service_name: str, environment: str, sequence: list) -> dict:
    scope_logs = []
    base_ns = time.time_ns()

    for idx, (severity_text, severity_num, logger, thread, msg, stack) in enumerate(sequence):
        attrs = [{"key": "thread.name", "value": {"stringValue": thread}}]
        if stack:
            attrs.append({"key": "exception.stacktrace", "value": {"stringValue": stack}})

        scope_logs.append({
            "scope": {"name": logger},
            "logRecords": [
                {
                    "timeUnixNano": str(base_ns + idx * 50_000_000),
                    "severityText": severity_text,
                    "severityNumber": severity_num,
                    "body": {"stringValue": msg},
                    "attributes": attrs,
                }
            ],
        })

    return {
        "resourceLogs": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": service_name}},
                        {"key": "deployment.environment.name", "value": {"stringValue": environment}},
                    ]
                },
                "scopeLogs": scope_logs,
            }
        ]
    }


def main():
    parser = argparse.ArgumentParser(description="Send 10 INFO + 3 ERROR OTLP logs to aiops-orchestrator")
    parser.add_argument(
        "--url",
        default=os.environ.get("OTLP_LOGS_URL", "http://localhost:8080/v1/logs"),
        help="OTLP /v1/logs endpoint URL (default: http://localhost:8080/v1/logs)",
    )
    parser.add_argument("--service", default="poc-spring-otlp", help="Service name label")
    parser.add_argument("--env", default="test", help="Environment label")
    args = parser.parse_args()

    sequence = build_sequence()
    payload = to_otlp_payload(args.service, args.env, sequence)

    print(f"Sending {len(sequence)} OTLP logs (10 INFO + 3 ERROR) to {args.url} ...")
    resp = requests.post(
        args.url,
        json=payload,
        headers={"Content-Type": "application/json"},
        timeout=10,
    )
    resp.raise_for_status()
    print(f"Success! HTTP {resp.status_code} - All 13 logs accepted by aiops-orchestrator. Done.")


if __name__ == "__main__":
    main()
