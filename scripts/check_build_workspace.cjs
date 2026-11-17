// Verify the connected Build screen using recorded live output and mocked HTTP boundaries.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('/tmp/aiae-prototype-browser/node_modules/playwright');
const system='11111111-1111-4111-8111-111111111111',artifact='22222222-2222-4222-8222-222222222222';
const run='33333333-3333-4333-8333-333333333333',conversation='44444444-4444-4444-8444-444444444444';
const root=path.resolve('artifacts/build-quality');const bundle=JSON.parse(fs.readFileSync(path.join(root,'qualification/consent/build.json')));
(async()=>{const browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1400,height:1000}});const commands=[],errors=[];let exists=false,revisionRequested=false,revised=false;const nextArtifact='55555555-5555-4555-8555-555555555555';
page.on('pageerror',e=>errors.push(e.message));
await page.route('http://127.0.0.1:8000/api/v1/**',async route=>{
 const req=route.request(),url=new URL(req.url()),base=`/api/v1/systems/${system}`;let data={};
 if(url.pathname===base+'/builds'){const row={artifact_id:artifact,revision:1,conversation_id:conversation,current_stage:'build',approvals:[{role:'technical_owner',status:revisionRequested?'changes_requested':'pending'},{role:'qa_lead',status:'pending'}]};data=exists?(revised?[{...row,artifact_id:nextArtifact,revision:2,approvals:[{role:'technical_owner',status:'pending'},{role:'qa_lead',status:'pending'}]},row]:[row]):[];}
 else if(url.pathname===base+'/builds/'+artifact||url.pathname===base+'/builds/'+nextArtifact)data=bundle;
 else if(url.pathname===base+'/agent-runs'&&req.method()==='POST'){const payload=req.postDataJSON();commands.push(payload);if(payload.action==='decide_build'&&payload.decision==='request_changes')revisionRequested=true;if(payload.action==='revise_build')revised=true;exists=true;data={id:run,status:'queued'};}
 else if(url.pathname===base+'/agent-runs/'+run)data={id:run,status:'waiting_human',current_message:'Build saved'};
 else if(url.pathname===base+'/builds/'+artifact+'/source.zip'){await route.fulfill({status:200,contentType:'application/zip',body:Buffer.from('fixture')});return;}
 else if(url.pathname==='/api/v1/auth/me')data={success:true,data:{principal:{email:'qa@example.test',is_workspace_admin:true},accessible_system_count:1}};
 await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
});
try{
 await page.goto(`http://127.0.0.1:5176/systems/${system}/application-build`);
 await page.getByRole('button',{name:'Build approved prototype'}).click();
 await page.getByRole('heading',{name:bundle.project.title,exact:true}).waitFor();
 assert.equal(commands[0].action,'start_build');assert.equal(commands[0].view_key,'build');
 assert((await page.getByRole('link',{name:'Download source ZIP'}).getAttribute('href')).endsWith(artifact+'/source.zip'));
 await page.getByRole('button',{name:"Record my role's approval"}).click();
 await page.waitForTimeout(300);assert.equal(commands[1].action,'decide_build');
 assert.equal(commands[1].artifact_id,artifact);assert.equal(commands[1].conversation_id,conversation);
 await page.getByRole('textbox',{name:'Review feedback'}).fill('Improve the error message');
 await page.getByRole('button',{name:'Request changes'}).click();
 await page.getByRole('button',{name:'Build revised version'}).click();
 await page.waitForFunction(id=>document.querySelector('select')?.value===id,nextArtifact);
 assert.equal(commands.at(-1).action,'revise_build');
 await page.evaluate(()=>scrollTo(0,0));
 await page.screenshot({path:path.join(root,'build-workspace-desktop.png'),fullPage:true});
 await page.setViewportSize({width:390,height:850});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'Mobile viewport overflow');
 await page.screenshot({path:path.join(root,'build-workspace-mobile.png'),fullPage:true});
 assert.deepEqual(errors,[]);const result={boundary:'mocked HTTP, recorded real source bundle',commands:'start, exact-version approval, change request and revised-version selection passed',source_download:'correct endpoint',mobile:'passed',errors};
 fs.writeFileSync(path.join(root,'workspace-browser-check.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
