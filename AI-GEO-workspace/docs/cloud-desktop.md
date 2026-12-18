# 云端浏览器与 Windows 工作台

先阅读[迁移与回退](server-migration.md)。只让一端执行计划。旧电脑上的 8020 和 SSH 转发后的 18020 读取不同数据库。端口和服务器配置可在部署时核对。

## 云端桌面

示例使用 Linux、systemd、Python 3.11、Edge、TigerVNC 的 Xvnc 与 vncpasswd、Openbox、xauth、xset、xprop、OpenSSL 和 socat。检查 Xvnc 是否支持 rfbunixpath。服务账号为 georadar，数据位于 /var/lib/geo-radar/data，程序和虚拟环境位于 /opt/geo-radar。工作台只监听回环地址，显示服务使用私有套接字。无需开放公网工作台和 VNC 端口。

在维护时段备份原配置和数据，确认没有活动任务、草稿、登录操作或待核对的对话。以下供已完成基础服务配置的管理员在工程目录执行。安装前核对现有同名文件。

~~~bash
sudo systemctl stop geo-radar
sudo install -d -o georadar -g georadar -m 700 /var/lib/geo-radar/.cache /var/lib/geo-radar/.config
sudo install -d /usr/local/libexec /etc/systemd/system/geo-radar.service.d
sudo install -m 755 deploy/cloud-desktop/geo-radar-display /usr/local/libexec/
sudo install -m 644 deploy/cloud-desktop/geo-radar-display.service /etc/systemd/system/
sudo install -m 644 deploy/cloud-desktop/web.conf /etc/systemd/system/geo-radar.service.d/
sudo systemctl daemon-reload
sudo systemctl enable --now geo-radar-display.service geo-radar.service
systemctl is-active geo-radar-display geo-radar
~~~

低内存模式一次处理一条任务。示例 web.conf 用 GEO_WINDOW_LIMIT=2 允许在同一桌面手动打开两个不同平台。默认或设为 1 时只开一个。第二个窗口需要可用内存达到保留量加 448 MiB，默认共 768 MiB。实际消耗取决于网页内容。可用内存不足时先处理已有窗口。切换到另一平台会保留待核对对话。

## Windows 入口

1. 安装 Node.js、Windows OpenSSH 和 Edge。在个人 SSH 配置中设置 geo-radar 别名，指向已授权的服务器账号和密钥，先核对主机指纹。使用其他别名时可设 GEO_SSH_HOST。示例客户端要求该账号有权限访问 georadar 的显示套接字和临时凭据，并支持本地端口转发。服务账号禁止 SSH 登录时，使用已授权且受限的运维通道适配客户端的两条远端命令。不要把密码或私钥放进工程。
2. 在 deploy/cloud-client 目录运行 npm ci --ignore-scripts，再运行 node connect.cjs test 核对服务。将两个 bat 文件的快捷方式放到桌面，保留原目录结构。
3. 双击「打开GEO工作台」后使用 [云端平台管理](http://127.0.0.1:18020/#platforms)。双击「打开GEO云端浏览器」查看服务器桌面。在平台管理依次选择需要打开的两个平台，在查看器中按「切换窗口」切换前后窗口。每个平台需本人登录并检查控件。关闭查看器只断开画面。
4. 旧电脑保留本机历史时，可在旧工作台 static/index.html 的 html 元素添加 data-cloud-project="default"（按实际项目 ID 替换）。这只给该项目显示云端入口和历史提示。先在旧端暂停总队列，提示本身不会修改调度状态。

## 排查每日计划

- 计划已启用且总队列运行时，按北京时间调度。网页发送暂停时仍可入队。检查本批已发送、已完成和待核对数量。
- 遇到验证、未确认的回答或未保存的草稿，先核对原对话。核对完再关闭对应的专用窗口。关闭全部平台网页会暂停网页派发。恢复网页任务只影响网页派发。
- 今天因未连接而停在待配置的任务，在本人登录并保存连接后，可从对应计划按平台继续。继续前会显示条数。重复操作、不同日期、已经发送或执行阶段不明的任务不自动重发。打开第二个平台不会增加同时发送数。
- 回退前先暂停、备份并核对最近一次入队记录，确保同日同一批任务仅执行一次。需要停用双窗口时设 GEO_WINDOW_LIMIT=1，在无活动窗口时重新加载服务配置并重启工作台。
