'use strict';
// This viewer only serves one Edge window from a local, ephemeral port.
// The cloud display is a private Unix socket. There is no public VNC listener.
const http = require('node:http');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {spawn, execFile} = require('node:child_process');
const {WebSocketServer, WebSocket, createWebSocketStream} = require('ws');
const {pipeline} = require('node:stream');
const {ssh, host, flags, openEdge} = require('./common.cjs');
const key = crypto.randomBytes(32).toString('base64url');
const viewer = fs.readFileSync(path.join(__dirname, 'viewer.html'));
const app = fs.readFileSync(path.join(__dirname, 'view.js'));
const modules = path.join(__dirname, 'node_modules','@novnc','novnc');
let addr, busy=false, active, last=Date.now();
const server = http.createServer({maxHeaderSize:8192}, (req,res) => {
  const finish=(code,body='',type='text/plain')=>{
    res.writeHead(code,{'Content-Type':type+'; charset=UTF-8','Cache-Control':'no-store',
      'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',
      'Cross-Origin-Resource-Policy':'same-origin','Content-Security-Policy':
      "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src data: blob:; connect-src 'self' ws://"+addr+"; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"});
    res.end(body);
  };
  if(req.headers.host!==addr) return finish(403);
  if(req.method==='GET'){
    if(req.url==='/') return finish(200,viewer,'text/html');
    if(req.url==='/view.js') return finish(200,app,'text/javascript');
    if(/^\/(core|vendor)\/[a-zA-Z0-9_/-]+\.js$/.test(req.url)) {
      return fs.readFile(path.join(modules,req.url.slice(1)),(err,buf)=>err?finish(404):finish(200,buf,'text/javascript'));
    }
    return finish(404);
  }
  if(req.method!=='POST'||req.headers.origin!=='http://'+addr||req.headers['x-geo-window']!==key) return finish(403);
  last=Date.now();
  if(req.url==='/ping')return finish(204);
  if(req.url!=='/connect'||busy) return finish(409);
  busy=true;
  execFile(ssh,[...flags,host,'exec cat /run/geo-radar-display/viewer'],
    {windowsHide:true,timeout:23500,maxBuffer:1024},(err,out)=>{
      busy=false;
      if(err||!/^[a-zA-Z0-9_-]{8}$/.test(out.trim())) return finish(503);
      // Runtime-only VNC challenge response credential, never logged or persisted on the PC.
      finish(200,out.trim());
    });
});
const wss=new WebSocketServer({noServer:true,maxPayload:1024*1024,perMessageDeflate:false});
server.on('upgrade',(req,socket,head)=>{
  if(req.headers.host!==addr || req.headers.origin!=='http://'+addr || req.url!=='/display/'+key ||
     active) return socket.destroy();
  wss.handleUpgrade(req,socket,head,ws=>{
    active=ws; last=Date.now();
    const child=spawn(ssh,[...flags,host,'exec socat STDIO UNIX-CONNECT:/run/geo-radar-display/rfb'],
                       {windowsHide:true,stdio:['pipe','pipe','ignore']});
    const stream=createWebSocketStream(ws,{binary:true});
    const close=()=>{
      if(!child.killed&&child.exitCode===null)child.kill();
      if(ws.readyState===WebSocket.OPEN) ws.terminate();
      if(active===ws)active=null;
    };
    ws.on('close',close);ws.on('error',close);
    child.on('exit',close);child.on('error',close);
    pipeline(child.stdout,stream,close);
    pipeline(stream,child.stdin,close);
  });
});
server.listen(0,'127.0.0.1',()=>{
  addr='127.0.0.1:'+server.address().port;
  const url='http://'+addr+'/#'+key;
  if(process.argv.includes('--test'))console.log('viewer ready');
  else {console.log('云端浏览器连接中。关闭浏览器页面后，此连接将自动结束。');openEdge(url,true);}
});
const idleGuard=setInterval(()=>{
  if(!active && !busy && Date.now()-last>120000){clearInterval(idleGuard);server.close();}
},10000).unref();
process.once('SIGINT',()=>{if(active)active.terminate();server.close();setTimeout(()=>process.exit(0),300);});
