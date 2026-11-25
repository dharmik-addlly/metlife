const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
function run(expression,port,shots){
  const pages=['JP','IN'].map(m=>`index.html?market=${m}&view=sign-in&tour=1&tourId=T01&preview=1&freeze=1&ws=${m==='IN'?'ws-in-digital-marketing':'ws-jp-digital-sales'}&tsys=${m==='IN'?'in-lead-nurturing':'jp-newsletter'}&coach=0`);
  const args=['dev/smoke.js','--fresh','--port',String(port),'--width','1440','--height','1000','--wait','700','--eval',expression];
  if(shots)args.push('--shots',shots);
  const child=spawnSync(process.execPath,[...args,...pages],{cwd:root,encoding:'utf8',timeout:60000,maxBuffer:12000000});
  let rows;try{rows=JSON.parse(child.stdout);}catch{assert.fail(child.stdout.slice(-3000)+child.stderr);}
  assert.equal(child.status,0,JSON.stringify(rows.filter(r=>!r.ok)));
  return rows;
}
test('email and password form replaces platform SSO and stays aligned with its tour highlight',()=>{
  const rows=run(`(()=>{
    const form=document.querySelector('form[data-form="p-index-sign-in"]'),email=form?.querySelector('[name="email"]'),password=form?.querySelector('[name="password"]');
    return {form:!!form,email:email?.type==='email'&&email.required&&email.autocomplete==='username'&&email.labels.length>0,password:password?.type==='password'&&password.required&&password.autocomplete==='current-password'&&password.labels.length>0,prefilled:!!email?.value&&password?.value==='Demo@123',locked:email?.readOnly&&password?.readOnly,validForm:form?.checkValidity(),noSSO:!/(?:Microsoft SSO|single sign.on|Try Microsoft)/i.test(document.body.innerText),target:!!document.querySelector('[data-tour="sign-in-form"]'),missing:AIAE.tour.missingTargets()};
  })()`,9950,process.env.SIGNIN_SHOTS);
  rows.forEach(row=>{for(const key of ['form','email','password','prefilled','locked','validForm','noSSO','target'])assert.equal(row.eval[key],true,JSON.stringify(row.eval));assert.deepEqual(row.eval.missing,[]);});
});
test('demo credentials validate before sign-in, select the correct workspace and never persist passwords',()=>{
  const rows=run(`(async()=>{
    let route;AIAE.nav.go=(page,params)=>{route={page,params};};
    const beforeSigned=AIAE.store.get().session.signedIn;
    let form=document.querySelector('form[data-form="p-index-sign-in"]');
    form.querySelector('[name="email"]').value='unknown@aiae.example';form.querySelector('[name="password"]').value='Wrong123!';form.requestSubmit();
    const rejected=!route&&AIAE.store.get().session.signedIn===beforeSigned&&!!document.querySelector('[role="alert"]');
    document.querySelector('[data-action="p-index-demo-accounts-open"]').click();
    const india=new URL(location.href).searchParams.get('market')==='IN',id=india?'p-priya':'u-aiko';
    document.querySelector('[data-action="p-index-account"][data-user="'+id+'"]').click();
    await new Promise(r=>setTimeout(r,250));
    form=document.querySelector('form[data-form="p-index-sign-in"]');
    const filled=!!form.querySelector('[name="email"]').value&&form.querySelector('[name="password"]').value==='Demo@123';
    const noBypass=!route&&AIAE.store.get().session.signedIn===beforeSigned;
    const toggle=document.querySelector('[data-action="p-index-toggle-password"]');let visibility=true;if(toggle){toggle.click();visibility=form.querySelector('[name="password"]').type==='text';toggle.click();visibility=visibility&&form.querySelector('[name="password"]').type==='password';}
    form.requestSubmit();await new Promise(r=>setTimeout(r,1700));
    const session=AIAE.store.get().session;
    return {rejected,filled,noBypass,visibility,signed:session.signedIn===true,persona:session.userId===id,workspace:session.workspaceId===(india?'ws-in-digital-marketing':'ws-jp-digital-sales'),route:route?.page==='systems'&&route.params.ws===session.workspaceId,tour:route?.params.tourId==='T03I',noPassword:!JSON.stringify(AIAE.store.get()).includes('Demo@123')&&!JSON.stringify(localStorage).includes('Demo@123')&&!JSON.stringify(sessionStorage).includes('Demo@123')};
  })()`,9951);
  rows.forEach(row=>Object.entries(row.eval).forEach(([key,value])=>assert.equal(value,true,`${key}: ${JSON.stringify(row.eval)}`)));
});

 test('prefilled demo credentials sign in with a single button click',()=>{
  const rows=run(`(async()=>{let route;AIAE.nav.go=(page,params)=>{route={page,params};};const form=document.querySelector('form[data-form="p-index-sign-in"]');const email=form.elements.email.value;form.querySelector('button[type="submit"]').click();await new Promise(r=>setTimeout(r,1400));return {signed:AIAE.store.get().session.signedIn,route:route?.page==='systems',correctWorkspace:route?.params.ws===(email.startsWith('priya.')?'ws-in-digital-marketing':'ws-jp-digital-sales'),tour:route?.params.tourId==='T03I'};})()`,9952);
  rows.forEach(row=>Object.values(row.eval).forEach(value=>assert.equal(value,true,JSON.stringify(row.eval))));
});
