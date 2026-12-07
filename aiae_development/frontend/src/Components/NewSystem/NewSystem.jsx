import { useMemo, useState } from "react";
import { useSelector } from "react-redux";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  CheckIcon,
} from "@heroicons/react/24/outline";
import Approvers from "./Approvers";
import Inputs from "./Inputs";
import { EMPTY_FILES } from "./emptyFiles";
import Repository from "./Repository";
import { asAttachment, isUsable, reasonOf } from "../../util/intake";
import { selectAuthUser } from "../../features/auth/authSlice";
import {
  connectProjectRepository,
  useCreateSystemMutation,
  useGetSourceCategoriesQuery,
  useGetWorkspaceMembersQuery,
  useUploadArtifactMutation,
} from "../../features/systems/systemsApi";
import { sourceCategoryFor } from "../../features/systems/sourceCategories";
import { useWorkspaceInfo } from "../../features/systems/useSystems";
import { mapWorkspaceMember } from "../../features/systems/systemMappers";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";
import { useToast } from "../ToastNotifications";
import { saveIntake } from "../System/Intake/intakeProgress";

const ICON = { strokeWidth: 1.75 };

const steps = [
  {
    id: "inputs",
    label: "Inputs",
    title: "Add the basics, name who approves it, and point AIAE at your code.",
  },
  {
    id: "approvers",
    label: "Approvers",
    title:
      "Choose who reviews the work, by role or with one approver for all.",
  },
  {
    id: "repository",
    label: "Repository",
    title:
      "Connect the repository AIAE will work on, and check the branch it proposes changes to.",
  },
];

function Stepper({ current }) {
  return (
    <ol className="flex w-full flex-wrap items-center gap-x-3 gap-y-2 sm:flex-nowrap sm:gap-4">
      {steps.map((step, i) => {
        const index = i + 1;
        const last = i === steps.length - 1;
        const state =
          index < current ? "done" : index === current ? "current" : "todo";

        return (
          <li
            key={step.id}
            className={`flex min-w-0 items-center gap-2.5 sm:gap-4 ${
              last ? "" : "flex-1"
            }`}
          >
            <span className="flex shrink-0 items-center gap-2">
              <span
                className={`grid h-7 w-7 place-items-center rounded-full text-[13px] font-semibold transition-colors duration-150 ${
                  state === "todo"
                    ? "bg-n-100 text-ink-3"
                    : "bg-primary text-on-solid"
                }`}
              >
                {state === "done" ? (
                  <CheckIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                ) : (
                  index
                )}
              </span>

              <span
                className={`text-[14px] ${
                  state === "todo"
                    ? "font-medium text-ink-3"
                    : "font-semibold text-ink"
                }`}
                aria-current={state === "current" ? "step" : undefined}
              >
                {step.label}
              </span>
            </span>

            {!last && (
              <span
                aria-hidden="true"
                className={`h-px min-w-6 flex-1 ${
                  index < current ? "bg-primary" : "bg-n-200"
                }`}
              />
            )}
          </li>
        );
      })}
    </ol>
  );
}

function slugifySystemKey(value) {
  const slug = String(value ?? "")
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80);

  return slug.length >= 2 ? slug : `project-${Date.now().toString(36)}`;
}

