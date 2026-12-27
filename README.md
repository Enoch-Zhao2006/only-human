<div align="center">

# 全桌只有我是真人　Only Human

**你和朋友混在四个电脑角色里。两轮发言，谁先露馅？**

<a href="https://github.com/Enoch-Zhao2006/only-human/releases/download/v0.1.1/OnlyHuman-v0.1.1-Windows-x64.zip"><img src="docs/download-windows.svg" width="410" alt="Windows 一键下载 · v0.1.1 免安装 ZIP"></a>

Windows 10 / 11 x64　·　[ZIP 直链 · 13.02 MB](https://github.com/Enoch-Zhao2006/only-human/releases/download/v0.1.1/OnlyHuman-v0.1.1-Windows-x64.zip)　·　[三步联机](#三步联机)　·　[v0.1.1 发布页](https://github.com/Enoch-Zhao2006/only-human/releases/tag/v0.1.1)　·　[校验文件](https://github.com/Enoch-Zhao2006/only-human/releases/download/v0.1.1/SHA256SUMS.txt)

**自己开房**　右键 ZIP 选「全部提取」，打开 `OnlyHuman` 文件夹，双击 `OnlyHuman.exe`。<br>
**收到邀请**　用手机或电脑打开房主发来的链接，点「坐上牌桌」。无需下载或注册。

</div>

<p align="center">
  <img src="docs/table.png" width="73%" alt="电脑端第二轮发言，右侧是第一轮六位玩家的匿名回答">
  <img src="docs/invite-mobile.png" width="21%" alt="手机打开同一桌的邀请，点下方黄色的「坐上牌桌」加入">
</p>

## 三步联机

1. **房主开桌**<br>
   **同一 Wi-Fi**　选「局域网开房」，选好 WLAN 或以太网后点「开房并显示邀请」。<br>
   **异地或手机流量**　选「异地邀请 · 测试」，同意开启 Cloudflare，等待连接检查通过。
2. **朋友入座**<br>
   房主点「复制玩家邀请」，把完整链接发给朋友，或展示「玩家二维码」。朋友打开链接或扫码，点「坐上牌桌」。
3. **开局找真人**<br>
   两位真人在线后，房主在浏览器点「随机入座，开始游戏」。记住自己的头像，每轮说一句，最后投给最像真人的那位。结算时揭晓身份。

> 房主请保留启动器和游戏页面，结束时点「停止共享」。只把邀请发给信任的朋友，别转发房主浏览器地址栏里的网址。

**一个人也能玩**　点「单人试玩」，和五个电脑角色玩一局。默认离线可玩，无需安装 Python 或下载模型。<br>
**还有朋友想围观？**　发「观众邀请」给他们。最多 12 位观众可以竞猜谁会出局，还能送出一颗演技星。

[怎么玩](#怎么赢)　·　[异地邀请详解](#不同网络下的临时邀请)　·　[本地模型](#本地模型)　·　[常见问题](#常见问题)　·　[实测记录](docs/QA.md)　·　[更新记录](CHANGELOG.md)

## 怎么赢

> **老师把你错认成助教，请你在群里提醒大家交作业。你发什么？**
>
> 「本人任期仅一分钟，请各位尽快提交。」
>
> 三秒后，私信来了。「助教好，可以宽限两天吗？」

14 组校园情境，每组都有一句追问。你要找出藏在桌上的朋友，也要让别人相信你是电脑角色。

- **随机入座**　六席随机分配。单人局有五个电脑角色，双人局有四个。结算前只会看到自己的身份。
- **两轮发言**　每轮 90 秒，每人一句，最多 60 字。收齐后或时间到才乱序亮相。未交卷算沉默。手机上可点「查看前面发言」再返回。
- **最终投票**　75 秒内投给其他玩家，理由选填。没投算弃票。最高票出局，同票从最高票者中随机抽一位。观众不影响六席正式票数。
- **身份揭晓**　每位未出局的真人分别获胜。猜没猜中朋友单列。结算展示所有票、简短理由、被投者的两轮原句和演技星。房主点「回到房间，再来一局」即可原班重开。

<details>
<summary>查看 Windows 启动器和单人牌桌</summary>

<p align="center">
  <img src="docs/launcher.png" width="39%" alt="启动器首页，可选单人试玩、局域网开房、异地邀请和模型设置">
  <img src="docs/solo.png" width="54%" alt="单人试玩的六席牌桌和开始游戏按钮">
</p>

</details>

<details>
<summary>查看手机投票和观众竞猜画面</summary>

<p align="center">
  <img src="docs/vote-mobile.png" width="44%" alt="手机投票页，可选目标并回看两轮发言">
  <img src="docs/audience.png" width="42%" alt="观众猜谁会出局，再送出一颗演技星">
</p>

</details>

<details>
<summary>展开查看结算与复盘实拍</summary>

![六席身份、票数与每一票对应的原话](docs/reveal.png)

</details>

## 不同网络下的临时邀请

本项目已用电脑和手机流量[实测跨网对局](docs/QA.md)。临时网址会随开房变化，能否连接取决于双方网络。

<p align="center"><img width="60%" alt="异地邀请的共享范围、组件下载确认和备用入口" src="docs/internet.png"></p>

- **首次使用**　房主确认后，程序会下载并校验免费的 [Cloudflare 临时隧道组件](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)。程序会检查网页和本桌访客接口，失败时关闭该入口，最多试三个地址。
- **手机打不开**　把完整链接复制到手机系统浏览器，保留井号及其后面的内容。若出现「重新确认入座」，在同一页重试。房间编号只用来辨认牌桌。
- **结束共享**　点「停止共享」并确认，本桌随即解散。下次请发新邀请。

**备用方式**　装有 Tailscale 的 Windows 房主可在同一页查看 [Tailscale Funnel](https://tailscale.com/docs/reference/tailscale-cli/funnel)。仅限本机已有正在使用的 Funnel。邀请会显示本机的 Tailscale 域名，务必只给信任的人。朋友仍通过浏览器加入，无需安装软件。房主单独确认后，游戏才会在已有服务以外的空闲 8443 或 10000 端口建立前台转发，保留 443。域名可能复用，邀请凭据每桌更换。两种方式不会自动互相切换。

<details>
<summary>Cloudflare 组件来源与离线准备</summary>

仅在确认后使用固定版本的 [cloudflared 2026.12.2 Windows amd64](https://github.com/cloudflare/cloudflared/releases/tag/2026.12.2)。程序检查自己的工具目录和 Program Files 下的 `cloudflared` 目录，只有文件摘要匹配才会运行。下载失败时可把官方的 `cloudflared-windows-amd64.exe` 放在 `%LOCALAPPDATA%\OnlyHuman\Tools\2026.12.2\cloudflared.exe`。程序核对的 SHA-256 为 `6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264`。不会覆写已有隧道配置。

开房时会尝试向 Cloudflare DNS 查询新分配的临时主机名，不含邀请码。检查时只发送页面请求和不带玩家信息的请求，必须匹配本次访客服务的响应才显示邀请。

</details>

## 断线与隐私

- 在原标签页刷新会找回座位。浏览器以会话存储保存座位凭据。房主还可以从桌面窗口重新打开游戏。关闭访客标签页或清空站点数据后，不保证找回原席位。
- 掉线期间倒计时继续。等候室中客人离线超过两分钟会释放座位。房主页面失联超过十分钟会清理房间。关闭应用后不能恢复之前的对局。
- 两类邀请分别生成，30 分钟后自动换新。「更新邀请」使旧链接失效，已加入的朋友保留座位。原班重开会轮换邀请和会话。不要公开转发邀请。
- 局域网模式是明文 HTTP，只用于可信网络。异地模式的数据经过房主选择的 Cloudflare 或 Tailscale 入口。房主电脑保存内存中的对局，游戏不写发言日志。浏览器、模型服务和提供网络连接的第三方可能留有各自的记录。
- 桌面窗口负责建房和设置。浏览器房主入口只监听本机回环地址。访客端只提供静态资源和本桌受限操作。不要向外映射模型端口或房主入口。

## 本地模型

打开本机已安装的聊天模型服务，在桌面点「模型设置」。程序仅查询回环地址上 Ollama 的 11434 端口和 LM Studio 的 1234 端口。选中本地聊天模型后，点「测试生成」查看实际返回席数及错误，或点「使用所选」。测试会启用所选模型。关闭模型或重启应用会恢复规则模式。

1. 使用前确认服务在本地推理、没有转发到云端，提前告知朋友。游戏不下载模型，不要求 API 密钥，不连接付费推理服务。
2. 每阶段由**同一模型**批量生成六席候选。模型只看到匿名语气、题目和公开发言。房间凭据、座位身份映射、本轮未揭晓内容不会放入请求。
3. 只采用电脑席有效结果。重复、缺失、超时或断开时逐席回退。页面会标出规则模拟、本地模型或混合使用，结算按阶段统计实际采用数。投票理由是游戏短评。

## 常见问题

| 现象 | 可以尝试的处理 |
| --- | --- |
| Windows 提示未签名 | 本版尚未签名。请核对发布来源和 [SHA-256 校验文件](https://github.com/Enoch-Zhao2006/only-human/releases/download/v0.1.1/SHA256SUMS.txt)，保留系统安全检查。 |
| 启动不了 | 在本地完整解压，确认 `_internal` 与 EXE 同级并已设置默认浏览器。使用「重新打开游戏」。 |
| 同网手机连不上 | 确认 Wi-Fi 和网卡，重新开房并刷新网卡。校园网和访客网络可能隔离设备，试个人热点。保留防火墙，只考虑对可信专用网络授予必要权限。 |
| 临时地址打不开 | 先检查邀请是否完整，试用手机系统浏览器。部分网络会限制临时域名或备用端口。可停止共享后重开，或在已启用 Funnel 的电脑手动选择备用方式。 |
| 提示旧邀请或旧座位 | 使用房主最新发送的完整邀请。玩家席已满或对局已开始时，改用观众邀请。 |
| 找到模型却没生成 | 服务发现只说明模型出现在列表里。测试一次真实生成，确认模型支持中文和 JSON。也可关闭模型继续玩。 |

## 开发与验证

普通玩家只需便携包。源码开发建议 Windows x64、Python 3.13 和随 Python 安装的 Tcl/Tk。

```powershell
py -3.13 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe launcher.py
.venv/Scripts/python.exe -B -m unittest -v
.venv/Scripts/python.exe -B smoke.py
```

在装有 Chrome 的开发机上，可另装 `requirements-test.txt`，执行 `python tests_e2e/browser.py`。默认使用两个独立回环端口，显式传入 `--lan` 时会绑定检测出的第一张可用内网网卡。测试创建三个独立浏览器上下文，校验玩家与观众二维码，执行断网、刷新、两轮发言、投票、揭晓、重开和解散。截图默认保存在不会提交的 `.qa/browser/`。

在 Windows 开发机双击 `build.cmd`，脚本会创建单独的构建环境、跑测试，用 PyInstaller 生成便携包，再从中文空格路径验收解压件。产物位于 `release/`。[工作流](.github/workflows/windows.yml) 对普通提交和拉取请求执行只读测试，手动运行时额外构建。只有推送与构建版本一致的版本标签才会进入发布任务。详见[发布说明](docs/RELEASING.md)。

### 从成品运行 Windows 局域网回归

以下测试需要可信局域网、可交互的 Windows 桌面和已使用 Chrome 作为默认浏览器的测试机。需选择自己构建或已确认来源的 ZIP，并在旁边放置对应的校验文件。脚本会真实启动程序，点击游戏窗口、使用系统浏览器和默认选中的局域网网卡。测试期间请留出桌面，勿操作鼠标或切换标签页。它不会开启公网服务。

```powershell
.venv/Scripts/python.exe -m pip install -r requirements-windows-test.txt
.venv/Scripts/python.exe -B tests_e2e/windows_lan.py release/OnlyHuman-v0.1.1-Windows-x64.zip --lan
```

可额外传入 `--minimize` 测试换轮时最小化及恢复窗口，或传入 `--switch-tab` 打开仅本机可访问的对照页，验证切回房主标签后能继续。脚本检查两个角色的邀请、座位、两轮发言回执、投票、竞猜、揭晓、重开、进程退出码和端口释放。详见[测试结果](docs/QA.md)。这一项需要真实桌面，独立于持续集成里的离线测试。

| 源码 | 职责 |
| --- | --- |
| `launcher.py` | Windows 图形入口、单实例、模型设置与共享生命周期 |
| `game.py`、`cast.py` | 权威计时、场次状态、计票、14 组校园题库和规则角色 |
| `transport.py` | 分离的本机与访客服务、会话、二维码和重复入座保护 |
| `share.py`、`tunnel.py`、`funnel.py` | 邀请检查、重试、临时 HTTPS 和现有 Funnel 的前台转发 |
| `director.py`、`choose_model.py` | 本机模型发现、匿名批处理、结果校验与降级 |
| `index.html`、`style.css`、`ui.js`、`animals.js` | 跨设备游戏界面和原创像素头像 |

本项目尚未指定开源许可证。依赖及分发声明见 [THIRD_PARTY.md](THIRD_PARTY.md)。
