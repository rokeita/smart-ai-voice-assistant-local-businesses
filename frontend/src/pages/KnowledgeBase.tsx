import { useEffect, useState } from 'react'
import { api } from '../api'

type Item = { id: number; question: string; answer: string; category: string }

export default function KnowledgeBase() {
  const [items, setItems] = useState<Item[]>([])
  const [form, setForm] = useState({ question: '', answer: '', category: 'general' })

  const load = () => api.knowledge().then(setItems).catch(console.error)
  useEffect(load, [])

  const add = async (e: React.FormEvent) => {
    e.preventDefault()
    await api.addKnowledge(form)
    setForm({ question: '', answer: '', category: 'general' })
    load()
  }

  const field = 'border rounded px-3 py-2 text-sm w-full'

  return (
    <div>
      <h2 className="text-2xl font-bold mb-4">Knowledge Base</h2>
      <p className="text-sm text-slate-500 mb-4">
        Everything the assistant knows about the business — hours, prices, services,
        policies. It answers from these entries and never invents facts.
      </p>

      <form onSubmit={add} className="bg-white rounded-xl shadow p-4 mb-6 space-y-3">
        <input className={field} placeholder="Question (e.g. What are your opening hours?)"
          value={form.question} onChange={(e) => setForm({ ...form, question: e.target.value })} required />
        <textarea className={field} rows={3} placeholder="Answer"
          value={form.answer} onChange={(e) => setForm({ ...form, answer: e.target.value })} required />
        <div className="flex gap-3">
          <input className={field} placeholder="Category" value={form.category}
            onChange={(e) => setForm({ ...form, category: e.target.value })} />
          <button className="bg-slate-900 text-white rounded px-4 py-2 text-sm shrink-0">Add</button>
        </div>
      </form>

      <div className="space-y-2">
        {items.map((i) => (
          <div key={i.id} className="bg-white rounded-xl shadow p-4">
            <div className="flex justify-between">
              <p className="font-semibold text-sm">{i.question}</p>
              <button onClick={() => api.deleteKnowledge(i.id).then(load)}
                className="text-red-600 text-sm ml-4 shrink-0">Delete</button>
            </div>
            <p className="text-sm text-slate-600 mt-1">{i.answer}</p>
            <p className="text-xs text-slate-400 mt-1">{i.category}</p>
          </div>
        ))}
        {items.length === 0 && <p className="text-slate-500">Nothing here yet — add the business's FAQs above.</p>}
      </div>
    </div>
  )
}
