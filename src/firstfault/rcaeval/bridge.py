"""Serves RCAEval's own prompt and tools for one case, as one line of JSON per message.

It runs in RCAEval's environment, so this project doesn't need RCAEval's libraries.
"""

import json
import sys

from RCAEval.agent.prompt import full_prompt
from RCAEval.agent.toolkit import TOOLS, CaseToolkit

toolkit = CaseToolkit(sys.argv[1])
print(json.dumps({"prompt": full_prompt(toolkit.task), "tools": TOOLS}), flush=True)
for line in sys.stdin:
    call = json.loads(line)
    print(json.dumps(toolkit.call(call["tool"], call["arguments"]), default=str), flush=True)
