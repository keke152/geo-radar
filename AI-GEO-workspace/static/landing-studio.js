(() => {
 const input=document.getElementById('home-question'),button=document.getElementById('home-start'),feedback=document.getElementById('home-question-feedback');
 if(!input||!button)return;
 const platformList=document.getElementById('landing-platform-list');
 const service=document.getElementById('landing-service');
 let platformNames='';
 window.renderLanding=state=>{
  const names=state.platforms.map(platform=>platform.name);
  const fingerprint=names.join('\u0000');
  if(platformList&&fingerprint!==platformNames){
   platformNames=fingerprint;
   platformList.replaceChildren(...names.map(name=>{
    const label=document.createElement('span');
    label.textContent=name;
    return label;
   }));
  }
  if(service)service.textContent=state.queue?.error?'本地执行器待检查':'本地工作空间已就绪';
 };
 if(typeof data!=='undefined'&&data?.platforms)window.renderLanding(data);
 button.onclick=()=>{
  const value=input.value.trim();if(!value){input.setAttribute('aria-invalid','true');if(feedback)feedback.textContent='先输入要研究的业务主题。';input.focus();return;}
  input.removeAttribute('aria-invalid');if(feedback)feedback.textContent='';
  window.PlatformPlans?.setTopic(value);
  location.hash='overview';window.openTaskComposer?.();
 };
 input.addEventListener('input',()=>{input.removeAttribute('aria-invalid');if(feedback)feedback.textContent='';});
 input.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();button.click();}};
})();
