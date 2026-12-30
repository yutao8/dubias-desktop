"""在线版在当前用户目录准备运行时，校验成功后才启用新目录。"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path


NODE_PACKAGE = 'node-v24.21.0-win-x64'
NODE_URL = f'https://nodejs.org/dist/v24.21.0/{NODE_PACKAGE}.zip'
NODE_SHA256 = '158f7685b44de51f6c0df1d153526cbcd3e1bc739a8dfc607721cef75de9e541'
NPM_CLI = 'node_modules/npm/bin/npm-cli.js'


def run(args, env, timeout, cwd=None):
    return subprocess.run(args, env=env, cwd=cwd, capture_output=True, timeout=timeout,
                          creationflags=subprocess.CREATE_NO_WINDOW, encoding='utf-8', errors='replace')


def usable_node(node, env):
    try:
        check = run([node, '--version'], env, 8)
        match = re.match(r'v(\d+)\.', check.stdout)
        return check.returncode == 0 and match is not None and int(match[1]) >= 22
    except (OSError, subprocess.TimeoutExpired):
        return False


def install_node(cache, client, env, notify):
    notify('正在从 Node.js 官网下载 Windows x64 运行时…')
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        folder = Path(temp)
        archive = folder / 'node.zip'
        digest = hashlib.sha256()
        with client.open(NODE_URL, timeout=45) as response, archive.open('wb') as output:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                output.write(chunk)
                notify(f'正在下载 Node.js 运行时，已接收 {output.tell() / 1048576:.1f} MB')
        if digest.hexdigest() != NODE_SHA256:
            raise ValueError('Node.js 安装包未通过 SHA-256 校验，请重试。')
        notify('正在解压并检查 Node.js 和 npm…')
        with zipfile.ZipFile(archive) as package:
            package.extractall(folder)
        stage = folder / NODE_PACKAGE
        if not usable_node(stage / 'node.exe', env) or not (stage / NPM_CLI).is_file():
            raise ValueError('下载的 Node.js 运行时无法启动。')
        target = cache / f'{NODE_PACKAGE}-{folder.name}'
        stage.rename(target)
        return target / 'node.exe'


def valid_engine(node, modules, version, resources, env):
    package = modules / 'lmfpd'
    try:
        manifest = json.loads((package / 'package.json').read_text(encoding='utf-8'))
        if manifest.get('version') != version or not (package / 'bin/fpd.js').is_file():
            return False
        check = run([node, resources / 'stream.mjs', package / 'bin/fpd.js', '--verify',
                     package / 'data/unified_bank.json'], env, 30)
        return check.returncode == 0
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


def prepare(resources, env, client, notify):
    local = Path(os.environ['LOCALAPPDATA'])
    cache = local / 'Dubias' / 'runtime'
    notify('正在检查本机 Node.js 和检测引擎…')
    nodes = list(cache.glob(f'{NODE_PACKAGE}-*/node.exe'))
    system = shutil.which('node.exe', path=env.get('PATH', ''))
    if system:
        nodes.insert(0, Path(system).resolve())
    node = next((item for item in nodes if usable_node(item, env)), None)
    if node is None:
        node = install_node(cache, client, env, notify)

    manifest = json.loads((resources / 'package.json').read_text(encoding='utf-8'))
    version = manifest['dependencies']['lmfpd']
    candidates = list(cache.glob(f'engine-{version}-*/node_modules'))
    candidates.append(node.parent / 'node_modules')
    candidates.append(Path(os.environ.get('APPDATA', local)) / 'npm/node_modules')
    candidates.extend((local / 'npm-cache/_npx').glob('*/node_modules'))
    for modules in candidates:
        if valid_engine(node, modules, version, resources, env):
            return node, modules / 'lmfpd/bin/fpd.js'

    # 使用独立目录执行 npm ci，避免改动已有的 Node.js 环境或其他进程正在用的库。
    if not (node.parent / NPM_CLI).is_file():
        node = next((item for item in nodes if (item.parent / NPM_CLI).is_file() and usable_node(item, env)), None)
        if node is None:
            node = install_node(cache, client, env, notify)
    notify(f'正在安装 lmfpd {version} 和指纹库，首次下载可能需要几分钟…')
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        stage = Path(temp) / 'engine'
        stage.mkdir()
        for name in ('package.json', 'package-lock.json'):
            shutil.copyfile(resources / name, stage / name)
        install = run([node, node.parent / NPM_CLI, 'ci', '--ignore-scripts', '--no-audit',
                       '--no-fund', '--prefer-offline', '--registry=https://registry.npmjs.org'],
                      env, 300, stage)
        if install.returncode:
            code = re.search(r'code ([A-Z0-9_]+)', install.stderr)
            reason = code[1] if code else str(install.returncode)
            raise ValueError(f'npm 安装失败（{reason}），请检查网络和当前用户目录的写入权限。')
        notify('正在验证新安装的检测引擎和指纹库…')
        if not valid_engine(node, stage / 'node_modules', version, resources, env):
            raise ValueError('检测引擎或指纹库校验失败，请重新安装。')
        target = cache / f'engine-{version}-{stage.parent.name}'
        stage.rename(target)
        return node, target / 'node_modules/lmfpd/bin/fpd.js'
