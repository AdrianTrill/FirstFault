"""FirstFault: an AI agent that finds the root cause of Kubernetes incidents."""

import warnings

# Stirrup's web tools, which neither agent uses, warn about a missing proxy library on import.
warnings.filterwarnings("ignore", message="SOCKS support in urllib3")
