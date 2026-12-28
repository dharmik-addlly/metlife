"""Run selected diagnostics as observations, independently from final verification.

Server configuration owns the endpoint and the exact terminal arguments.
"""

import asyncio
import hashlib
import json
import tempfile
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.build.container_process import bounded_check
from core.v1.services.code_change.check_execution import execute_check
from core.v1.services.code_change.repository import LocalRepository
from model.api.v1.code_verification import CodeCheckProfile
from utils.v1.errors import BadRequestError, ConflictError

_VERSION = "2025-06-18"


async def _mcp(name: str, url: str) -> str:
    """Read a registered zero-argument MCP tool over local JSON Streamable HTTP."""
    parsed = urlsplit(url)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "::1"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or "\\" in url
    ):
        raise ConflictError("MCP requires a registered loopback endpoint.")
    headers = {"Accept": "application/json, text/event-stream"}
    async with (
        asyncio.timeout(12),
        httpx.AsyncClient(follow_redirects=False, trust_env=False) as client,
    ):

        async def rpc(method: str, params: dict, *, notify: bool = False) -> dict:
            """Check identity and size of each complete server response."""
            identifier = uuid4().hex
            body = dict(jsonrpc="2.0", method=method, params=params)
            if not notify:
                body["id"] = identifier
            async with client.stream(
                "POST", url, json=body, headers=headers
            ) as response:
                response.raise_for_status()
                if notify and response.status_code == 202:
                    return {}
                if method == "initialize":
                    headers["MCP-Protocol-Version"] = _VERSION
                    if session := response.headers.get("Mcp-Session-Id"):
                        headers["Mcp-Session-Id"] = session
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(data) + len(chunk) > 64_000:
                        raise ConflictError("MCP response exceeds diagnostic limit.")
                    data.extend(chunk)
                value = json.loads(data)
                if (
                    not isinstance(value, dict)
                    or value.get("jsonrpc") != "2.0"
                    or value.get("id") != identifier
                    or not isinstance(value.get("result"), dict)
                ):
                    raise ConflictError("Invalid MCP response.")
                return value["result"]

        info = await rpc(
            "initialize",
            dict(
                protocolVersion=_VERSION,
                capabilities={},
                clientInfo=dict(name="aiae", version="1"),
            ),
        )
        if info.get("protocolVersion") != _VERSION or "tools" not in info.get(
            "capabilities", {}
        ):
            raise ConflictError("MCP tool protocol unavailable.")
        await rpc("notifications/initialized", {}, notify=True)
        result = await rpc("tools/call", dict(name=name, arguments={}))
        content = result.get("content", [])
        if result.get("isError") or not isinstance(content, list):
            raise ConflictError("MCP diagnostic failed.")
        return "\n".join(
            c["text"]
            for c in content
            if isinstance(c, dict)
            and c.get("type") == "text"
            and isinstance(c.get("text"), str)
        )[:4000]


@bounded_check
async def _diagnose(profile: CodeCheckProfile, root: Path) -> dict:
    """Run the exact approved terminal argument vector in a disposable container."""
    with tempfile.TemporaryDirectory(prefix="aiae-diagnostic-") as directory:
        details = await execute_check(profile, root, Path(directory) / "diagnostic.xml")
    return {
        k: details.get(k)
        for k in ("status", "exit_code", "stdout", "stderr", "output_truncated")
    }


async def observe(
    names: list[str], worktree: Path, plan: dict, profiles: list[CodeCheckProfile]
) -> list[dict]:
    """Validate every capability before starting any tool from the batch."""
    checks = dict(zip(plan.get("verification_profile_ids", []), profiles, strict=True))
    settings = CodeChangeConfig()
    jobs = []
    for name in names:
        kind, _, key = name.partition("/")
        if kind == "check" and key in checks and settings.AIAE_CODE_CHECKS_ENABLED:
            jobs.append(partial(_diagnose, checks[key], worktree))
        elif name == "git/diff":
            jobs.append(partial(LocalRepository.diff, worktree, plan["files"]))
        elif kind == "mcp" and key in plan.get("mcp_tools", {}):
            url = settings.AIAE_CODE_MCP_TOOLS.get(key)
            if (
                not url
                or hashlib.sha256(url.encode()).hexdigest() != plan["mcp_tools"][key]
            ):
                raise ConflictError("MCP registration changed. Replan.")
            jobs.append(partial(_mcp, key, url))
        else:
            raise BadRequestError("Tool was not approved for this plan.")
    try:
        results = await run_independent(jobs, limit=3)
    except (TimeoutError, httpx.HTTPError, ValueError) as error:
        raise ConflictError("Diagnostic transport failed.") from error
    return [
        dict(name=name, result=result if name != "git/diff" else result[1][:8000])
        for name, result in zip(names, results, strict=True)
    ]
