// ══════════════════════════════════════════════════════════
// Sentinel-2 다운로드 + 전처리 + 메타데이터 API 라우트
// ══════════════════════════════════════════════════════════

import { spawn }    from 'child_process'
import path         from 'path'
import fs           from 'fs'
import { fileURLToPath } from 'url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

const PROJECT_ROOT      = path.resolve(__dirname, '../../..')
const PIPELINE_SCRIPT   = path.join(PROJECT_ROOT, '센티넬', 'pipeline.py')
const PREPROCESS_SCRIPT = path.join(PROJECT_ROOT, '센티넬', 'preprocess.py')
const METADATA_SCRIPT   = path.join(PROJECT_ROOT, '센티넬', 'make_metadata.py')

// ── Python 경로 (Windows: Scripts/python.exe, Linux: bin/python) ──
const VENV_PYTHON_WIN = path.join(PROJECT_ROOT, 'venv', 'Scripts', 'python.exe')
const VENV_PYTHON_LIN = path.join(PROJECT_ROOT, 'venv', 'bin', 'python')
const VENV_PYTHON     = fs.existsSync(VENV_PYTHON_WIN) ? VENV_PYTHON_WIN : VENV_PYTHON_LIN

const RAW_DIR       = path.join(PROJECT_ROOT, 'sentinel_data', 'raw')
const PROCESSED_DIR = path.join(PROJECT_ROOT, 'sentinel_data', 'processed')
const PREVIEW_DIR   = path.join(PROJECT_ROOT, 'sentinel_data', 'preview')
const METADATA_PATH = path.join(PROJECT_ROOT, 'sentinel_data', 'metadata.json')

// venv 있으면 venv Python, 없으면 시스템 python3 사용
const getPython = () => fs.existsSync(VENV_PYTHON) ? VENV_PYTHON : 'python3'

console.log('[Sentinel] PROJECT_ROOT:', PROJECT_ROOT)
console.log('[Sentinel] PYTHON:', getPython())
console.log('[Sentinel] PIPELINE exists:', fs.existsSync(PIPELINE_SCRIPT))
console.log('[Sentinel] PREPROCESS exists:', fs.existsSync(PREPROCESS_SCRIPT))

// ── 공유 상태 ──────────────────────────────────────────────
let taskState = {
  type: 'idle', status: 'idle', progress: 0,
  success: 0, fail: 0, log: null, logType: 'info',
  savePath: RAW_DIR, message: null, process: null,
}

function resetState(type = 'idle') {
  taskState = { ...taskState, type, status: 'running',
    progress: 0, success: 0, fail: 0,
    log: null, logType: 'info', message: null, process: null }
}

function spawnPython(args) {
  return spawn(getPython(), args, {
    cwd: PROJECT_ROOT,
    env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
  })
}

function handleStdout(data) {
  const lines = data.toString('utf8').trim().split('\n')
  for (const line of lines) {
    if (!line.trim()) continue
    try {
      const msg = JSON.parse(line)
      if (msg.progress  !== undefined) taskState.progress = msg.progress
      if (msg.success   !== undefined) taskState.success  = msg.success
      if (msg.fail      !== undefined) taskState.fail     = msg.fail
      if (msg.log)                     taskState.log      = msg.log
      if (msg.logType)                 taskState.logType  = msg.logType
      if (msg.status)                  taskState.status   = msg.status
      if (msg.outputDir)               taskState.savePath = msg.outputDir
    } catch (_) {
      taskState.log = line; taskState.logType = 'info'
    }
  }
}

function handleStderr(data, fastify) {
  const s = data.toString('utf8')
  if (!s.includes('DeprecationWarning') && !s.includes('FutureWarning') && !s.includes('arning')) {
    fastify.log.error(`[Sentinel] stderr: ${s.trim()}`)
  }
}

