import { apiRequest } from './client'

export interface SessionUser {
  username: string
  role: 'operator' | 'viewer'
}

export const getSession = () => apiRequest<SessionUser>('/auth/session')
export const signIn = (username: string, password: string) =>
  apiRequest<SessionUser>('/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) })
export const signOut = () => apiRequest<{ status: string }>('/auth/logout', { method: 'POST' })
