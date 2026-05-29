// GET /health - 서버 상태 확인
async function healthRoutes(fastify) {
  fastify.get('/', {
    schema: {
      description: '서버 헬스 체크',
      tags: ['Health'],
      response: {
        200: {
          type: 'object',
          properties: {
            status: { type: 'string' },
            timestamp: { type: 'string' },
            uptime: { type: 'number' },
          },
        },
      },
    },
    handler: async (request, reply) => {
      return {
        status: 'ok',
        timestamp: new Date().toISOString(),
        uptime: process.uptime(),
      }
    },
  })
}

export default healthRoutes
