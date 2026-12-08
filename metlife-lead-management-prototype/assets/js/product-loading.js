/* Visible feedback around local product operations; domain logic stays synchronous. */
(function () {
  'use strict';
  var A=window.AIAE, pending=null;
  var paint=function(){return new Promise(function(resolve){requestAnimationFrame(function(){requestAnimationFrame(resolve);});});};
  var delay=function(ms){return new Promise(function(resolve){setTimeout(resolve,ms);});};
  A.productLoading={
    idle:function(){return pending||Promise.resolve();},
    run:function(label,work,save){
      if(pending)return pending;
      var app=document.getElementById('app');
      var regions=Array.from(document.querySelectorAll('#app,#overlays,#s-tour')).map(function(el){return {el:el,inert:el.inert};});
      var focused=document.activeElement;
      var status=document.createElement('div');
      status.className='jp-loading';status.setAttribute('role','status');status.setAttribute('aria-live','polite');
      var card=document.createElement('div');card.className='jp-loading-card';
      var spinner=document.createElement('span');spinner.className='jp-loading-spinner';spinner.setAttribute('aria-hidden','true');
      var title=document.createElement('strong');title.textContent=label;
      card.append(spinner,title);status.appendChild(card);document.body.appendChild(status);
      app.setAttribute('aria-busy','true');regions.forEach(function(item){item.el.inert=true;});
      pending=(async function(){
        try {
          await paint();
          await delay(300);
          var result=await work();
          await Promise.all([save&&A.japanStorage?A.japanStorage.flush():Promise.resolve(),paint(),delay(80)]);
          return result;
        } catch(error) {
          console.error('Lead Management action failed',error);
          A.ui.toast({tone:'error',text:'We couldn’t complete this action. Please try again.'});
          return false;
        } finally {
          status.remove();regions.forEach(function(item){item.el.inert=item.inert;});app.setAttribute('aria-busy','false');
          if(focused?.isConnected&&!focused.disabled)focused.focus({preventScroll:true});
          else document.querySelector('#s-tour-title, #main-title')?.focus({preventScroll:true});
          pending=null;
        }
      })();
      return pending;
    }
  };
})();
