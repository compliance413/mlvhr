import { useEffect, useState } from 'react'
import { CalendarDays, Clock3, Plus, RefreshCw, Send, ShieldCheck } from 'lucide-react'

const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
const tabs = [['records', 'Time records'], ['shifts', 'Shifts'], ['holidays', 'Holidays'], ['requests', 'Regularization']]

async function request(path, token, tenant, options = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant, ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers },
  })
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try { const body = await response.json(); message = body.detail || Object.values(body).flat().join(' ') || message } catch {}
    throw new Error(message)
  }
  return response.status === 204 ? null : response.json()
}

const inputClass = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100'
function SmallButton({ children, className = '', ...props }) { return <button {...props} className={`inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-[#172442] px-3 text-xs font-semibold text-white hover:bg-[#22345c] disabled:opacity-50 ${className}`}>{children}</button> }

export default function AttendancePanel({ token, tenant, canManage, role, employees, rows, onRefresh, onError }) {
  const [tab, setTab] = useState('records')
  const [shifts, setShifts] = useState([])
  const [assignments, setAssignments] = useState([])
  const [calendars, setCalendars] = useState([])
  const [holidays, setHolidays] = useState([])
  const [requests, setRequests] = useState([])
  const [saving, setSaving] = useState(false)
  const canDecide = ['hr_admin', 'payroll_admin', 'manager'].includes(role)

  async function refreshTab() {
    try {
      onError('')
      if (tab === 'shifts') {
        const [shiftRows, assignmentRows] = await Promise.all([
          request('/api/attendance/shifts/', token, tenant),
          request('/api/attendance/shift-assignments/', token, tenant),
        ])
        setShifts(shiftRows); setAssignments(assignmentRows)
      } else if (tab === 'holidays') {
        const [calendarRows, holidayRows] = await Promise.all([
          request('/api/attendance/holiday-calendars/', token, tenant),
          request('/api/attendance/holidays/', token, tenant),
        ])
        setCalendars(calendarRows); setHolidays(holidayRows)
      } else if (tab === 'requests') setRequests(await request('/api/attendance/regularizations/', token, tenant))
    } catch (error) { onError(error.message) }
  }

  useEffect(() => { refreshTab() }, [tab, token, tenant])

  async function submit(event, path, onDone = refreshTab) {
    event.preventDefault(); const form = event.currentTarget; setSaving(true); onError('')
    const values = Object.fromEntries(new FormData(form).entries())
    Object.keys(values).forEach(key => { if (values[key] === '') delete values[key] })
    try { await request(path, token, tenant, { method: 'POST', body: JSON.stringify(values) }); form.reset(); await onDone() }
    catch (error) { onError(error.message) } finally { setSaving(false) }
  }

  async function punch(action) {
    setSaving(true); onError('')
    try { await request(`/api/attendance/records/${action}/`, token, tenant, { method: 'POST', body: JSON.stringify({}) }); await onRefresh() }
    catch (error) { onError(error.message) } finally { setSaving(false) }
  }

  async function decide(id, decision) {
    setSaving(true); onError('')
    try { await request(`/api/attendance/regularizations/${id}/decide/`, token, tenant, { method: 'POST', body: JSON.stringify({ decision }) }); await refreshTab() }
    catch (error) { onError(error.message) } finally { setSaving(false) }
  }

  const totalOvertime = rows.reduce((sum, row) => sum + row.overtime_minutes, 0)
  return <div className="min-w-[720px]">
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
      <nav className="flex flex-wrap gap-1">{tabs.map(([key, label]) => <button key={key} onClick={() => setTab(key)} className={`rounded-lg px-3 py-2 text-xs font-semibold ${tab === key ? 'bg-emerald-50 text-emerald-800' : 'text-slate-500 hover:bg-slate-50'}`}>{label}</button>)}</nav>
      {tab === 'records' && <div className="flex gap-2"><SmallButton disabled={saving} onClick={() => punch('check-in')}><Clock3 size={14}/>Check in</SmallButton><button disabled={saving} onClick={() => punch('check-out')} className="h-9 rounded-lg border border-slate-200 px-3 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50">Check out</button><button title="Refresh records" onClick={onRefresh} className="grid h-9 w-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"><RefreshCw size={15}/></button></div>}
    </div>
    {tab === 'records' && <div><div className="flex flex-wrap gap-5 border-b border-slate-100 px-5 py-3 text-xs text-slate-500"><span><b className="text-slate-800">{rows.length}</b> records</span><span><b className="text-slate-800">{Math.floor(totalOvertime / 60)}h {totalOvertime % 60}m</b> overtime</span></div><div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500"><tr>{['Date', 'Employee', 'Department', 'Check in', 'Check out', 'Worked', 'Overtime', 'Status'].map(label => <th key={label} className="px-4 py-3">{label}</th>)}</tr></thead><tbody className="divide-y divide-slate-100">{rows.map(row => <tr key={row.id}><td className="px-4 py-3">{row.work_date}</td><td className="px-4 py-3 font-medium">{row.employee_name}</td><td className="px-4 py-3 text-slate-500">{row.department_name || '—'}</td><td className="px-4 py-3">{row.check_in_at ? new Date(row.check_in_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—'}</td><td className="px-4 py-3">{row.check_out_at ? new Date(row.check_out_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—'}</td><td className="px-4 py-3">{Math.floor(row.worked_minutes / 60)}h {row.worked_minutes % 60}m</td><td className="px-4 py-3">{row.overtime_minutes ? `${Math.floor(row.overtime_minutes / 60)}h ${row.overtime_minutes % 60}m` : '—'}</td><td className="px-4 py-3"><span className="rounded-full bg-slate-100 px-2 py-1 text-xs capitalize text-slate-600">{row.status.replace('_', ' ')}</span></td></tr>)}</tbody></table>{!rows.length && <Empty icon={Clock3} title="No attendance records" text="Check in to create today's first record, or request a correction."/>}</div></div>}
    {tab === 'shifts' && <div className="space-y-6 p-5">
      {canManage && <div className="grid gap-6 lg:grid-cols-2"><form onSubmit={event => submit(event, '/api/attendance/shifts/')} className="rounded-xl border border-slate-200 p-4"><h3 className="mb-3 text-sm font-semibold">Create shift</h3><div className="grid grid-cols-2 gap-3"><input name="name" className={inputClass} placeholder="Shift name" required/><input name="code" className={inputClass} placeholder="Code" required/><label className="text-xs text-slate-500">Starts<input name="start_time" type="time" className={`${inputClass} mt-1`} required/></label><label className="text-xs text-slate-500">Ends<input name="end_time" type="time" className={`${inputClass} mt-1`} required/></label><label className="text-xs text-slate-500">Break (minutes)<input name="break_minutes" type="number" min="0" defaultValue="30" className={`${inputClass} mt-1`}/></label><label className="text-xs text-slate-500">Grace (minutes)<input name="grace_minutes" type="number" min="0" defaultValue="5" className={`${inputClass} mt-1`}/></label></div><SmallButton className="mt-3" disabled={saving}><Plus size={14}/>Save shift</SmallButton></form>
        <form onSubmit={event => submit(event, '/api/attendance/shift-assignments/')} className="rounded-xl border border-slate-200 p-4"><h3 className="mb-3 text-sm font-semibold">Assign a shift</h3><div className="grid gap-3"><select name="employee" className={inputClass} required><option value="">Select employee</option>{employees.map(employee => <option key={employee.id} value={employee.id}>{employee.legal_name} · {employee.employee_number}</option>)}</select><select name="shift" className={inputClass} required><option value="">Select shift</option>{shifts.map(shift => <option key={shift.id} value={shift.id}>{shift.name} ({shift.code})</option>)}</select><label className="text-xs text-slate-500">Effective from<input name="effective_from" type="date" className={`${inputClass} mt-1`} required/></label><label className="text-xs text-slate-500">Effective to (optional)<input name="effective_to" type="date" className={`${inputClass} mt-1`}/></label></div><SmallButton className="mt-3" disabled={saving}><Plus size={14}/>Assign</SmallButton></form></div>}
      <div><h3 className="mb-2 text-sm font-semibold">Shift assignments</h3><table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs text-slate-500"><tr>{['Employee', 'Shift', 'Effective from', 'Effective to'].map(x => <th key={x} className="px-3 py-2">{x}</th>)}</tr></thead><tbody className="divide-y divide-slate-100">{assignments.map(item => <tr key={item.id}><td className="px-3 py-2">{item.employee_name} · {item.employee_number}</td><td className="px-3 py-2">{item.shift_name}</td><td className="px-3 py-2">{item.effective_from}</td><td className="px-3 py-2">{item.effective_to || 'Ongoing'}</td></tr>)}</tbody></table>{!assignments.length && <p className="py-4 text-sm text-slate-500">No shift assignments yet.</p>}</div>
    </div>}
    {tab === 'holidays' && <div className="space-y-6 p-5">{canManage && <div className="grid gap-6 lg:grid-cols-2"><form onSubmit={event => submit(event, '/api/attendance/holiday-calendars/')} className="rounded-xl border border-slate-200 p-4"><h3 className="mb-3 text-sm font-semibold">Create holiday calendar</h3><input name="name" className={inputClass} placeholder="e.g. India public holidays" required/><SmallButton className="mt-3" disabled={saving}><Plus size={14}/>Save calendar</SmallButton></form><form onSubmit={event => submit(event, '/api/attendance/holidays/')} className="rounded-xl border border-slate-200 p-4"><h3 className="mb-3 text-sm font-semibold">Add holiday</h3><div className="grid gap-3"><select name="calendar" className={inputClass} required><option value="">Select calendar</option>{calendars.map(calendar => <option key={calendar.id} value={calendar.id}>{calendar.name}</option>)}</select><input name="name" className={inputClass} placeholder="Holiday name" required/><input name="holiday_date" type="date" className={inputClass} required/><label className="flex items-center gap-2 text-xs text-slate-600"><input name="optional" type="checkbox" value="true"/>Optional holiday</label></div><SmallButton className="mt-3" disabled={saving}><Plus size={14}/>Add holiday</SmallButton></form></div>}
      <div className="grid gap-6 lg:grid-cols-2"><div><h3 className="mb-2 text-sm font-semibold">Calendars</h3>{calendars.map(calendar => <div key={calendar.id} className="mb-2 rounded-xl border border-slate-200 p-3"><p className="text-sm font-medium">{calendar.name}</p><p className="mt-1 text-xs text-slate-500">{calendar.location_name || 'Company-wide'}</p></div>)}{!calendars.length&&<p className="text-sm text-slate-500">No calendars created.</p>}</div><div><h3 className="mb-2 text-sm font-semibold">Holidays</h3>{holidays.map(holiday => <div key={holiday.id} className="mb-2 flex items-center justify-between rounded-xl border border-slate-200 p-3"><div><p className="text-sm font-medium">{holiday.name}</p><p className="mt-1 text-xs text-slate-500">{holiday.calendar_name}</p></div><span className="text-sm text-slate-600">{holiday.holiday_date}</span></div>)}{!holidays.length&&<p className="text-sm text-slate-500">No holidays configured.</p>}</div></div>
    </div>}
    {tab === 'requests' && <div className="space-y-5 p-5">
      <div className="flex items-center gap-2 rounded-xl bg-emerald-50 p-3 text-xs text-emerald-900"><ShieldCheck size={16}/>Requests are reviewed by the employee's manager or a company administrator.</div>
      <form onSubmit={event => submit(event, '/api/attendance/regularizations/')} className="grid gap-3 rounded-xl border border-slate-200 p-4 sm:grid-cols-2"><h3 className="text-sm font-semibold sm:col-span-2">Request attendance correction</h3><label className="text-xs text-slate-500">Work date<input name="work_date" type="date" className={`${inputClass} mt-1`} required/></label><label className="text-xs text-slate-500">Reason<input name="reason" className={`${inputClass} mt-1`} maxLength="500" placeholder="Explain the missed or incorrect punch" required/></label><label className="text-xs text-slate-500">Correct check-in<input name="requested_check_in" type="datetime-local" className={`${inputClass} mt-1`} required/></label><label className="text-xs text-slate-500">Correct check-out<input name="requested_check_out" type="datetime-local" className={`${inputClass} mt-1`} required/></label><div className="sm:col-span-2"><SmallButton disabled={saving}><Send size={14}/>Submit request</SmallButton></div></form>
      <div><h3 className="mb-2 text-sm font-semibold">Requests</h3>{requests.map(item => <div key={item.id} className="mb-2 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-4"><div><p className="text-sm font-semibold">{item.employee_name} · {item.work_date}</p><p className="mt-1 text-xs text-slate-500">{new Date(item.requested_check_in).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} to {new Date(item.requested_check_out).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} · {item.reason}</p>{item.decision_note&&<p className="mt-1 text-xs text-slate-500">Decision: {item.decision_note}</p>}</div><div className="flex items-center gap-2"><span className={`rounded-full px-2.5 py-1 text-xs capitalize ${item.status==='approved'?'bg-emerald-50 text-emerald-800':item.status==='rejected'?'bg-rose-50 text-rose-700':'bg-amber-50 text-amber-800'}`}>{item.status}</span>{canDecide&&item.status==='pending'&&<><button disabled={saving} onClick={()=>decide(item.id,'approve')} className="h-8 rounded-lg bg-emerald-700 px-3 text-xs font-semibold text-white">Approve</button><button disabled={saving} onClick={()=>decide(item.id,'reject')} className="h-8 rounded-lg border border-slate-200 px-3 text-xs font-semibold text-slate-600">Reject</button></>}</div></div>)}{!requests.length&&<Empty icon={CalendarDays} title="No regularization requests" text="Requests from you and your reports will appear here."/>}</div>
    </div>}
  </div>
}

function Empty({ icon: Icon, title, text }) { return <div className="p-10 text-center"><span className="mx-auto grid h-11 w-11 place-items-center rounded-xl bg-slate-50 text-slate-400"><Icon size={19}/></span><p className="mt-3 text-sm font-medium text-slate-700">{title}</p><p className="mt-1 text-xs text-slate-500">{text}</p></div> }
