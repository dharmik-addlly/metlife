import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  CheckIcon,
} from "@heroicons/react/24/outline";
import PersonPicker from "../../util/PersonPicker";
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
import "./NewSystem.css";

const ICON = { strokeWidth: 1.75 };

const steps = [
  { label: "Details", title: "Project details", description: "Give the project a name and choose its owner." },
  { label: "Reviewers", title: "Assign reviewers", description: `All ${reviewStages.length} stages require approval. You can assign reviewers here and adjust them later in Project settings.` },
  { label: "Repository", title: "Create your project", description: "Start with your project documents. You can connect GitHub now or later." },
];

const REPOSITORY_FORM = "new-project-repository";

function Stepper({ current }) {
  return <ol aria-label="Project setup steps" className="grid grid-cols-3 divide-x divide-line">
    {steps.map(({ label }, index) => {
      const selected = index === current;
      const completed = index < current;
      return <li key={label} aria-current={selected ? "step" : undefined}
        className={`flex min-w-0 items-center gap-1.5 px-2.5 py-2 first:pl-0 last:pr-0 max-[359px]:flex-col max-[359px]:items-start max-[359px]:gap-1 sm:gap-2.5 sm:px-4 ${selected ? "font-semibold text-ink" : "text-ink-2"}`}>
        <span className={`grid size-5 shrink-0 place-items-center rounded-full text-xs font-semibold sm:size-6 ${selected
          ? "bg-primary text-on-solid" : completed ? "bg-primary/10 text-primary-ink" : "bg-n-100 text-ink-3"}`}>
          {completed ? <>
            <span className="sr-only">Completed</span>
            <CheckIcon className="size-3.5" aria-hidden="true" {...ICON} />
          </> : index + 1}
        </span>
        <span className="min-w-0 text-xs sm:text-sm">{label}</span>
      </li>;
    })}
  </ol>;
}

