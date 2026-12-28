"""A made-up case in RCAEval's format: payment starts to use five times its CPU and times out."""

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

FAULT = 1_700_000_000
STEP = 5
SERVICES = ["cartservice", "payment", "web"]

type Row = dict[str, object]


def write_bookshop(folder: Path) -> Path:
    case = folder / "tasks" / "re2-ob" / "cases" / "re2-ob-0001"
    case.mkdir(parents=True)
    _write_metrics(case / "metrics.csv")
    _write_logs(case / "logs.csv")
    _write_traces(case / "traces.csv")
    task = {"system": "Bookshop", "inject_time": FAULT, "candidate_services": SERVICES}
    (case / "task.json").write_text(json.dumps(task))
    label = {"case_id": "re2-ob-0001", "service": "payment", "fault": "planted-fault"}
    (folder / "tasks" / "re2-ob.answers.jsonl").write_text(json.dumps(label) + "\n")
    return case


def fault_time() -> datetime:
    return datetime.fromtimestamp(FAULT, UTC).replace(tzinfo=None)


def _write_metrics(path: Path) -> None:
    rows: list[Row] = []
    for moment in range(FAULT - 600, FAULT + 600, STEP):
        broken = moment >= FAULT + 20
        wobble = 0.1 * (moment % 2)
        rows.append(
            {
                "time": moment,
                "payment_cpu": (5 if broken else 1) + wobble,
                "payment_latency-90": 0.9 if broken else 0.1,
                "payment_workload": 2,
                "cartservice_cpu": 0.5 + wobble,
                "web_workload": 10,
                "web_error": 1 if broken else 0,
                "web_latency-90": "",
            }
        )
    _write(path, rows)


def _write_logs(path: Path) -> None:
    lines = [(FAULT - 500 + 10 * i, f"paid order {i}") for i in range(20)]
    lines += [(FAULT + 30 + i, f"timeout calling bank, id '{i}x', try {i}") for i in range(6)]
    rows: list[Row] = [
        {
            "time": "12:00:00",
            "timestamp": moment * 1_000_000_000,
            "container_name": "payment",
            "message": message,
            "error": "bank is closed" if "timeout" in message else "",
        }
        for moment, message in lines
    ]
    _write(path, rows)


def _write_traces(path: Path) -> None:
    rows: list[Row] = []
    for i in range(40):
        moment = FAULT - 200 + 10 * i
        failed = moment >= FAULT + 20
        for span, parent, service, name in (
            ("a", "", "web", "GET /checkout"),
            ("b", "a", "web", "app.CartService/GetCart"),
            ("c", "a", "payment", "app.Payment/Charge"),
        ):
            rows.append(
                {
                    "traceID": f"t{i}",
                    "spanID": f"{span}{i}",
                    "parentSpanID": f"{parent}{i}" if parent else "",
                    "serviceName": service,
                    "operationName": name,
                    "startTime": moment * 1_000_000,
                    "duration": 5_000,
                    "statusCode": 14.0 if failed and service == "payment" else 0.0,
                }
            )
    _write(path, rows)


def _write(path: Path, rows: list[Row]) -> None:
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
