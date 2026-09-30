import { useEffect, useState } from 'react'
import { api } from '../api'

type Stats = {
  total_calls: number
  voice_calls: number
  whatsapp_chats: number
  upcoming_appointments: number
  appointments_today: number
  customers: number
  knowledge_items: number
  integrations: Record<string, boolean>
}

function Card({ title, value }: { title: string; value: React.ReactNode }) {
  return (
    <div className="bg-white rounded-xl shadow p-4">
      <p className="text-xs text-slate-500 uppercase">{title}</p>
      <p className="text-2xl font-bold mt-1">{value}</p>
    </div>
  )
}

export default function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.stats().then(setStats).catch((e) => setError(e.message))
  }, [])

  if (error)
    return (
      <p className="text-red-600">
        Couldn't reach the backend at {import.meta.env.VITE_API_URL ?? 'http://localhost:8000'}.{' '}
        {error}
      </p>
    )
  if (!stats) return <p>Loading…</p>

  return (
    <div>
      <h2 className="text-2xl font-bold mb-4">Dashboard</h2>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <Card title="Total conversations" value={stats.total_calls} />
        <Card title="Voice calls" value={stats.voice_calls} />
        <Card title="WhatsApp chats" value={stats.whatsapp_chats} />
        <Card title="Appointments today" value={stats.appointments_today} />
        <Card title="Upcoming bookings" value={stats.upcoming_appointments} />
        <Card title="Customers" value={stats.customers} />
        <Card title="Knowledge items" value={stats.knowledge_items} />
      </div>
      <h3 className="font-semibold mb-2">Integrations</h3>
      <div className="bg-white rounded-xl shadow p-4 grid grid-cols-2 md:grid-cols-4 gap-2 text-sm">
        {Object.entries(stats.integrations).map(([k, v]) => (
          <div key={k} className="flex items-center gap-2">
            <span>{v ? '🟢' : '⚪'}</span>
            <span className="capitalize">{k.replace('_', ' ')}</span>
          </div>
        ))}
      </div>
      <p className="text-xs text-slate-500 mt-4">
        Grey dots mean that integration has no API key in <code>.env</code> yet — the app
        still runs, the assistant just falls back to safe scripted replies.
      </p>
    </div>
  )
}
