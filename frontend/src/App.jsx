import { useState } from 'react'
import { Building2, Check, ChevronRight, Fingerprint, Layers3, LockKeyhole, Mail, ShieldCheck, UsersRound } from 'lucide-react'
import Workspace from './Workspace.jsx'

const features = [
  { icon: UsersRound, title: 'One home for your people', text: 'Employee records, payroll, leave, and talent in a connected workspace.' },
  { icon: ShieldCheck, title: 'Designed for India', text: 'A foundation for local payroll and statutory workflows.' },
  { icon: Fingerprint, title: 'Company data stays scoped', text: 'Members see only the organizations they are authorized to access.' },
]

export default function App() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [signedIn, setSignedIn] = useState(Boolean(localStorage.getItem('mlvhr.access')))

  if (signedIn) return <Workspace onSignOut={() => { localStorage.removeItem('mlvhr.access'); localStorage.removeItem('mlvhr.refresh'); setSignedIn(false) }} />

  async function signIn(event) {
    event.preventDefault(); setBusy(true); setMessage('')
    try {
      const response = await fetch(`${import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')}/api/auth/token/`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password }),
      })
      if (!response.ok) throw new Error('Email or password was not recognized.')
      const tokens = await response.json()
      localStorage.setItem('mlvhr.access', tokens.access); localStorage.setItem('mlvhr.refresh', tokens.refresh)
      setSignedIn(true)
    } catch (error) { setMessage(error.message || 'Could not reach the MLVHR server.') }
    finally { setBusy(false) }
  }

  return <main className="min-h-screen bg-[#f5f7fb] lg:grid lg:grid-cols-[1.08fr_.92fr]">
    <section className="relative hidden overflow-hidden bg-[#111b39] px-12 py-10 text-white lg:flex lg:flex-col lg:justify-between xl:px-20">
      <div className="absolute -right-40 top-20 h-[560px] w-[560px] rounded-full border border-white/10" /><div className="absolute -right-16 top-44 h-[330px] w-[330px] rounded-full border border-white/10" />
      <a className="relative flex items-center gap-3 text-white no-underline" href="#"><span className="grid h-10 w-10 place-items-center rounded-xl bg-[#7ee0bc] text-[#10203c]"><Layers3 size={22}/></span><span className="text-xl font-bold tracking-tight">MLVHR</span></a>
      <div className="relative max-w-xl"><div className="mb-5 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1.5 text-xs text-slate-200"><span className="h-2 w-2 rounded-full bg-[#7ee0bc]"/>People operations, in one place</div><h1 className="text-5xl font-semibold leading-[1.12] tracking-tight xl:text-6xl">Build a better<br/><span className="text-[#7ee0bc]">workplace</span> from here.</h1><p className="mt-6 max-w-md text-base leading-7 text-slate-300">A unified workspace for the people who make your organization work.</p>
        <div className="mt-12 space-y-5">{features.map(({icon: Icon,title,text})=><div key={title} className="flex gap-4"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-white/10 text-[#7ee0bc]"><Icon size={19}/></span><div><h2 className="text-sm font-semibold">{title}</h2><p className="mt-1 text-sm leading-5 text-slate-400">{text}</p></div></div>)}</div>
      </div><p className="relative text-xs text-slate-500">MLVHR · Human resources, thoughtfully connected</p>
    </section>
    <section className="flex min-h-screen items-center justify-center px-5 py-12 sm:px-10"><div className="w-full max-w-[420px]"><a className="mb-12 flex items-center gap-2.5 text-[#15203d] no-underline lg:hidden" href="#"><span className="grid h-9 w-9 place-items-center rounded-xl bg-[#15203d] text-[#7ee0bc]"><Layers3 size={19}/></span><span className="text-lg font-bold">MLVHR</span></a>
      <div className="mb-8"><div className="mb-4 grid h-12 w-12 place-items-center rounded-2xl bg-[#e8f8f2] text-[#177a5d]"><Building2 size={23}/></div><p className="text-sm font-medium text-[#218267]">Welcome back</p><h2 className="mt-1 text-3xl font-semibold tracking-tight text-[#15203d]">Sign in to MLVHR</h2><p className="mt-2 text-sm leading-6 text-slate-500">Enter your work account details to continue.</p></div>
      <form className="space-y-5" onSubmit={signIn}><label className="block"><span className="mb-2 block text-sm font-medium text-slate-700">Work email</span><span className="flex h-12 items-center gap-3 rounded-xl border border-slate-200 bg-white px-3.5 focus-within:border-[#3f9e7e] focus-within:ring-4 focus-within:ring-[#3f9e7e]/10"><Mail size={18} className="text-slate-400"/><input className="w-full border-0 bg-transparent text-sm outline-none placeholder:text-slate-400" type="email" autoComplete="username" placeholder="you@company.com" value={email} onChange={e=>setEmail(e.target.value)} required/></span></label>
        <label className="block"><span className="mb-2 flex justify-between text-sm font-medium text-slate-700">Password <a className="font-medium text-[#218267] no-underline hover:underline" href="#forgot">Forgot password?</a></span><span className="flex h-12 items-center gap-3 rounded-xl border border-slate-200 bg-white px-3.5 focus-within:border-[#3f9e7e] focus-within:ring-4 focus-within:ring-[#3f9e7e]/10"><LockKeyhole size={18} className="text-slate-400"/><input className="w-full border-0 bg-transparent text-sm outline-none placeholder:text-slate-400" type="password" autoComplete="current-password" placeholder="Enter your password" value={password} onChange={e=>setPassword(e.target.value)} required/></span></label>
        <button disabled={busy} className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#172442] text-sm font-semibold text-white transition hover:bg-[#22345c] disabled:opacity-60">{busy?'Signing in…':<>Sign in <ChevronRight size={17}/></>}</button>
      </form>{message&&<p role="status" className="mt-4 rounded-lg bg-slate-100 px-3 py-2 text-sm text-slate-700">{message}</p>}<div className="mt-7 flex items-center justify-center gap-2 text-xs text-slate-400"><Check size={14} className="text-[#218267]"/>Secure access to your people workspace</div><p className="mt-12 text-center text-xs text-slate-400">Need access? Ask your company’s MLVHR administrator.</p>
    </div></section>
  </main>
}
