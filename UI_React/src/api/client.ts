const API_BASE_PATH = '/api'

export class AuthenticationError extends Error {}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers)
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(`${API_BASE_PATH}${path}`, {
    ...options,
    headers,
    credentials: 'same-origin',
  })

  if (!response.ok) {
    const body = await response.text()
    let message = body || `Request failed with status ${response.status}`
    try {
      const payload: unknown = JSON.parse(body)
      if (
        typeof payload === 'object' &&
        payload !== null &&
        'detail' in payload &&
        typeof payload.detail === 'string'
      ) {
        message = payload.detail
      }
    } catch {
      // Use response text when the server does not return JSON.
    }
    if (response.status === 401) {
      if (path !== '/auth/login') {
        window.dispatchEvent(new Event('netpulse-session-expired'))
      }
      throw new AuthenticationError(message)
    }
    throw new Error(message)
  }

  return (await response.json()) as T
}
