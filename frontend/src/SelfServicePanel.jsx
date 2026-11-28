import { useEffect, useState } from 'react'
import { CalendarDays, Clock3, FileDown, FileText, Leaf, Send, ShieldCheck, UserRound } from 'lucide-react'

const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
const input = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100'

async function call(path, token, tenant, options = {}) {
  const response = await fetch(`${API}${path}`, { ...options, headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant, ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers } })
  if (!response.ok) { let message = `Request failed (${response.status})`; try { const body = await response.json(); message = body.detail || Object.values(body).flat().join(' ') || message } catch {}; throw new Error(message) }
  return response.status === 204 ? null : response.json()
}

export default function SelfServicePanel({ token, tenant, role, onError, onSection }) {
  const isAdmin = ['hr_admin', 'payroll_admin'].includes(role)
  const [profile, setProfile] = useState(null)
  const [slips, setSlips] = useState([])
  const [balances, setBalances] = useState([])
  const [records, setRecords] = useState([])
  const [documents, setDocuments] = useState([])
  const [requests, setRequests] = useState([])
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')

  async function refresh() {
    try {
      onError(''); setMessage('')
      const canSeePayroll = ['hr_admin', 'payroll_admin', 'employee'].includes(role)
      const canSeeTimeLeave = role !== 'recruiter'
      const [me, employees, pay, leave, attendance, changes] = await Promise.all([
        call('/api/auth/me/', token), call('/api/organization/employees/', token, tenant),
        canSeePayroll ? call('/api/payroll/payslips/', token, tenant) : Promise.resolve([]), canSeeTimeLeave ? call('/api/leave/balances/', token, tenant) : Promise.resolve([]),
        canSeeTimeLeave ? call('/api/attendance/records/', token, tenant) : Promise.resolve([]), call('/api/organization/profile-change-requests/', token, tenant),
      ])
      const own = employees.find(employee => employee.user_email === me.email)
      setProfile(own || null); setSlips(pay.filter(item => !own || item.employee_id === own.id)); setBalances(leave.filter(item => !own || item.employee === own.id)); setRecords(attendance.filter(item => !own || item.employee === own.id)); setRequests(changes)
      if (own) setDocuments(await call(`/api/organization/employees/${own.id}/documents/`, token, tenant))
    } catch (error) { onError(error.message) }
  }
  useEffect(() => { refresh() }, [tenant, token])

  async function submit(event) {
    event.preventDefault(); const form = event.currentTarget; setSaving(true); onError(''); setMessage('')
    const values = Object.fromEntries(new FormData(form).entries())
    const fields = ['preferred_name', 'work_email', 'phone', 'address', 'date_of_birth']
    const changes = Object.fromEntries(fields.filter(key => String(values[key]) !== String(profile?.[key] ?? '')).map(key => [key, key === 'date_of_birth' && !values[key] ? null : values[key]]))
    const reason = values.reason
    if (!Object.keys(changes).length) { setMessage('Your profile already matches these values.'); setSaving(false); return }
    try {
      await call('/api/organization/profile-change-requests/', token, tenant, { method: 'POST', body: JSON.stringify({ requested_changes: changes, reason }) })
      form.reset(); await refresh(); setMessage('Your profile change request was sent to HR.')
    } catch (error) { onError(error.message) } finally { setSaving(false) }
  }

  async function decide(id, decision) {
    setSaving(true); onError('')
    try { await call(`/api/organization/profile-change-requests/${id}/decide/`, token, tenant, { method: 'POST', body: JSON.stringify({ decision }) }); await refresh() }
    catch (error) { onError(error.message) } finally { setSaving(false) }
  }

  async function download(path, name) {
    try {
      const response = await fetch(`${API}${path}`, { headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant } })
      if (!response.ok) throw new Error('Download failed.')
      const url = URL.createObjectURL(await response.blob()); const anchor = document.createElement('a'); anchor.href = url; anchor.download = name; anchor.click(); URL.revokeObjectURL(url)
    } catch (error) { onError(error.message) }
  }

  return <div className="space-y-5 p-4 sm:p-6">
    <div className="grid gap-3 sm:grid-cols-3">
      <button onClick={() => onSection('attendance')} className="flex items-center gap-3 rounded-xl border border-slate-200 p-4 text-left hover:bg-slate-50"><Clock3 className="text-emerald-700"/><span><b className="block text-sm">Attendance</b><small className="text-slate-500">Check in, records and corrections</small></span></button>
      <button onClick={() => onSection('leave')} className="flex items-center gap-3 rounded-xl border border-slate-200 p-4 text-left hover:bg-slate-50"><Leaf className="text-emerald-700"/><span><b className="block text-sm">Leave</b><small className="text-slate-500">Requests and balances</small></span></button>
      <button onClick={() => onSection('payroll')} className="flex items-center gap-3 rounded-xl border border-slate-200 p-4 text-left hover:bg-slate-50"><FileText className="text-emerald-700"/><span><b className="block text-sm">Payroll</b><small className="text-slate-500">Payslips and tax declarations</small></span></button>
    </div>
    <div className="grid gap-5 xl:grid-cols-2">
      <section className="rounded-xl border border-slate-200 p-4"><h2 className="flex items-center gap-2 font-semibold"><UserRound size={18}/>Profile updates</h2>
        {!profile ? <p className="mt-3 text-sm text-slate-500">No employee profile is linked to your account yet.</p> : <><p className="mt-1 text-xs text-slate-500">Changes are sent to HR for review. Employment and pay details remain managed by HR.</p>
          <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-2"><label className="text-xs font-medium text-slate-600">Preferred name<input name="preferred_name" defaultValue={profile.preferred_name} className={`${input} mt-1`}/></label><label className="text-xs font-medium text-slate-600">Work email<input name="work_email" type="email" defaultValue={profile.work_email} className={`${input} mt-1`}/></label><label className="text-xs font-medium text-slate-600">Phone<input name="phone" defaultValue={profile.phone} className={`${input} mt-1`}/></label><label className="text-xs font-medium text-slate-600">Date of birth<input name="date_of_birth" type="date" defaultValue={profile.date_of_birth || ''} className={`${input} mt-1`}/></label><label className="text-xs font-medium text-slate-600 sm:col-span-2">Address<textarea name="address" defaultValue={profile.address} className="mt-1 min-h-20 w-full rounded-lg border border-slate-200 p-3 text-sm"/></label><label className="text-xs font-medium text-slate-600 sm:col-span-2">Reason<input name="reason" className={`${input} mt-1`} placeholder="Optional note for HR"/></label><button disabled={saving} className="flex h-9 items-center justify-center gap-2 rounded-lg bg-[#172442] px-3 text-xs font-semibold text-white disabled:opacity-50 sm:col-span-2"><Send size={14}/>Submit profile change</button></form></>}
        {message && <p role="status" className="mt-3 text-sm text-emerald-700">{message}</p>}
      </section>
      <section className="rounded-xl border border-slate-200 p-4"><h2 className="flex items-center gap-2 font-semibold"><CalendarDays size={18}/>My overview</h2><p className="mt-3 text-xs font-semibold uppercase tracking-wide text-slate-400">Recent attendance</p><div className="mt-2 space-y-2">{records.slice(0, 4).map(row=><p key={row.id} className="flex justify-between rounded-lg bg-slate-50 p-2 text-xs"><span>{row.work_date}</span><span className="capitalize">{row.status?.replace('_', ' ') || 'Recorded'}</span></p>)}{!records.length && <p className="text-sm text-slate-500">No attendance records yet.</p>}</div><p className="mt-4 text-xs font-semibold uppercase tracking-wide text-slate-400">Leave balances</p><div className="mt-2 space-y-2">{balances.slice(0, 4).map(row=><p key={row.id} className="flex justify-between rounded-lg bg-slate-50 p-2 text-xs"><span>{row.leave_type_name || row.leave_type_code}</span><span>{row.available_days} days</span></p>)}{!balances.length && <p className="text-sm text-slate-500">No leave balances to show.</p>}</div></section>
    </div>
    <div className="grid gap-5 xl:grid-cols-2">
      <section className="rounded-xl border border-slate-200 p-4"><h2 className="font-semibold">Payslips and letters</h2><div className="mt-3 space-y-2">{slips.map(slip=><div key={slip.id} className="flex items-center justify-between rounded-lg bg-slate-50 p-3"><span className="text-sm">{slip.period_name || slip.period || 'Payslip'}</span><button onClick={() => download(`/api/payroll/payslips/${slip.id}/download/`, `MLVHR-payslip-${slip.id}.pdf`)} className="text-xs font-semibold text-emerald-800"><FileDown className="mr-1 inline" size={14}/>Download</button></div>)}{!slips.length&&<p className="text-sm text-slate-500">No payslips have been issued.</p>}{documents.map(doc=><button key={doc.id} onClick={() => download(`/api/organization/employees/${profile.id}/documents/${doc.id}/download/`, doc.display_name)} className="flex w-full items-center gap-2 rounded-lg border border-slate-100 p-3 text-left text-sm hover:bg-slate-50"><FileText size={15} className="text-emerald-700"/>{doc.display_name}</button>)}</div><p className="mt-3 text-xs text-slate-500">Employee-visible letters and documents appear here.</p></section>
      <section className="rounded-xl border border-slate-200 p-4"><h2 className="flex items-center gap-2 font-semibold"><ShieldCheck size={18}/>Profile change requests</h2><div className="mt-3 space-y-2">{requests.map(row=><div key={row.id} className="rounded-lg bg-slate-50 p-3"><div className="flex justify-between text-sm"><b>{isAdmin ? `${row.employee_name} · ${row.employee_number}` : 'Your request'}</b><span className="capitalize text-slate-500">{row.status}</span></div><p className="mt-1 text-xs text-slate-600">{Object.keys(row.requested_changes).join(', ')}{row.reason ? ` · ${row.reason}` : ''}</p>{row.review_note&&<p className="mt-1 text-xs text-slate-500">HR: {row.review_note}</p>}{isAdmin&&row.status==='pending'&&<div className="mt-2 flex gap-2"><button disabled={saving} onClick={()=>decide(row.id,'approve')} className="rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white">Approve</button><button disabled={saving} onClick={()=>decide(row.id,'reject')} className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-semibold">Reject</button></div>}</div>)}{!requests.length&&<p className="text-sm text-slate-500">No profile change requests.</p>}</div></section>
    </div>
  </div>
}
