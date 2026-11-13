const fs=require('fs'),path=require('path'),crypto=require('crypto');
const base=path.resolve(__dirname,'..');
const backend='lead_nurturing/metlife_agents_backend/';
const sources={
 rules:backend+'core/v1/services/agents/rules/scenario_rules.py',
 config:backend+'config/v1/api_config.py',
 graph:backend+'core/v1/services/agents/graph.py',
 identity:backend+'core/v1/services/agents/nodes/identity_unifier.py',
 persona:backend+'core/v1/services/agents/nodes/persona_classifier.py',
 intent:backend+'core/v1/services/agents/nodes/intent_analyser.py',
 content:backend+'core/v1/services/agents/nodes/content_strategist.py',
 writer:backend+'core/v1/services/agents/nodes/generative_writer.py',
 gates:backend+'core/v1/services/agents/nodes/hitl_gates.py',
 send:backend+'core/v1/services/agents/nodes/send_engine.py',
 dormant:backend+'core/v1/services/agents/nodes/dormancy_agent.py',
 score:backend+'core/v1/services/agents/nodes/propensity_scorer.py',
 handoff:backend+'core/v1/services/agents/nodes/sales_handoff.py',
 workflowAPI:backend+'core/v1/api/agents/agent_api.py',
 reviewAPI:backend+'core/v1/api/agents/hitl_api.py',
 adminAPI:backend+'core/v1/api/admin/admin_api.py',
 templateAPI:backend+'core/v1/api/templates/email_templates_api.py',
 authAPI:backend+'core/v1/api/authentication/authentication.py',
 leadsAPI:backend+'core/v1/api/leads/leads_api.py',
 dashboardAPI:backend+'core/v1/api/dashboard/dashboard_api.py',
 analyticsAPI:backend+'core/v1/api/analytics/analytics_api.py',
 permissions:backend+'utils/v1/permissions.py',
 seed:backend+'scripts/seed_database.py',
 routes:'lead_nurturing/metlife-frontend/routes/AppRoutes.jsx',
 settings:'lead_nurturing/metlife-frontend/pages/Settings.jsx',
 batches:'lead_nurturing/metlife-frontend/pages/Campaigns.jsx',
 notes:'lead_nurturing/BRD_CONTEXT_PACKAGE.md'
};
const requirements=[
 ['JP-01','Source-record intake',['identity','workflowAPI','seed']],
 ['JP-02','Identity and shared context',['identity','leadsAPI','seed']],
 ['JP-03','Intake modes and synthetic demonstration fixtures',['workflowAPI','settings']],
 ['JP-04','S1/S2/S3/S5 rules and precedence',['rules','persona','graph']],
 ['JP-05','S6 consultation branches',['rules','graph','intent','handoff']],
 ['JP-06','S7 callback branches',['rules','graph','intent','handoff']],
 ['JP-07','S4 revival route and lock',['dormant','persona','graph']],
 ['JP-08','Persona, confidence and intent',['persona','intent','rules']],
 ['JP-09','Japanese formality',['rules','config','writer']],
 ['JP-10','Template selection and drafting',['content','writer','templateAPI']],
 ['JP-11','G1–G4 trigger and decision evidence',['gates','graph','reviewAPI']],
 ['JP-12','Review outcomes and redraft/hold/rejection',['reviewAPI','graph','content']],
 ['JP-13','Consent and suppression',['persona','send','dormant','workflowAPI']],
 ['JP-14','Cadence, quiet window and caps',['config','rules','graph','send','settings']],
 ['JP-15','Outbox, timers and simulated delivery',['graph','send','workflowAPI']],
 ['JP-16','Dormancy eligibility and P1/P2/P3 segments',['dormant','config']],
 ['JP-17','Supplied-score routing; calculation excluded',['score','graph','rules']],
 ['JP-18','Journey progression and stopping',['graph','workflowAPI']],
 ['JP-19','Brief, G4, assignment and handoff completion',['handoff','reviewAPI']],
 ['JP-20','Event and outcome history; handoff is not sale',['workflowAPI','send','reviewAPI']],
 ['JP-21','Lead, review and workflow screens',['routes','leadsAPI','reviewAPI','workflowAPI']],
 ['JP-22','Progress, saved history and reconnect',['workflowAPI','graph']],
 ['JP-23','Dashboard and analytics definitions',['dashboardAPI','analyticsAPI','batches']],
 ['JP-24','Approved POC users and permissions',['authAPI','adminAPI','permissions','settings']],
 ['JP-25','Scenario and runtime settings',['workflowAPI','settings','config']],
 ['JP-26','Templates and eligible batch operation',['templateAPI','workflowAPI','batches']],
 ['JP-27','Authorised start/resume/retry without duplicates',['graph','workflowAPI','send']],
 ['JP-29','Reference, scope and executed-evidence separation',['notes','graph','routes']],
 ['JP-30','Original 58-case mapping and excluded differences',[]]
];
const catalog=[
 ['Source-record intake',['JP-01','JP-03']],['Identity and signal context',['JP-02']],
 ['Seven journey routes',['JP-04','JP-05','JP-06','JP-07']],['Persona classification',['JP-08','JP-11']],
 ['Japanese formality',['JP-09']],['Intent and memo interpretation',['JP-08']],
 ['Content strategy and templates',['JP-10','JP-26']],['Japanese message drafting',['JP-09','JP-10','JP-12']],
 ['Human review queues',['JP-11','JP-12','JP-21']],['Consent and suppression checks',['JP-13']],
 ['Cadence, quiet hours and contact caps',['JP-14','JP-15']],['Dormant-lead revival',['JP-07','JP-16']],
 ['Engagement scoring and next action',['JP-17','JP-18']],['Advisor briefing and handoff',['JP-19']],
 ['Internal delivery and engagement records',['JP-15','JP-20']],['Lead and workflow views',['JP-21','JP-22']],
 ['Dashboards and analytics',['JP-23']],['User and scenario administration',['JP-24','JP-25','JP-26','JP-27']]
];
function register(){
 return {reviewDate:'2026-11-13',includedReviewGates:['G1','G2','G3','G4'],retiredRequirements:[{id:'JP-28',reason:'Reference-settings page removed at the user’s request.'}],excludedReferenceFeatures:[{feature:'Near-threshold review gate',reason:'Removed from POC scope at the user’s request; source application code is unchanged.'}],basis:'Inspected local source; no application tests executed by this document review.',sourceSnapshot:Object.entries(sources).map(([key,file])=>({key,file,sha256:crypto.createHash('sha256').update(fs.readFileSync(path.join(base,file))).digest('hex')})),requirements:requirements.map(([id,title,keys])=>({id,title,sources:keys.map(k=>sources[k]),deliveryStatus:'Not demonstrated by this review',originalUATCaseIDs:[],mappingStatus:'Original 58-case pack required; case IDs must not be invented'})),referenceInventoryCoverage:catalog.map(([feature,requirements])=>({feature,requirements})),referenceDifferences:[{item:'Engagement score calculation and base-score updates',scope:'Excluded; consume approved supplied scores unchanged.'},{item:'Live messaging / acquisition / public signup / enterprise SSO',scope:'Not included by the Japan feature inventory; existing PRD exclusions apply.'},{item:'Converted / is_converted',meaning:'Reference marks accepted sales handoff; not a policy sale.'}],openReferenceIssues:[{item:'Engagement import',evidence:'Seed script requests AdobeCampaignHistory.xlsx; supplied filename is AdobeAnalytics.xlsx.',closure:'Data owner confirms filename, schema and identity join; actual import checks required.'},{item:'G2 confidence threshold',evidence:'Persona node uses configured threshold; should_fire_g2 hard-codes 0.60.',closure:'Confirm rule and align trigger checks before claiming consistent behaviour.'},{item:'Quiet start',evidence:'Backend config defaults to 21; Settings UI fallback is 23.',closure:'Record approved effective runtime setting and test both boundaries.'},{item:'Consent semantics',evidence:'Reference opt_in=True suppresses.',closure:'Business/Data confirms the mapping and missing-value treatment.'},{item:'Original UAT cases',evidence:'Original pack not located in supplied workspace material.',closure:'Import original 58 IDs and expected results before UAT mapping/acceptance.'}],privacy:'Only application source and interface definitions were read for this register. No customer workbook rows were copied into the PRD.'};
}
module.exports={register};
if(require.main===module){const out=process.argv[2];if(!out)throw Error('Provide an output JSON path.');fs.writeFileSync(out,JSON.stringify(register(),null,2));console.log(JSON.stringify({requirements:requirements.length,referenceFeatures:catalog.length,sourceFiles:Object.keys(sources).length}));}
