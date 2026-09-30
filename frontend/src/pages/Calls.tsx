import { useEffect, useState } from 'react'
import { api } from '../api'

type Call = {
  id: number
  channel: string
  caller: string
  summary: string
  duration_seconds: number
  created_at: string
}

export default function Calls() {
  const [calls, setCalls] = useState<Call[]>([])

  useEffect(() => {
    api.recentCalls().then(setCalls).catch(console.error)
  }, [])

  return (
    <div>
      <h2 className="text-2xl font-bold mb-4">Calls & Chats</h2>
      {calls.length === 0 && <p className="text-slate-500">No conversations yet.</p>}
      <div className="space-y-3">
        {calls.map((c) => (
          <div key={c.id} className="bg-white rounded-xl shadow p-4">
            <div className="flex justify-between text-sm mb-1">
              <span className="font-semibold">
                {c.channel === 'voice' ? '📞' : '💬'} {c.caller || 'Unknown caller'}
              </span>
              <span className="text-slate-500">
                {new Date(c.created_at).toLocaleString()}
                {c.duration_seconds > 0 && ` · ${c.duration_seconds}s`}
              </span>
            </div>
            <p className="text-sm text-slate-700">{c.summary || '—'}</p>
          </div>
        ))}
      </div>
    </div>
  )
}
