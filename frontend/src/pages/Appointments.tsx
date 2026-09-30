import { useEffect, useState } from 'react'
import { api } from '../api'

type Appt = {
  id: number
  customer_name: string
  customer_phone: string
  starts_at: string
  ends_at: string
  service: string
  status: string
}

const empty = { customer_name: '', customer_phone: '', starts_at: '', ends_at: '', service: '' }

export default function Appointments() {
  const [appts, setAppts] = useState<Appt[]>([])
  const [form, setForm] = useState(empty)
  const [error, setError] = useState('')

  const load = () => api.appointments().then(setAppts).catch(console.error)
  useEffect(load, [])

  const book = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await api.bookAppointment({
        ...form,
        starts_at: new Date(form.starts_at).toISOString(),
        ends_at: new Date(form.ends_at).toISOString(),
      })
      setForm(empty)
      load()
    } catch (err: any) {
      setError(err.message)
    }
  }

  const cancel = async (id: number) => {
    await api.cancelAppointment(id)
    load()
  }

  const field = 'border rounded px-3 py-2 text-sm w-full'

  return (
    <div>
      <h2 className="text-2xl font-bold mb-4">Appointments</h2>

      <form onSubmit={book} className="bg-white rounded-xl shadow p-4 mb-6 grid md:grid-cols-2 gap-3">
        <input className={field} placeholder="Customer name" value={form.customer_name}
          onChange={(e) => setForm({ ...form, customer_name: e.target.value })} required />
        <input className={field} placeholder="Phone (e.g. +233…)" value={form.customer_phone}
          onChange={(e) => setForm({ ...form, customer_phone: e.target.value })} />
        <input className={field} type="datetime-local" value={form.starts_at}
          onChange={(e) => setForm({ ...form, starts_at: e.target.value })} required />
        <input className={field} type="datetime-local" value={form.ends_at}
          onChange={(e) => setForm({ ...form, ends_at: e.target.value })} required />
        <input className={field} placeholder="Service" value={form.service}
          onChange={(e) => setForm({ ...form, service: e.target.value })} />
        <button className="bg-slate-900 text-white rounded px-4 py-2 text-sm md:col-span-2">
          Book appointment
        </button>
        {error && <p className="text-red-600 text-sm md:col-span-2">{error}</p>}
      </form>

      <div className="space-y-2">
        {appts.map((a) => (
          <div key={a.id} className="bg-white rounded-xl shadow p-4 flex justify-between items-center">
            <div className="text-sm">
              <p className="font-semibold">{a.customer_name} <span className="font-normal text-slate-500">· {a.service}</span></p>
              <p className="text-slate-500">
                {new Date(a.starts_at).toLocaleString()} → {new Date(a.ends_at).toLocaleTimeString()}
                {a.customer_phone && ` · ${a.customer_phone}`}
              </p>
            </div>
            <button onClick={() => cancel(a.id)} className="text-red-600 text-sm">Cancel</button>
          </div>
        ))}
        {appts.length === 0 && <p className="text-slate-500">No upcoming appointments.</p>}
      </div>
    </div>
  )
}
