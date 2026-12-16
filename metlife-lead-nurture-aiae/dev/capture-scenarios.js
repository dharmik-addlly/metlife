'use strict';

const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const screens = [];
const action = name => `[data-action="${name}"]`;
const command = name => `[data-command="${name}"]`;
const dialog = 'dialog[open]';
const drawer = '.s-drawer, dialog[open]';
const add = (group, label, url, ready, ...actions) => screens.push([`${group}/${label}`, url, ready, actions]);
const group = (folder, url, rows) => rows.forEach(([label, ready, ...actions]) => add(folder, label, url, ready, ...actions));

const workspace = 'workspace.html?u=1';
const project = 'system.html?at=synthetic.review';
const admin = ['aiae-admin'];
group('Admin_settings', workspace, [
  ['01_People_and_role_access', '.p-workspace-stack:has(#markets-title) #role-access-title', admin],
  ['02_Create_user', `${dialog} [name="password"]`, admin, [action('p-workspace-create-user')]],
  ['03_Edit_member', `${dialog} [name="role"]`, admin, [action('p-workspace-edit-member')]],
  ['04_Remove_member_confirmation', dialog, admin, [action('p-workspace-remove-member')]],
  ['05_Create_market', `${dialog} [name="timeZone"]`, admin, [action('p-workspace-create-market')]],
  ['Create_market_admin', `${dialog} select:has(option[value="marketAdmin"]:checked)`, admin,
    [action('p-workspace-create-user')], [`${dialog} [name="role"]`, 'marketAdmin']],
]);
add('Admin_settings', 'Market_admin_access', `${workspace}&ws=ws-jp-digital-sales`,
  '.p-workspace-stack:not(:has(#markets-title)) #role-access-title', ['aiae-admin', 'p-jp-admin']);
for (const [role, name] of [
  ['businessOwner', 'Business_owner'], ['productOwner', 'Product_owner'],
  ['businessAnalyst', 'Business_analyst'], ['businessDevelopmentExecutive', 'Business_development_executive'],
  ['requester', 'Project_requester'], ['dataOwner', 'Data_owner'], ['technicalOwner', 'Technical_owner'],
  ['designReviewer', 'Solution_architect'], ['repositoryOwner', 'Repository_owner'], ['prReviewer', 'Code_reviewer'],
  ['securityOwner', 'Security_owner'], ['governanceOwner', 'Governance_owner'], ['compliance', 'Compliance_reviewer'],
  ['qaLead', 'QA_lead'], ['deploymentOwner', 'Release_owner'], ['opsOwner', 'Operations_owner'],
  ['budgetOwner', 'Finance_reviewer'], ['viewer', 'Viewer'],
]) {
  add('Admin_settings', `Role_access_${name}`, workspace, `${dialog} .p-workspace-screen-group`, admin,
    [`${action('p-workspace-role-access')}[data-role="${role}"]`]);
}
add('Admin_settings', 'Empty_access_list', `${workspace}&sim=empty`, '.p-workspace-body', admin);
add('Admin_settings', 'Conversations_list_and_transcript', 'admin.html?u=1', '.p-admin-list .p-admin-item', admin);
add('Admin_settings', 'Conversations_search_empty', 'admin.html?u=1&q=no-matching-topic', '.p-admin-none', admin);

add('Project_settings', '01_Project_overview', `${project}&view=overview`, 'main .s-view');
group('Project_settings', `${project}&view=settings`, [
  ['02_General_people_repository', '#p-set-people'],
  ['03_Change_repository', dialog, ['aiae-saved-project'], [action('p-system-change-repo')]],
  ['04_Delete_project_confirmation', dialog, admin, ['aiae-saved-project'], [action('p-system-delete')]],
]);
add('Project_settings', '05_Audit_logs', `${project}&view=audit`, '[data-project-audit]', ['aiae-saved-project']);
add('Project_settings', '06_Project_files', `${project}&view=overview`, '.s-explorer', [action('shell-toggle-explorer')]);
add('Project_settings', '07_Conversation_history', `${project}&view=overview`, drawer, [action('shell-toggle-ask')], [action('conversation-history')]);

