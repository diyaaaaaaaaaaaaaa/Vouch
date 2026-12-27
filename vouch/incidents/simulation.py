"""Turns settings and load into the percentage of requests or jobs that fail."""

from typing import Any


def _shortfall(demand: float, capacity: float) -> float:
    """Percentage of demand that does not fit."""
    return max(0.0, demand - capacity) * 100 / demand


def error_rate(incident: dict[str, Any], settings: dict[str, Any]) -> float:
    # Settings not read here are harmless at every value the incident allows.
    load = incident["load"]
    failures = [0.0]
    if "db_pool_size" in settings:
        capacity = settings["db_pool_size"] * 1000 / load["query_ms"]
        failures.append(_shortfall(load["traffic_rps"], capacity))
    if "request_timeout_ms" in settings:
        if settings["request_timeout_ms"] < load["response_ms"]:
            failures.append(100.0)
    if "rate_limit_rps" in settings:
        failures.append(_shortfall(load["traffic_rps"], settings["rate_limit_rps"]))
    if "queue_workers" in settings:
        capacity = settings["queue_workers"] * 1000 / load["job_ms"]
        failures.append(_shortfall(load["jobs_per_second"], capacity))
    return max(failures)
