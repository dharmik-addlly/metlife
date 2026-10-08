import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const html = readFileSync(new URL('../02_aiae_monitoring_dataflow.html', import.meta.url), 'utf8');

const phaseSource = html.match(/const phases=(\[[\s\S]*?\n\]);\n\nconst esc=/)?.[1];
const phases = phaseSource ? Function(`return (${phaseSource})`)() : [];
const rows = phases.flatMap(([, , items]) => items);
const rowById = new Map(rows.map(row => [row[0], row]));

test('presents the complete twelve-phase monitoring lifecycle', () => {
  assert.deepEqual(phases.map(([, title]) => title), [
    'Sign in & authorize',
    'Connect a project',
    'Define monitoring contract',
    'Provision telemetry',
    'Establish baseline',
    'Observe operations',
    'Evaluate guardrails',
    'Handle incidents',
    'Propose improvement',
    'Build, test & release',
    'Measure & close loop',
    'Save & sign out'
  ]);
  assert(rows.length >= 85, `Expected at least 85 connected steps, received ${rows.length}`);
  assert(rowById.has('selectproject'));
  assert.equal(rows.some(row => /select workspace/i.test(row[1])), false);
});

test('defines all monitoring data contracts', () => {
  const required = [
    'auth_request_id', 'regional_instance_id', 'monitoring_connection_id', 'monitoring_contract_id',
    'signal_source_id', 'approved_fields', 'metric_description', 'baseline_window', 'warning_threshold',
    'collector_id', 'freshness_seconds', 'guardrail_policy_id', 'guardrail_policy_version',
    'project_policy_version', 'consent_status', 'contact_window_status', 'regional_boundary_status',
    'pii_redaction_status', 'agent_action_status', 'p95_latency', 'error_rate', 'retry_count',
    'engagement_rate', 'qualification_rate', 'handoff_rate', 'median_response_time', 'opt_out_rate',
    'finding_id', 'incident_id', 'suggestion_id', 'change_id', 'measurement_window', 'outcome_status',
    'new_baseline_version', 'report_id', 'audit_event_id'
  ];
  for (const field of required) assert.match(html, new RegExp(`\\['${field}'`), `Missing field ${field}`);
});

test('maps all nineteen blueprint guardrails to monitoring steps', () => {
  const ids = [...html.matchAll(/^\s{4}(G\d{2}):\{/gm)].map(match => match[1]);
  assert.deepEqual(ids, Array.from({ length: 19 }, (_, index) => `G${String(index + 1).padStart(2, '0')}`));
  assert.match(html, /guardrailIds/);
  assert.match(html, /<h3>Guardrails<\/h3>/);
  for (const id of ids) assert.match(html, new RegExp(`guardrailIds:[^\\n]*['\"]${id}['\"]`), `${id} is not assigned to a step`);
});

test('shows technical, business, agent and guardrail observations', () => {
  for (const id of ['readtechnical', 'readbusiness', 'readagent', 'readguardrails']) assert(rowById.has(id), `Missing ${id}`);
});

test('records a complete audit envelope at every human approval', () => {
  const approvals = rows.filter(row => row[2] === 'Approval');
  assert(approvals.length >= 10);
  for (const row of approvals) {
    const outputFields = row[9].split(' ');
    for (const field of ['approval_id', 'approver_role', 'approver_name', 'approved_version', 'decision', 'timestamp', 'evidence_link', 'next_review_date']) {
      assert(outputFields.includes(field), `${row[0]} is missing approval field ${field}`);
    }
  }
});

test('routes access, eligibility, telemetry, incidents and improvements explicitly', () => {
  assert.match(html, /routes\.set\('checkaccess',[^;]*monitoringhome[^;]*requestaccess/);
  assert.match(html, /routes\.set\('checkrelease',[^;]*loadcontext[^;]*deliveryreadiness/);
  assert.match(html, /routes\.set\('connectiondecision',[^;]*resumeconnection[^;]*requestconnection/);
  assert.match(html, /routes\.set\('telemetrydecision',[^;]*approvetelemetry[^;]*repairtelemetry/);
  assert.match(html, /routes\.set\('confidencegate',[^;]*approvebaseline[^;]*extendbaseline/);
  assert.match(html, /routes\.set\('classify',[^;]*recordnormal[^;]*createwatch[^;]*createincident[^;]*createinconclusive/);
  assert.match(html, /routes\.set\('proposaldecision',[^;]*createchange[^;]*deferproposal[^;]*declineproposal/);
  assert.match(html, /routes\.set\('testdecision',[^;]*uat[^;]*buildimprovement/);
  assert.match(html, /routes\.set\('livecheck',[^;]*stabilize[^;]*rollback/);
  assert.match(html, /routes\.set\('outcomedecision',[^;]*acceptoutcome[^;]*extendmeasurement[^;]*rollback/);
});

test('preserves evidence and returns resolved work to observation', () => {
  assert.match(html, /routes\.set\('verifyrecovery',[^;]*postincident/);
  assert.match(html, /routes\.set\('postincident',[^;]*schedulechecks/);
  assert.match(html, /routes\.set\('acceptoutcome',[^;]*updatebaseline/);
  assert.match(html, /routes\.set\('updatebaseline',[^;]*savereport/);
  assert.match(html, /routes\.set\('savereport',[^;]*schedulechecks/);
  assert.match(html, /monitoring remains active after the user session ends/i);
});

test('governs policy changes through separate proposal, test, approval and activation', () => {
  for (const id of ['proposepolicychange', 'testpolicychange', 'approvepolicychange', 'activatepolicychange']) {
    assert(rowById.has(id), `Missing controlled policy step ${id}`);
  }
  assert.equal(rowById.get('approvepolicychange')[2], 'Approval');
  assert.match(html, /routes\.set\('activatepolicychange',[^;]*schedulechecks/);
  assert.match(html, /Project rules cannot weaken platform rules/);
});

test('keeps the compact graph and accessible modal interaction model', () => {
  for (const pattern of [
    /id="phase-links"/, /class="phase-toggle"/, /data-view-mode="all"/, /data-view-mode="focus"/,
    /searchParams\.get\('step'\)/, /history\.replaceState/, /event\.key==='Tab'/,
    /aria-haspopup="dialog"/, /id="step-modal"/
  ]) assert.match(html, pattern);
});
