"""Governed local planning, editing, checking, and review for AIAE code runs.

This component creates the source-grounded code change plan before any repository write
occurs. The plan records intended files, checks, assumptions and approval evidence.
"""

import hashlib
import json
from pathlib import PurePosixPath
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.code_change_config import CodeChangeConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.code_change.context_sync import prepare_context
from core.v1.services.code_change.layout import ABSENT, validate_layout
from core.v1.services.code_change.repository_context import require_base
from core.v1.services.code_change.repository_utils import git
from core.v1.services.code_change.service_core import _hash_json, _response
from core.v1.services.code_change.verification import freeze_profiles, offered_profiles
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodePlan,
    CodeRunCreate,
    CodeRunResponse,
)
from model.database.v1 import (
    Approval,
    CodeRun,
)
from utils.v1.enum import ApprovalStatus, RoleKey
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
)


class _CodeChangePlan:
    """Define the data and behavior for code change plan."""

    @classmethod
    async def create(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        request: CodeRunCreate,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
    ) -> CodeRunResponse:
        """Create and persist code change plan."""
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, version_id=request.system_version_id
        )
        if scope.system.working_version_id != request.system_version_id:
            raise ConflictError("Code runs require the current working version.")
        if (
            not principal.is_workspace_admin
            and RoleKey.TECHNICAL_OWNER not in scope.system_roles
        ):
            raise AuthorizationError(
                "Technical Owner access is required to start a code run."
            )
        obj = await cls._approved_package(
            session, system_id, request.system_version_id, request.context_package_id
        )
        repo = await cls._repository(system_id, request.repository)
        base_sha = await git("rev-parse", "HEAD", cwd=repo.repo)
        context_text = await cls._package_text(storage, obj)
        profiles = offered_profiles(request.check_commands)
        settings = CodeChangeConfig()
        registry = settings.AIAE_CODE_MCP_TOOLS
        if any(not key or key not in registry for key in request.diagnostics):
            raise BadRequestError("Unknown diagnostic registration.")
        tools = {
            key: hashlib.sha256(registry[key].encode()).hexdigest()
            for key in request.diagnostics
        }
        sources, targets = await validate_layout(
            repo.repo, base_sha, request.operations
        )
        pinned = list(dict.fromkeys(request.allowed_paths + sources))
        if set(pinned).intersection(targets):
            raise BadRequestError("New paths cannot also be existing targets.")
        repository_context, context_audit = await prepare_context(
            repo,
            base_sha,
            request.intent,
            pinned,
            context_text,
            provider,
            targets,
        )
        candidates = pinned
        if request.discover_paths:
            candidates = [
                p
                for p in context_audit["paths"]
                if PurePosixPath(p).name != "AGENTS.md"
            ]
            if not candidates and not targets:
                raise ConflictError("No tracked edit candidates were inspected.")
        candidates = candidates + targets
        context_audit["paths"].extend(targets)
        context_audit["file_hashes"].update(dict.fromkeys(targets, ABSENT))
        context = {
            "diagnostics": list(tools),
            "required_operations": [op.model_dump() for op in request.operations],
            "untrusted_approved_context_package": context_text,
            "task_intent": request.intent,
            "base_sha": base_sha,
            "repository_context": repository_context,
            "editable_paths": candidates,
            "propose_scope": request.discover_paths,
            "allowed_checks": request.check_commands,
            "verification_profiles": {
                key: value.model_dump(mode="json") for key, value in profiles.items()
            },
        }
        plan_prompt = load_agent_prompt(AgentPromptName.CODE_PLAN)
        result = await provider.generate(
            AIRequest(
                system_instruction=plan_prompt,
                messages=(AIMessage(role="user", text=json.dumps(context)),),
                sources=(),
                response_schema=CodePlan,
                model=gemini_config.GEMINI_MODEL,
                prompt_version="code-plan-v3",
                thinking_level="low",
            )
        )
        plan = CodePlan.model_validate(result.output)
        if plan.operations and plan.operations != request.operations:
            raise BadRequestError("Plan changed reserved file operations.")
        plan.operations = request.operations
        if plan.mcp_tools and plan.mcp_tools != tools:
            raise BadRequestError("Planner proposed an unapproved diagnostic.")
        plan.mcp_tools = tools
        plan.docker_contexts = settings.AIAE_CODE_DOCKER_CONTEXTS
        plan.check_image = settings.AIAE_CODE_CHECK_IMAGE
        if not set(sources + targets) <= set(plan.files):
            raise BadRequestError("Plan must include every source and destination.")
        verification = freeze_profiles(plan, profiles, request.check_commands)
        commands = [item["argv"] for item in verification.values()]
        if len(plan.files) != len(set(plan.files)) or not set(plan.files).issubset(
            candidates
        ):
            raise BadRequestError("Generated plan named a file outside allowed paths.")
        allowed_paths = list(plan.files) if request.discover_paths else candidates
        file_hashes = {
            path: context_audit["file_hashes"][path] for path in allowed_paths
        }
        await require_base(repo.repo, base_sha)
        plan_data = plan.model_dump(mode="json")
        plan_hash = _hash_json(
            {
                "plan": plan_data,
                "base_sha": base_sha,
                "context_package_sha256": obj.checksum_sha256,
                "allowed_paths": allowed_paths,
                "check_commands": commands,
                "verification_profiles": verification,
                "repository_context": context_audit,
            }
        )
        run = CodeRun(
            id=uuid4(),
            system_id=system_id,
            system_version_id=request.system_version_id,
            context_package_id=request.context_package_id,
            created_by_id=principal.user_id,
            operation="code_change",
            repo_path=request.repository,
            base_sha=base_sha,
            context_fingerprint=obj.checksum_sha256,
            state="awaiting_plan_approval",
            intent=request.intent,
            plan=plan_data,
            plan_hash=plan_hash,
            allowed_paths=allowed_paths,
            check_commands=commands,
            event_sequence=0,
            state_version=0,
        )
        session.add(run)
        session.add(
            Approval(
                id=uuid4(),
                approval_group_id=run.id,
                system_id=system_id,
                system_version_id=request.system_version_id,
                gate_key="code_plan",
                subject_type="code_run",
                subject_id=run.id,
                required_role_key=RoleKey.TECHNICAL_OWNER,
                requested_by_id=principal.user_id,
                status=ApprovalStatus.PENDING,
                subject_hash=plan_hash,
                input_fingerprint=obj.checksum_sha256,
            )
        )
        cls._event(
            session,
            run,
            "PlanProposed",
            {
                "plan_hash": run.plan_hash,
                "base_sha": base_sha,
                "context_package_sha256": obj.checksum_sha256,
                "selected_file_hashes": file_hashes,
                "model": result.model,
                "prompt_version": "code-plan-v3",
                "prompt_sha256": hashlib.sha256(plan_prompt.encode()).hexdigest(),
                "repository_context": context_audit,
                "verification_profiles": verification,
            },
            principal.user_id,
            correlation_id,
        )
        await session.commit()
        await session.refresh(run)
        return _response(run)
