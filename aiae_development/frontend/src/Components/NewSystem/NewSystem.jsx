import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
} from "@heroicons/react/24/outline";
import Approvers, { defaultApprovers } from "./Approvers";
import Inputs from "./Inputs";
import { EMPTY_FILES } from "./emptyFiles";
import Repository from "./Repository";
import { isUsable } from "../../util/intake";
import {
  currentUser,
  newSystemRepository,
} from "../../data/mockData";
import {
  useCreateSystemMutation,
  useGetSourceCategoriesQuery,
  useUploadArtifactMutation,
} from "../../features/systems/systemsApi";
import { sourceCategoryFor } from "../../features/systems/sourceCategories";
import { useWorkspaceInfo } from "../../features/systems/useSystems";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";
import { useToast } from "../ToastNotifications";
import {
  connectRepository,
  skipRepository,
} from "../System/Requirement/repositoryProgress";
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
      "Workspace defaults are already selected — change only what differs.",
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
  const navigate = useNavigate();
  const { regionCode } = useWorkspaceInfo();
  const [createSystem, { isLoading: creating }] = useCreateSystemMutation();
  const [uploadArtifact] = useUploadArtifactMutation();
  const { data: categoryData } = useGetSourceCategoriesQuery();
  const categories = unwrapApi(categoryData) ?? [];
  const { notify } = useToast();
  const [error, setError] = useState("");
  const [step, setStep] = useState(0);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [owner, setOwner] = useState("");
  const [files, setFiles] = useState(EMPTY_FILES);
  const [approvers, setApprovers] = useState(defaultApprovers);
  const [repo, setRepo] = useState({
    organisation: newSystemRepository.organisation,
    project: newSystemRepository.project,
    repository: newSystemRepository.repositories[0],
    defaultBranch: newSystemRepository.defaultBranch,
  });
  const [connected, setConnected] = useState(false);
  const [authorizing, setAuthorizing] = useState(false);
  const timer = useRef(null);

  // Microsoft Entra takes a moment to come back with a token.
  const authorize = () => {
    setAuthorizing(true);
    timer.current = setTimeout(() => {
      setAuthorizing(false);
      setConnected(true);
    }, 900);
  };

  useEffect(() => () => clearTimeout(timer.current), []);

  const last = step === steps.length - 1;

  /* Create the governed project first, then attach the documents the person
     selected. The repository choice is recorded locally for the existing
     repository screens; GitHub itself is a later integration section. */
  const finish = async (later) => {
    if (creating) return;
    setError("");

    try {
      const created = await createSystem({
        system_key: slugifySystemKey(name),
        market_code: regionCode || "IN",
        lifecycle_template_key: "lead-nurturing",
        owners: [],
      }).unwrap();

      const systemId = unwrapApi(created).id;

      if (later) skipRepository(systemId);
      else connectRepository(systemId);

      const entries = Object.entries(files).flatMap(([groupId, list]) =>
        (list ?? []).map((source) => ({ groupId, source })),
      );

      const uploads = [];
      let skipped = 0;

      for (const { groupId, source } of entries) {
        const category = source._file
          ? sourceCategoryFor(groupId, source.name, categories)
          : null;
        if (!source._file || !category) {
          skipped += 1;
          continue;
        }
        uploads.push(
          uploadArtifact({
            systemId,
            file: source._file,
            sourceCategoryKey: category,
          }).unwrap(),
        );
      }

      const results = await Promise.allSettled(uploads);
      const failed =
        skipped + results.filter((result) => result.status === "rejected").length;

      saveIntake(
        systemId,
        entries.map(({ source }) => {
          const rest = { ...source };
          delete rest._file;
          return rest;
        }),
      );

      if (failed) {
        notify({
          level: "warning",
          category: "Context",
          title: "Project created",
          detail: `${failed} of ${entries.length} document${entries.length === 1 ? "" : "s"} could not be uploaded. You can add them again from the project.`,
        });
      }

      navigate(`/systems/${systemId}/context/clarification?creating=1`);
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Could not create the project."));
    }
  };

  const canContinue = last
    ? connected && !creating
    : step === 0
      ? name.trim().length > 0 && Boolean(owner)
      : true;

  const actions = (
    <>
      {last && (
        <button
          type="button"
          className="btn btn--secondary"
          disabled={creating}
          onClick={() => finish(true)}
        >
          Connect later
        </button>
      )}

      {step > 0 && (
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

      <button
        type="button"
        className="btn btn--primary"
        disabled={!canContinue}
        onClick={() => (last ? finish(false) : setStep((s) => s + 1))}
      >
        {creating ? (
          <span aria-hidden="true" className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
        ) : last ? (
          <CheckCircleIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
        ) : (
          <ArrowRightIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
        )}
        {creating ? "Creating…" : "Continue"}
      </button>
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

      {error && (
        <div
          role="alert"
          className="rounded-ctl border border-danger-200 bg-danger-50 px-4 py-3 text-[13px] leading-5 text-danger-700"
        >
          {error}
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
            files={files}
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
          repo={repo}
          onRepoChange={setRepo}
          connected={connected}
          authorizing={authorizing}
          connectedAs={currentUser.name}
          onConnect={authorize}
          summary={{
            name,
            owner,
            docCount: Object.values(files)
              .flat()
              .filter(isUsable).length,
          }}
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
