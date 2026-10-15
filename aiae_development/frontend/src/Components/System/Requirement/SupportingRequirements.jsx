import {
  ChevronDownIcon,
  ExclamationTriangleIcon,
  ShieldCheckIcon,
  FlagIcon,
} from "@heroicons/react/24/outline";
import { requirementDetails } from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };

/** What each supporting list is for, shown under its heading. */
const SECTIONS = [
  {
    id: "nfr",
    key: "nonFunctional",
    title: "Non-functional requirements",
    intro:
      "How the system must operate, with a clear check for each requirement.",
    icon: ShieldCheckIcon,
    details: [
      ["verification", "How verified"],
      ["status", "Status"],
    ],
  },
  {
    id: "measures",
    key: "measures",
    title: "Success measures",
    intro: "How the pilot result will be measured and what success means.",
    icon: FlagIcon,
    details: [
      ["target", "Target"],
      ["calculation", "Calculation"],
    ],
  },
  {
    id: "assumptions",
    key: "assumptions",
    title: "Assumptions to confirm",
    intro:
      "Working assumptions that must be confirmed before the affected work is finalized.",
    icon: ExclamationTriangleIcon,
    details: [
      ["impact", "Impact if wrong"],
      ["confirmedBy", "Confirmed by"],
    ],
  },
];

/**
 * The requirements that are not about a single business rule: how the system
 * has to behave, how the pilot is judged, and what is still assumed rather than
 * confirmed. Collapsed by default so the functional requirements stay the focus.
 */
export default function SupportingRequirements() {
  return (
    <details className="group border-t border-line">
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-3 gap-y-1 px-5 py-4 sm:px-8">
        <span className="text-[15px] leading-6 font-semibold text-ink">
          Supporting requirements
        </span>
        <span className="text-[13px] leading-5 text-ink-3">
          Non-functional, measures and assumptions
        </span>
        <ChevronDownIcon
          className="ml-auto h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 group-open:rotate-180"
          aria-hidden="true"
          {...ICON}
        />
      </summary>

      {SECTIONS.map((section) => {
        const entries = requirementDetails[section.key] ?? [];
        if (!entries.length) return null;

        const Icon = section.icon;

        return (
          <section key={section.id} aria-label={section.title}>
            <div className="border-t border-line px-5 py-4 sm:px-6">
              <h3 className="flex items-baseline gap-2 text-[15px] leading-6 font-semibold text-ink">
                {section.title}
                <span className="text-[13px] leading-5 font-medium text-ink-3 tabular-nums">
                  {entries.length}
                </span>
              </h3>
              <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
                {section.intro}
              </p>
            </div>

            <ul className="m-0 flex list-none flex-col p-0">
              {entries.map((entry) => (
                <li key={entry.id} className="contents">
                  <div className="flex items-start gap-3 border-t border-line px-5 py-3.5 sm:px-6">
                    <Icon
                      className="mt-0.5 h-4 w-4 shrink-0 text-primary"
                      aria-hidden="true"
                      {...ICON}
                    />

                    <div className="min-w-0">
                      <div className="flex flex-wrap items-baseline gap-2">
                        <span className="text-[12px] leading-4 font-semibold text-ink-3 tabular-nums">
                          {entry.id}
                        </span>
                        <span className="text-[14px] leading-6 font-semibold text-ink">
                          {entry.title}
                        </span>
                      </div>

                      <p className="mt-0.5 text-[14px] leading-6 text-ink-2">
                        {entry.text}
                      </p>

                      {section.details.some(([key]) => entry[key]) && (
                        <dl className="mt-2 flex flex-col gap-1">
                          {section.details
                            .map(([key, label]) => [label, entry[key]])
                            .filter(([, value]) => Boolean(value))
                            .map(([label, value]) => (
                              <div key={label} className="flex flex-wrap gap-x-2">
                                <dt className="text-[13px] leading-5 font-medium text-ink-3">
                                  {label}
                                </dt>
                                <dd className="text-[13px] leading-5 text-ink-2">
                                  {value}
                                </dd>
                              </div>
                            ))}
                        </dl>
                      )}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </details>
  );
}