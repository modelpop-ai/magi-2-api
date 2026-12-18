#!/usr/bin/env node
/**
 * Zero-dependency Node.js 18+ SDK & CLI for Sand AI Magi-2 ($0.072/s via ModelPop AI).
 */

import fs from 'node:fs'
import crypto from 'node:crypto'

const BASE_URL = (process.env.MODELPOP_BASE_URL || 'https://modelpop.dev').replace(/\/+$/, '')
const DONE = new Set(['completed', 'succeeded', 'success', 'done'])
const FAIL = new Set(['failed', 'fail', 'failure', 'error', 'expired', 'cancelled', 'canceled'])
const TRANSIENT_STATUS = new Set([429, 500, 502, 503, 504])

export function isTrustedAuthUrl(targetUrl, baseUrl = BASE_URL) {
  try {
    const parsed = new URL(targetUrl)
    if (parsed.protocol !== 'https:') return false
    const host = parsed.hostname.toLowerCase().replace(/\.$/, '')
    const baseHost = new URL(baseUrl).hostname.toLowerCase().replace(/\.$/, '')
    return host === 'modelpop.dev' || host.endsWith('.modelpop.dev') || (Boolean(baseHost) && host === baseHost)
  } catch {
    return false
  }
}

export function buildDownloadHeaders(downloadUrl, apiKey, baseUrl = BASE_URL) {
  const headers = { 'User-Agent': 'magi-2-api-node/1.0.1' }
  if (isTrustedAuthUrl(downloadUrl, baseUrl)) {
    headers.Authorization = `Bearer ${apiKey}`
  }
  return headers
}

export function buildMagi2Payload({
  prompt,
  duration = 5,
  ratio = '16:9',
  generateAudio = true,
  firstFrame = '',
  lastFrame = '',
  refs = [],
}) {
  if (!prompt || !String(prompt).trim()) throw new Error('Prompt is required.')
  if (!Number.isInteger(duration) || duration < 4 || duration > 30) {
    throw new Error(`magi-2 requires integer duration 4..30s (got ${duration}).`)
  }
  const allUrls = [firstFrame, lastFrame, ...refs].filter(Boolean)
  if (allUrls.length > 10) throw new Error(`magi-2 allows at most 10 images (got ${allUrls.length}).`)
  for (const url of allUrls) {
    if (!String(url).toLowerCase().startsWith('https://')) {
      throw new Error(`magi-2 requires public https:// URLs (got ${String(url).slice(0, 40)}).`)
    }
  }
  const body = {
    model: 'magi-2',
    prompt: String(prompt).trim(),
    duration,
    seconds: String(duration),
    resolution: '1080P',
    ratio,
    generate_audio: Boolean(generateAudio),
  }
  const images = []
  if (firstFrame) images.push({ url: firstFrame.trim(), role: 'first_frame' })
  if (lastFrame) images.push({ url: lastFrame.trim(), role: 'last_frame' })
  for (const url of refs) {
    if (String(url).trim()) images.push({ url: String(url).trim(), role: 'reference_image' })
  }
  if (images.length) body.images = images
  return body
}

function extractVideoUrl(obj) {
  if (!obj || typeof obj !== 'object') return ''
  for (const k of ['url', 'video_url', 'output_url']) {
    if (typeof obj[k] === 'string' && obj[k].startsWith('https://')) return obj[k]
  }
  for (const k of ['video', 'output', 'result', 'data', 'file']) {
    const found = extractVideoUrl(obj[k])
    if (found) return found
  }
  return ''
}

