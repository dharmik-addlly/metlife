import { requirementDetails, testCasesScreen, testScenarios } from "../../../data/mockData";
import { casesFor } from "./testCasesProgress";

// Japan scenarios shared by the case review and blank Business UAT sheet.
const JAPAN_SCENARIOS = [
  ["JP-01", "REQ-01", "Repeated source event is processed once", "a synthetic sign-up event has already been accepted", "the same source event is received again", "one lead record exists and the repeated source event creates no duplicate", "Synthetic Japan sign-up · identical source event ID"],
  ["JP-02", "REQ-01", "Confirmed identity retains both sign-up sources", "two synthetic sign-ups are confirmed to belong to the same person", "the identity match is applied", "one lead retains both source records without merging a different person", "Synthetic Japan sign-ups · confirmed identity match · distinct source IDs"],
  ["JP-03", "REQ-02", "Opted-in lead is eligible for email", "a synthetic lead has OPT_IN 1 and an email is due outside quiet hours", "contact permission is checked before queuing", "the email is queued only while the recorded opt-in remains valid", "Synthetic Japan lead · OPT_IN 1 · Adobe Campaign test workspace"],
  ["JP-04", "REQ-02", "Withdrawal cancels queued email", "an email is queued for a synthetic lead who then withdraws opt-in", "the queued message is checked before release", "the message is cancelled and no email is sent after withdrawal", "Synthetic Japan lead · opt-in changed from 1 to withdrawn · queued email"],
  ["JP-05", "REQ-03", "Confirmed attributes select exactly one journey", "a synthetic lead has confirmed ANS3–ANS5 answers and an age band from POWN_DOB", "the configured Japan routing rules run", "the lead enters exactly one of the four journeys matching its confirmed answers and age band", "Synthetic Japan survey answers · POWN_DOB age band · approved journey rules"],
  ["JP-06", "REQ-03", "Missing routing attributes keep the lead on hold", "a synthetic lead is missing an answer needed to select its journey", "routing evaluates the available attributes", "the lead remains on hold for clarification instead of receiving an invented journey assignment", "Synthetic Japan lead · required survey answer missing"],
  ["JP-07", "REQ-04", "Quiet-hours email waits until 08:00 JST", "a permitted email becomes due during the proposed 21:00–08:00 JST quiet window", "the schedule reaches 08:00 JST and contact permission is rechecked", "the email stays held during quiet hours and is released no earlier than 08:00 JST", "Synthetic Japan schedule · 22:00 JST due time · valid opt-in"],
  ["JP-08", "REQ-04", "A fourth follow-up is never sent", "a synthetic lead has already received three follow-ups", "another follow-up becomes due", "the fourth follow-up is blocked and the limit decision is recorded", "Synthetic Japan lead · three recorded follow-ups · fourth queued attempt"],
  ["JP-09", "REQ-05", "Priority-score changes retain approved event reasons", "a synthetic lead has recorded email engagement and linked consultation-page events", "the approved rule-based event weights are applied", "each score change records the contributing events and rule rather than an unexplained model prediction", "Synthetic Japan opens and clicks · linked consultation-page event · approved event weights"],
  ["JP-10", "REQ-06", "Priority 80 reaches the advisor queue with all eight fields", "a synthetic lead reaches priority 80 and has a complete eight-field handoff summary", "the ready-lead handoff is submitted", "the Salesforce test advisor queue receives the lead within five minutes with all eight summary fields", "Synthetic Japan lead · priority 80 · complete eight-field summary · Salesforce sandbox"],
  ["JP-11", "REQ-06", "Retrying an advisor handoff creates no duplicate", "a synthetic handoff received a temporary failure and is safe to retry", "the same handoff request is retried after recovery", "one advisor-queue handoff is recorded with its original lead and request identifiers", "Synthetic Japan handoff · repeated request ID · temporary integration failure"],
  ["JP-12", "REQ-07", "A dormant lead receives at most one revival email a month", "a synthetic lead has no recorded activity for 180 days", "the reference dormancy rule schedules revival contact", "the lead moves to the monthly revival cadence and receives at most one permitted email that month", "Synthetic Japan lead · 180 days without activity · monthly revival schedule"],
  ["JP-13", "REQ-08", "Each send, hold and handoff records its rule version", "a synthetic Japan lead reaches a send, hold or advisor-handoff decision", "the decision is committed", "the audit record contains the lead, decision, rule and version that produced the outcome", "Synthetic Japan decision events · rule identifier · versioned audit record"],
  ["JP-14", "REQ-08", "J-01–J-04 outcomes match the approved Japan POC evidence", "the synthetic inputs and expected evidence for J-01–J-04 are available", "the four reference scenarios are reviewed against their recorded outcomes", "all four outcomes match the approved Japan POC evidence and retain their decision rule versions", "Synthetic J-01–J-04 inputs · approved Japan POC expected evidence"],
].map(([id, req, title, given, when, then, data]) => ({ id, req, title, given, when, then, data }));


export function caseCatalogue(system, requirements) {
  const caseTypes = testCasesScreen.caseTypes;
  const currentRequirements = requirements?.items ?? requirementDetails.items;
  const titles = new Map(currentRequirements.map((item) => [item.code ?? item.id, item.title]));
  const tones = Object.fromEntries(caseTypes.map((item) => [item.id, item.tone]));
  const revisedRequirements = new Set(currentRequirements.filter((item) => {
    const original = requirementDetails.items.find((candidate) => candidate.id === item.id);
    return original && (original.statement !== item.statement || original.acceptance !== item.acceptance);
  }).map((item) => item.code ?? item.id));
  const sourceScenarios = system.marketCode === "JP" ? JAPAN_SCENARIOS : testScenarios.scenarios;
  const existingScenarios = sourceScenarios.filter((scenario) => titles.has(scenario.req) && !revisedRequirements.has(scenario.req));
  const coveredRequirements = new Set(existingScenarios.map((scenario) => scenario.req));
  const scenarios = [
    ...existingScenarios,
    ...currentRequirements.filter((item) => !coveredRequirements.has(item.code ?? item.id)).map((item) => ({
      id: item.code ?? item.id,
      req: item.code ?? item.id,
      title: item.title,
      given: item.statement,
      when: "Evaluate the action against the approved acceptance criteria.",
      then: item.acceptance,
    })),
  ];
  const allCases = scenarios.flatMap((scenario) => casesFor(scenario).map((item) => ({
    ...item,
    req: scenario.req,
    reqTitle: titles.get(scenario.req) ?? scenario.req,
    scenarioTitle: scenario.title,
    preconditions: item.preconditions ?? scenario.given,
    inputs: item.inputs ?? scenario.data,
    tone: tones[item.type],
  })));
  return { currentRequirements, titles, scenarios, allCases };
}
