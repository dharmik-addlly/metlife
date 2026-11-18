import { useState } from "react";
import {
  CheckCircleIcon,
  ClockIcon,
  EyeSlashIcon,
  GlobeAltIcon,
  ShieldCheckIcon,
  UserGroupIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import Dropdown from "../../../util/Dropdown";
import { dataModel, directoryUsers, modelGate } from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };

const PROTECTION_ICON = {
  shield: ShieldCheckIcon,
  globe: GlobeAltIcon,
  clock: ClockIcon,
  mask: EyeSlashIcon,
  people: UserGroupIcon,
};

const stamp = (at) =>
  new Date(at).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    timeZone: "Asia/Kolkata",
  });

const nameOf = (id) => directoryUsers.find((person) => person.id === id)?.name ?? "Not named";

/** Holding an item back from Compliance's confirmation: someone owns it, and the next step is written down. */
function HoldForm({ onSave, onCancel }) {
  const [ownerId, setOwnerId] = useState("");
  const [action, setAction] = useState("");

  return (
    <div className="mt-2 flex max-w-[460px] flex-col gap-2 rounded-ctl border border-line bg-n-25 p-3">
      <Dropdown
        field
        full
        ariaLabel="Who owns this item"
        label={ownerId ? nameOf(ownerId) : "Who owns this?"}
        selected={ownerId}
        items={directoryUsers.map((person) => ({
          id: person.id,
          label: person.name,
          detail: person.title,
          onSelect: () => setOwnerId(person.id),
        }))}
      />
      <input
        className="field"
        value={action}
        onChange={(event) => setAction(event.target.value)}
        placeholder="Next step, for example: agree retention with Legal"
        aria-label="Next step"
      />
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={!ownerId || !action.trim()}
          onClick={() => onSave({ ownerId, action: action.trim() })}
          className="btn btn--primary btn--sm"
        >
          Hold this item
        </button>
        <button type="button" onClick={onCancel} className="btn btn--ghost btn--sm">
          Cancel
        </button>
      </div>
    </div>
  );
}

/**
 * The protection items are policy statements, so they are Compliance's to
 * confirm, not the signer's to tick. One confirmation covers them all; an item
 * Compliance cannot confirm yet is held, with an owner and a next step.
 */
export default function ModelProtection({
  compliance,
  held,
  locked,
  onConfirm,
  onUndoConfirm,
  onHold,
  onRelease,
}) {
  const [confirming, setConfirming] = useState(false);
  const [holding, setHolding] = useState(null);

  const items = dataModel.protection;
  const heldCount = items.filter((item) => held[item.id]).length;
  const confirmedCount = compliance ? items.length - heldCount : 0;

  return (
    <section aria-labelledby="protection-title" className="border-t border-line px-5 py-5 sm:px-6">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 flex-[1_1_24rem]">
          <h3 id="protection-title" className="flex flex-wrap items-center gap-2 text-[15px] leading-6 font-semibold text-ink">
            Data protection
            <span className="text-[12px] font-medium text-ink-3">
              {confirmedCount} of {items.length} confirmed
              {heldCount > 0 ? ` · ${heldCount} held` : ""}
            </span>
          </h3>
          <p className="mt-0.5 max-w-[640px] text-[13px] leading-5 text-ink-3">
            These are policy statements, so {modelGate.compliance.name} (
            {modelGate.compliance.role}) confirms them. The Data Owner and the
            Technical Owner cannot approve the model until Compliance has.
          </p>
        </div>

        {compliance ? (
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <span className="tag" data-tone="success">
              <CheckCircleIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
              Confirmed by {compliance.by} · {stamp(compliance.at)}
            </span>
            {!locked && (
              <button type="button" onClick={onUndoConfirm} className="btn btn--ghost btn--sm">
                Undo
              </button>
            )}
          </div>
        ) : (
          !locked && (
            <button
              type="button"
              onClick={() => setConfirming(true)}
              disabled={heldCount === items.length}
              className="btn btn--secondary shrink-0"
            >
              <ShieldCheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Record Compliance confirmation
            </button>
          )
        )}
      </div>

      <ul className="m-0 mt-4 grid list-none gap-x-6 gap-y-4 p-0 md:grid-cols-2">
        {items.map((item) => {
          const Icon = PROTECTION_ICON[item.icon] ?? ShieldCheckIcon;
          const hold = held[item.id];

          return (
            <li key={item.id} className="flex gap-3 border-b border-line pb-4 last:border-b-0">
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-n-100 text-ink-2">
                <Icon className="h-4 w-4" {...ICON} />
              </span>

              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] leading-5 font-semibold text-ink">
                  {item.title}
                  {hold ? (
                    <span className="tag" data-tone="warning">Held</span>
                  ) : compliance ? (
                    <span className="tag" data-tone="success">Confirmed</span>
                  ) : (
                    <span className="tag">Proposed</span>
                  )}
                </p>
                <p className="mt-0.5 text-[12px] leading-5 text-ink-2">{item.detail}</p>

                {hold && (
                  <p className="mt-1 text-[12px] leading-5 text-warning-700">
                    {nameOf(hold.ownerId)} · Next: {hold.action}
                  </p>
                )}

                {!locked && holding !== item.id && (
                  <div className="mt-1.5">
                    {hold ? (
                      <button type="button" onClick={() => onRelease(item.id)} className="btn btn--ghost btn--sm">
                        Release the hold
                      </button>
                    ) : (
                      <button type="button" onClick={() => setHolding(item.id)} className="btn btn--ghost btn--sm">
                        Hold this item
                      </button>
                    )}
                  </div>
                )}

                {holding === item.id && (
                  <HoldForm
                    onCancel={() => setHolding(null)}
                    onSave={(next) => {
                      onHold(item.id, next);
                      setHolding(null);
                    }}
                  />
                )}
              </div>
            </li>
          );
        })}
      </ul>

      {confirming && (
        <Dialog
          title="Record Compliance confirmation?"
          description={`${modelGate.compliance.name} (${modelGate.compliance.role}) has confirmed ${items.length - heldCount} data-protection items.`}
          onClose={() => setConfirming(false)}
          footer={
            <>
              <button type="button" onClick={() => setConfirming(false)} className="btn btn--ghost">
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  onConfirm();
                  setConfirming(false);
                }}
                className="btn btn--primary"
              >
                Record confirmation
              </button>
            </>
          }
        >
          <p className="text-[14px] leading-6 text-ink-2">
            This records who confirmed the items and when. Items you have held
            are not part of it.
          </p>
        </Dialog>
      )}
    </section>
  );
}