export async function generateMagi2Video(opts) {
  const fetchImpl = opts.fetchImpl || fetch
  const root = (opts.baseUrl || BASE_URL).replace(/\/+$/, '')
  const apiKey = (opts.apiKey || process.env.MODELPOP_API_KEY || '').trim()
  if (!apiKey) throw new Error('Set MODELPOP_API_KEY (create one at https://modelpop.dev).')
  const payload = buildMagi2Payload(opts)
  const idemKey = opts.idempotencyKey || `magi2-${crypto.randomBytes(8).toString('hex')}`

  const res = await fetchImpl(`${root}/v1/videos`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${apiKey}`,
      'Content-Type': 'application/json',
      'Idempotency-Key': idemKey,
    },
    body: JSON.stringify(payload),
  })
  const createdText = await res.text()
  let created
  try {
    created = JSON.parse(createdText)
  } catch {
    throw new Error(`HTTP ${res.status} non-JSON response on create: ${createdText.slice(0, 300)}`)
  }
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${JSON.stringify(created)}`)

  const taskId = String(created.id || created.task_id || created?.data?.id || '').trim()
  if (!taskId) throw new Error(`Missing task id: ${JSON.stringify(created)}`)

  let state = created
  let completed = false
  let lastStatus = String(state.status || state?.data?.status || 'submitted').toLowerCase()
  const timeoutMs = opts.timeoutMs ?? 600_000
  const pollIntervalMs = opts.pollIntervalMs ?? 8000
  const deadline = Date.now() + timeoutMs

  while (true) {
    lastStatus = String(state?.status || state?.data?.status || lastStatus).toLowerCase()
    if (DONE.has(lastStatus)) {
      completed = true
      break
    }
    if (FAIL.has(lastStatus)) {
      throw new Error(`Task ${taskId} failed (auto $0 refunded): ${JSON.stringify(state)}`)
    }
    const remaining = deadline - Date.now()
    if (remaining <= 0) break
    await new Promise((r) => setTimeout(r, Math.min(pollIntervalMs, remaining)))
    let poll
    try {
      poll = await fetchImpl(`${root}/v1/videos/${encodeURIComponent(taskId)}`, {
        headers: { Authorization: `Bearer ${apiKey}`, Accept: 'application/json' },
      })
    } catch {
      if (Date.now() >= deadline) break
      continue
    }
    const pollText = await poll.text()
    if (!poll.ok) {
      if (TRANSIENT_STATUS.has(poll.status)) {
        if (Date.now() >= deadline) break
        continue
      }
      throw new Error(`Polling HTTP ${poll.status} for ${taskId}: ${pollText.slice(0, 300)}`)
    }
    try {
      state = JSON.parse(pollText)
    } catch {
      if (Date.now() >= deadline) break
      continue
    }
  }

  if (!completed) {
    throw new Error(
      `Task ${taskId} timed out after ${timeoutMs}ms before completion (last status: ${lastStatus}). Poll GET ${root}/v1/videos/${taskId} before retrying.`
    )
  }

  const videoUrl = extractVideoUrl(state) || `${root}/v1/videos/${encodeURIComponent(taskId)}/content`
  if (opts.outPath) {
    const dl = await fetchImpl(videoUrl, { headers: buildDownloadHeaders(videoUrl, apiKey, root) })
    if (!dl.ok) throw new Error(`Download failed: HTTP ${dl.status}`)
    fs.writeFileSync(opts.outPath, Buffer.from(await dl.arrayBuffer()))
  }

  return {
    task_id: taskId,
    idempotency_key: idemKey,
    video_url: videoUrl,
    saved_to: opts.outPath || null,
    estimated_cost_usd: Number((payload.duration * 0.072).toFixed(4)),
  }
}

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith('magi2.mjs')) {
  const args = process.argv.slice(2)
  const get = (flag, fallback = '') => {
    const idx = args.indexOf(flag)
    return idx >= 0 && args[idx + 1] ? args[idx + 1] : fallback
  }
  const prompt = get('--prompt')
  if (!prompt) {
    console.error('Usage: node magi2.mjs --prompt "..." [--duration 5] [--ratio 16:9] [--first-frame https://...] [--out clip.mp4]')
    process.exit(1)
  }
  const result = await generateMagi2Video({
    prompt,
    duration: Number(get('--duration', '5')),
    ratio: get('--ratio', '16:9'),
    generateAudio: !args.includes('--no-audio'),
    firstFrame: get('--first-frame', ''),
    lastFrame: get('--last-frame', ''),
    outPath: get('--out', ''),
  })
  console.log(JSON.stringify(result, null, 2))
}