const portfolio = 'systems.html?at=synthetic.review';
group('Workspace', portfolio, [
  ['Projects_table_view', '.p-systems-table', ['aiae-saved-project'], [`${action('p-systems-layout')}[data-value="table"]`]],
  ['Market_switcher', '.c-popover', admin, [action('shell-market-menu')]],
  ['Waiting_for_you_notifications', '.s-apprpop', ['.s-bell']],
]);
add('Workspace', 'Approvals_queue', 'approvals.html?at=synthetic.review', 'main .s-view');

const context = 'context.html?view=analysis&at=context.documents';
const contextPackage = 'context.html?view=package&at=context.documents';
group('Context', context, [
  ['Review_request_changes', drawer, [action('ctx-pkg-request-changes')]],
]);
group('Context', contextPackage, [
  ['Context_package_request_changes', drawer, [action('ctx-pkg-request-changes')]],
]);
const requirements = 'requirements.html?view=review&at=requirements.review';
group('Requirements', requirements, [
  ['Requirement_details', '.s-task-review__details .req-story-detail', [action('req-select')]],
  ['Requirement_change_conversation', '.s-task-review__conversation', [action('req-select')], [action('shell-task-conversation')]],
  ['Request_changes', drawer, ['aiae-saved-project'], [action('req-correction')]],
]);
const mapping = 'data.html?view=mapping&at=data.mapping';
group('Data_design', mapping, [
  ['Update_source_via_conversation', '.s-drawer', [action('shell-toggle-ask')]],
  ['Field_mapping_details', drawer, [action('data-mapping-detail-view')]],
  ['Field_mapping_request_changes', '.s-task-review__conversation', [action('data-mapping-detail-view')], [action('shell-task-conversation')]],
  ['Source_file_preview', `${dialog} .c-overlay__body`, [action('data-mapping-detail-view')], [action('data-source-preview')]],
]);
add('Data_design', 'Data_flow_step_details', 'data.html?view=flow&at=data.mapping', drawer, [action('data-flow-step-open')]);
add('Data_design', 'ER_field_details', 'data.html?view=model&at=data.model', drawer, ['[data-erd-host] [data-field]']);
for (const [kind, name] of [['infra', 'Infrastructure'], ['ai', 'AI']]) {
  add('Solution_design', `${name}_component_details`, `design.html?view=architecture&at=design.done&kind=${kind}`, drawer,
    [action('arch-node')]);
}
const cases = 'cases.html?view=cases&at=design.done';
const expand = [action('cases-toggle-feature')];
group('Test_cases', cases, [
  ['Feature_with_test_cases', 'main .cases-row', expand],
  ['Test_case_details', '.s-task-review__details .test-case-detail', expand, [action('cases-detail-open')]],
  ['Delete_test_case_confirmation', dialog, expand, [action('cases-detail-open')], [action('cases-delete-open')]],
  ['Request_changes', '.s-task-review__conversation', expand, [action('cases-detail-open')], [action('shell-task-conversation')]],
]);

const preview = 'interactive-prototype.html?view=prototype&at=synthetic.approved';
add('Interactive_preview', 'Lead_Gen_tab_hover', `${preview}&surface=lead-gen`, '.prototype-launch img[src*="lead-gen-form"]');
add('Interactive_preview', 'Lead_Gen_request_changes', `${preview}&surface=lead-gen&requestChanges=1`, drawer);
add('Interactive_preview', 'Admin_Portal_request_changes', `${preview}&surface=admin&requestChanges=1`, drawer);

