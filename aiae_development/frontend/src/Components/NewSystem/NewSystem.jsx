import { useEffect, useMemo, useRef, useState } from "react";
import { useSelector } from "react-redux";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  CheckIcon,
} from "@heroicons/react/24/outline";
import ReviewPolicy from "../System/projectSettings/ReviewPolicy.jsx";
import { reviewStages } from "../System/projectSettings/reviewPolicyStages.js";
import ProjectDetails from "./ProjectDetails";
import ProjectPreparation from "./ProjectPreparation";
import { DefaultReviewer, ReviewerModeChoices, SetupChoice } from "./ProjectApprovalOptions";
import Repository from "./Repository";
import {
  connectProjectRepository,
  useCreateSystemMutation,
  useGetWorkspaceMembersQuery,
} from "../../features/systems/systemsApi";
import { useWorkspaceInfo } from "../../features/systems/useSystems";
import { workspaceReviewers } from "../../features/systems/systemMappers";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";
import { selectAuthUser } from "../../features/auth/authSlice";
import { textError } from "../../util/textValidation";
import { projectNameError } from "../../util/projectName";
import "../../assets/css/NewSystem.css";
import { feedbackEpoch, publishFeedback } from "../../features/notifications/workflowFeedback";

const ICON = { strokeWidth: 1.75 };

const steps = [
  { label: "Details", title: "Project details", description: "Give the project a name and choose its owner." },
  { label: "Reviewers", title: "Approvals and reviewers", description: "All stages wait for approval. Choose who reviews each stage." },
  { label: "Repository", title: "Create your project", description: "Start with your project documents. You can connect GitHub now or later." },
];

const REPOSITORY_FORM = "new-project-repository";

function Stepper({ current }) {
  return <ol aria-label="Project setup steps" className="grid grid-cols-3 gap-1">
    {steps.map(({ label }, index) => {
      const selected = index === current;
      const completed = index < current;
      return <li key={label} aria-current={selected ? "step" : undefined}
        className={`flex min-w-0 items-center gap-2 border-b-2 px-2 py-3 max-[359px]:flex-col max-[359px]:items-start sm:gap-2.5 sm:px-3 ${selected ? "border-primary font-semibold text-ink" : "border-transparent text-ink-2"}`}>
        <span className={`grid size-5 shrink-0 place-items-center rounded-full text-xs font-semibold sm:size-6 ${selected
          ? "bg-primary text-on-solid" : completed ? "bg-primary/10 text-primary-ink" : "bg-n-100 text-ink-3"}`}>
          {completed ? <>
            <span className="sr-only">Completed</span>
            <CheckIcon className="size-3.5" aria-hidden="true" {...ICON} />
          </> : index + 1}
        </span>
        <span className="min-w-0 text-ui">{label}</span>
      </li>;
    })}
  </ol>;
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
  const [prepared, setPrepared] = useState(false);
  return prepared ? <ProjectSetup /> : <ProjectPreparation onContinue={() => setPrepared(true)} />;
}

