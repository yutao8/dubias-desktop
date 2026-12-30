# Dubias Desktop

Dubias Desktop 是一款 Windows x64 模型指纹检测工具，可以对比不同 API 渠道提供的同名模型，也可以复测同一接口在不同时间的表现。

程序通过本机 Magpie 或自定义 API 请求模型生成几百个整数，再用本地指纹库比对数字分布，列出最相似的候选模型。检测引擎来自 [Dubias](https://github.com/Ikaleio/dubias) 的 [lmfpd](https://www.npmjs.com/package/lmfpd) 包。

## 下载与选版

在 GitHub 仓库打开 **Actions → 构建 Windows 离线版和在线版**，选择一次成功的构建，在 **Artifacts** 中按需下载。自行编译时，两个文件都在 `dist/` 目录。

| 版本 | 文件 | 适用场景 |
| --- | --- | --- |
| **离线独立版** | `Dubias-Portable.exe` | 希望复制到其他电脑就能用，或电脑无法访问 npm。已内置 Python、Node.js、检测引擎和指纹库。 |
| **在线版** | `Dubias-Online.exe` | 希望首次下载的文件更小。已内置 Python，启动时检查本机 Node.js 22+ 和指定版本的检测引擎，按需安装缺少的组件。 |

两版都需要连通目标模型服务。离线独立版可在仅有内网的环境中检测本地模型。

## 第一次检测

1. **连接接口。** 启动 Magpie 后双击 EXE，程序会自动从本机网关拉取模型。使用其他服务时，填写服务商提供的 **Base URL**（例如 `https://api.example.com/v1`）和 **API Key**，点击 **拉取模型**。本机网关允许免鉴权时，密钥可留空。
2. **选择一个模型。** 在 **模型 ID** 中选中目标，或手动输入完整 ID，例如 `provider/model-name`。对比不同渠道时，分别选择带渠道前缀的模型，避免自动路由在多次采样间切换上游。
3. **选择采样方式。** 首次建议选 **快速 · 1 次** 验证连通性。需要查看置信度时，选 **标准 · 3 次**。标准模式串行发送 3 次请求，失败的样本不会自动重试。请求会消耗所选服务的额度。
4. **点击「开始检测」。** 在 **模型输出** 中查看每次采样的原文、首包耗时和整数数量。获得排名后，界面会切换到 **指纹排名**，可随时切回查看原文。

### 接口协议怎么选

默认用 **自动**。如果模型列表声明支持 `/v1/responses` 且未声明支持 `/v1/chat/completions`，程序选用 Responses。其余情况选用 Chat Completions。手动输入列表之外的模型时，可按服务商文档指定协议。

| 服务商提供的接口 | 选择 |
| --- | --- |
| OpenAI Chat Completions 或兼容接口 | `Chat Completions` |
| OpenAI Responses | `Responses` |
| Anthropic Messages | `Messages` |
| Gemini 原生接口 | `Gemini` |

## 如何读懂结果

- **首位候选**是当前参考库中与这组输出最相似的模型。如果指纹库尚未收录实际模型，其他候选也可能排在首位。
- **同名模型排名**按模型 ID 最后一个 `/` 后的名称匹配。例如 `provider/model-name` 会查找 `model-name`。显示 `—` 表示本次排名中没有完全同名的条目。
- **库内置信度**需要 3 份有效样本。只有 1～2 份有效样本时仍可能产生排名，置信度显示为 `—`。

**单次排名无法证明模型身份。** 如果首位候选和请求的模型不同，建议保持渠道、模型 ID、协议和指纹库版本一致，重复几轮标准检测，再对照历史记录看结果是否稳定。

## 检测记录与指纹库

点击 **打开检测记录**，选择程序保存的单轮 JSON 文件，可以重新查看当时的原文和排名，无需再次调用模型。

点击 **更新指纹库**，程序会检查 npm 上的新版数据，校验下载包完整性和引擎兼容性。校验通过后，新库从下一次检测开始生效。更新失败时继续使用原版本。

| 内容 | 保存位置 |
| --- | --- |
| 检测报告，包括请求信息、模型原文和排名 | `检测记录/` |
| 更新后的指纹库和配套检测参数 | `指纹库/` |
| 在线版自动安装的运行时及依赖 | `%LOCALAPPDATA%\Dubias\runtime` |

前两项以 EXE 所在目录为根目录，源码运行时以项目根目录为准。API Key 仅在本次运行中使用。分享检测结果时，建议只摘录所需的排名和置信度，完整报告可能包含接口地址、渠道名称和模型原文。

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 拉取模型返回 401 或 403 | 检查密钥及列出模型的权限。更换 URL 或密钥后，重新拉取列表。 |
| 列表为空或返回 404 | 程序会向 Base URL 追加 `/models`。核对服务地址是否需要 `/v1`。服务未提供列表接口时，直接输入模型 ID 并指定协议。 |
| 进度停住或状态变为橙色 | **等待首包**表示请求已发出，**等待正文**表示已收到首包。连续 15 秒没有新输出时状态变为橙色。可继续等待，或点击 **停止检测**。 |
| 在线版环境准备失败 | 检查能否访问 `nodejs.org` 和 `registry.npmjs.org`，然后点击 **重试安装**。网络受限时可直接使用离线独立版。 |

## 开发与打包

使用 Windows x64、带 Tkinter 的 Python 3.10+、Node.js 22+ 和 npm。当前构建环境为 Python 3.12、Node.js 24 和 PyInstaller 6.16.0。在项目根目录打开 PowerShell。

### 安装依赖并运行

```powershell
npm ci --ignore-scripts
npm start
```

### 编译 Windows 程序

首次构建前先执行 `npm ci --ignore-scripts` 安装项目依赖。以下命令安装打包工具并生成两个版本。

```powershell
python -m pip install -r requirements-build.txt
npm run build
```

只需要一个版本时，运行对应的命令。

```powershell
# 离线独立版
npm run build:offline

# 在线版
npm run build:online
```

### 提交前检查

首次克隆后，在仓库根目录执行以下命令，为当前仓库启用 [提交前检查](.githooks/pre-commit)。

```powershell
git config --local core.hooksPath .githooks
```

提交时会检查暂存的文件内容，拦截常见密钥、内网地址、个人路径和检测报告。遇到提示时，请先替换敏感内容，再重新暂存。截图和其他二进制文件需要人工检查。

### GitHub Actions

推送到 `main`、向 `main` 提交拉取请求或推送 `v*` 标签时，工作流会校验指纹库、编译两个版本并分别上传 EXE。也可在 Actions 页面点击 **Run workflow** 手动构建。[工作流配置](.github/workflows/build-windows.yml)

### 维护检测引擎

- [Dubias.py](Dubias.py) 管理界面、接口请求、检测记录和指纹库更新。
- [online_runtime.py](online_runtime.py) 负责检测本地环境、校验下载包并安装依赖。
- [stream.mjs](stream.mjs) 调用 `lmfpd` 的采样与评分模块，把实时输出传给界面。
- [Dubias-Portable.spec](Dubias-Portable.spec) 定义两个版本各自打包的文件。

升级 `lmfpd` 时，同步更新 `package.json`、`package-lock.json` 和 `Dubias.py` 中的 `BUILTIN_VERSION`，并核对 `stream.mjs` 引用的模块文件名和导出函数。可在本地执行与 CI 相同的兼容性检查。

```powershell
node stream.mjs node_modules/lmfpd/bin/fpd.js --verify node_modules/lmfpd/data/unified_bank.json
```