const build = 'build.html?view=build&at=build.review&delivery=built';
const visibleCode = '.delivery-code[data-editor="monaco"] .view-line span span:not(:empty)';
group('Build', build, [
  ['Completed_task_list', '[data-tour="task-timeline"]'],
  ['Task_checks_details', dialog, [action('build-checks-open')]],
  ['Task_code', visibleCode, ['.delivery-task ' + action('build-code-open')]],
  ['Browse_all_code', visibleCode, ['[data-tour="build-code-browser"]'], ['[data-file="prototype-runtime/domain.js"]']],
]);
const testing = 'test.html?view=final&at=test.fixed&delivery=passed';
group('Application_testing', testing, [
  ['Result_details', dialog, [action('delivery-result-detail')]],
  ['Build_task_checks_suite', '[data-result-rows] tr', ['[data-result-suite]', 'tasks']],
  ['Business_cases_suite', '[data-result-rows] tr', ['[data-result-suite]', 'cases']],
]);
add('Application_testing', 'Running', 'test.html?view=final&at=test.running&delivery=running', '[data-state="running"][data-tour="final-testing"]');
add('Application_testing', 'Failed_test_evidence', 'test.html?view=evidence&at=test.fixed&delivery=failed', '[data-result-rows] tr');
const handover = 'test.html?view=handover&at=test.evidence&delivery=handover';
for (const [kind, label] of [['code', 'Source_code'], ['documents', 'Project_documents'], ['data', 'Test_dataset'], ['evidence', 'Test_evidence'], ['prototype', 'Application'], ['uat', 'Business_UAT_sheet']]) {
  add('Handover', label, handover, dialog, [`${action('delivery-artifact-preview')}[data-kind="${kind}"]`]);
}

const portal = '../metlife-lead-management-prototype/index.html';
const reviewQuery = 'surface=admin&sys=jp-newsletter&at=synthetic.approved&view=prototype';
const linkedPortal = `${portal}?aiaeReview=${encodeURIComponent(reviewQuery)}`;
const portalAdmin = ['portal-sign-in', 'admin@example.test'];
const screen = (name, id) => ['portal-screen', id ? `${name}:${id}` : name];
add('Lead_management', 'Sign_in', portal, 'form[data-kind="login"]');
for (const [route, label, id, open = screen(route, id)] of [
  ['dashboard', 'Dashboard'], ['leads', 'Lead_list'], ['lead', 'Lead_details', 'JP-1001'], ['capture', 'New_enquiry'],
  ['agents', 'Agents'], ['campaigns', 'Campaigns'], ['email-library', 'Email_template_list'],
  ['reviews', 'Human_review_queue'], ['review-detail', 'Review_details', 'JP-1001'], ['handoff', 'Advisor_workspace'],
  ['applications', 'Application_list'], ['applications', 'Application_details', null, ['portal-application-details']], ['customers', 'Customer_journey_list'],
  ['customers', 'Customer_journey_details', 'JP-1009'], ['analytics', 'Analytics'], ['activity', 'Activity'],
  ['settings', 'Settings'], ['users', 'User_list'], ['profile', 'Profile'], ['identity', 'Identity_and_duplicates'],
  ['consent', 'Contact_preferences', 'JP-1001'], ['revival', 'Follow_up_and_revival'],
]) {
  add('Lead_management', label, linkedPortal, `.jp-app[data-screen-name="${route}"]`, portalAdmin, open);
}
group('Lead_management', linkedPortal, [
  ['New_enquiry_demo_lead_generator', 'form[data-kind="scenario-demo"]', portalAdmin, screen('leads'), ['main [data-screen="capture"]'], [command('toggle-demo-generator')]],
  ['User_add', 'form[data-kind="member-create"]', portalAdmin, screen('users'), [command('member-new')]],
  ['User_details_and_edit', 'form[data-kind="member-edit"]', portalAdmin, screen('users'), ['portal-demo-user'],
    [`${command('member-select')}[data-id="capture-user@example.test"]`]],
  ['Email_template_create', 'form[data-kind="template-edit"]', portalAdmin, screen('email-library', 'new')],
  ['Notifications', dialog, portalAdmin, screen('dashboard'), [command('notifications')]],
]);
const leadGen = `${portal}?surface=lead-gen&aiaeReview=${encodeURIComponent(reviewQuery.replace('surface=admin', 'surface=lead-gen'))}`;
const customerForm = 'form[data-kind="capture"]';
const leadGenField = name => `[data-lead-gen-config] [name="fields"][value="${name}"]`;
add('Lead_Gen_form', 'Customer_form', leadGen, customerForm);
add('Lead_Gen_form', 'Submission_confirmation', leadGen, '.jp-intake-sheet > a.jp-btn',
  [`${customerForm} [name="name"]`, 'Sample customer'],
  [`${customerForm} [name="email"]`, 'lead-gen-capture@example.test'],
  [`${customerForm} [name="phone"]`, '000-0000-0000'],
  [`${customerForm} [type="submit"]`]);

