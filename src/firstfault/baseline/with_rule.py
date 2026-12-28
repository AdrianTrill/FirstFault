"""The standard agent with FirstFault's rule about edits, to measure what the rule alone adds."""

from functools import partial

from firstfault.agent.investigation import PROMPTS, RULES
from firstfault.baseline.agent import PROMPT, investigate

# FirstFault also reads it right after the rules for inclusion, in the same words.
PROMPT_WITH_RULE = PROMPT.replace(RULES, f"{RULES}\n{PROMPTS['edits_rule'].rstrip()}")

investigate_with_rule = partial(investigate, prompt=PROMPT_WITH_RULE)
