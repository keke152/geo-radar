'use strict';
const path=require('node:path'),fs=require('node:fs');
const {spawn}=require('node:child_process');
const ssh=path.join(process.env.SystemRoot,'System32','OpenSSH','ssh.exe');
const flags=['-T','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=12','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=4'];
const host=process.env.GEO_SSH_HOST || 'geo-radar';
if(!/^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$/.test(host))throw Error('请使用 SSH 配置文件中的主机别名');
function openEdge(url,asApp=false){
  const exe=[process.env['ProgramFiles(x86)'],process.env.ProgramFiles,process.env.LOCALAPPDATA].filter(Boolean)
    .map(p=>path.join(p,'Microsoft','Edge','Application','msedge.exe')).find(p=>fs.existsSync(p));
  if(!exe)throw new Error('没有找到 Microsoft Edge');
  const child=spawn(exe,asApp?['--app='+url,'--window-size=1440,968']:[url],{detached:true,stdio:'ignore'});
  child.unref();
}
module.exports={ssh,host,flags,openEdge};
