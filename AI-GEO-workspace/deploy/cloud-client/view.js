import RFB from '/core/rfb.js';
const get=id=>document.getElementById(id);
const token=location.hash.substring(1)||sessionStorage.getItem('window');
history.replaceState(null,'','/');
if(token)sessionStorage.setItem('window',token);
const call=url=>fetch(url,{method:'POST',headers:{'X-Geo-Window':token},cache:'no-store'});
let rfb;
function state(label,extra=''){
 get('state').textContent=label;
 get('state').classList.toggle('ok',label==='已连接');
 get('retry').disabled=label==='正在连接';
 get('wait').hidden=!extra;
 get('wait').textContent=extra;
}
async function connect(){
 if(!token){state('未连接','请从桌面双击「打开GEO云端浏览器」。');return}
 const last=rfb;rfb=null;if(last)last.disconnect();
 get('display').replaceChildren();
 state('正在连接','正在连接服务器上的专用桌面…');
 try{
  const r=await call('/connect');
  if(!r.ok)throw Error();
  const cur=rfb=new RFB(get('display'),'ws://'+location.host+'/display/'+token,{credentials:{password:await r.text()}});
  cur.scaleViewport=true; cur.background='#0d131e'; cur.qualityLevel=7;
  cur.addEventListener('connect',()=>{if(cur===rfb)state('已连接')});
  cur.addEventListener('disconnect',()=>{if(cur===rfb)state('连接断开','请点击「重新连接」。云端工作台仍可独立运行。')});
  cur.addEventListener('credentialsrequired',()=>{cur.disconnect()});
  setTimeout(()=>{if(cur===rfb&&get('retry').disabled)cur.disconnect()},30000);
 }catch{state('连接失败','请检查网络后重试，或从桌面重新打开云端浏览器。')}
}
get('switch').onclick=()=>{
 if(!rfb||get('state').textContent!=='已连接')return;
 // Send Alt+Tab to Openbox, not to the user's Windows desktop.
 rfb.sendKey(0xffe9,'AltLeft',true);
 try{rfb.sendKey(0xff09,'Tab');}finally{rfb.sendKey(0xffe9,'AltLeft',false);}
 rfb.focus();
};
get('retry').onclick=connect;
get('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
document.addEventListener('fullscreenchange',()=>get('full').textContent=document.fullscreenElement?'退出全屏':'全屏显示');
window.addEventListener('pagehide',()=>rfb?.disconnect());
setInterval(()=>{if(token)call('/ping').catch(()=>{})},25000);
connect();