export default function NewSystem() {
  const uploaderId = useSelector(selectAuthUser)?.user_id;
  const navigate = useNavigate();
  const { regionCode } = useWorkspaceInfo();
  const [createSystem] = useCreateSystemMutation();
  const [uploadArtifact] = useUploadArtifactMutation();
  const { data: categoryData } = useGetSourceCategoriesQuery();
  const { data: memberships, isError: membersError } = useGetWorkspaceMembersQuery();
  const people = useMemo(() => {
    const members = (memberships?.items ?? [])
      .filter((member) => member.status === "active")
      .map(mapWorkspaceMember);
    return Array.from(
      new Map(members.map((member) => [member.userId, { ...member, id: member.userId }])).values(),
    );
  }, [memberships]);
  const categories = unwrapApi(categoryData) ?? [];
  const { notify } = useToast();
  const [error, setError] = useState("");
  const [creating, setCreating] = useState(false);
  const [step, setStep] = useState(0);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [owner, setOwner] = useState("");
  const [files, setFiles] = useState(EMPTY_FILES);
  const [approvers, setApprovers] = useState({});
  const [approvalMode, setApprovalMode] = useState("roles");
  const [singleApprover, setSingleApprover] = useState("");
  const [createdProject, setCreatedProject] = useState(null);

  const last = step === steps.length - 1;

  // Create the project first so each accepted upload attaches to its initial version.
  const finish = async (repository, token) => {
    if (creating) return false;
    setError("");
    if (!createdProject && approvalMode === "single" && !people.some((person) => person.id === singleApprover)) {
      setError("Choose an active workspace member as the approver for all four roles.");
      setStep(1);
      return false;
    }

    const entries = Object.entries(files).flatMap(([groupId, list]) =>
      list.map((source) => ({
        source: asAttachment(source, uploaderId),
        category: sourceCategoryFor(groupId, source.name, categories),
      })),
    );
    const invalidFile = entries.find(({ source, category }) =>
      !isUsable(source) || !source._file || !category,
    );
    if (!createdProject && invalidFile) {
      const { source, category } = invalidFile;
      const reason = reasonOf(source) || (!category
        ? "The file type does not match this source category."
        : "Choose the file again.");
      setError(`${source.name}. ${reason}`);
      setStep(0);
      return false;
    }

    const owners = Object.entries({ ...(approvalMode === "roles" ? approvers : {}), business_owner: owner })
      .filter(([, userId]) => Boolean(userId))
      .map(([roleKey, userId]) => ({
        user_id: userId,
        role_key: roleKey,
        is_primary: true,
      }));

    setCreating(true);
    try {
      let project = createdProject;
      if (!project) {
        const created = await createSystem({
        system_key: slugifySystemKey(name),
        display_name: name.trim(),
        description: description.trim() || null,
        market_code: regionCode || "IN",
        lifecycle_template_key: "lead-nurturing",
        owners,
        ...(approvalMode === "single" && { single_approver_id: singleApprover }),
      }).unwrap();

        const systemId = unwrapApi(created).id;

      const results = await Promise.allSettled(
        entries.map(async ({ source, category }) => {
          const { _file: file, ...metadata } = source;
          const uploaded = unwrapApi(await uploadArtifact({
            systemId,
            file,
            sourceCategoryKey: category,
          }).unwrap());
          return { ...metadata, id: uploaded.id };
        }),
      );
      const storedSources = results.flatMap((result) =>
        result.status === "fulfilled" ? [result.value] : [],
      );
      const failed = entries.length - storedSources.length;
      saveIntake(systemId, storedSources);

      if (failed) {
        notify({
          level: "warning",
          category: "Context",
          title: "Project created",
          detail: `${failed} of ${entries.length} document${entries.length === 1 ? "" : "s"} could not be uploaded. You can add them again from the project.`,
        });
      }

        project = { systemId, startContext: !failed && storedSources.length > 0 };
        setCreatedProject(project);
      }

      if (repository) await connectProjectRepository(project.systemId, repository, token);
      navigate(`/systems/${project.systemId}/context/clarification${project.startContext ? "?creating=1" : ""}`);
      return true;
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Could not save the project or connect the repository."));
      return false;
    } finally {
      setCreating(false);
    }
  };

  const canContinue = step === 0
      ? name.trim().length > 0 && people.some((person) => person.id === owner)
      : approvalMode !== "single" || people.some((person) => person.id === singleApprover);

  const actions = (
    <>
      {last && (
        <button
          type="button"
          className="btn btn--secondary"
          disabled={creating}
          onClick={() => finish()}
        >
          {createdProject ? "Continue without connecting" : "Connect later"}
        </button>
      )}

      {step > 0 && !createdProject && (
        <button
          type="button"
          className="btn btn--secondary"
          disabled={creating}
          onClick={() => setStep((s) => s - 1)}
        >
          <ArrowLeftIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          Back
        </button>
      )}

      {!last && <button
        type="button"
        className="btn btn--primary"
        disabled={!canContinue}
        onClick={() => setStep((s) => s + 1)}
      >
        {(
          <ArrowRightIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
        )}
        Continue
      </button>}
    </>
  );

  const cancel = (
    <button
      type="button"
      className="btn btn--secondary"
      onClick={() => navigate("/systems")}
    >
      Cancel
    </button>
  );

  return (
    <div className="flex flex-col gap-5">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Onboarding
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              New Project
            </h1>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
              {steps[step].title}
            </p>
          </div>

          <div className="w-full lg:max-w-[520px]">
            <Stepper current={step + 1} />
          </div>
        </header>
      </article>

      {(error || membersError) && (
        <div
          role="alert"
          className="rounded-ctl border border-danger-200 bg-danger-50 px-4 py-3 text-[13px] leading-5 text-danger-700"
        >
          {error || "Could not load the workspace members."}
        </div>
      )}

      {step === 0 && (
        <div className="card px-6 py-6 sm:px-7">
          <Inputs
            name={name}
            onNameChange={setName}
            description={description}
            onDescriptionChange={setDescription}
            owner={owner}
            onOwnerChange={setOwner}
            people={people}
            files={files}
            uploaderId={uploaderId}
            onFilesChange={setFiles}
            footer={
              <span className="flex flex-wrap items-center gap-3">
                {cancel}
                {actions}
              </span>
            }
          />
        </div>
      )}

      {step === 1 && (
        <div className="card px-6 py-6 sm:px-7">
          <Approvers
            approvers={approvers}
            onApproversChange={setApprovers}
            approvalMode={approvalMode}
            onApprovalModeChange={setApprovalMode}
            singleApprover={singleApprover}
            onSingleApproverChange={setSingleApprover}
            owner={owner}
            people={people}
            footer={
              <span className="flex flex-wrap items-center gap-3">
                {cancel}
                {actions}
              </span>
            }
          />
        </div>
      )}

      {step === 2 && (
        <Repository
          authorizing={creating}
          onConnect={finish}
          footer={
            <div className="flex flex-wrap items-center justify-end gap-3">
              {cancel}
              {actions}
            </div>
          }
        />
      )}

      <span className="sr-only" aria-live="polite">
        Step {step + 1} of {steps.length}: {steps[step].label}
      </span>
    </div>
  );
}
