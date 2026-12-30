import { useNavigate } from "react-router-dom";
import { ArrowLeftIcon, ArrowRightIcon, CheckCircleIcon, DocumentTextIcon } from "@heroicons/react/24/outline";

const prerequisites = [
  ["Hosting and deployment", "Ask IT to arrange approved hosting with enough capacity to run the application. Name an owner to coordinate deployment and launch."],
  ["Deployment team access", "Make sure the delivery team can access the code repository, approved software and deployment tools, with permission to install and release the application."],
  ["Database and file storage", "Ask IT to set up a secure database and file storage, with backups and permission for the application to save and update records."],
  ["Secure access for users and connected systems", "Arrange a secure web address and staff sign-in. Ask IT to connect the services the application uses and keep passwords and access details safe."],
  ["AI service access (MetIQ)", "If your application uses AI, ask IT to arrange approved model access through MetIQ. Confirm the usage allowance supports the expected workload."],
  ["Data sources and integrations", "Arrange access to the systems that supply or receive project data. Use approved test records to check that information can move between them."],
  ["Messaging service accounts", "For each messaging channel you plan to use, arrange an approved account and sender. Check that the application can send test messages to approved recipients and report delivery status."],
];

const documents = [
  ["Business requirements and workflows", "Goals, scope, journeys and expected results."],
  ["Permitted sources and field mappings", "Approved test data, source fields and their meanings."],
  ["Consent and business rules", "Consent by channel, contact limits and routing decisions, where relevant."],
  ["Supplied API contracts", "Interfaces and data contracts for connected services, where relevant."],
];

const helpful = [
  "Meeting notes, call transcripts and chat exports",
  "Approved message templates",
  "KPIs and baseline",
  "Existing test cases and expected outcomes",
];

function PreparationItems({ items, icon: Icon }) {
  return <ul className="space-y-4">
    {items.map(([title, description]) => <li key={title} className="flex items-start gap-2.5">
      <Icon className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" strokeWidth={1.75} />
      <div className="min-w-0">
        <p className="text-ui font-semibold text-ink">{title}</p>
        {description && <p className="type-subtitle mt-1">{description}</p>}
      </div>
    </li>)}
  </ul>;
}

export default function ProjectPreparation({ onContinue }) {
  const navigate = useNavigate();
  return <div className="@container/preparation flex h-[calc(100dvh-3.5rem)] min-h-0 flex-col bg-[var(--bg-review-canvas)]">
    <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-6 sm:px-8">
      <div className="mx-auto w-full max-w-[1100px]">
        <header className="mb-6">
          <h1 className="type-page-title">Prepare before you start</h1>
          <p className="type-subtitle mt-2">Review what to arrange and what to bring before setting up your project.</p>
        </header>

        <section aria-labelledby="project-prerequisites" className="rounded-card border border-line bg-surface p-5 sm:p-6">
          <h2 id="project-prerequisites" className="type-section-title">What you need to get the system running</h2>
          <p className="type-subtitle mt-1">Work with your IT team to have these basics ready for deployment. Arrange the items that apply to your project.</p>
          <div className="mt-5 grid gap-4 border-t border-line pt-5 @min-[720px]/preparation:grid-cols-2 @min-[720px]/preparation:gap-8">
            <PreparationItems items={prerequisites.slice(0, 4)} icon={CheckCircleIcon} />
            <PreparationItems items={prerequisites.slice(4)} icon={CheckCircleIcon} />
          </div>
        </section>

        <section aria-labelledby="project-preparation-documents" className="mt-5 rounded-card border border-line bg-surface p-5 sm:p-6">
          <h2 id="project-preparation-documents" className="type-section-title">What to bring to setup</h2>
          <p className="type-subtitle mt-1">Bring the documents you already have. AIAE will ask about anything it needs to clarify. You will upload documents after creating the project.</p>
          <div className="mt-5 grid gap-6 border-t border-line pt-5 @min-[720px]/preparation:grid-cols-2 @min-[720px]/preparation:gap-8">
            <div>
              <h3 className="mb-4 text-ui font-semibold text-ink">Most useful</h3>
              <PreparationItems items={documents} icon={DocumentTextIcon} />
            </div>
            <div>
              <h3 className="mb-4 text-ui font-semibold text-ink">Helpful if available</h3>
              <PreparationItems items={helpful.map((title) => [title])} icon={DocumentTextIcon} />
            </div>
          </div>
        </section>
      </div>
    </div>

    <footer className="shrink-0 border-t border-line bg-surface px-5 py-3 sm:px-8">
      <div className="mx-auto flex w-full max-w-[1100px] flex-wrap items-center justify-between gap-3">
        <button type="button" className="btn btn--ghost" onClick={() => navigate("/systems")}>
          <ArrowLeftIcon className="size-4 shrink-0" aria-hidden="true" strokeWidth={1.75} /> Back to My projects
        </button>
        <button type="button" className="btn btn--primary ml-auto" onClick={onContinue}>
          Acknowledge and continue <ArrowRightIcon className="size-4 shrink-0" aria-hidden="true" strokeWidth={1.75} />
        </button>
      </div>
    </footer>
  </div>;
}
