import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const html = readFileSync(new URL('../01_aiae_delivery_dataflow.html', import.meta.url), 'utf8');

test('uses distinct source and generated artifact identities', () => {
  assert.match(html, /source_artifact_id/);
  assert.match(html, /generated_artifact_id/);
  assert.doesNotMatch(html, /\['artifact_id'/);
  assert.doesNotMatch(html, /\['owner'/);
  assert.doesNotMatch(html, /\['version'/);
});

test('supports saved-work resume and conditional context questions', () => {
  assert.match(html, /\['resume','Resume saved work'/);
  assert.match(html, /routes\.set\('mode',[^;]*Resume saved/);
  assert.match(html, /\['restorecheckpoint','Restore saved checkpoint'/);
  assert.match(html, /routes\.set\('resume',\[\{to:'restorecheckpoint'/);
  assert.match(html, /routes\.set\('restorecheckpoint',\[\{toField:'checkpoint_step_id'/);
  assert.match(html, /data-go-field/);
  assert.match(html, /runtimeValues\[button\.dataset\.goField\]/);
  assert.doesNotMatch(html, /routes\.set\('resume',[^;]*contextchat/);
  assert.match(html, /routes\.set\('contextgaps',[^;]*No blocking gaps/);
  assert.match(html, /routes\.set\('contextgaps',[^;]*Gaps found/);
  assert.match(html, /routes\.set\('updatecontext',[^;]*Gaps remain[^;]*Ready for review/);
});

test('captures approval purpose and full integration readiness', () => {
  for (const field of ['requested_use', 'api_operation_scope', 'rate_limit', 'failure_behavior', 'secret_owner', 'environment']) {
    assert.match(html, new RegExp(`\\['${field}'`));
  }
  assert.match(html, /connectspec[^\n]*api_operation_scope[^\n]*rate_limit failure_behavior secret_owner environment/);
});

test('separates baseline and feature branches', () => {
  assert.match(html, /\['base_branch'/);
  assert.match(html, /repository[^\n]*repository_id base_branch/);
  assert.match(html, /branch[^\n]*branch_name/);
});

test('shows final requirements reconciliation and an explicit recovery path', () => {
  assert.match(html, /\['finalrequirements','Reconcile requirements'/);
  assert.match(html, /\['rollback','Execute rollback'/);
  assert.match(html, /\['verifyrecovery','Verify recovery'/);
  assert.match(html, /routes\.set\('smoke',[^;]*Healthy[^;]*Checks failed/);
});

test('provides compact phase navigation controls', () => {
  assert.match(html, /id="phase-links"/);
  assert.match(html, /class="phase-toggle"/);
  assert.match(html, /data-phase-link/);
  assert.match(html, /data-view-mode="all"/);
  assert.match(html, /data-view-mode="focus"/);
  assert.match(html, /function setViewMode/);
});

test('supports shareable phase and step deep links', () => {
  assert.match(html, /searchParams\.get\('step'\)/);
  assert.match(html, /searchParams\.set\('step'/);
  assert.match(html, /searchParams\.delete\('step'\)/);
  assert.match(html, /history\.replaceState/);
});

test('records a complete audit envelope at every human approval', () => {
  const approvalRows = html.split('\n').filter(line => line.includes(",'Approval',"));
  assert(approvalRows.length >= 10);
  for (const row of approvalRows) {
    const outputFields = row.trim().split("','")[9];
    for (const field of ['approval_id', 'approver_role', 'approver_name', 'approved_version', 'decision', 'timestamp', 'evidence_link', 'next_review_date']) {
      assert(outputFields.includes(field), `Approval output is missing ${field}: ${row.trim()}`);
    }
  }
});

test('represents the complete source-to-target mapping contract', () => {
  for (const field of ['consent_timestamp', 'intent_score_raw', 'mapping_entry_id', 'source_field_reference', 'target_field', 'transformation_rule', 'missing_value_rule']) {
    assert.match(html, new RegExp(`\\['${field}'`));
  }
  assert.match(html, /mapping[^\n]*consent_timestamp[^\n]*intent_score_raw[^\n]*mapping_entry_id source_field_reference target_field transformation_rule missing_value_rule mapping_version/);
});

test('enforces every blueprint guardrail through the delivery lifecycle', () => {
  const ids = [...html.matchAll(/^\s{4}(G\d{2}):\{/gm)].map(match => match[1]);
  assert.deepEqual(ids, Array.from({ length: 19 }, (_, index) => `G${String(index + 1).padStart(2, '0')}`));
  assert.match(html, /const guardrailCatalog=/);
  assert.match(html, /guardrailIds/);
  assert.match(html, /<h3>Guardrails<\/h3>/);
  assert.match(html, /guardrail_policy_version/);
  assert.match(html, /project_policy_version/);
});

test('stops failed delivery guardrails before deployment', () => {
  for (const checkpoint of ['intakeguardrails', 'policyguardrails', 'candidateguardrails', 'releaseguardrails', 'monitoringhandoff']) {
    assert.match(html, new RegExp(`\\['${checkpoint}'`));
  }
  assert.match(html, /routes\.set\('releaseguardrails',[^;]*deploy[^;]*releasecorrection/);
  assert.match(html, /releaseguardrails[^\n]*guardrail_policy_version project_policy_version guardrail_result evidence_link audit_event_id/);
  assert.match(html, /monitoringhandoff[^\n]*guardrail_policy_version project_policy_version guardrail_result evidence_link audit_event_id/);
});

test('shows field validation and required state in delivery modals', () => {
  assert.match(html, /field\.required/);
  assert.match(html, /Validation: /);
});
