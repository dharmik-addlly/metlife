"""Measured workflow timing, attempts and evidence-based quality observations.

The observation journal and read service retain timings and review outcomes
using existing execution and durable run-event tables, without recording model
prompts or secrets.
"""

__all__ = ["observations", "metrics"]
