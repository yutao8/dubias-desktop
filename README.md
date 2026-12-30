# Dubias Desktop

用 [Dubias](https://github.com/Ikaleio/dubias) 对比不同 API 渠道的同名模型。程序通过 Magpie 或自定义接口让模型生成一组整数，再根据数字分布从本地指纹库中找出最相似的模型。

**[下载 Windows x64 版](https://github.com/yutao8/dubias-desktop/actions/workflows/build-windows.yml)** · 登录 GitHub，打开最近一次成功的构建，在 **Artifacts** 中选择一个 EXE。

| 版本 | 文件 | 启动方式 |
| --- | --- | --- |
| 离线独立版 | `Dubias-Portable.exe` | 内置运行时和指纹库，双击即用 |
| 在线轻量版 | `Dubias-Online.exe` | 优先复用本机环境，自动下载并缓存缺少的依赖 |

![接口配置、模型选择和指纹排名，使用模拟数据](docs/images/ranking.png)

## 跑一次检测

1. 启动 Magpie 后打开程序，模型列表会自动加载。使用其他服务时，填写 **Base URL** 和 **API Key**，点击 **拉取模型**。
2. 选择或填写 **模型 ID**。选 **快速** 发 1 次请求，选 **标准** 依次发 3 次，均消耗接口额度。点击 **开始检测**。
3. 在 **模型输出** 查看实时进度。完成后自动切换到 **指纹排名**，收齐 3 份有效样本后可查看库内置信度。

![第 2 次采样进行中，显示已接收的整数、首包耗时和总用时](docs/images/sampling.png)

*截图使用模拟数据。排名仅反映与参考库中模型的相似程度，无法单独证明模型身份。*

对比不同渠道时，分别选择带渠道前缀的模型，保持协议和指纹库版本一致。点击 **打开检测记录** 可回看原文和排名。

<details>
<summary>本地开发与打包</summary>

在 Windows x64 安装带 Tkinter 的 Python 3.10+ 和 Node.js 22+，在项目根目录打开 PowerShell。

```powershell
npm ci --ignore-scripts
git config --local core.hooksPath .githooks  # 启用提交前脱敏检查
npm start                                   # 启动桌面程序
```

```powershell
python -m pip install -r requirements-build.txt
npm run build          # 两个版本输出到 dist/
npm run build:offline  # 仅离线版
npm run build:online   # 仅在线版
```

[GitHub Actions 工作流](.github/workflows/build-windows.yml) 支持推送到 `main`、向 `main` 提交 PR、推送 `v*` 标签和手动触发。

</details>
