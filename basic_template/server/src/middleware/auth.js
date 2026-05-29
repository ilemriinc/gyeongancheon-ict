// JWT 인증 미들웨어
export async function authenticate(request, reply) {
  try {
    await request.jwtVerify()
  } catch (err) {
    reply.code(401).send({ message: '인증이 필요합니다.' })
  }
}

// 권한 체크 미들웨어
export function authorize(...roles) {
  return async (request, reply) => {
    await authenticate(request, reply)
    if (!roles.includes(request.user?.role)) {
      reply.code(403).send({ message: '접근 권한이 없습니다.' })
    }
  }
}
