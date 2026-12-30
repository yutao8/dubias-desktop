// 复用 lmfpd 0.0.1798611342410 的采样回调和报告格式。升级时需同步核对模块名。
import { pathToFileURL } from 'node:url'

const bin = pathToFileURL(process.argv[2])
const load = name => import(new URL(name, bin))
const { parseOptions } = await load('fpd-b36qbdh0.js')
const { runDetection, readJson, readDetector, serializeResult } = await load('fpd-gv6xv6jw.js')
const { supportsSharedDetector } = await load('fpd-16fybn2z.js')
const verify = process.argv[3] === '--verify'
const options = verify ? { bank: process.argv[4] } : parseOptions(process.argv.slice(3))
const [bank, detector] = await Promise.all([
    readJson(options.bank ?? new URL('../data/unified_bank.json', bin)), readDetector(options.bank)
])
if (!bank.models?.length || !supportsSharedDetector(bank, detector)) {
    throw new Error('指纹库和检测引擎版本不匹配。')
}

// 每行一个事件，流式输出最多每 80 毫秒刷新一次，阶段切换立即通知。
let lastSent = 0
let phase = ''
function progress(state) {
    const samples = state.rounds[0]?.samples
    if (!samples) return
    const next = samples.map(s => s.state).join('/')
    const now = Date.now()
    if (next === phase && now - lastSent < 80) return
    phase = next
    lastSent = now
    const snapshot = samples.map(s => ({
        state: s.state, count: s.count, expectedCount: s.expectedCount,
        firstByteMs: s.firstByteMs, error: s.error,
        rawText: (s.rawText || s.text || '').replaceAll(options.config.apiKey, '[已隐藏]')
    }))
    console.log(JSON.stringify({ samples: snapshot }))
}

if (verify) {
    console.log(JSON.stringify({ models: bank.models.length, built: bank.built_at }))
} else {
    const state = await runDetection(options, bank, detector, progress, new AbortController().signal)
    console.log(JSON.stringify(JSON.parse(serializeResult(state, options, bank))))
}
