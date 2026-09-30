const BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

async function req(path: string, init?: RequestInit) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `Request failed: ${res.status}`)
  }
  return res.json()
}

export const api = {
  stats: () => req('/dashboard/stats'),
  recentCalls: (limit = 20) => req(`/dashboard/recent-calls?limit=${limit}`),
  getProfile: () => req('/dashboard/profile'),
  updateProfile: (data: object) =>
    req('/dashboard/profile', { method: 'PUT', body: JSON.stringify(data) }),
  appointments: (upcomingOnly = true) =>
    req(`/appointments?upcoming_only=${upcomingOnly}`),
  bookAppointment: (data: object) =>
    req('/appointments/book', { method: 'POST', body: JSON.stringify(data) }),
  cancelAppointment: (id: number) =>
    req(`/appointments/${id}/cancel`, { method: 'POST' }),
  knowledge: () => req('/knowledge'),
  addKnowledge: (data: object) =>
    req('/knowledge', { method: 'POST', body: JSON.stringify(data) }),
  deleteKnowledge: (id: number) => req(`/knowledge/${id}`, { method: 'DELETE' }),
}
