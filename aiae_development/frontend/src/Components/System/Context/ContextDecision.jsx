import { useState } from "react";
import { currentUser } from "../../../data/mockData";
import { TestingDrawer } from "../Test/TestResults";
import { requestContextChanges } from "./contextSnapshots";

export default function ContextDecision({ system, kind, approved, ready = true, onApprove, onContinue }) {
  const [mode, setMode] = useState(null);
  const [message, setMessage] = useState("");
  const [sent, setSent] = useState(false);
  const name = kind === "understanding" ? "understanding" : "Context Package";
  return <>
    {sent && <p role="status" className="border-t border-line px-5 py-3 text-[13px] text-ink-2">Changes requested. Review the current understanding before approving the package again.</p>}
    <footer className="flex flex-wrap items-center justify-between gap-4 border-t border-line bg-n-25 px-5 py-4 sm:px-7"><p className="max-w-[420px] text-[12px] leading-5 text-ink-3">{approved ? `The saved ${name} approval applies to this exact version and source basis.` : "Approval confirms this document as a working basis. Unconfirmed policies and permissions remain open."}</p><div className="ml-auto flex flex-wrap gap-2"><button type="button" className="btn btn--secondary" onClick={() => setMode("changes")}>Request changes</button>{approved ? <button type="button" className="btn btn--primary" onClick={onContinue}>{kind === "understanding" ? "Open Context Package" : "Continue to Requirements"}</button> : <button type="button" className="btn btn--approve" disabled={!ready} onClick={() => setMode("approve")}>Approve</button>}</div></footer>
    {mode && <TestingDrawer title={mode === "approve" ? `Approve ${name}` : "Request changes"} description={kind === "understanding" ? "Overall understanding" : "Context package"} onClose={() => setMode(null)} footer={<><button type="button" className="btn btn--ghost" onClick={() => setMode(null)}>Cancel</button><button type="button" disabled={mode === "approve" ? !ready : !message.trim()} className={mode === "approve" ? "btn btn--approve" : "btn btn--primary"} onClick={() => { if (mode === "approve") onApprove(); else { requestContextChanges(system.id, kind, message.trim(), currentUser.name); setSent(true); setMessage(""); } setMode(null); }}>{mode === "approve" ? "Approve" : "Send request"}</button></>}>
      {mode === "approve" ? <p className="text-[14px] leading-7 text-ink-2">Confirm this {name} as the current business understanding for review and requirements preparation. Unanswered questions remain working assumptions; this does not approve a contact channel, policy, production access or customer-data use.</p> : <label className="block text-[13px] font-medium text-ink">Changes requested<textarea rows={6} className="field mt-2 min-h-[160px] w-full" value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Describe what needs to change…" /></label>}
    </TestingDrawer>}
  </>;
}