function Choice({ name, value, selected, onChange, label, description, disabled }) {
  return <label className={`flex min-w-0 cursor-pointer items-start gap-2.5 rounded-ctl border px-3 py-3 has-[:disabled]:cursor-default ${selected
    ? "border-primary bg-blue-25" : "border-line hover:border-ink-3"}`}>
    <input type="radio" name={name} value={value} checked={selected} disabled={disabled}
      onChange={() => onChange(value)} className="mt-0.5 size-4 shrink-0 accent-primary" />
    <span className="min-w-0">
      <span className="block text-sm font-medium text-ink">{label}</span>
      <span className="type-caption mt-0.5 block">{description}</span>
    </span>
  </label>;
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
  const { data: memberships, isError: membersError, isLoading: membersLoading, refetch: retryMembers } = useGetWorkspaceMembersQuery();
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
  const sectionTitle = useRef(null);
  useEffect(() => {
    if (step > 0) sectionTitle.current?.focus({ preventScroll: true });
  }, [step]);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [owner, setOwner] = useState("");
  const [reviewMode, setReviewMode] = useState("same");
  const [commonReviewer, setCommonReviewer] = useState("");
  const [repositoryMode, setRepositoryMode] = useState("later");
  const [reviewers, setReviewers] = useState({});
  const sharedReviewer = commonReviewer || owner;
  const getStage = (gate) => {
    const selected = reviewMode === "same" ? sharedReviewer : reviewers[gate] ?? owner;
    return {
      required: true,
      reviewerId: people.some((person) => person.id === selected) ? selected : "",
      eligible: people,
    };
  };
  const missingReviewers = reviewStages.filter(([gate]) => !getStage(gate).reviewerId).length;
  const [createdProject, setCreatedProject] = useState(null);
  const [repositoryError, setRepositoryError] = useState(null);

  const last = step === steps.length - 1;

  const finish = async (repository, token) => {
    if (creating) return false;
    if (!createdProject && (!name.trim() || !people.some(({ id }) => id === owner))) {
      setError("Enter a project name and select an active project owner.");
      setStep(0);
      return false;
    }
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
          review_gate_approvers: Object.fromEntries(reviewStages.map(([gate]) => [gate, getStage(gate).reviewerId])),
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

  const activeStep = steps[step];
  const ownerName = people.find(({ id }) => id === owner)?.name;
  const reviewerName = people.find(({ id }) => id === sharedReviewer)?.name;
  const connectNow = repositoryMode === "connect";
  const primaryLabel = !last ? step === 0 ? "Continue to reviewers" : "Continue to repository"
    : creating ? connectNow ? "Connecting…" : "Creating project…"
      : createdProject ? connectNow ? "Retry connection" : "Open project"
        : connectNow ? "Connect and create" : "Create project";

  const next = () => {
    setError("");
    setStep((current) => current + 1);
  };

  return (
    <div className="@container/setup flex h-[calc(100dvh-3.5rem)] min-h-0 flex-col bg-[var(--bg-review-canvas)] px-4 pt-4 pb-3 sm:px-8 sm:pt-8 sm:pb-6">
      <article className="mx-auto flex min-h-0 w-full max-w-[1056px] flex-col">
        <header className="mb-4 shrink-0 sm:mb-6">
          <h1 className="text-2xl leading-tight font-semibold tracking-tight text-ink sm:text-[26px]">New project</h1>
          <p className="type-subtitle mt-1">Set up a project before you add your documents.</p>
        </header>

        <div className="flex min-h-0 flex-col overflow-hidden rounded-[var(--radius-card)] border border-line bg-panel">
          <nav aria-label="Project setup" className="shrink-0 border-b border-line px-4 py-2 sm:px-6">
            <Stepper current={step} />
          </nav>

          <div key={step} className="new-project-step min-h-0 overflow-y-auto overscroll-contain">
            <div className="grid min-w-0 @min-[740px]/setup:grid-cols-[minmax(0,1fr)_minmax(216px,27%)]">
              <section aria-labelledby="project-setup-title" className="min-w-0 px-4 py-5 sm:px-6 sm:py-6">
                <h2 id="project-setup-title" ref={sectionTitle} tabIndex={-1}
                  className="type-section-title focus:outline-none">{activeStep.title}</h2>
                <p className="type-subtitle mt-1 max-w-[62ch]">{activeStep.description}</p>

                {(error || membersError) && <div role="alert"
                  className="mt-4 rounded-ctl border border-danger-200 bg-danger-50 px-3 py-2.5 text-sm text-danger-700">
                  {error || "Could not load workspace members."}
                  {membersError && <button type="button" className="link ml-2" onClick={retryMembers}>Retry</button>}
                </div>}

                {step === 0 && <div className="mt-5">
                  <ProjectDetails name={name} onNameChange={setName}
                    description={description} onDescriptionChange={setDescription}
                    owner={owner} onOwnerChange={setOwner} people={people}
                    membersLoading={membersLoading} />
                </div>}

                {step === 1 && <div className="mt-5 space-y-4">
                  <fieldset className="grid gap-2 sm:grid-cols-2">
                    <legend className="sr-only">Reviewer assignment</legend>
                    <Choice name="review-mode" value="same" selected={reviewMode === "same"} onChange={setReviewMode}
                      label="One reviewer for all stages" description="The project owner is selected by default." />
                    <Choice name="review-mode" value="individual" selected={reviewMode === "individual"} onChange={setReviewMode}
                      label="Assign by stage" description="Choose who reviews each stage." />
                  </fieldset>
                  {reviewMode === "same" ? <div className="max-w-[340px]">
                    <p className="label mb-1.5">Reviewer for all stages</p>
                    <PersonPicker personId={sharedReviewer} onChange={setCommonReviewer} people={people}
                      placeholder="Choose a reviewer" labelledBy="Reviewer for all stages" />
                    {missingReviewers > 0 && <p className="mt-2 text-sm text-danger-700" role="status">
                      Choose an active workspace member to continue.
                    </p>}
                  </div> : <div className="rounded-ctl border border-line">
                    <ReviewPolicy getStage={getStage} people={people} missingReviewers={missingReviewers}
                      requiredOnly onReviewer={(gate, userId) => setReviewers((saved) => ({ ...saved, [gate]: userId }))} />
                  </div>}
                </div>}

                {step === 2 && <div className="mt-5 space-y-4">
                  {createdProject && <p role="status" className="hint">
                    Your project is created. Retry the connection or open it without a repository.
                  </p>}
                  <fieldset className="grid gap-2 sm:grid-cols-2">
                    <legend className="sr-only">Repository connection</legend>
                    <Choice name="repository-mode" value="later" selected={!connectNow} onChange={setRepositoryMode}
                      label="Connect later" description="Add a repository in Project settings." disabled={creating} />
                    <Choice name="repository-mode" value="connect" selected={connectNow} onChange={setRepositoryMode}
                      label="Connect GitHub now" description="Use an existing development branch." disabled={creating} />
                  </fieldset>
                  {connectNow && <div className="border-t border-line pt-4">
                    <Repository embedded formId={REPOSITORY_FORM} error={repositoryError}
                      authorizing={creating} onConnect={finish} />
                  </div>}
                </div>}
              </section>

              <aside className="min-w-0 border-t border-line bg-n-25 px-4 py-4 sm:px-6 sm:py-5 @min-[740px]/setup:border-t-0 @min-[740px]/setup:border-l">
                {step === 0 ? <>
                  <h3 className="text-sm font-semibold text-ink">After you create the project</h3>
                  <p className="type-subtitle mt-2">Open <strong className="font-medium text-ink">Requirements → Inputs</strong> to add the business documents, meeting notes, and sample data AIAE should use.</p>
                </> : <>
                  <h3 className="text-sm font-semibold text-ink">Project summary</h3>
                  <dl className="mt-3 space-y-3">
                    <div><dt className="type-caption">Project</dt><dd className="mt-0.5 break-words text-sm font-medium text-ink">{name.trim()}</dd></div>
                    <div><dt className="type-caption">Owner</dt><dd className="mt-0.5 break-words text-sm text-ink">{ownerName ?? "Not selected"}</dd></div>
                    {last && <div><dt className="type-caption">Reviewers</dt>
                      <dd className="mt-0.5 break-words text-sm text-ink">{reviewMode === "same" ? reviewerName : "Assigned by stage"}</dd>
                    </div>}
                  </dl>
                </>}
              </aside>
            </div>
          </div>

          <footer aria-label="Project setup actions"
            className="flex shrink-0 flex-wrap items-center justify-between gap-x-2 gap-y-2 border-t border-line bg-panel px-4 py-3 sm:px-6">
            <div className="flex flex-wrap items-center gap-2">
              {!createdProject && <button type="button" className="btn btn--secondary max-[359px]:border-transparent max-[359px]:bg-transparent max-[359px]:px-2 max-[359px]:shadow-none" disabled={creating}
                onClick={() => navigate("/systems")}>Cancel</button>}
              {step > 0 && !createdProject && <button type="button" className="btn btn--ghost max-[359px]:px-2" disabled={creating}
                onClick={() => { setError(""); setStep((current) => current - 1); }}>
                <ArrowLeftIcon className="size-4 shrink-0" aria-hidden="true" {...ICON} /> Back
              </button>}
            </div>
            <button type={last && connectNow ? "submit" : "button"} form={last && connectNow ? REPOSITORY_FORM : undefined}
              className="btn btn--primary ml-auto shrink-0" aria-label={primaryLabel} disabled={creating || (step === 0 && !canContinue) || (step === 1 && missingReviewers > 0)}
              onClick={last ? connectNow ? undefined : () => void finish() : next}>
              {last ? primaryLabel : <><span className="sm:hidden">Continue</span><span className="hidden sm:inline">{primaryLabel}</span></>}
              {!last && <ArrowRightIcon className="size-4 shrink-0" aria-hidden="true" {...ICON} />}
            </button>
          </footer>
        </div>
        <p className="sr-only" aria-live="polite">Step {step + 1} of {steps.length}. {activeStep.label}</p>
      </article>
    </div>
  );
}
