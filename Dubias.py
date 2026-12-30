"""源码需同目录的 stream.mjs、Python 3.10+、Node 22+ 和 lmfpd@0.0.1798611342410。"""
import base64
import ctypes
import hashlib
import io
import json
import os
import queue
import re
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from urllib.parse import urlsplit


DEFAULT_URL = 'http://127.0.0.1:3425/v1'
PACKAGED = getattr(sys, 'frozen', False)
# 单文件 EXE 的资源由 PyInstaller 临时解压，检测记录保存在程序旁边。
RESOURCES = Path(__file__).resolve().parent
ONLINE = PACKAGED and (RESOURCES / 'package-lock.json').is_file()
ROOT = Path(sys.executable).resolve().parent if PACKAGED else RESOURCES
REPORTS = ROOT / '检测记录'
BANKS = ROOT / '指纹库'
BUILTIN_VERSION = '0.0.1798611342410'
REGISTRY = 'https://registry.npmjs.org/lmfpd'
PROTOCOLS = {'自动': '', 'Chat Completions': 'cc', 'Responses': 'responses', 'Messages': 'message', 'Gemini': 'gemini'}
SAMPLES = {'标准 · 3 次': 3, '快速 · 1 次': 1}
BG, INK, GRAY, BLUE = '#f1f5f9', '#14263c', '#52647b', '#1855c9'
GREEN, RED = '#08795c', '#b63238'


def base_url(text):
    url = text.strip().rstrip('/')
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None:
        raise ValueError('请填写完整的 HTTP 或 HTTPS 接口地址，密钥请填在 API Key 中。')
    if parts.query or parts.fragment or any(c.isspace() for c in url) or '\\' in url:
        raise ValueError('Base URL 请使用接口根路径，例如 https://api.example.com/v1')
    if parts.port == 0:
        raise ValueError('请检查端口号。')
    for suffix in ('/chat/completions', '/responses', '/messages', '/models'):
        if url.endswith(suffix):
            return url[:-len(suffix)]
    return url


class NoRedirect(urllib.request.HTTPRedirectHandler):
    # 避免把 Authorization 随重定向发送到其他地址。
    def redirect_request(self, *args):
        return None


def http_client(url):
    handlers = [NoRedirect]
    if urlsplit(url).hostname in ('127.0.0.1', 'localhost', '::1'):
        handlers.append(urllib.request.ProxyHandler({}))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs()
    handlers.append(urllib.request.HTTPSHandler(context=context))
    return urllib.request.build_opener(*handlers)


