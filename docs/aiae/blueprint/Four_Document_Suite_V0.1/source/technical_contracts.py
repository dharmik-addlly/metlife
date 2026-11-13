"""Proposed documentation contracts. No application endpoints or tables are created."""
import json

def obj(fields, optional=()):
 return {'type':'object','additionalProperties':False,'properties':fields,'required':[k for k in fields if k not in optional]}
def arr(item,minimum=0):return {'type':'array','items':item,'minItems':minimum}
def enum(*values):return {'type':'string','enum':list(values)}
def ref(name):return {'$ref':'#/definitions/'+name}
S={'type':'string','minLength':1}
U={'type':'string','format':'uuid'}
H={'type':'string','pattern':'^[0-9a-f]{64}$'}
D={'type':'string','format':'date-time'}
N={'type':'integer','minimum':1}
Z={'type':'integer','minimum':0}
B={'type':'boolean'}

def write_contracts(out):
 defs={}
 defs['ArtifactRef']=obj({'artifact_id':U,'revision':N,'content_sha256':H})
 defs['SourceLocator']=obj({'source':ref('ArtifactRef'),'locator':S})
 defs['Requirement']=obj({'requirement_id':S,'rule':S,'expected_result':S,'sources':arr(ref('SourceLocator')),'owner_decision_ref':{'type':['string','null']},'pending_item_ids':arr(S)})
 defs['Case']=obj({'case_id':S,'requirement_ids':arr(S,1),'fixture_ref':ref('ArtifactRef'),'preconditions':arr(S),'input_description':S,'expected_result':S,'mandatory':B})
 defs['FieldMapping']=obj({'mapping_id':S,'source_field':S,'target_entity':S,'target_field':S,'data_type':S,'nullable':B,'conversion_rule':S,'validation_rule':S,'missing_value_rule':S,'rejection_rule':S})
 defs['FileOperation']=obj({'operation':enum('create','modify','delete'),'path':S,'expected_old_sha256':{'anyOf':[H,{'type':'null'}]},'new_sha256':{'anyOf':[H,{'type':'null'}]},'component_owner':S})
 defs['Task']=obj({'task_id':S,'depends_on':arr(S),'requirement_ids':arr(S,1),'operations':arr(ref('FileOperation'),1),'check_ids':arr(S,1)})
 defs['CaseResult']=obj({'case_id':S,'status':enum('passed','failed','blocked','not_run'),'expected':S,'actual':S,'evidence_refs':arr(ref('ArtifactRef')),'defect_ref':{'type':['string','null']}})
 envelope={'schema_version':{'const':'1.0'},'kind':enum('context','requirements','cases','data_design','plan','result'),'artifact_id':U,'system_id':U,'system_version_id':U,'revision':N,'content_sha256':H,'input_refs':arr(ref('ArtifactRef'),1),'created_at':D,'created_by':U,'decision_refs':arr(S),'payload':{'type':'object'}}
 defs['ArtifactEnvelope']=obj(envelope)
 payloads={
  'context':obj({'goals':arr(S,1),'source_refs':arr(ref('SourceLocator'),1),'pending_items':arr(S),'assumptions':arr(S)}),
  'requirements':obj({'requirements':arr(ref('Requirement'),1)}),
  'cases':obj({'cases':arr(ref('Case'),1)}),
  'data_design':obj({'er_model_ref':ref('ArtifactRef'),'data_flow_ref':ref('ArtifactRef'),'mappings':arr(ref('FieldMapping'),1),'database_choice':S,'migration_plan_ref':ref('ArtifactRef')}),
  'plan':obj({'base_commit':S,'template_ref':S,'data_design_ref':ref('ArtifactRef'),'tasks':arr(ref('Task'),1),'protected_case_set_sha256':H}),
  'result':obj({'candidate_sha256':H,'configuration_sha256':H,'fixture_sha256':H,'started_at':D,'completed_at':D,'results':arr(ref('CaseResult'),1)})}
 defs['ArtifactEnvelope']['allOf']=[{'if':{'properties':{'kind':{'const':kind}}},'then':{'properties':{'payload':schema}}} for kind,schema in payloads.items()]
 defs['Checkpoint']=obj({'checkpoint_id':S,'stage':enum('context','requirements','design','build','checks','handover'),'enabled':B,'kind':enum('project','metlife_process'),'reviewer_ids':arr(U),'submitter_id':U,'receiving_team':S,'required_outcome':enum('accepted','conditions_resolved'),'artifact_types':arr(S,1)})
 defs['Checkpoint']['allOf']=[{'if':{'properties':{'kind':{'const':'metlife_process'}}},'then':{'properties':{'enabled':{'const':True}}}},{'if':{'properties':{'enabled':{'const':True}}},'then':{'properties':{'reviewer_ids':arr(U,1)}}}]
 defs['ReviewPlan']=obj({'schema_version':{'const':'1.0'},'system_id':U,'system_version_id':U,'plan_revision':N,'checkpoints':arr(ref('Checkpoint'))})
 defs['ReviewResult']=obj({'schema_version':{'const':'1.0'},'system_id':U,'system_version_id':U,'checkpoint_id':S,'submission_ref':S,'review_plan_sha256':H,'reviewed_refs':arr(ref('ArtifactRef'),1),'outcome':enum('accepted','conditions','changes','rejected'),'findings':arr(S),'blocking_conditions':arr(S),'decision_owner':U,'decision_time':D,'external_process_ref':{'type':['string','null']}})
 defs['ExecutionProfile']=obj({'schema_version':{'const':'1.0'},'profile_id':S,'environment':S,'owner_ref':S,'decision_ref':S,'build_concurrency':N,'model_concurrency_per_worker':N,'queue_limit':N,'model_timeout_seconds':N,'action_timeout_seconds':N,'active_run_seconds':N,'cancel_grace_seconds':N,'retry_allowance':Z,'cpu_millicores':N,'memory_mib':N,'process_limit':N,'disk_mib':N,'output_bytes':N,'file_count':N,'file_bytes':N,'extracted_bytes':N,'parser_timeout_seconds':N,'prompt_tokens':N,'output_tokens':N})
 defs['PackageFile']=obj({'path':S,'media_type':S,'size_bytes':Z,'sha256':H})
 defs['HandoverManifest']=obj({'schema_version':{'const':'1.0'},'package_id':U,'package_type':enum('aiae_platform','generated_poc'),'system_id':U,'system_version_id':U,'created_at':D,'request_ref':S,'repository_ref':S,'commit':S,'tree_sha256':H,'image_digest':{'type':['string','null']},'configuration_sha256':H,'database_engine':enum('postgresql','sqlite'),'database_revision':S,'design_refs':arr(ref('ArtifactRef'),1),'result_refs':arr(ref('ArtifactRef'),1),'review_result_refs':arr(S),'known_limits':arr(S),'draft_only_parts':arr(S),'setup_guide_path':S,'receiving_owner_ref':S,'files':arr(ref('PackageFile'),1)})
 defs['HandoverManifest']['allOf']=[{'if':{'properties':{'package_type':{'const':'aiae_platform'}}},'then':{'properties':{'database_engine':{'const':'postgresql'}}}}]
 uid='00000000-0000-4000-8000-000000000001';sha='a'*64
 ar={'artifact_id':uid,'revision':1,'content_sha256':sha}
 examples={
 'ArtifactEnvelope':dict(schema_version='1.0',kind='requirements',artifact_id=uid,system_id=uid,system_version_id=uid,revision=1,content_sha256=sha,input_refs=[ar],created_at='2026-11-11T00:00:00Z',created_by=uid,decision_refs=['example-only'],payload={'requirements':[{'requirement_id':'REQ-EXAMPLE','rule':'Hold a simulated send when consent is withdrawn.','expected_result':'No simulated send; hold reason recorded.','sources':[{'source':ar,'locator':'Example rule; not a real source approval'}],'owner_decision_ref':None,'pending_item_ids':[]}]}),
 'ReviewPlan':{'schema_version':'1.0','system_id':uid,'system_version_id':uid,'plan_revision':1,'checkpoints':[{'checkpoint_id':'example-check','stage':'design','enabled':True,'kind':'project','reviewer_ids':[uid],'submitter_id':uid,'receiving_team':'Example reviewer','required_outcome':'accepted','artifact_types':['data_design']}]},
 'ReviewResult':{'schema_version':'1.0','system_id':uid,'system_version_id':uid,'checkpoint_id':'example-check','submission_ref':'example-submission','review_plan_sha256':sha,'reviewed_refs':[ar],'outcome':'changes','findings':['Example: clarify a field type.'],'blocking_conditions':['Revised mapping needed.'],'decision_owner':uid,'decision_time':'2026-11-11T00:00:00Z','external_process_ref':None},
 'ExecutionProfile':{k:('1.0' if k=='schema_version' else 'example-only-not-approved' if v.get('type')=='string' else 1) for k,v in defs['ExecutionProfile']['properties'].items()},
 'HandoverManifest':{'schema_version':'1.0','package_id':uid,'package_type':'generated_poc','system_id':uid,'system_version_id':uid,'created_at':'2026-11-11T00:00:00Z','request_ref':'example-request','repository_ref':'example-repository','commit':'example-not-a-real-commit','tree_sha256':sha,'image_digest':None,'configuration_sha256':sha,'database_engine':'sqlite','database_revision':'example-001','design_refs':[ar],'result_refs':[ar],'review_result_refs':[],'known_limits':['Example only; no application has been tested.'],'draft_only_parts':[],'setup_guide_path':'README.md','receiving_owner_ref':'example-owner','files':[{'path':'README.md','media_type':'text/markdown','size_bytes':1,'sha256':sha}]}}
 semantic=[
 'All examples are fabricated contract fixtures. UUIDs/digests and values demonstrate shape only; they are not approvals, measured limits or actual evidence.',
 'Resolve every artifact/actor reference and permission against the specified system/version. JSON Schema cannot prove authorisation, digest equality or storage existence.',
 'Artifact content_sha256 hashes the exact stored payload bytes, excluding the envelope and its own digest; serialization must be fixed by the adapter. Verify against the ready stored version.',
 'Require a source or confirmed owner decision for each accepted requirement. Non-empty critical pending items hold dependent work.',
 'Require unique IDs and an acyclic task graph; resolve input versions and map to current Pydantic models explicitly. These schemas do not replace current request models.',
 'Create requires expected_old_sha256=null and actual absence. Modify requires both hashes. Delete requires an old hash, new_sha256=null and explicit permission.',
 'MetLife process results require a real external_process_ref. Disabled project reviews create not_required state, never a fabricated ReviewResult.',
 'Review plan, reviewed digests, submission and current authority must match. Conditions require evidenced resolution before continuing.',
 'An execution profile is usable only with actual owner approval and enforced values; examples do not set operating policy.',
 'A POC SQLite choice requires request approval; the platform always uses PostgreSQL. A manifest is complete only if hashes, checks and receiving-owner requirements are independently verified.'
 ]
 pack={'status':'Design proposal; mapping and owner decisions pending','schema':{'$schema':'http://json-schema.org/draft-07/schema#','definitions':defs},'contracts':list(examples),'examples':examples,'semantic_validation_required':semantic}
 (out/'references/AIAE_TDD_Contract_Pack.json').write_text(json.dumps(pack,indent=2,ensure_ascii=False)+'\n')
