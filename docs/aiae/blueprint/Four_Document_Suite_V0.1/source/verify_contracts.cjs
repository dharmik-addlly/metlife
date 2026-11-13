// Validate proposed documentation examples, not the application runtime.
const fs=require('node:fs');const path=require('node:path');
const root=path.resolve(__dirname,'../../../../..');const out=path.resolve(__dirname,'..');
const Ajv=require(path.join(root,'aiae_development/frontend/node_modules/ajv'));
const pack=JSON.parse(fs.readFileSync(path.join(out,'references/AIAE_TDD_Contract_Pack.json')));
const ajv=new Ajv({allErrors:true});const validators={};const results=[];
function check(name,data,expected,label){const ok=validators[name](data);if(ok!==expected)throw Error(label+': '+JSON.stringify(validators[name].errors));results.push({contract:name,case:label,passed:true});}
for(const name of pack.contracts){validators[name]=ajv.compile({...pack.schema,$ref:'#/definitions/'+name});check(name,pack.examples[name],true,'valid illustrative shape');check(name,{...pack.examples[name],unexpected:true},false,'unknown field rejected');const missing={...pack.examples[name]};delete missing.schema_version;check(name,missing,false,'missing version rejected');}
function example(name){return JSON.parse(JSON.stringify(pack.examples[name]));}
let bad=example('ReviewPlan');bad.checkpoints[0].kind='metlife_process';bad.checkpoints[0].enabled=false;check('ReviewPlan',bad,false,'required MetLife checkpoint cannot be disabled');
bad=example('ReviewPlan');bad.checkpoints[0].reviewer_ids=[];check('ReviewPlan',bad,false,'enabled review requires reviewer');
bad=example('HandoverManifest');bad.package_type='aiae_platform';check('HandoverManifest',bad,false,'platform cannot use SQLite');
bad=example('ArtifactEnvelope');bad.schema_version='2.0';check('ArtifactEnvelope',bad,false,'unsupported version rejected');
bad=example('ArtifactEnvelope');bad.content_sha256='not-a-hash';check('ArtifactEnvelope',bad,false,'malformed hash rejected');
bad=example('ArtifactEnvelope');bad.kind='data_design';check('ArtifactEnvelope',bad,false,'payload must match artifact kind');
bad=example('ExecutionProfile');bad.action_timeout_seconds=0;check('ExecutionProfile',bad,false,'unbounded/zero action timeout rejected');
const report={schema_cases:results.length,passed:true,application_runtime_tested:false,semantic_checks:'Authorisation, stored hashes, actual approvals and runtime effects require application verification.',results};
fs.writeFileSync(path.join(out,'references/AIAE_Contract_Validation.json'),JSON.stringify(report,null,2));
console.log(report.schema_cases+' documentation-schema cases passed. No application runtime test.');
