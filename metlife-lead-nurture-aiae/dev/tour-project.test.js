// Run: node --test dev/tour-project.test.js
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
function setup(sys){const state={session:{tour:{}},systems:{saved:{name:'Keep this project'}}};let context={sys,ws:{id:sys.workspaceId,market:sys.market},params:{sys:sys.id},pageKey:'data',view:'mapping'},route;
 const A={util:{},registry:{},actions:{},ctx:()=>context,defineTourSteps(steps){this.registry.tourSteps=steps;},store:{get:()=>state,persist(){},reset(){throw Error('A tour must never reset saved projects');}},nav:{go:(page,params)=>{route={page,params};},href:(page,params)=>({page,params})},design:{latest:()=>2}};
 const sandbox={window:{AIAE:A},document:{querySelectorAll:()=>[{getBoundingClientRect:()=>({width:100,height:50})}]}};for(const file of ['data/tour-steps.js','tour.js'])vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets/js',file),'utf8'),sandbox);
 return {A,state,index:id=>A.registry.tourSteps.findIndex(s=>s.id===id),route:()=>route,context:value=>{context=value;}};
}
for(const sys of [{id:'jp-newsletter',market:'JP',workspaceId:'ws-jp-digital-sales'},{id:'in-lead-nurturing',market:'IN',workspaceId:'ws-in-digital-marketing'},{id:'saved-japan-project',market:'JP',workspaceId:'ws-jp-digital-sales'}])test('all tour tracks preserve '+sys.id+' through Next, Back, restart and chapter jumps',()=>{
 const h=setup(sys),{A}=h;for(const track of ['full','business','technical','qa']){h.state.session.tour.track=track;const list=A.tour.trackSteps();A.tour.goto(h.index('T34I'));A.tour.next();assert.equal(h.route().params.tourId,'T34');assert.equal(h.route().params.track,track);A.tour.prev();assert.equal(h.route().params.tourId,'T34I');for(const id of ['T28I','T40I','T45I','T56H']){A.tour.goto(h.index(id));assert.equal(h.route().params.sys,sys.id);assert.equal(h.route().params.ws,sys.workspaceId);assert.equal(h.route().params.track,track);}A.tour.restart();assert.equal(h.route().params.tourId,list[0].id);assert.equal(h.route().params.tsys,sys.id);assert.equal(h.route().params.track,track);}
});
test('audience changes move to the next relevant step without changing project or clearing data',()=>{const h=setup({id:'custom-japan',market:'JP',workspaceId:'ws-jp-digital-sales'});h.A.tour.goto(h.index('T38II'));h.A.tour.setTrack('qa');assert.equal(h.route().params.tourId,'T43BI');assert.equal(h.route().params.track,'qa');assert.equal(h.route().params.sys,'custom-japan');h.A.actions['tour-reset']();assert.equal(h.route().params.tourId,'T00I');assert.equal(h.state.systems.saved.name,'Keep this project');h.A.actions['tour-firsttime']();assert.equal(h.route().params.preview,'1');assert.equal(h.route().params.freeze,'1');assert.equal(h.route().params.track,'qa');});
test('invalid audience values fall back to Full demo and do not add extra modes',()=>{const h=setup({id:'jp-newsletter',market:'JP',workspaceId:'ws-jp-digital-sales'});h.state.session.tour.track='unknown';assert.ok(h.A.tour.trackSteps().length>0);assert.equal(h.state.session.tour.track,'full');h.A.tour.setTrack('admin');assert.equal(h.state.session.tour.track,'full');assert.equal(h.route(),undefined);assert.equal(h.A.tourTracks.length,4);});

test('a removed saved tour step opens the chooser instead of silently resuming an unrelated screen',()=>{const h=setup({id:'jp-newsletter',market:'JP',workspaceId:'ws-jp-digital-sales'});Object.assign(h.state.session.tour,{active:true,index:38,stepId:'T35P',track:'business'});assert.equal(h.A.tour.activeStep(),null);assert.equal(h.state.session.tour.index,0);assert.equal(h.state.session.tour.track,'business');});

for (const market of ['JP','IN']) test('Next and Back skip guided application screens in '+market,()=>{
 const h=setup({id:market==='JP'?'jp-newsletter':'in-lead-nurturing',market,workspaceId:'ws-'+market});
 h.context({...h.A.ctx(),session:h.state.session});
 for (const track of ['full','business','qa']) {
  h.state.session.tour.track=track;
  h.A.tour.goto(h.index('T40I'));
  h.A.tour.next();
  assert.equal(h.route().page,track==='qa'?'synthetic-data':'interactive-prototype');
  assert.equal(h.route().params.tourId,track==='qa'?'T52BI':'T43E');
  h.A.tour.prev();
  assert.equal(h.route().params.tourId,'T40I');
 }
 h.state.session.tour.track='technical';
 h.A.tour.goto(h.index('TEAM-TECHNICAL-REVIEW'));
 h.A.tour.next();
 assert.equal(h.route().params.tourId,'T52BI');
 h.A.tour.prev();
 assert.equal(h.route().params.tourId,'TEAM-TECHNICAL-REVIEW');
});
