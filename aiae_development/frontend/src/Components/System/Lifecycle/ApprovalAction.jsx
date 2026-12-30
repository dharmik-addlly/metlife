import { useId } from "react";
import { Link } from "react-router-dom";
import { useGetReviewAnswersQuery } from "../../../features/context/contextApi";
import { approvalBlocker, architectureApprovalResolution, ARCHITECTURE_QUESTIONS_BLOCKER } from "./stageReviewState";
import useStageDocument from "./useStageDocument";

export default function ApprovalAction({ artifact, kind, systemId, document, loading, fetchDocument = false,
  busy, onApprove, onRecheck, recheckAllowed = false, children = "Approve", className = "btn btn--approve" }) {
  const noticeId = useId();
  const fetched = useStageDocument({ systemId, kind, artifactId: artifact.artifact_id, enabled: fetchDocument });
  const issue = approvalBlocker({ artifact, kind, systemId,
    document: fetchDocument ? fetched.saved : document, loading: fetchDocument ? fetched.loading : loading });
  const answers = useGetReviewAnswersQuery({ systemId, artifactId: artifact.artifact_id }, {
    skip: issue !== ARCHITECTURE_QUESTIONS_BLOCKER, refetchOnMountOrArgChange: true, refetchOnFocus: true,
  });
  const resolution = issue === ARCHITECTURE_QUESTIONS_BLOCKER ? architectureApprovalResolution({
    artifact, document: fetchDocument ? fetched.saved : document,
    answers: answers.currentData, loading: answers.isFetching, error: answers.isError,
  }) : null;
  const approve = () => {
    if (!busy && !issue) onApprove();
  };
  const recheck = () => {
    if (!busy && resolution?.canRecheck && recheckAllowed) onRecheck();
  };
  return <div className="contents">
    <button type="button" className={className} disabled={busy || Boolean(issue)}
      aria-describedby={issue ? noticeId : undefined} onClick={approve}>{children}</button>
    {resolution?.canRecheck && (onRecheck && recheckAllowed
      ? <button type="button" className="btn btn--secondary" disabled={busy} onClick={recheck}>Recheck architecture</button>
      : <Link className="link text-xs" to={`/systems/${systemId}/design/architecture`}>Open Architecture to recheck</Link>)}
    {issue && <p id={noticeId} role="status" className="order-last basis-full text-right text-xs leading-4 text-ink-3">{resolution?.message ?? issue}</p>}
  </div>;
}