async function sentinelRoutes(fastify) {

  // ── 1. 검색 ────────────────────────────────────────────
  fastify.post('/search', {
    schema: {
      description: 'Sentinel-2 영상 검색', tags: ['Sentinel'],
      body: { type:'object', required:['startYear','endYear','cloudMax'],
        properties:{ startYear:{type:'integer'}, endYear:{type:'integer'}, months:{}, cloudMax:{type:'integer'} } },
    },
    handler: async (request, reply) => {
      const { startYear, endYear, months, cloudMax } = request.body
      if (!fs.existsSync(RAW_DIR)) fs.mkdirSync(RAW_DIR, { recursive: true })

      return new Promise((resolve, reject) => {
        const args = [ PIPELINE_SCRIPT, '--action','search',
          '--start-year', String(startYear), '--end-year', String(endYear),
          '--cloud-max', String(cloudMax), '--save-dir', RAW_DIR ]
        if (months?.length > 0) args.push('--months', months.join(','))

        const py = spawnPython(args)
        let output = ''
        py.stdout.on('data', d => { output += d.toString('utf8') })
        py.stderr.on('data', d => handleStderr(d, fastify))
        py.on('close', () => {
          const jsonLines = output.trim().split('\n').filter(l => { try{JSON.parse(l);return true}catch{return false} })
          for (let i = jsonLines.length-1; i >= 0; i--) {
            try { const r = JSON.parse(jsonLines[i]); if (r.total !== undefined) return resolve(r) } catch (_) {}
          }
          reject(reply.code(500).send({ error: '검색 실패', detail: output.slice(0,200) }))
        })
        py.on('error', err => reject(reply.code(500).send({ error: `Python 실행 실패: ${err.message}` })))
      })
    },
  })

  // ── 2. 다운로드 ─────────────────────────────────────────
  fastify.post('/download', {
    schema: {
      description: 'Sentinel-2 영상 다운로드', tags: ['Sentinel'],
      body: { type:'object', required:['startYear','endYear','cloudMax'],
        properties:{ startYear:{type:'integer'}, endYear:{type:'integer'}, months:{}, cloudMax:{type:'integer'} } },
    },
    handler: async (request, reply) => {
      if (taskState.status === 'running') return reply.code(409).send({ error: '이미 작업 중입니다.' })

      const { startYear, endYear, months, cloudMax } = request.body
      if (!fs.existsSync(RAW_DIR)) fs.mkdirSync(RAW_DIR, { recursive: true })

      resetState('downloading')
      taskState.savePath = RAW_DIR

      const args = [ PIPELINE_SCRIPT, '--action','download',
        '--start-year', String(startYear), '--end-year', String(endYear),
        '--cloud-max', String(cloudMax), '--save-dir', RAW_DIR ]
      if (months?.length > 0) args.push('--months', months.join(','))

      const py = spawnPython(args)
      taskState.process = py
      py.stdout.on('data', handleStdout)
      py.stderr.on('data', d => handleStderr(d, fastify))
      py.on('close', code => {
        if (taskState.status !== 'stopped') taskState.status = code === 0 ? 'done' : 'error'
        taskState.process = null
      })
      py.on('error', err => { taskState.status='error'; taskState.message=err.message; taskState.process=null })

      return { message: '다운로드 시작', savePath: RAW_DIR }
    },
  })

  // ── 3. 전처리 ───────────────────────────────────────────
  fastify.post('/preprocess', {
    schema: { description: 'Sentinel-2 전처리', tags: ['Sentinel'] },
    handler: async (request, reply) => {
      if (taskState.status === 'running') return reply.code(409).send({ error: '이미 작업 중입니다.' })

      const safeFolders = fs.existsSync(RAW_DIR)
        ? fs.readdirSync(RAW_DIR).filter(f => f.endsWith('.SAFE'))
        : []
      if (safeFolders.length === 0)
        return reply.code(400).send({ error: '전처리할 SAFE 파일이 없습니다.' })

      if (!fs.existsSync(PROCESSED_DIR)) fs.mkdirSync(PROCESSED_DIR, { recursive: true })
      if (!fs.existsSync(PREVIEW_DIR))   fs.mkdirSync(PREVIEW_DIR,   { recursive: true })

      resetState('preprocessing')
      taskState.savePath = PROCESSED_DIR

      const args = [ PREPROCESS_SCRIPT, '--action','preprocess',
        '--raw-dir', RAW_DIR, '--output-dir', PROCESSED_DIR, '--preview-dir', PREVIEW_DIR ]

      const py = spawnPython(args)
      taskState.process = py
      py.stdout.on('data', handleStdout)
      py.stderr.on('data', d => handleStderr(d, fastify))
      py.on('close', async code => {
        if (taskState.status !== 'stopped') taskState.status = code === 0 ? 'done' : 'error'
        taskState.process = null
        if (code === 0) {
          fastify.log.info('[Sentinel] 메타데이터 자동 생성 시작')
          await generateMetadata(fastify)
        }
      })
      py.on('error', err => { taskState.status='error'; taskState.message=err.message; taskState.process=null })

      return { message: '전처리 시작', total: safeFolders.length }
    },
  })

  // ── 4. 상태 조회 ────────────────────────────────────────
  fastify.get('/status', {
    schema: { description: '작업 진행률 조회', tags: ['Sentinel'] },
    handler: async () => ({
      type: taskState.type, status: taskState.status,
      progress: taskState.progress, success: taskState.success,
      fail: taskState.fail, log: taskState.log, logType: taskState.logType,
      savePath: taskState.savePath, message: taskState.message,
    }),
  })

  // ── 5. 메타데이터 조회 ──────────────────────────────────
  fastify.get('/metadata', {
    schema: { description: '위성영상 메타데이터', tags: ['Sentinel'] },
    handler: async (request, reply) => {
      if (!fs.existsSync(METADATA_PATH)) {
        await generateMetadata(fastify)
      }
      try {
        const data = JSON.parse(fs.readFileSync(METADATA_PATH, 'utf-8'))
        return data
      } catch (e) {
        return reply.code(500).send({ error: '메타데이터 읽기 실패' })
      }
    },
  })

  // ── 6. 메타데이터 재생성 ────────────────────────────────
  fastify.post('/metadata/rebuild', {
    schema: { description: '메타데이터 재생성', tags: ['Sentinel'] },
    handler: async () => {
      await generateMetadata(fastify)
      const data = JSON.parse(fs.readFileSync(METADATA_PATH, 'utf-8'))
      return { message: '재생성 완료', total: data.total }
    },
  })

  // ── 7. PNG 미리보기 서빙 ─────────────────────────────────
  fastify.get('/preview/:filename', {
    schema: { description: 'PNG 미리보기 이미지', tags: ['Sentinel'] },
    handler: async (request, reply) => {
      const filename  = request.params.filename
      const imagePath = path.join(PREVIEW_DIR, filename)
      if (!fs.existsSync(imagePath) || !filename.endsWith('.png')) {
        return reply.code(404).send({ error: '이미지 없음' })
      }
      reply.type('image/png')
      return reply.send(fs.createReadStream(imagePath))
    },
  })

  // ── 8. 중지 ─────────────────────────────────────────────
  fastify.post('/stop', {
    schema: { description: '작업 중지', tags: ['Sentinel'] },
    handler: async () => {
      if (taskState.process) { taskState.process.kill('SIGTERM'); taskState.process = null }
      taskState.status = 'stopped'
      return { message: '중지되었습니다.' }
    },
  })
}

// ── 메타데이터 생성 헬퍼 ──────────────────────────────────
async function generateMetadata(fastify) {
  return new Promise((resolve) => {
    const py = spawn(getPython(), [METADATA_SCRIPT], {
      cwd: PROJECT_ROOT,
      env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
    })
    py.on('close', code => {
      if (fastify) fastify.log.info(`[Sentinel] 메타데이터 생성 완료 (code: ${code})`)
      resolve()
    })
    py.on('error', err => {
      if (fastify) fastify.log.error(`[Sentinel] 메타데이터 생성 실패: ${err.message}`)
      resolve()
    })
  })
}

export default sentinelRoutes
