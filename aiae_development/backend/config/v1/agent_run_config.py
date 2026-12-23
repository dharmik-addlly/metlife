"""Configuration for durable asynchronous agent workflow workers.

The lease controls crash recovery rather than workflow duration; runs have no overall
deadline and workers renew ownership while model or document processing continues.
"""

from pydantic import Field

from config.v1 import BaseSettingsWrapper


class AgentRunConfig(BaseSettingsWrapper):
    """Hold polling and renewable lease settings for agent workers."""

    AIAE_AGENT_WORKFLOW_LANES: int = Field(default=2, ge=1, le=4)
    AIAE_AGENT_RUN_POLL_SECONDS: float = Field(default=1.0, gt=0)
    AIAE_AGENT_RUN_LEASE_SECONDS: int = Field(default=120, ge=30)


agent_run_config = AgentRunConfig()