function ProjectSetup() {
  const navigate = useNavigate();
  const { regionCode } = useWorkspaceInfo();
  const [createSystem] = useCreateSystemMutation();
  const { data: memberships, isError: membersError, isLoading: membersLoading, refetch: retryMembers } = useGetWorkspaceMembersQuery();
  const people = useMemo(() => workspaceReviewers(memberships?.items), [memberships]);
  const currentUser = useSelector(selectAuthUser);
  const [error, setError] = useState("");
  const [creating, setCreating] = useState(false);
  const [step, setStep] = useState(0);
  const sectionTitle = useRef(null);
  useEffect(() => {
    sectionTitle.current?.focus({ preventScroll: true });
  }, [step]);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [selectedOwner, setOwner] = useState("");
  const defaultOwner = currentUser?.user_id && people.some((person) => person.id === currentUser.user_id)
    ? currentUser.user_id
    : "";
  const owner = selectedOwner || defaultOwner;
  const [reviewMode, setReviewMode] = useState("same");
  const [commonReviewer, setCommonReviewer] = useState("");
  const [repositoryMode, setRepositoryMode] = useState("later");
  const [reviewers, setReviewers] = useState({});
  const assignByStage = reviewMode === "individual";
  const sharedReviewer = commonReviewer || owner;
  const getStage = (gate) => {
    const selected = assignByStage ? reviewers[gate] ?? owner : sharedReviewer;
    return {
      required: true,
      reviewerId: people.some((person) => person.id === selected) ? selected : "",
      eligible: people,
    };
  };
  const requiredStages = reviewStages;
  const missingReviewers = requiredStages.filter(([gate]) => !getStage(gate).reviewerId).length;
  const approvalCount = `All ${reviewStages.length} stages require approval`;
  const [createdProject, setCreatedProject] = useState(null);
  const [repositoryError, setRepositoryError] = useState(null);

  const last = step === steps.length - 1;

  const finish = async (repository, token) => {
    if (creating) return false;
    if (!createdProject && (projectNameError(name) || textError(description, "Description", { required: false }) || !people.some(({ id }) => id === owner))) {
      setError(projectNameError(name) || textError(description, "Description", { required: false }) || "Select an active project owner.");
      setStep(0);
      return false;
    }
    setError("");
    setRepositoryError(null);
    if (!createdProject && missingReviewers) {
      setError("Choose a reviewer for each stage that needs approval.");
      setStep(1);
      return false;
    }

    if (!regionCode) {
      setError("Workspace information is unavailable. Reload before creating the project.");
      return false;
    }

    setCreating(true);
    const ownEpoch = feedbackEpoch();
    try {
      let project = createdProject;
      if (!project) {
        const created = await createSystem({
          system_key: slugifySystemKey(name),
          display_name: name.trim(),
          description: description.trim() || null,
          market_code: regionCode,
          lifecycle_template_key: "lead-nurturing",
          owners: [
            { user_id: owner, role_key: "project_owner", is_primary: true },
            { user_id: owner, role_key: "business_owner", is_primary: true },
          ],
          review_gates: Object.fromEntries(reviewStages.map(([gate]) => [gate, getStage(gate).required])),
          review_gate_approvers: Object.fromEntries(requiredStages.map(([gate]) => [gate, getStage(gate).reviewerId])),
        }).unwrap();

        project = { systemId: unwrapApi(created).id };
        setCreatedProject(project);
      }

      if (repository) {
        try {
          await connectProjectRepository(project.systemId, repository, token, false);
        } catch (connectionError) {
          publishFeedback({ level: "warning", category: "Project", title: "Project created, but repository connection failed", detail: "Retry the connection here. Your project has already been saved." }, ownEpoch);
          setRepositoryError(connectionError);
          return false;
        }
      }
      publishFeedback({ level: "success", category: "Project", title: createdProject ? (repository ? "Repository connected" : "Project ready") : "Project created" }, ownEpoch);
      navigate(`/systems/${project.systemId}/context/inputs`);
      return true;
    } catch (requestError) {
      publishFeedback({ level: "error", category: "Project", title: "Could not create the project. Review the details and try again." }, ownEpoch);
      setError(getErrorMessage(requestError, "Could not save the project or connect the repository."));
      return false;
    } finally {
      setCreating(false);
    }
  };

  const canContinue = step === 0
      ? !projectNameError(name) && !textError(description, "Description", { required: false }) && people.some((person) => person.id === owner)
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
    <div className="@container/setup flex h-[calc(100dvh-3.5rem)] min-h-0 flex-col bg-[var(--bg-review-canvas)]">
      <article className="flex min-h-0 w-full flex-1 flex-col">
        <header className="shrink-0 px-5 pb-5 pt-6 sm:px-8">
          <h1 className="type-page-title">New project</h1>
          <p className="type-subtitle mt-1">Set up a project before you add your documents.</p>
        </header>

        <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
          <div className="shrink-0 px-5 sm:px-8">
            <nav aria-label="Project setup" className="rounded-card border border-line bg-surface px-3">
              <Stepper current={step} />
            </nav>
          </div>

          <div key={step} className="new-project-step min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-4 sm:px-8">
            <div className="grid min-w-0 items-start gap-4 @min-[1050px]/setup:grid-cols-[minmax(0,1fr)_240px]">
              <section aria-labelledby="project-setup-title" className="min-w-0 rounded-card border border-line bg-surface p-5">
                <h2 id="project-setup-title" ref={sectionTitle} tabIndex={-1}
                  className="type-section-title focus:outline-none">{activeStep.title}</h2>
                <p className="type-subtitle mt-1 max-w-[62ch]">{activeStep.description}</p>

                {(error || membersError) && <div role="alert"
                  className="mt-4 rounded-ctl border border-danger-200 bg-danger-50 px-3 py-2.5 text-ui text-danger-700">
                  {error || "Could not load workspace members."}
                  {membersError && <button type="button" className="link ml-2" onClick={retryMembers}>Retry</button>}
                </div>}

                {step === 0 && <div className="mt-5">
                  <ProjectDetails name={name} onNameChange={setName}
                    description={description} onDescriptionChange={setDescription}
                    owner={owner} onOwnerChange={setOwner} people={people}
                    membersLoading={membersLoading} />
                </div>}

                {step === 1 && <div className="@container/approval-options mt-5 space-y-4">
                  <ReviewerModeChoices mode={reviewMode} onChange={setReviewMode} />
                  {!assignByStage && requiredStages.length > 0 && <DefaultReviewer reviewerId={sharedReviewer}
                    onChange={setCommonReviewer} people={people}>
                    {missingReviewers > 0 && <p className="mt-2 text-ui text-danger-700" role="status">
                      Choose an active workspace member to continue.
                    </p>}
                  </DefaultReviewer>}
                  <div className="border-t border-line pt-3">
                    <ReviewPolicy getStage={getStage} missingReviewers={assignByStage ? missingReviewers : undefined}
                      requiredOnly compact showReviewers={assignByStage}
                      onReviewer={(gate, userId) => setReviewers((saved) => ({ ...saved, [gate]: userId }))} />
                  </div>
                </div>}

                {step === 2 && <div className="mt-5 space-y-4">
                  {createdProject && <p role="status" className="hint">
                    Your project is created. Retry the connection or open it without a repository.
                  </p>}
                  <fieldset className="grid gap-2 sm:grid-cols-2">
                    <legend className="sr-only">Repository connection</legend>
                    <SetupChoice name="repository-mode" value="later" selected={!connectNow} onChange={setRepositoryMode}
                      label="Connect later" description="Add a repository in Project settings." disabled={creating} />
                    <SetupChoice name="repository-mode" value="connect" selected={connectNow} onChange={setRepositoryMode}
                      label="Connect GitHub now" description="Use an existing development branch." disabled={creating} />
                  </fieldset>
                  {connectNow && <div className="border-t border-line pt-4">
                    <Repository embedded formId={REPOSITORY_FORM} error={repositoryError}
                      authorizing={creating} onConnect={finish} />
                  </div>}
                </div>}
              </section>

              <aside className="min-w-0 rounded-card border border-line bg-surface p-5">
                {step === 0 ? <>
                  <h3 className="text-ui font-semibold text-ink">After you create the project</h3>
                  <p className="type-subtitle mt-2">Open <strong className="font-medium text-ink">Requirements → Inputs</strong> to add the business documents, meeting notes, and sample data AIAE should use.</p>
                </> : <>
                  <h3 className="text-ui font-semibold text-ink">Project summary</h3>
                  <dl className="mt-3 space-y-3">
                    <div><dt className="type-caption">Project</dt><dd className="mt-0.5 break-words text-ui font-medium text-ink">{name.trim()}</dd></div>
                    <div><dt className="type-caption">Owner</dt><dd className="mt-0.5 break-words text-ui text-ink">{ownerName ?? "Not selected"}</dd></div>
                    {last && <>
                      <div><dt className="type-caption">Required approvals</dt>
                        <dd className="mt-0.5 text-ui text-ink">{requiredStages.length ? approvalCount : "No manual approvals"}</dd>
                      </div>
                      {requiredStages.length > 0 && <div><dt className="type-caption">Reviewers</dt>
                        <dd className="mt-0.5 break-words text-ui text-ink">{assignByStage ? "Assigned by stage" : reviewerName}</dd>
                      </div>}
                    </>}
                  </dl>
                </>}
              </aside>
            </div>
          </div>

          <footer aria-label="Project setup actions"
            className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-t border-line bg-surface px-5 py-3 sm:px-8">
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
