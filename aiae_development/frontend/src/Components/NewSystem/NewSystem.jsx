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
    title: "Choose who reviews each required stage.",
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
    <ol aria-label="Project setup steps" className="grid grid-cols-3 divide-x divide-line">
      {steps.map((step, index) => {
        const number = index + 1;
        const selected = number === current;
        const completed = number < current;

        return (
          <li
            key={step.id}
            aria-current={selected ? "step" : undefined}
            className={`flex min-w-0 flex-col items-start gap-2 px-3 first:pl-0 last:pr-0 sm:flex-row sm:items-center sm:gap-3 sm:px-5 ${
              selected ? "font-semibold text-ink" : completed ? "text-ink-2" : "text-ink-3"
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
            <span className="min-w-0 text-ui">{step.label}</span>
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
  const [commonReviewer, setCommonReviewer] = useState("");
  const [reviewers, setReviewers] = useState({});
  const getStage = (gate) => {
    const selected = commonReviewer || (reviewers[gate] ?? owner);
    return {
      required: true,
      reviewerId: people.some((person) => person.id === selected) ? selected : "",
      eligible: people,
    };
  };
  const requiredReviews = reviewStages;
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
    <div className="flex h-[calc(100dvh-3.5rem)] min-h-0 flex-col bg-[var(--bg-review-canvas)]">
      <header className="shrink-0 border-b border-line bg-panel px-5 py-4 sm:px-8">
        <div className="mx-auto w-full max-w-[1040px]">
          <h1 className="type-page-title">New project</h1>
          <p className="type-subtitle mt-1">{steps[step].title}</p>
        </div>
      </header>

      <div key={step} className="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-8">
        <article className="mx-auto w-full max-w-[1040px] space-y-4">
          <nav aria-label="Project setup" className="border border-line bg-panel px-5 py-4">
            <Stepper current={step + 1} />
          </nav>

          {(error || membersError) && (
            <div role="alert" className="rounded-ctl border border-danger-200 bg-danger-50 px-4 py-3 text-ui text-danger-700">
              {error || "Could not load the workspace members."}
            </div>
          )}

          <section aria-labelledby="project-setup-title" className="border border-line bg-panel">
            <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
              <h2 id="project-setup-title" className="type-section-title">{steps[step].label}</h2>
              <p className="type-caption shrink-0">Step {step + 1} of {steps.length}</p>
            </div>

            {step === 0 && <div className="p-5">
              <ProjectDetails name={name} onNameChange={setName}
                description={description} onDescriptionChange={setDescription}
                owner={owner} onOwnerChange={setOwner} people={people} />
            </div>}

            {step === 1 && <>
              <p className="type-subtitle border-b border-line px-5 py-3">All stages require approval. Choose one reviewer for all stages, or assign reviewers individually.</p>
              <ReviewPolicy getStage={getStage} people={people} missingReviewers={missingReviewers}
                requiredOnly commonReviewerId={commonReviewer}
                onReviewer={(gate, userId) => setReviewers((saved) => ({ ...saved, [gate]: userId }))}
                onUseReviewer={setCommonReviewer} />
            </>}

            {step === 2 && <div className="p-5">
              <Repository embedded error={repositoryError} authorizing={creating} onConnect={finish} />
            </div>}
          </section>
        </article>
      </div>

      <footer aria-label="Project setup actions" className="shrink-0 border-t border-line bg-panel px-5 py-3 sm:px-8">
        <div className="mx-auto w-full max-w-[1040px]">{footer}</div>
      </footer>
      <span className="sr-only" aria-live="polite">Step {step + 1} of {steps.length}: {steps[step].label}</span>
    </div>
  );
}
