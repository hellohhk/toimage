import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

const LOCAL_HOSTS = new Set(['localhost', '127.0.0.1', '0.0.0.0', '::1'])

function validateProductionApiBaseUrl(rawValue: string) {
  const value = rawValue.trim().replace(/\/+$/, '')
  if (!value) {
    throw new Error('VITE_API_BASE_URL is required for production builds.')
  }

  let url: URL
  try {
    url = new URL(value)
  } catch {
    throw new Error('Admin production VITE_API_BASE_URL must be an absolute HTTPS URL.')
  }

  const hostname = url.hostname.toLowerCase()
  const isPlaceholder =
    value.toLowerCase().includes('yourdomain.com') || hostname.endsWith('.example.com')
  if (
    url.protocol !== 'https:' ||
    LOCAL_HOSTS.has(hostname) ||
    isPlaceholder ||
    value.includes('*') ||
    !url.pathname.replace(/\/+$/, '').endsWith('/v1')
  ) {
    throw new Error('Admin production VITE_API_BASE_URL must be an HTTPS production URL ending in /v1.')
  }
}

// https://vite.dev/config/
export default defineConfig(({ command, mode }) => {
  if (command === 'build') {
    const env = loadEnv(mode, '.', '')
    validateProductionApiBaseUrl(env.VITE_API_BASE_URL || '')
  }

  return {
    plugins: [react()],
  }
})
