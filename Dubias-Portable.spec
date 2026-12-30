# -*- mode: python ; coding: utf-8 -*-
import argparse
import shutil
from pathlib import Path


root = Path(SPECPATH)
parser = argparse.ArgumentParser()
parser.add_argument('edition', choices=['offline', 'online', 'both'], nargs='?', default='both')
edition = parser.parse_args().edition


def build(name, binaries, data):
    analysis = Analysis(
        [str(root / 'Dubias.py')],
        binaries=binaries,
        datas=[(str(root / 'stream.mjs'), '.'), *data],
    )
    EXE(PYZ(analysis.pure), analysis.scripts, analysis.binaries, analysis.datas, [],
        name=name, console=False, upx=False)


if edition in ('both', 'offline'):
    node_path = shutil.which('node.exe')
    if not node_path:
        raise SystemExit('请安装 Windows x64 版 Node.js 22 或以上版本。')
    node = Path(node_path).resolve()
    license_file = node.with_name('LICENSE')
    if not license_file.is_file():
        raise SystemExit(f'Node.js 安装目录缺少许可证文件 {license_file}')
    modules = root / 'node_modules'
    if not (modules / 'lmfpd/bin/fpd.js').is_file():
        raise SystemExit('缺少 lmfpd，请先在项目根目录执行 npm ci。')
    build('Dubias-Portable', [(str(node), 'runtime')], [
        (str(license_file), 'runtime'),
        (str(modules), 'node_modules'),
    ])

if edition in ('both', 'online'):
    build('Dubias-Online', [], [
        (str(root / 'package.json'), '.'),
        (str(root / 'package-lock.json'), '.'),
    ])