// Reuse the walkthrough catalogue so every named workflow checkpoint opens the sample state shown in the app.
const tourRoot = path.resolve(__dirname, '../../metlife-lead-management-prototype/assets/js/data');
let tour;
const contextForTour = { window: { AIAE: { defineTourSteps(steps) { tour = steps; } } } };
for (const file of ['s1-tour.js', 'tour-steps.js']) vm.runInNewContext(fs.readFileSync(path.join(tourRoot, file), 'utf8'), contextForTour);
const trackFolders = { full: 'Lead_scenarios', stakeholder: 'Stakeholder_scenarios', s1: 'Lead_journey_practice' };
for (const track of Object.keys(trackFolders)) {
  const steps = tour.filter(step => step.track.includes(track) && step.id !== 'JP-SIGNUP' &&
    (track !== 's1' || ['inspect', 'action'].includes(step.practice?.kind)));
  steps.forEach((step, index) => {
    const params = new URLSearchParams(Object.entries(step.params).filter(([, value]) => value != null));
    params.set('walkthrough', track);
    params.set('tourId', step.id);
    params.set('demo', '1');
    const title = step.title.replace(/[^a-z0-9]+/gi, '_').replace(/^_|_$/g, '');
    add(trackFolders[track], `${String(index + 1).padStart(2, '0')}_${step.id}_${title}`, `${portal}?${params}`, 'main');
  });
}

for (const [tab, label] of [['you', 'Waiting_for_you'], ['others', 'Waiting_for_others'], ['done', 'Completed_approvals']]) {
  add('Workspace', label, `approvals.html?at=synthetic.review&tab=${tab}`, 'main .s-view');
}
add('Workspace', 'Regional_project_list', `${portfolio}&ws=all`, 'main .s-view', admin);
add('Context', 'Edit_context_package', contextPackage, '.p-context-package-editor', ['.ctx-pkg-options > summary'], [action('ctx-pkg-open-editor')]);
add('Data_design', 'Project_files_for_source_updates', mapping, '.s-explorer', [action('shell-toggle-explorer')]);
add('Lead_Gen_form', 'Source_channel_and_campaign_code', leadGen, `${customerForm}:has([name="source"][value="Campaign"]):has([name="bannerCode"][value="BN-0412"])`,
  ['[data-lead-gen-config] select[name="source"]', 'Campaign'], ['#jp-lead-banner', 'BN-0412']);
add('Lead_management', 'Email_template_details_and_edit', linkedPortal, 'form[data-kind="template-edit"]', portalAdmin,
  screen('email-library'), ['.jp-template-library [data-screen="email-library"]']);
add('Lead_management', 'Lead_simulator', linkedPortal, '[data-command="demo-mode"][aria-expanded="true"]', portalAdmin,
  screen('lead', 'JP-1001'), [command('demo-mode')]);
add('Lead_management', 'Customer_servicing_signal_form', linkedPortal, 'form[data-kind="servicing-signal"]', portalAdmin,
  screen('customers', 'JP-1009'), ['details:has(form[data-kind="servicing-signal"]) > summary']);
