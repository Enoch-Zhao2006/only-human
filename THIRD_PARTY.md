# 第三方组件

游戏源码沿用项目原有权利状态。本版本没有为游戏指定开源许可证。便携包内的 `licenses/` 随附下列组件的原始许可文本。构建和测试工具未作为独立工具分发。

| 组件 | 用途 | 许可资料 |
| --- | --- | --- |
| [CPython](https://www.python.org/) 3.13，含标准库 | 运行时 | Python.txt |
| [Tcl/Tk](https://www.tcl.tk/) 8.6 | 中文启动器 | Tcl-Tk.txt |
| [psutil](https://github.com/giampaolo/psutil) 7.2.2 | 活动网卡 | psutil-7.2.2.txt |
| [qrcode](https://github.com/lincolnloop/python-qrcode) 8.3.1 | 本地二维码矩阵 | qrcode-8.3.1.txt |
| [colorama](https://github.com/tartley/colorama) 0.4.6 | qrcode 的 Windows 依赖 | colorama-0.4.6.txt |
| [PyInstaller](https://pyinstaller.org/) 6.22.3 | Windows 引导程序及运行时辅助模块 | pyinstaller-6.22.3.txt 中的 Bootloader Exception |

六个头像、应用图标和启动器像素图源于本项目的 `animals.js`。未捆绑第三方角色、字体、音乐、AI 模型或模型服务。

[cloudflared](https://github.com/cloudflare/cloudflared/releases/tag/2026.12.2) 是可选的外部程序，使用 [Apache 2.0](https://github.com/cloudflare/cloudflared/blob/2026.12.2/LICENSE)。应用仅在房主同意时从官方发布页下载并校验指定的 Windows x64 文件。使用临时服务时还需遵守 [Cloudflare 的服务条款](https://www.cloudflare.com/terms/)。Ollama、LM Studio 和具体模型由房主独立提供。

[Tailscale Funnel](https://tailscale.com/docs/reference/tailscale-cli/funnel) 是可选的独立网络服务。游戏仅在房主明确同意后调用已安装的 Tailscale 客户端，要求设备已有活动的 Funnel 配置。应用不分发客户端，不注册、修改套餐或代为开通服务。

构建工具版本见 `requirements-build.txt`。可选的浏览器回归使用 `requirements-test.txt` 中的 Playwright、Pillow 和 ZXing-C++，以及本机 Chrome。
