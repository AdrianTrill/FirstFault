"""The simplest opponent on RCAEval: one rule and no language model.

It names the services in the order in which their use of CPU, memory, disk or sockets grew. It was
added after the test, to see how hard these cases are.
"""

import json

from stirrup.core.models import LLMClient

from firstfault.data.download import Incident
from firstfault.rcaeval.cases import read_info
from firstfault.rcaeval.load import load_case
from firstfault.runs import Outcome
from firstfault.sandbox.database import open_locked
from firstfault.transcript import Transcript

GROWTH = """
    SELECT service FROM (
        SELECT service, metric,
            median(value) FILTER (time >= $fault) / median(value) FILTER (time < $fault) AS growth
        FROM metrics
        WHERE regexp_matches(metric, '_(cpu|mem|diskio|socket)$') AND service IN $services
        GROUP BY service, metric)
    WHERE isfinite(growth) GROUP BY service ORDER BY max(growth) DESC, service
"""


async def investigate(incident: Incident, _client: LLMClient, _transcript: Transcript) -> Outcome:
    info = read_info(incident.snapshot)
    with open_locked(load_case(incident.snapshot, incident.databases)) as connection:
        parameters = {"fault": info.fault, "services": info.candidate_services}
        rows = connection.execute(GROWTH, parameters).fetchall()
    return Outcome(answer=json.dumps({"ranks": [service for (service,) in rows]}), finished=True)
