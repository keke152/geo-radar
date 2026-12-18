'use strict';
// One explicit local tunnel, using the same host and key as the original desktop launcher.
const {ssh,host,flags,openEdge}=require('./common.cjs');
const {spawn}=require('node:child_process');
const http=require('node:http');
const pause=ms=>new Promise(done=>setTimeout(done,ms));
const port=18020, origin='http://127.0.0.1:'+port;
let tunnel=null;
function status(){
  return new Promise(resolve=>{
    const r=http.get(origin+'/api/health',{agent:false,timeout:5000},res=>{
      let body='';
      res.on('data',buf=>{body+=buf;if(body.length>1048576)r.destroy()});
      res.on('end',()=>{
        try{
          const h=JSON.parse(body);
          if(res.statusCode===200 && h.service==='ai-geo-workspace' && h.status==='ok' && h.server_mode==='web' &&
             h.queue?.worker_alive && h.queue?.scheduler_alive) return resolve('ready');
        }catch{}
        resolve('invalid');
      });
      res.on('error',()=>resolve('timeout'));
    });
    r.on('timeout',()=>r.destroy());
    r.on('error',e=>resolve(e.code==='ECONNREFUSED'?'offline':'timeout'));
  });
}
async function ensureConnected(){
  let result=await status();
  if(result==='ready')return;
  if(result==='invalid')throw Error('本机 18020 端口没有返回云端工作台。请核对连接。');
  if(result==='offline'){
    tunnel=spawn(ssh,[...flags,'-o','ExitOnForwardFailure=yes','-N','-L','127.0.0.1:18020:127.0.0.1:8020',host],{stdio:['ignore','ignore','inherit'],windowsHide:true});
    tunnel.on('error',()=>{console.error('未能启动 Windows OpenSSH。')});
  }
  const start=Date.now();
  do{
    await pause(500);
    result=await status();
    if(result==='ready')return;
    if(result==='invalid'||(tunnel?.exitCode!=null&&result==='offline'))break;
  }while(Date.now()-start<28000);
  throw Error('未能连接云端工作台。请确认网络和阿里云服务后重新打开。');
}
async function main(){
  const mode=process.argv[2];
  if(!['test','platforms','workbench','viewer'].includes(mode))throw Error('入口参数错误');
  console.log('GEO Radar  ·  正在核对云端服务');
  await ensureConnected();
  console.log('已连接云端工作台。关闭本机连接不会停止服务器。');
  if(mode==='test'){if(tunnel)tunnel.kill();return;}
  if(tunnel){
    console.log('使用期间请保留此窗口，按 Ctrl+C 可断开连接。');
    const session=tunnel;
    session.on('exit',()=>console.log('本机访问连接已断开。再次双击桌面入口即可重连。'));
    process.once('SIGINT',()=>{if(session.exitCode===null)session.kill()});
  }
  if(mode==='viewer')require('./viewer.cjs');
  else openEdge(origin+(mode==='platforms'?'/#platforms':'/#operations'));
}
main().catch(e=>{
  if(tunnel && tunnel.exitCode===null)tunnel.kill();
  console.error(e.message);
  process.exitCode=1;
});