add('Lead_management', 'User_access_history', linkedPortal, '.jp-supporting[open]', portalAdmin,
  screen('users'), ['.jp-supporting > summary']);

for (const [id, label] of [['S1', 'Young_professional'], ['S2', 'Life_event'], ['S3', 'Later_life'], ['S4', 'Dormant_revival'],
  ['S5', 'Active_buyer'], ['S6', 'Face_to_face_consultation'], ['S7', 'Callback_or_seminar']]) {
  add('Lead_scenarios', `${id}_${label}_lead_details`, linkedPortal, '.jp-app[data-screen-name="lead"]',
    portalAdmin, ['portal-scenario-lead', id]);
}

add('Business_sign_off', '01_Business_sign_off', handover, '.uat-responses-page');
add('Business_sign_off', '02_Upload_form', handover, '#uat-response-file', ['aiae-uat-response', 'upload']);
add('Business_sign_off', '03_Recorded_sample_results', handover, '.uat-response-table', ['aiae-uat-response', 'recorded']);
add('Business_sign_off', '04_Create_follow_up', handover, dialog, ['aiae-uat-response', 'recorded'], [action('uat-response-follow-up')]);
add('Business_sign_off', '05_MetLife_SIT_and_UAT', 'uat.html?view=testing&at=uat.ready', '.p-uat-external');

for (const [tab, label, sample] of [
  ['technical', 'Technical_logs', 'ERROR delivery_failed timeout\nERROR validation_error missing_required'],
  ['business', 'Business_logs', 'INFO consent_withdrawn suppressed\nWARN handoff_delayed advisor_unavailable'],
]) {
  const page = `improvements.html?sys=jp-consult&view=${tab}&u=1`;
  add('Logs_and_recommendations', `${label}_upload`, page, '[data-form="imp-import"]');
  add('Logs_and_recommendations', `${label}_recommendations`, page, '[data-tour="improvement-artifact"]', ['aiae-log-sample', sample]);
  add('Logs_and_recommendations', `${label}_file_details`, page, `${dialog} .p-improvements-log`,
    ['aiae-log-sample', sample], ['[data-tour="improvement-artifact"] ' + action('imp-view-log')]);
}
add('Workspace', 'One_approver_for_all_stages', 'new-system.html?step=people', '.p-new-system-single-approver',
  [`${action('wz-approval-mode')}[data-value="single"]`]);
add('Lead_management', 'Assigned_reviewer_decision_form', linkedPortal, 'form[data-kind="review"]',
  ['portal-sign-in', 'advisor@example.test'], screen('review-detail', 'JP-1001'));
for (const id of ['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7']) {
  const rule = `details:has(form[data-kind="scenario-rules"] [value="${id}"])`;
  add('Lead_management/Scenario_settings', `${id}_edit_rules`, linkedPortal, `${rule}[open] form`,
    portalAdmin, screen('settings'), [`${rule} > summary`]);
}

add('Data_design', 'Data_flow_diagram', 'data.html?view=flow&at=data.mapping', '.lead-flow #flow-step-signout .flowchart-node');
add('Workspace', 'Project_setup_preparation', 'new-system.html?step=prepare', '[data-tour="prepare-checklist"]');
add('Lead_Gen_form', 'Form_configuration', leadGen, `${customerForm}:has(select[name="location"]):has(select[name="product"]):has([name="consent"])`,
  ['[data-lead-gen-config] select[name="source"]', 'Quote form'], ['#jp-lead-banner', ''],
  [leadGenField('location'), true], ['[data-lead-gen-config] [name="location"][value="Tokyo"]', true],
  [leadGenField('gender'), true], ['[data-lead-gen-config] [name="gender"][value="Prefer not to say"]', true],
  [leadGenField('product'), true], [leadGenField('needs'), true], [leadGenField('dob'), true],
  [leadGenField('ans3'), true], [leadGenField('ans4'), true],
  [leadGenField('consultationConsent'), true], [leadGenField('consent'), true]);

module.exports = screens;
