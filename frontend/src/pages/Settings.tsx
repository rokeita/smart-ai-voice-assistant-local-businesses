import { useEffect, useState } from 'react'
import { api } from '../api'

export default function Settings() {
  const [form, setForm] = useState({ name: '', phone: '', hours: '', greeting: '', language: 'en' })
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    api.getProfile().then(setForm).catch(console.error)
  }, [])

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    await api.updateProfile(form)
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
  }

  const field = 'border rounded px-3 py-2 text-sm w-full'

  return (
    <div>
      <h2 className="text-2xl font-bold mb-4">Business Settings</h2>
      <form onSubmit={save} className="bg-white rounded-xl shadow p-4 space-y-3 max-w-xl">
        <label className="block text-sm">
          <span className="text-slate-500">Business name</span>
          <input className={field} value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </label>
        <label className="block text-sm">
          <span className="text-slate-500">Phone</span>
          <input className={field} value={form.phone}
            onChange={(e) => setForm({ ...form, phone: e.target.value })} />
        </label>
        <label className="block text-sm">
          <span className="text-slate-500">Opening hours</span>
          <input className={field} value={form.hours}
            onChange={(e) => setForm({ ...form, hours: e.target.value })} />
        </label>
        <label className="block text-sm">
          <span className="text-slate-500">Phone greeting</span>
          <textarea className={field} rows={2} value={form.greeting}
            onChange={(e) => setForm({ ...form, greeting: e.target.value })} />
        </label>
        <label className="block text-sm">
          <span className="text-slate-500">Language</span>
          <select className={field} value={form.language}
            onChange={(e) => setForm({ ...form, language: e.target.value })}>
            <option value="en">English</option>
            <option value="tw">Twi (roadmap)</option>
            <option value="fat">Fante (roadmap)</option>
          </select>
        </label>
        <button className="bg-slate-900 text-white rounded px-4 py-2 text-sm">Save</button>
        {saved && <span className="text-green-600 text-sm ml-2">Saved ✓</span>}
      </form>
      <p className="text-xs text-slate-500 mt-4 max-w-xl">
        API keys (OpenAI, Twilio, WhatsApp, Google) live in the backend <code>.env</code> —
        never in the frontend.
      </p>
    </div>
  )
}
