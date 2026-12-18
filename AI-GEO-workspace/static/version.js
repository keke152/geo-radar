/* Safe UI upgrade detection; never replays a request or discards an edited form. */
(() => {
 const current=document.documentElement.dataset.uiVersion||'',dirty=new Set();let timer=0;
 const newer=(a,b)=>{const aa=a.split('.').map(Number),bb=b.split('.').map(Number);for(let i=0;i<3;i++){if((aa[i]||0)!==(bb[i]||0))return (aa[i]||0)>(bb[i]||0);}return false;};
 for(const type of ['input','change'])document.addEventListener(type,event=>{const form=event.target.closest('form');if(event.isTrusted&&form)dirty.add(form);});
 const safe=()=>![...dirty].some(form=>form.isConnected)&&!document.querySelector('dialog[open]')&&
  !window.WorkspaceConnection?.state.pendingWrites&&!window.WorkspaceProjects?.state.stale&&!window.WorkspaceProjects?.state.switching;
 const reloadKey=()=>window.WorkspaceProjects?.storageKey('geo-ui-reload-at')||'geo-ui-reload-at';
 function check(version){
  if(!version||!newer(version,current)||timer||!safe())return;
  try{
   if(Date.now()-Number(sessionStorage.getItem(reloadKey())||0)<60000)return;
  }catch{return;}
  timer=setTimeout(()=>{
   timer=0;
   if(!safe())return;
   try{sessionStorage.setItem(reloadKey(),String(Date.now()));}catch{return;}
   location.reload();
  },1200);
 }
 window.WorkspaceVersion={check,saved:form=>dirty.delete(form),dirtySet:dirty,current};
})();
