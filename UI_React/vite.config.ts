import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ command, mode }) => {
  if (command === 'build') {
    return { plugins: [react()] }
  }

  const env = loadEnv(mode, process.cwd(), '')
  const target = env.API_PROXY_TARGET

  if (!target) {
    throw new Error('Set API_PROXY_TARGET in UI_React/.env before starting Vite.')
  }

  let url: URL
  try {
    url = new URL(target)
  } catch {
    throw new Error('API_PROXY_TARGET must be a valid HTTP or HTTPS origin.')
  }
  if (
    !['http:', 'https:'].includes(url.protocol) ||
    url.username || url.password || url.pathname !== '/' || url.search || url.hash
  ) {
    throw new Error('API_PROXY_TARGET must be an HTTP or HTTPS origin without credentials or a path.')
  }

  const proxy = {
    '^/api(?:/|$)': {
      target,
      changeOrigin: true,
      rewrite: (path: string) => path.replace(/^\/api(?=\/|$)/, ''),
    },
  }
  return {
    plugins: [react()],
    server: { proxy },
    preview: { proxy },
  }
})
