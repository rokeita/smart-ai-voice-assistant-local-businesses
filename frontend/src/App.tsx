import { Link, Route, Routes, useLocation } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import Calls from './pages/Calls'
import Appointments from './pages/Appointments'
import KnowledgeBase from './pages/KnowledgeBase'
import Settings from './pages/Settings'

const NAV = [
  { to: '/', label: 'Dashboard' },
  { to: '/calls', label: 'Calls & Chats' },
  { to: '/appointments', label: 'Appointments' },
  { to: '/knowledge', label: 'Knowledge Base' },
  { to: '/settings', label: 'Settings' },
]

export default function App() {
  const { pathname } = useLocation()
  return (
    <div className="min-h-screen flex">
      <aside className="w-56 bg-slate-900 text-white p-4 shrink-0">
        <h1 className="text-lg font-bold mb-1">AI Receptionist</h1>
        <p className="text-xs text-slate-400 mb-6">for local businesses</p>
        <nav className="space-y-1">
          {NAV.map((n) => (
            <Link
              key={n.to}
              to={n.to}
              className={`block px-3 py-2 rounded text-sm ${
                pathname === n.to ? 'bg-slate-700' : 'hover:bg-slate-800'
              }`}
            >
              {n.label}
            </Link>
          ))}
        </nav>
      </aside>
      <main className="flex-1 p-6 max-w-5xl">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/calls" element={<Calls />} />
          <Route path="/appointments" element={<Appointments />} />
          <Route path="/knowledge" element={<KnowledgeBase />} />
          <Route path="/settings" element={<Settings />} />
        </Routes>
      </main>
    </div>
  )
}
