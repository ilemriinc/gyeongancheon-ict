// POST /api/auth/login
// POST /api/auth/logout
// POST /api/auth/refresh

async function authRoutes(fastify) {
  // 로그인
  fastify.post('/login', {
    schema: {
      description: '로그인',
      tags: ['Auth'],
      body: {
        type: 'object',
        required: ['username', 'password'],
        properties: {
          username: { type: 'string' },
          password: { type: 'string' },
        },
      },
      response: {
        200: {
          type: 'object',
          properties: {
            accessToken: { type: 'string' },
            refreshToken: { type: 'string' },
            user: { type: 'object' },
          },
        },
      },
    },
    handler: async (request, reply) => {
      const { username, password } = request.body

      // TODO: 실제 DB 인증 로직 구현
      if (username === 'admin' && password === 'admin') {
        const token = fastify.jwt.sign(
          { username, role: 'ADMIN' },
          { expiresIn: process.env.JWT_EXPIRES_IN || '1h' }
        )
        return { accessToken: token, user: { username, role: 'ADMIN' } }
      }

      reply.code(401).send({ message: '아이디 또는 비밀번호가 올바르지 않습니다.' })
    },
  })

  // 로그아웃
  fastify.post('/logout', {
    schema: { description: '로그아웃', tags: ['Auth'] },
    handler: async (request, reply) => {
      return { message: '로그아웃 되었습니다.' }
    },
  })
}

export default authRoutes
