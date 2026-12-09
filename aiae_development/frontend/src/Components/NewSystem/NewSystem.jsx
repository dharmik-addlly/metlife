import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  CheckIcon,
} from "@heroicons/react/24/outline";
import ReviewPolicy from "../System/ReviewPolicy";
import { reviewStages } from "../System/reviewPolicyStages";
import ProjectDetails from "./ProjectDetails";
import Repository from "./Repository";
import {
  connectProjectRepository,
  useCreateSystemMutation,
  useGetWorkspaceMembersQuery,
} from "../../features/systems/systemsApi";
import { useWorkspaceInfo } from "../../features/systems/useSystems";
import { mapWorkspaceMember } from "../../features/systems/systemMappers";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";

const ICON = { strokeWidth: 1.75 };

const steps = [
  {
    id: "details",
    label: "Project details",
    title: "Set up your project, then add documents in Requirements under Inputs.",
  },
  {
    id: "approvers",
    label: "Review policy",
    title: "Choose which stages need approval and who reviews them.",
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
    <ol aria-label="Project setup steps" className="grid grid-cols-3 gap-3 sm:gap-5">
      {steps.map((step, index) => {
        const number = index + 1;
        const selected = number === current;
        const completed = number < current;

        return (
          <li
            key={step.id}
            aria-current={selected ? "step" : undefined}
            className={`flex min-w-0 flex-col items-start gap-2 border-t-2 pt-3 text-xs font-medium sm:flex-row sm:items-center sm:gap-2.5 sm:text-sm ${
              selected ? "border-primary font-semibold text-ink"
                : completed ? "border-primary/40 text-ink-2" : "border-line text-ink-3"
            }`}
          >
            <span
              className={`grid size-6 shrink-0 place-items-center rounded-full text-xs font-semibold transition-colors duration-150 motion-reduce:transition-none ${
                selected ? "bg-primary text-on-solid"
                  : completed ? "bg-primary/10 text-primary-ink" : "bg-n-100 text-ink-3"
              }`}
            >
              {completed ? <>
                <span className="sr-only">Step {number}, completed.</span>
                <CheckIcon className="size-3.5" aria-hidden="true" {...ICON} />
              </> : number}
            </span>
            <span className="min-w-0 leading-tight">{step.label}</span>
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
  const [createSystem] = useCreateSystemMutation();
  const { data: memberships, isError: membersError } = useGetWorkspaceMembersQuery();
  const people = useMemo(() => {
    const members = (memberships?.items ?? [])
      .filter((member) => member.status === "active")
      .map(mapWorkspaceMember);
    return Array.from(
      new Map(members.map((member) => [member.userId, { ...member, id: member.userId }])).values(),
    );
  }, [memberships]);
  const [error, setError] = useState("");
  const [creating, setCreating] = useState(false);
  const [step, setStep] = useState(0);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [owner, setOwner] = useState("");
  const [reviewGates, setReviewGates] = useState({});
  const [reviewers, setReviewers] = useState({});
  const getStage = (gate) => {
    const selected = reviewers[gate] ?? owner;
    return {
      required: reviewGates[gate] ?? (gate === "context" || gate === "requirements"),
      reviewerId: people.some((person) => person.id === selected) ? selected : "",
      eligible: people,
    };
  };
  const requiredReviews = reviewStages.filter(([gate]) => getStage(gate).required);
  const missingReviewers = requiredReviews.filter(([gate]) => !getStage(gate).reviewerId).length;
  const [createdProject, setCreatedProject] = useState(null);
  const [repositoryError, setRepositoryError] = useState(null);

  const last = step === steps.length - 1;

  const finish = async (repository, token) => {
    if (creating) return false;
    setError("");
    setRepositoryError(null);
    if (!createdProject && missingReviewers) {
      setError("Choose a reviewer for every required stage.");
      setStep(1);
      return false;
    }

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
          owners: [{ user_id: owner, role_key: "business_owner", is_primary: true }],
          review_gates: Object.fromEntries(reviewStages.map(([gate]) => [gate, getStage(gate).required])),
          review_gate_approvers: Object.fromEntries(requiredReviews.map(([gate]) => [gate, getStage(gate).reviewerId])),
        }).unwrap();

        project = { systemId: unwrapApi(created).id };
        setCreatedProject(project);
      }

      if (repository) {
        try {
          await connectProjectRepository(project.systemId, repository, token);
        } catch (connectionError) {
          setRepositoryError(connectionError);
          return false;
        }
      }
      navigate(`/systems/${project.systemId}/context/inputs`);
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
      : !missingReviewers;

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
        Continue
        <ArrowRightIcon className="size-4 shrink-0" aria-hidden="true" {...ICON} />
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

  const footer = (
    <div className="flex flex-wrap items-center gap-2.5 sm:gap-3">
      {cancel}
      <div className="ml-auto flex flex-wrap items-center justify-end gap-2.5 sm:gap-3">
        {actions}
      </div>
    </div>
  );

  return (
    <div className="min-h-[calc(100dvh-3.5rem)] bg-surface">
      <article className="mx-auto w-full max-w-[900px] px-5 pb-8 pt-6 sm:px-8 sm:pt-10">
        <header className="border-b border-line pb-4">
          <h1 className="text-2xl font-semibold leading-tight tracking-[-0.02em] text-ink sm:text-[28px]">
            New Project
          </h1>
          <p className="mt-2 max-w-prose text-sm leading-5 text-ink-2">
            {steps[step].title}
          </p>
          <div className="mt-6 sm:mt-7">
            <Stepper current={step + 1} />
          </div>
        </header>

        {(error || membersError) && (
          <div
            role="alert"
            className="mt-4 rounded-ctl border border-danger-200 bg-danger-50 px-4 py-3 text-sm leading-5 text-danger-700"
          >
            {error || "Could not load the workspace members."}
          </div>
        )}

        <div className="pt-5 sm:pt-6">
          {step === 0 && <ProjectDetails
            name={name}
            onNameChange={setName}
            description={description}
            onDescriptionChange={setDescription}
            owner={owner}
            onOwnerChange={setOwner}
            people={people}
            footer={footer}
          />}

          {step === 1 && <>
            <p className="hint mb-3">Context and Business requirements need approval by default. Turn on other approvals if your team needs them. Build and test checks still run.</p>
            <div className="overflow-hidden rounded-card border border-line">
              <ReviewPolicy getStage={getStage} people={people} missingReviewers={missingReviewers}
                onToggle={(gate, required) => setReviewGates((saved) => ({ ...saved, [gate]: required }))}
                onReviewer={(gate, userId) => setReviewers((saved) => ({ ...saved, [gate]: userId }))}
                onUseReviewer={(userId) => setReviewers((saved) => ({
                  ...saved, ...Object.fromEntries(requiredReviews.map(([gate]) => [gate, userId])),
                }))} />
            </div>
            <div className="mt-5">{footer}</div>
          </>}

          {step === 2 && <Repository
            error={repositoryError}
            authorizing={creating}
            onConnect={finish}
            footer={footer}
          />}
        </div>
      </article>

      <span className="sr-only" aria-live="polite">
        Step {step + 1} of {steps.length}: {steps[step].label}
      </span>
    </div>
  );
}
