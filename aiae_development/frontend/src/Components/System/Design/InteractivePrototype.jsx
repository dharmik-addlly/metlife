import {
  ArrowTopRightOnSquareIcon,
  ArrowsPointingOutIcon,
  ChatBubbleLeftRightIcon,
  ComputerDesktopIcon,
} from "@heroicons/react/24/outline";
import PageHeader from "../../Layout/PageHeader";
import EmptyState from "../../../util/EmptyState";

const ICON = { strokeWidth: 1.75 };

export default function InteractivePrototype({ system }) {
  const reviewNoteId = `prototype-review-note-${system.id}`;

  return (
    <div className="mx-auto w-full min-w-0 max-w-[1500px]">
      <article className="card min-w-0 overflow-hidden">
        <PageHeader
          eyebrow="Prototype & approval"
          title="Interactive Prototype"
          subtitle="Review the screens and workflows before approving the prototype."
          approvalStatus="draft"
          approvalLabel="Awaiting prototype"
          system={system}
          extraActions={
            <button
              type="button"
              disabled
              title="Prototype preparation is not available yet."
              className="btn btn--primary"
            >
              Prepare prototype
            </button>
          }
        />

        <section aria-labelledby="prototype-preview-title">
          <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-4 sm:px-6">
            <h3 id="prototype-preview-title" className="text-[14px] leading-5 font-semibold text-ink">
              Prototype preview
            </h3>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled
                title="Available when the prototype is ready"
                className="btn btn--secondary btn--sm min-h-10"
              >
                <ArrowsPointingOutIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Expand preview
              </button>
              <button
                type="button"
                disabled
                title="Available when the prototype is ready"
                className="btn btn--secondary btn--sm min-h-10"
              >
                <ArrowTopRightOnSquareIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Open in new tab
              </button>
            </div>
          </header>

          <div role="status" className="flex min-h-[320px] items-center justify-center bg-n-25 px-4 py-8 sm:min-h-[440px] sm:px-6">
            <EmptyState
              icon={ComputerDesktopIcon}
              title="Prototype not available yet"
              description="Your prototype will appear here when it is ready."
              tone="primary"
              className="w-full border-0 bg-transparent"
            />
          </div>
        </section>

        <footer className="flex flex-wrap items-center justify-between gap-4 border-t border-line px-4 py-4 sm:px-6">
          <p id={reviewNoteId} className="max-w-[440px] text-[12px] leading-5 text-ink-3">
            Review the prototype before requesting changes or approving.
          </p>
          <div className="flex flex-wrap items-center gap-2" aria-describedby={reviewNoteId}>
            <button type="button" disabled className="btn btn--secondary" aria-describedby={reviewNoteId}>
              <ChatBubbleLeftRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Request changes
            </button>
            <button type="button" disabled className="btn btn--approve" aria-describedby={reviewNoteId}>
              Approve
            </button>
          </div>
        </footer>
      </article>
    </div>
  );
}
