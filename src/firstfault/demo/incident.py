"""Writes the made-up outage in the benchmark's files, so it takes the same way as a real one."""

import json
from datetime import timedelta
from pathlib import Path

from firstfault.demo.cluster import alerts_at, events, objects
from firstfault.demo.story import END, START
from firstfault.demo.traffic import Traffic, logs, metrics, spans
from firstfault.live.collect import (
    LOG_COLUMNS,
    METRIC_COLUMNS,
    OBJECT_COLUMNS,
    SPAN_COLUMNS,
    write_rows,
)


def write_incident(folder: Path) -> dict[str, int]:
    """Write one incident folder, and return how much of everything it holds."""
    (folder / "metrics").mkdir(parents=True)
    (folder / "alerts").mkdir()
    for minute in range(int((END - START) / timedelta(minutes=1)) + 1):
        time = START + timedelta(minutes=minute)
        name = f"alerts_at_{time:%Y-%m-%dT%H-%M-%S}.json"
        (folder / "alerts" / name).write_text(json.dumps(alerts_at(time)), "utf-8")
    calls = Traffic().run()
    bodies = [{"Timestamp": str(time), "Body": body} for time, body in objects()]
    happened = [{"Timestamp": str(END), "Body": event} for event in events()]
    return {
        "objects": write_rows(folder / "k8s_objects_raw.tsv", OBJECT_COLUMNS, bodies),
        "events": write_rows(folder / "k8s_events_raw.tsv", OBJECT_COLUMNS, happened),
        "log lines": write_rows(folder / "otel_logs_raw.tsv", LOG_COLUMNS, logs(calls)),
        "spans": write_rows(folder / "otel_traces_raw.tsv", SPAN_COLUMNS, spans(calls)),
        "metric values": write_rows(
            folder / "metrics" / "prometheus.tsv", METRIC_COLUMNS, metrics(calls)
        ),
    }