def fetch_models(url, key):
    headers = {'Accept': 'application/json'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    request = urllib.request.Request(url + '/models', headers=headers)
    client = http_client(url)
    try:
        with client.open(request, timeout=15) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        hint = '请检查 API Key 和模型列表权限。' if exc.code in (401, 403) else '请检查 Base URL 和 /models 接口。'
        raise ValueError(f'HTTP {exc.code}  {hint}') from exc
    except urllib.error.URLError as exc:
        raise ValueError(f'连接失败，请检查接口地址和网关。{exc.reason}') from exc
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('接口未返回有效 JSON，请检查 Base URL 是否需要 /v1。') from exc
    if isinstance(data, dict):
        data = data.get('data') or data.get('models')
    if not isinstance(data, list):
        raise ValueError('未获得可用的模型列表，可在模型框中手动输入 ID。')
    models = {}
    for item in data:
        if isinstance(item, str):
            item = {'id': item}
        if not isinstance(item, dict):
            continue
        name = item.get('id') or item.get('name')
        if isinstance(name, str) and name.strip():
            models[name.strip()] = item.get('native_endpoints') or []
    if not models:
        raise ValueError('模型列表为空，请检查权限或手动输入模型 ID。')
    return models


def detector_paths():
    cli = RESOURCES / 'node_modules/lmfpd/bin/fpd.js'
    if PACKAGED:
        node = RESOURCES / 'runtime/node.exe'
        if not node.is_file() or not cli.is_file():
            raise ValueError('内置运行时或检测引擎缺失，请重新复制完整的独立版 EXE。')
        return node, cli

    node = shutil.which('node.exe')
    if not node:
        raise ValueError('运行源码需要 Node.js 22 或更高版本。')
    if cli.is_file():
        return node, cli
    cache = Path(os.environ['LOCALAPPDATA']) / 'npm-cache/_npx'
    for path in cache.glob('*/node_modules/lmfpd/bin/fpd.js'):
        if path.with_name('fpd-gv6xv6jw.js').is_file():
            return node, path
    raise ValueError('请在 PowerShell 运行 npx lmfpd@0.0.1798611342410 --help。')


def active_bank():
    # 更新包和内置版都使用 npm 的毫秒时间戳版本号，只选择完整安装的版本。
    version, path = BUILTIN_VERSION, None
    for folder in BANKS.glob('0.0.*'):
        if not re.fullmatch(r'0\.0\.\d{13}', folder.name) or folder.name <= version:
            continue
        if (folder / 'unified_bank.json').is_file() and (folder / 'shared_detector.bin').is_file():
            version, path = folder.name, folder / 'unified_bank.json'
    return version, path


def engine_env():
    env = os.environ.copy()
    for name in ('NODE_OPTIONS', 'NODE_PATH', 'NODE_COMPILE_CACHE', 'API_KEY'):
        env.pop(name, None)
    return env


def update_bank(notify, paths=None):
    client = http_client(REGISTRY)
    with client.open(REGISTRY + '/latest', timeout=15) as response:
        package = json.load(response)
    version = package['version']
    if package['name'] != 'lmfpd' or not re.fullmatch(r'0\.0\.\d{13}', version):
        raise ValueError('无法识别官方包的版本格式，请检查独立版更新。')
    if version <= active_bank()[0]:
        return '当前指纹库已是最新版本。'
    notify('正在下载官方 lmfpd 数据包…')
    with client.open(f'{REGISTRY}/-/lmfpd-{version}.tgz', timeout=45) as response:
        archive = response.read(64 * 1024 * 1024)
    digest = base64.b64encode(hashlib.sha512(archive).digest()).decode('ascii')
    if 'sha512-' + digest != package['dist']['integrity']:
        raise ValueError('下载包完整性校验失败，已保留现有指纹库。')
    notify('正在检查指纹库与检测参数是否匹配…')
    BANKS.mkdir(exist_ok=True)
    # 仅取两份数据，校验成功后一次性启用整个版本目录。
    with tempfile.TemporaryDirectory(dir=BANKS) as temp:
        stage = Path(temp) / 'data'
        stage.mkdir()
        with tarfile.open(fileobj=io.BytesIO(archive), mode='r:gz') as bundle:
            for name in ('unified_bank.json', 'shared_detector.bin'):
                member = bundle.getmember('package/data/' + name)
                if not member.isfile() or not 0 < member.size <= 128 * 1024 * 1024:
                    raise ValueError('指纹数据文件异常。')
                with bundle.extractfile(member) as src, (stage / name).open('wb') as dst:
                    shutil.copyfileobj(src, dst)
        node, cli = paths or detector_paths()
        check = subprocess.run([node, RESOURCES / 'stream.mjs', cli, '--verify', stage / 'unified_bank.json'],
                               env=engine_env(), capture_output=True, timeout=30,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        if check.returncode:
            raise ValueError('新版数据与当前引擎不兼容，已保留现有指纹库。')
        info = json.loads(check.stdout)
        if version > active_bank()[0]:
            stage.rename(BANKS / version)
    return f"指纹库已更新，共 {info['models']} 个参考模型，下次检测自动使用。"


def detect(url, key, model, api, count, cancel, on_sample, paths=None):
    node, cli = paths or detector_paths()
    # 只在子进程环境传递密钥。无鉴权网关使用占位值，满足 CLI 必填校验。
    env = engine_env()
    env['API_KEY'] = key or 'magpie'
    cmd = [str(node), str(RESOURCES / 'stream.mjs'), str(cli), '-b', url, '-m', model, '-a', api,
           '--count', str(count), '-p', '1', '-r', '0', '--timeout', '120',
           '--json', '--no-update-check']
    _, bank = active_bank()
    if bank:
        cmd.extend(['--bank', str(bank)])
    messages = queue.Queue()

    def read_lines(stream):
        try:
            for line in stream:
                messages.put(line)
        finally:
            messages.put(None)

    report = None
    errors = []
    with subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          creationflags=subprocess.CREATE_NO_WINDOW) as child:
        threading.Thread(target=read_lines, args=(child.stdout,), daemon=True).start()
        deadline = time.monotonic() + count * 150 + 10
        while True:
            if cancel.is_set() or time.monotonic() >= deadline:
                child.kill()
                if cancel.is_set():
                    return None
                raise TimeoutError('检测超时，请检查模型服务或切换接口协议。')
            try:
                line = messages.get(timeout=.15)
            except queue.Empty:
                continue
            if line is None:
                break
            try:
                event = json.loads(line)
            except (ValueError, UnicodeError):
                errors.append(line.decode('utf-8', 'replace').strip())
                continue
            if event.get('schema') == 'fpd-detection-v1':
                report = event
            elif 'samples' in event:
                on_sample(event['samples'])
    if not report:
        detail = next((line for line in errors if 'Error:' in line), ' '.join(errors))
        raise ValueError(detail or '检测引擎未返回有效结果。')
    return report


def save_report(report):
    REPORTS.mkdir(exist_ok=True)
    model = re.sub(r'[^\w.-]+', '_', report['request']['model'])[:68]
    name = datetime.now().strftime('%Y-%m-%d_%H%M%S_%f_') + model
    path = REPORTS / (name + '.json')
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    temp.replace(path)
    return path


def percent(value):
    if not isinstance(value, (float, int)):
        return '—'
    if 0 < value < .0001:
        return '< 0.01%'
    if .99995 < value < 1:
        return '> 99.99%'
    return f'{value:.2%}'


def label(parent, text, size=10, color=INK, bold=False, **opts):
    return tk.Label(parent, text=text, font=('Microsoft YaHei UI', size, 'bold' if bold else 'normal'),
                    bg=parent['bg'], fg=color, anchor='w', **opts)


def button(parent, text, action, primary=False):
    bg = BLUE if primary else '#e9f0fe'
    fg = 'white' if primary else BLUE
    return tk.Button(parent, text=text, command=action, bg=bg, fg=fg, bd=0, padx=16, pady=7,
                     cursor='hand2', activebackground='#133e97', activeforeground='white',
                     disabledforeground='#8a9ab0', font=('Microsoft YaHei UI', 10, 'bold'))


class Detector:
    def __init__(self, root):
        self.root = root
        edition = '在线版' if ONLINE else '离线独立版'
        root.title('Dubias  ·  模型指纹检测' + (f'  ·  {edition}' if PACKAGED else ''))
        self.runtime_paths = None
        self.setup_message = ''
        root.configure(bg=BG)
        scale = min(root.winfo_fpixels('1i') / 96, 1.8)
        width = min(int(920 * scale), root.winfo_screenwidth() - 40)
        height = min(int(740 * scale), root.winfo_screenheight() - 85)
        root.geometry(f'{width}x{height}')
        root.minsize(min(width, int(790 * scale)), min(height, int(625 * scale)))
        self.models = {}
        self.busy = ''
        self.cancel = threading.Event()
        self.events = queue.Queue()
        self.live_samples = []
        self.last_change = 0
        self.url = tk.StringVar(value=DEFAULT_URL)
        self.key = tk.StringVar()
        self.model = tk.StringVar()
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', font=('Microsoft YaHei UI', 10))
        for widget in ('TEntry', 'TCombobox'):
            style.configure(widget, padding=7, fieldbackground='white', bordercolor='#ccd7e5',
                            lightcolor='white', darkcolor='white', foreground=INK)
            style.map(widget, bordercolor=[('focus', BLUE)], fieldbackground=[('readonly', 'white')])
        style.configure('Treeview', rowheight=int(29 * scale), background='white', fieldbackground='white',
                        borderwidth=0, foreground=INK)
        style.configure('Treeview.Heading', background='#eef3fa', foreground=GRAY, padding=5, relief='flat')
        style.map('Treeview', background=[('selected', '#deebff')], foreground=[('selected', BLUE)])
        style.configure('TNotebook', background=BG, borderwidth=0)
        style.configure('TNotebook.Tab', padding=(16, 6), font=('Microsoft YaHei UI', 10, 'bold'))
        style.map('TNotebook.Tab', background=[('selected', 'white')], foreground=[('selected', BLUE)])
        style.configure('Horizontal.TProgressbar', background=BLUE, troughcolor='#dce6f2',
                        bordercolor=BG, lightcolor=BLUE, darkcolor=BLUE, thickness=3, borderwidth=0)
        root.option_add('*TCombobox*Listbox.font', ('Microsoft YaHei UI', 10))

        top = tk.Frame(root, bg=BG)
        top.pack(fill='x', padx=24, pady=(16, 12))
        label(top, 'Dubias', 18, BLUE, True).pack(side='left')
        label(top, '   模型指纹检测', 14, INK, True).pack(side='left')
        self.open_btn = button(top, '打开检测记录', self.open_report)
        self.open_btn.pack(side='right')
        self.update_btn = button(top, '更新指纹库', self.check_bank)
        self.update_btn.pack(side='right', padx=10)
        self.version = label(top, '', 9, GRAY)
        self.version.pack(side='right')
        self.show_version()

        form = tk.Frame(root, bg='white', padx=18, pady=14)
        form.pack(fill='x', padx=24)
        form.columnconfigure(0, weight=6)
        form.columnconfigure(1, weight=4)
        label(form, 'Base URL', bold=True).grid(row=0, column=0, sticky='w')
        label(form, 'API Key  ·  本机免鉴权可留空', bold=True).grid(row=0, column=1, sticky='w')
        url_input = ttk.Entry(form, textvariable=self.url, font=('Segoe UI', 11), width=32)
        key_input = ttk.Entry(form, textvariable=self.key, font=('Segoe UI', 11), show='●', width=18)
        url_input.grid(row=1, column=0, sticky='ew', padx=(0, 14), pady=5)
        key_input.grid(row=1, column=1, sticky='ew', padx=(0, 14), pady=5)
        self.fetch_btn = button(form, '拉取模型', self.load_models)
        self.fetch_btn.grid(row=1, column=2, sticky='nsew', pady=5)
        self.caption = label(form, '模型 ID  ·  可选择或直接输入', bold=True)
        self.caption.grid(row=2, column=0, sticky='w', pady=(7, 0))
        label(form, '接口协议', bold=True).grid(row=2, column=1, sticky='w', pady=(7, 0))
        label(form, '采样方式', bold=True).grid(row=2, column=2, sticky='w', pady=(7, 0))
        self.combo = ttk.Combobox(form, textvariable=self.model, font=('Segoe UI', 10), width=38, height=15)
        self.protocol = ttk.Combobox(form, values=list(PROTOCOLS), state='readonly', width=19)
        self.samples = ttk.Combobox(form, values=list(SAMPLES), state='readonly', width=12)
        self.protocol.current(0)
        self.samples.current(0)
        self.combo.grid(row=3, column=0, sticky='ew', padx=(0, 14), pady=5)
        self.protocol.grid(row=3, column=1, sticky='ew', padx=(0, 14), pady=5)
        self.samples.grid(row=3, column=2, sticky='ew', pady=5)
        self.entries = [url_input, key_input, self.combo]
        self.hint = label(form, '', 9, GRAY)
        self.hint.grid(row=4, column=0, columnspan=2, sticky='w', pady=(8, 0))
        self.start_btn = button(form, '开始检测', self.start, True)
        self.start_btn.grid(row=4, column=2, sticky='ew', pady=(8, 0))
        self.progress = ttk.Progressbar(root, mode='determinate', length=100)
        self.progress.pack(fill='x', padx=24, pady=(8, 0))
        self.status = label(root, '准备就绪', 10, GRAY, wraplength=width-65, justify='left')
        self.status.pack(fill='x', padx=24, pady=7)
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill='both', expand=True, padx=24, pady=(0, 10))
        self.live = tk.Frame(self.tabs, bg='white', padx=14, pady=10)
        self.results = results = tk.Frame(self.tabs, bg='white', padx=18, pady=12)
        self.tabs.add(self.live, text='模型输出')
        self.tabs.add(results, text='指纹排名')
        self.output = tk.Text(self.live, wrap='word', bg='white', fg=INK, height=5, width=40,
                              relief='flat', font=('Consolas', 11), spacing2=3, padx=3)
        self.output.tag_configure('sample', foreground=BLUE, font=('Microsoft YaHei UI', 10, 'bold'),
                                  spacing1=4, spacing3=5)
        self.output.tag_configure('error', foreground=RED)
        self.output.insert('end', '开始检测后，这里会按采样顺序显示模型返回的内容。')
        self.output.configure(state='disabled')
        output_scroll = ttk.Scrollbar(self.live, orient='vertical', command=self.output.yview)
        self.output.configure(yscrollcommand=output_scroll.set)
        output_scroll.pack(side='right', fill='y')
        self.output.pack(side='left', fill='both', expand=True)
        self.heading = label(results, '指纹排名', 13, INK, True)
        self.heading.pack(fill='x')
        self.detail = label(results, '选择一个模型后开始检测，或打开已保存的 JSON 记录。', 9, GRAY)
        self.detail.pack(fill='x', pady=(3, 9))
        table = tk.Frame(results, bg='white')
        table.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(table, columns=('rank', 'model', 'family', 'confidence'),
                                 show='headings', selectmode='browse', height=5)
        for col, title, size, anchor in [('rank', '排名', 65, 'center'), ('model', '候选模型', 320, 'w'),
                                         ('family', '模型家族', 120, 'w'), ('confidence', '库内置信度', 130, 'center')]:
            self.tree.heading(col, text=title, anchor=anchor)
            self.tree.column(col, width=int(size * scale), anchor=anchor, stretch=col == 'model')
        scroll = ttk.Scrollbar(table, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.tree.pack(side='left', fill='both', expand=True)
        self.tree.tag_configure('best', background='#e9f2ff', foreground=BLUE)
        self.tree.tag_configure('alt', background='#f7f9fc')
        label(root, '仅在 Dubias 参考库内比较。有效样本满 3 份才计算置信度，排名不能证明真实模型身份。', 9, GRAY).pack(
            fill='x', padx=24, pady=(0, 12))
        self.url.trace_add('write', self.reset_models)
        self.key.trace_add('write', self.reset_models)
        self.model.trace_add('write', self.update_hint)
        self.samples.bind('<<ComboboxSelected>>', self.update_hint)
        self.protocol.bind('<<ComboboxSelected>>', self.update_hint)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(100, self.poll)
        self.update_hint()
        self.load_models()

    def reset_models(self, *_):
        self.models = {}
        self.combo.configure(values=())
        self.model.set('')
        self.caption.configure(text='模型 ID  ·  可选择或直接输入')
        self.status.configure(text='连接信息已修改，请重新拉取模型或手动填写模型 ID。', fg=GRAY)

    def show_version(self):
        version, path = active_bank()
        date = datetime.fromtimestamp(int(version.split('.')[-1]) / 1000)
        source = '本地库' if path or ONLINE else '内置库'
        self.version.configure(text=source + f'  {date:%Y-%m-%d %H:%M}')

    def check_bank(self):
        self.status.configure(text='正在查询官方指纹库版本…', fg=BLUE)
        self.run('update', update_bank, self.notify, self.runtime_paths)

    def notify(self, text):
        self.events.put(('notice', text))

    def api(self):
        choice = PROTOCOLS[self.protocol.get()]
        if choice:
            return choice
        endpoints = self.models.get(self.model.get().strip(), [])
        if '/v1/responses' in endpoints and '/v1/chat/completions' not in endpoints:
            return 'responses'
        return 'cc'

    def update_hint(self, *_):
        api = next(k for k, v in PROTOCOLS.items() if v == self.api())
        count = SAMPLES[self.samples.get()]
        note = '只显示排名' if count == 1 else '串行采样，失败不重试'
        self.hint.configure(text=f'{api}   ·   {count} 次请求   ·   {note}')

    def set_busy(self, mode):
        self.busy = mode
        for entry in self.entries + [self.fetch_btn, self.open_btn, self.update_btn]:
            entry.configure(state='disabled' if mode else 'normal')
        for item in (self.samples, self.protocol):
            item.configure(state='disabled' if mode else 'readonly')
        self.start_btn.configure(state='disabled' if mode in ('fetch', 'update', 'prepare') else 'normal',
                                 text='停止检测' if mode == 'detect' else '开始检测',
                                 bg=RED if mode == 'detect' else BLUE)
        if mode:
            self.started = time.monotonic()
        if mode in ('fetch', 'update', 'prepare'):
            self.progress.configure(mode='indeterminate')
            self.progress.start(14)
        else:
            self.progress.stop()
            self.progress.configure(mode='determinate', value=0)

    def run(self, mode, func, *args):
        key = self.key.get().strip()
        self.cancel.clear()
        self.set_busy(mode)
        def worker():
            try:
                result = func(*args)
                self.events.put((mode, result))
            except Exception as exc:
                message = str(exc)
                if key:
                    message = message.replace(key, '***')
                self.events.put(('error', message[:320]))
        threading.Thread(target=worker, daemon=mode != 'detect').start()

    def load_models(self):
        if ONLINE and self.runtime_paths is None:
            from online_runtime import prepare
            self.setup_message = '正在检查本机运行环境…'
            self.status.configure(text=self.setup_message, fg=BLUE)
            self.run('prepare', prepare, RESOURCES, engine_env(), http_client(REGISTRY), self.notify)
            return
        try:
            url = base_url(self.url.get())
        except ValueError as exc:
            self.status.configure(text=str(exc), fg=RED)
            return
        self.status.configure(text='正在拉取模型列表…', fg=BLUE)
        self.run('fetch', fetch_models, url, self.key.get().strip())

    def start(self):
        if self.busy:
            self.cancel.set()
            self.start_btn.configure(state='disabled')
            return
        model = self.model.get().strip()
        if not model or model.startswith('-') or ',' in model or any(ord(c) < 32 for c in model):
            self.status.configure(text='请选择或填写一个有效的模型 ID。', fg=RED)
            return
        try:
            url = base_url(self.url.get())
        except ValueError as exc:
            self.status.configure(text=str(exc), fg=RED)
            return
        self.tree.delete(*self.tree.get_children())
        self.heading.configure(text='指纹排名')
        self.detail.configure(text=model)
        self.tabs.select(self.live)
        self.live_samples = []
        self.last_change = time.monotonic()
        self.render_output([])
        self.run('detect', detect, url, self.key.get().strip(), model, self.api(),
                 SAMPLES[self.samples.get()], self.cancel,
                 lambda samples: self.events.put(('samples', samples)), self.runtime_paths)

    def render_output(self, samples):
        states = {'waiting': '等待响应', 'streaming': '接收中', 'complete': '完成',
                  'truncated': '已截取', 'failed': '失败', 'cancelled': '已停止'}
        position, end = self.output.yview()
        self.output.configure(state='normal')
        self.output.delete('1.0', 'end')
        if not samples:
            self.output.insert('end', '正在加载指纹库…')
        for index, sample in enumerate(samples, 1):
            state = sample.get('state')
            if state == 'queued':
                continue
            count = sample.get('count', 0)
            target = sample.get('expectedCount', '—')
            first = sample.get('firstByteMs')
            info = f'第 {index} 次采样    {states.get(state, state)}    {count} / {target} 个整数'
            if first is not None:
                info += f'    首包 {first / 1000:.1f} 秒'
            if index > 1:
                self.output.insert('end', '\n\n')
            self.output.insert('end', info + '\n', 'sample')
            self.output.insert('end', sample.get('rawText') or sample.get('text') or '')
            if sample.get('error'):
                self.output.insert('end', '\n' + sample['error'], 'error')
        self.output.configure(state='disabled')
        self.output.yview_moveto(1 if end >= .999 or not samples else position)

    def update_progress(self):
        now = time.monotonic()
        idle = int(now - self.last_change)
        seconds = int(now - self.started)
        text = '加载指纹库'
        color = BLUE
        active = next((s for s in self.live_samples if s['state'] in ('waiting', 'streaming')), None)
        if active:
            index = self.live_samples.index(active) + 1
            total = len(self.live_samples)
            count, target = active['count'], active['expectedCount']
            fraction = min(1, count / target)
            self.progress.configure(value=100 * (index - 1 + fraction) / total)
            stage = '等待首包' if active['state'] == 'waiting' else '已连接，等待正文'
            if active.get('rawText'):
                stage = f'已接收 {count} / {target} 个整数'
            freshness = f'{idle} 秒无新输出' if idle else '刚刚更新'
            text = f'采样 {index} / {total}    {stage}    {freshness}'
            if idle >= 15:
                color = '#ae5700'
        elif self.live_samples and all(s['state'] != 'queued' for s in self.live_samples):
            text = '采样结束，正在比对指纹'
            self.progress.configure(value=100)
        if self.cancel.is_set():
            text = '正在停止检测…'
        self.status.configure(text=f'{text}    总用时 {seconds} 秒', fg=color)

    def poll(self):
        self.root.after(100, self.poll)
        while True:
            try:
                mode, data = self.events.get_nowait()
            except queue.Empty:
                if self.busy == 'detect':
                    self.update_progress()
                elif self.busy == 'prepare':
                    seconds = int(time.monotonic() - self.started)
                    self.status.configure(text=f'{self.setup_message}    已用时 {seconds} 秒')
                return
            if mode == 'notice':
                if self.busy == 'prepare':
                    self.setup_message = data
                self.status.configure(text=data, fg=BLUE)
                continue
            if mode != 'samples':
                break
            if data != self.live_samples:
                self.live_samples = data
                self.last_change = time.monotonic()
                self.render_output(data)
        task = self.busy
        self.set_busy('')
        if task == 'prepare':
            if mode == 'error':
                self.status.configure(text='环境准备失败  ' + data, fg=RED)
                self.fetch_btn.configure(text='重试安装')
                self.start_btn.configure(state='disabled')
                self.update_btn.configure(state='disabled')
            else:
                self.runtime_paths = data
                self.fetch_btn.configure(text='拉取模型')
                self.load_models()
            return
        if task == 'update':
            self.show_version()
            self.status.configure(text=data if mode == 'update' else '更新失败  ' + data,
                                  fg=GREEN if mode == 'update' else RED)
            return
        if mode == 'error' or data is None:
            for sample in self.live_samples:
                if sample['state'] in ('streaming', 'waiting'):
                    sample['state'] = 'cancelled'
            if self.live_samples:
                self.render_output(self.live_samples)
            elif self.tabs.select() == str(self.live):
                self.output.configure(state='normal')
                self.output.delete('1.0', 'end')
                self.output.insert('end', '尚未收到模型输出。')
                self.output.configure(state='disabled')
            self.status.configure(text=data or '已停止检测。', fg=RED if data else GRAY)
        elif mode == 'fetch':
            self.models = data
            ids = sorted(data, key=lambda x: (x.startswith(('auto/', 'group/')), x.lower()))
            self.combo.configure(values=ids)
            self.caption.configure(text=f'模型 ID  ·  共 {len(ids)} 个')
            if self.model.get() not in data:
                self.model.set(ids[0])
            self.update_hint()
            self.status.configure(text=f'已连接，获取到 {len(ids)} 个模型。请选择要检测的模型。', fg=GREEN)
        else:
            try:
                save_report(data)
                self.show(data, '已保存')
            except OSError as exc:
                self.show(data, '保存失败  ' + str(exc))

    def show(self, report, source):
        request = report.get('request') or {}
        model = request.get('model', '未知模型')
        analysis = report.get('analysis') or {}
        rows = analysis.get('results') or []
        self.tree.delete(*self.tree.get_children())
        used = analysis.get('used_outputs', 0)
        rank = '—'
        for i, row in enumerate(rows, 1):
            name = row['model']
            if name == model.split('/')[-1]:
                rank = f'第 {i} 名'
            prob = percent(row.get('probability')) if used == 3 else '—'
            tag = 'best' if i == 1 else ('alt' if i % 2 == 0 else 'normal')
            self.tree.insert('', 'end', values=(i, name, row.get('family_name', '—'), prob), tags=(tag,))
        self.heading.configure(text='指纹排名   ·   ' + model)
        stamp = datetime.fromisoformat(report['created_at'].replace('Z', '+00:00')).astimezone()
        self.detail.configure(text=f"有效样本 {used} / {request.get('count', 3)}     同名模型排名 {rank}     {source}  {stamp:%Y-%m-%d %H:%M:%S}",
                              wraplength=self.root.winfo_width()-110, justify='left')
        first = report['rounds'][0]
        self.live_samples = first.get('samples', [])
        self.render_output(self.live_samples)
        self.progress.configure(value=100)
        self.tabs.select(self.results if rows else self.live)
        error = next((s['error'] for s in first.get('samples', []) if s.get('error')), '')
        if not rows:
            error = error or first.get('error') or '无法计算指纹排名。'
            self.status.configure(text='检测失败  ' + error[:240], fg=RED)
        elif error:
            self.status.configure(text='部分样本失败  ' + error[:200], fg=RED)
        else:
            self.status.configure(text='首位候选   ' + rows[0]['model'], fg=GREEN)

    def open_report(self):
        name = filedialog.askopenfilename(initialdir=REPORTS if REPORTS.exists() else ROOT,
                                          title='选择单次检测记录', filetypes=[('Dubias 检测记录', '*.json')])
        if name:
            try:
                data = json.loads(Path(name).read_text(encoding='utf-8-sig'))
                if data.get('schema') != 'fpd-detection-v1' or len(data['rounds']) != 1:
                    raise ValueError
                self.show(data, '历史记录')
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                messagebox.showerror('打开失败', '请选择有效的 Dubias 单轮检测 JSON 文件。')

    def close(self):
        self.cancel.set()
        self.root.destroy()


if __name__ == '__main__':
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    window = tk.Tk()
    Detector(window)
    window.mainloop()
