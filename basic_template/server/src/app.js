import 'dotenv/config'
import Fastify from 'fastify'
import corsPlugin from '@fastify/cors'
import helmetPlugin from '@fastify/helmet'
import jwtPlugin from '@fastify/jwt'
import swagger from '@fastify/swagger'
import swaggerUi from '@fastify/swagger-ui'

import authRoutes     from './routes/auth.js'
import healthRoutes   from './routes/health.js'
import sentinelRoutes from './routes/sentinel.js'

const isDev = process.env.NODE_ENV !== 'production'

const fastify = Fastify({
  logger: isDev
    ? {
        level: process.env.LOG_LEVEL || 'info',
        transport: {
          target: 'pino-pretty',
          options: { colorize: true },
        },
      }
    : { level: process.env.LOG_LEVEL || 'info' },
})

// ── 플러그인 등록 ──────────────────────────────────────────
await fastify.register(helmetPlugin)

await fastify.register(corsPlugin, {
  origin: process.env.CORS_ORIGIN || 'http://localhost:5173',
  credentials: true,
})

await fastify.register(jwtPlugin, {
  secret: process.env.JWT_SECRET || 'default-secret-change-me',
})

// Swagger (API 문서)
await fastify.register(swagger, {
  openapi: {
    info: { title: '기본 템플릿 API', version: '1.0.0' },
    servers: [{ url: `http://localhost:${process.env.SERVER_PORT || 3000}` }],
  },
})
await fastify.register(swaggerUi, { routePrefix: '/docs' })

// ── 라우터 등록 ───────────────────────────────────────────
await fastify.register(healthRoutes,   { prefix: '/health' })
await fastify.register(authRoutes,     { prefix: '/api/auth' })
await fastify.register(sentinelRoutes, { prefix: '/api/sentinel' })

// ── 서버 시작 ─────────────────────────────────────────────
const PORT = process.env.SERVER_PORT || 3000
const HOST = process.env.SERVER_HOST || '0.0.0.0'

try {
  await fastify.listen({ port: PORT, host: HOST })
  console.log(`🚀 서버 실행 중: http://localhost:${PORT}`)
  console.log(`📄 API 문서: http://localhost:${PORT}/docs`)
} catch (err) {
  fastify.log.error(err)
  process.exit(1)
}
