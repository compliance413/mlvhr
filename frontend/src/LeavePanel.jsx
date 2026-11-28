import { useEffect, useState } from 'react'
import { CalendarDays, Check, Leaf, Plus, RefreshCw, Send, Settings2, Wallet } from 'lucide-react'

const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
const tabs = [['requests', 'Requests'], ['balances', 'Balances'], ['setup', 'Policies & setup']]
const inputClass = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100'
async function call(path, token, tenant, options = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant, ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers },
  })
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try { const data = await response.json(); message = data.detail || Object.values(data).flat().join(' ') || message } catch {}
    throw new Error(message)
  }
  return response.status === 204 ? null : response.json()
}
function Btn({ children, className = '', ...props }) { return <button {...props} className={`inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-[#172442] px-3 text-xs font-semibold text-white hover:bg-[#22345c] disabled:opacity-50 ${className}`}>{children}</button> }
function Blank({ icon: Icon, title, text }) { return <div className="p-10 text-center"><span className="mx-auto grid h-11 w-11 place-items-center rounded-xl bg-slate-50 text-slate-400"><Icon size={19}/></span><p className="mt-3 text-sm font-medium text-slate-700">{title}</p><p className="mt-1 text-xs text-slate-500">{text}</p></div> }

export default function LeavePanel({ token, tenant, role, canManage, employees, balances, onRefresh, onError }) {
  const [tab, setTab] = useState('requests')
  const [types, setTypes] = useState([])
  const [policies, setPolicies] = useState([])
  const [entitlements, setEntitlements] = useState([])
  const [assignments, setAssignments] = useState([])
  const [requests, setRequests] = useState([])
  const [documents, setDocuments] = useState([])
  const [selfId, setSelfId] = useState('')
  const [saving, setSaving] = useState(false)
  const [accrualMessage, setAccrualMessage] = useState('')
  const canDecide = ['hr_admin', 'payroll_admin', 'manager'].includes(role)

  async function refreshTab() {
    try {
      onError('')
      if (tab === 'requests') {
        const [requestRows, typeRows, profile] = await Promise.all([
          call('/api/leave/requests/', token, tenant),
          call('/api/leave/types/', token, tenant),
          call('/api/auth/me/', token),
        ])
        setRequests(requestRows); setTypes(typeRows.filter(item => item.active))
        const ownProfile = await call('/api/organization/employees/', token, tenant)
        const self = ownProfile.find(employee => employee.user_email === profile.email)
        if (self) { setSelfId(self.id); setDocuments(await call(`/api/organization/employees/${self.id}/documents/`, token, tenant)) }
      } else if (tab === 'setup') {
        const [typeRows, policyRows, entitlementRows, assignmentRows] = await Promise.all([
          call('/api/leave/types/', token, tenant), call('/api/leave/policies/', token, tenant),
          call('/api/leave/entitlements/', token, tenant), call('/api/leave/assignments/', token, tenant),
        ])
        setTypes(typeRows); setPolicies(policyRows); setEntitlements(entitlementRows); setAssignments(assignmentRows)
      }
    } catch (error) { onError(error.message) }
  }

  useEffect(() => { refreshTab() }, [tab, token, tenant])

  async function submit(event, path, after = refreshTab) {
    event.preventDefault(); const form = event.currentTarget; setSaving(true); onError('')
    const values = Object.fromEntries(new FormData(form).entries())
    for (const key of Object.keys(values)) if (values[key] === '') delete values[key]
    if (values.working_days) values.working_days = values.working_days.split(',').map(value => Number(value.trim())).filter(value => Number.isInteger(value))
    for (const key of ['negative_allowed', 'paid', 'requires_document', 'active', 'optional']) if (values[key] === 'on' || values[key] === 'true') values[key] = true
    try { await call(path, token, tenant, { method: 'POST', body: JSON.stringify(values) }); form.reset(); await after() }
    catch (error) { onError(error.message) } finally { setSaving(false) }
  }

  async function decide(id, decision) {
    setSaving(true); onError('')
    try { await call(`/api/leave/requests/${id}/decide/`, token, tenant, { method: 'POST', body: JSON.stringify({ decision }) }); await refreshTab(); await onRefresh() }
    catch (error) { onError(error.message) } finally { setSaving(false) }
  }

  async function cancel(id) {
    setSaving(true); onError('')
    try { await call(`/api/leave/requests/${id}/cancel/`, token, tenant, { method: 'POST', body: JSON.stringify({}) }); await refreshTab() }
    catch (error) { onError(error.message) } finally { setSaving(false) }
  }

  async function runAccrual() {
    setSaving(true); onError(''); setAccrualMessage('')
    try { const result = await call('/api/leave/accrue/', token, tenant, { method: 'POST', body: JSON.stringify({}) }); setAccrualMessage(`${result.transactions_created} accrual or carry-forward transaction(s) posted.`); await onRefresh() }
    catch (error) { onError(error.message) } finally { setSaving(false) }
  }

  const outstanding = requests.filter(item => item.status === 'pending').length
  return <div className="min-w-[720px]">
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-4 py-3"><nav className="flex flex-wrap gap-1">{tabs.filter(([key]) => key !== 'setup' || canManage).map(([key, label]) => <button key={key} onClick={() => setTab(key)} className={`rounded-lg px-3 py-2 text-xs font-semibold ${tab === key ? 'bg-emerald-50 text-emerald-800' : 'text-slate-500 hover:bg-slate-50'}`}>{label}</button>)}</nav>{tab === 'requests' && <span className="text-xs text-slate-500">{outstanding} pending</span>}{tab === 'balances' && canManage && <Btn onClick={runAccrual} disabled={saving}><RefreshCw size={14}/>Run accrual</Btn>}</div>
    {accrualMessage && <p className="border-b border-emerald-100 bg-emerald-50 px-5 py-2 text-xs text-emerald-800">{accrualMessage}</p>}
    {tab === 'requests' && <div className="space-y-5 p-5">
      <form onSubmit={event => submit(event, '/api/leave/requests/', async () => { await refreshTab(); await onRefresh() })} className="grid gap-3 rounded-xl border border-slate-200 p-4 sm:grid-cols-2"><h3 className="text-sm font-semibold sm:col-span-2">Request leave</h3><label className="text-xs text-slate-500">Leave type<select name="leave_type" className={`${inputClass} mt-1`} required><option value="">Choose type</option>{types.map(type => <option key={type.id} value={type.id}>{type.name}{type.requires_document ? ' · document required' : ''}</option>)}</select></label><label className="text-xs text-slate-500">Reason<input name="reason" className={`${inputClass} mt-1`} placeholder="Optional note" maxLength="500"/></label><label className="text-xs text-slate-500">First day<input name="start_date" type="date" className={`${inputClass} mt-1`} required/></label><label className="text-xs text-slate-500">Last day<input name="end_date" type="date" className={`${inputClass} mt-1`} required/></label>{documents.length>0&&<label className="text-xs text-slate-500 sm:col-span-2">Supporting document (if required)<select name="supporting_document" className={`${inputClass} mt-1`}><option value="">No document</option>{documents.map(doc=><option key={doc.id} value={doc.id}>{doc.display_name}</option>)}</select></label>}<div className="sm:col-span-2"><Btn disabled={saving}><Send size={14}/>Submit leave request</Btn><span className="ml-3 text-xs text-slate-400">Working days follow the assigned policy and company holiday calendar.</span></div></form>
      <div><h3 className="mb-2 text-sm font-semibold">Leave requests</h3>{requests.map(item=><div key={item.id} className="mb-2 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-4"><div><p className="text-sm font-semibold">{item.employee_name} · {item.leave_type_name} · {item.requested_days} day(s)</p><p className="mt-1 text-xs text-slate-500">{item.start_date} to {item.end_date}{item.reason?` · ${item.reason}`:''}</p>{item.decision_note&&<p className="mt-1 text-xs text-slate-500">Decision: {item.decision_note}</p>}</div><div className="flex items-center gap-2"><span className={`rounded-full px-2.5 py-1 text-xs capitalize ${item.status==='approved'?'bg-emerald-50 text-emerald-800':item.status==='rejected'?'bg-rose-50 text-rose-700':item.status==='pending'?'bg-amber-50 text-amber-800':'bg-slate-100 text-slate-600'}`}>{item.status}</span>{canDecide&&item.status==='pending'&&<><button disabled={saving} onClick={()=>decide(item.id,'approve')} className="h-8 rounded-lg bg-emerald-700 px-3 text-xs font-semibold text-white">Approve</button><button disabled={saving} onClick={()=>decide(item.id,'reject')} className="h-8 rounded-lg border border-slate-200 px-3 text-xs font-semibold text-slate-600">Reject</button></>}{item.status==='pending'&&(item.employee===selfId||canManage)&&<button disabled={saving} onClick={()=>cancel(item.id)} className="h-8 rounded-lg border border-slate-200 px-3 text-xs text-slate-600">Cancel</button>}</div></div>)}{!requests.length&&<Blank icon={CalendarDays} title="No leave requests" text="Requests from you and your direct reports will appear here."/>}</div>
    </div>}
    {tab === 'balances' && <div className="overflow-x-auto">{canManage&&<form onSubmit={event=>submit(event,'/api/leave/transactions/',async()=>{await onRefresh()})} className="m-4 grid gap-2 rounded-xl border border-slate-200 p-4 sm:grid-cols-6"><h3 className="text-sm font-semibold sm:col-span-6">Add opening balance or adjustment</h3><select name="employee" className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" required><option value="">Employee</option>{employees.map(item=><option key={item.id} value={item.id}>{item.legal_name}</option>)}</select><select name="leave_type" className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" required><option value="">Leave type</option>{types.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select><input name="amount" type="number" step="0.01" className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" placeholder="Days (+/-)" required/><select name="transaction_type" className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm"><option value="opening">Opening balance</option><option value="adjustment">Adjustment</option></select><input name="effective_date" type="date" className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" required/><input name="note" className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" placeholder="Reason"/><div className="sm:col-span-6"><Btn disabled={saving}><Plus size={14}/>Post balance transaction</Btn></div></form>}<table className="w-full text-left text-sm"><thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500"><tr>{['Employee','Leave type','Policy','Annual allowance','Balance','Carry forward'].map(label=><th key={label} className="px-4 py-3">{label}</th>)}</tr></thead><tbody className="divide-y divide-slate-100">{balances.map(item=><tr key={`${item.employee}-${item.leave_type}`}><td className="px-4 py-3"><span className="font-medium">{item.employee_name}</span><span className="ml-2 text-xs text-slate-400">{item.employee_number}</span></td><td className="px-4 py-3">{item.leave_type_name}</td><td className="px-4 py-3 text-slate-500">{item.policy_name}</td><td className="px-4 py-3">{item.annual_entitlement}</td><td className="px-4 py-3 font-semibold">{item.balance}</td><td className="px-4 py-3">{item.carry_forward_limit}</td></tr>)}</tbody></table>{!balances.length&&<Blank icon={Wallet} title="No leave balances configured" text="Create leave types, a policy, entitlements, and employee assignments in Policies & setup."/>}</div>}
    {tab === 'setup' && canManage && <SetupPanel token={token} tenant={tenant} types={types} policies={policies} entitlements={entitlements} assignments={assignments} employees={employees} saving={saving} submit={submit} onError={onError} onRefresh={refreshTab}/>}
  </div>
}

function SetupPanel({ token, tenant, types, policies, entitlements, assignments, employees, saving, submit, onError, onRefresh }) {
  return <div className="space-y-7 p-5">
    <section><div className="mb-3 flex items-center gap-2"><Settings2 size={17} className="text-emerald-700"/><h3 className="text-sm font-semibold">Leave types and policy</h3></div><div className="grid gap-5 lg:grid-cols-2"><form onSubmit={event=>submit(event,'/api/leave/types/')} className="rounded-xl border border-slate-200 p-4"><p className="mb-3 text-xs font-semibold text-slate-700">Create leave type</p><div className="grid grid-cols-2 gap-2"><input name="name" className={inputClass} placeholder="Name" required/><input name="code" className={inputClass} placeholder="Code" required/></div><div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-600"><select name="paid" className="h-10 w-auto rounded-lg border border-slate-200 px-3 text-sm"><option value="true">Paid</option><option value="false">Unpaid</option></select><label><input type="checkbox" name="requires_document"/> Document required</label></div><Btn className="mt-3" disabled={saving}><Plus size={14}/>Save type</Btn></form>
      <form onSubmit={event=>submit(event,'/api/leave/policies/')} className="rounded-xl border border-slate-200 p-4"><p className="mb-3 text-xs font-semibold text-slate-700">Create leave policy</p><div className="grid grid-cols-2 gap-2"><input name="name" className={inputClass} placeholder="Policy name" required/><input name="effective_from" type="date" className={inputClass} required/><input name="effective_to" type="date" className={inputClass}/><input name="working_days" className={inputClass} defaultValue="0,1,2,3,4" placeholder="Weekdays: 0,1,2,3,4"/></div><p className="mt-2 text-[11px] text-slate-500">Weekdays use 0=Monday through 6=Sunday. Default is Monday to Friday.</p><Btn className="mt-3" disabled={saving}><Plus size={14}/>Save policy</Btn></form></div>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">{types.map(item=><div key={item.id} className="rounded-lg bg-slate-50 p-3 text-xs"><b>{item.name} ({item.code})</b><span className="ml-2 text-slate-500">{item.paid?'Paid':'Unpaid'}{item.requires_document?' · evidence required':''}</span></div>)}{policies.map(item=><div key={item.id} className="rounded-lg bg-slate-50 p-3 text-xs"><b>{item.name}</b><span className="ml-2 text-slate-500">From {item.effective_from} · weekdays {item.working_days.join(', ')}</span></div>)}</div>
    </section>
    <section className="grid gap-5 lg:grid-cols-2"><form onSubmit={event=>submit(event,'/api/leave/entitlements/')} className="rounded-xl border border-slate-200 p-4"><p className="mb-3 text-xs font-semibold text-slate-700">Add policy entitlement</p><div className="grid gap-2"><select name="policy" className={inputClass} required><option value="">Select policy</option>{policies.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select><select name="leave_type" className={inputClass} required><option value="">Select leave type</option>{types.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select><div className="grid grid-cols-2 gap-2"><input name="annual_entitlement" type="number" min="0" step="0.5" className={inputClass} placeholder="Days per year" required/><select name="accrual_frequency" className={inputClass}><option value="monthly">Accrue monthly</option><option value="annual">Grant annually</option><option value="none">No automatic accrual</option></select><input name="carry_forward_limit" type="number" min="0" step="0.5" className={inputClass} placeholder="Carry forward cap" required defaultValue="0"/><label className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 text-xs text-slate-600"><input name="negative_allowed" type="checkbox"/>Allow negative balance</label></div></div><Btn className="mt-3" disabled={saving}><Plus size={14}/>Save entitlement</Btn></form>
      <form onSubmit={event=>submit(event,'/api/leave/assignments/')} className="rounded-xl border border-slate-200 p-4"><p className="mb-3 text-xs font-semibold text-slate-700">Assign policy to employee</p><div className="grid gap-2"><select name="employee" className={inputClass} required><option value="">Select employee</option>{employees.map(item=><option key={item.id} value={item.id}>{item.legal_name} · {item.employee_number}</option>)}</select><select name="policy" className={inputClass} required><option value="">Select policy</option>{policies.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select><div className="grid grid-cols-2 gap-2"><input name="effective_from" type="date" className={inputClass} required/><input name="effective_to" type="date" className={inputClass}/></div></div><Btn className="mt-3" disabled={saving}><Plus size={14}/>Assign policy</Btn></form></section>
    <section className="grid gap-5 lg:grid-cols-2"><div><h3 className="mb-2 text-sm font-semibold">Entitlements</h3>{entitlements.map(item=><div key={item.id} className="mb-2 rounded-lg border border-slate-200 p-3 text-xs"><b>{item.policy_name} · {item.leave_type_name}</b><span className="ml-2 text-slate-500">{item.annual_entitlement} annual · {item.accrual_frequency} · carry cap {item.carry_forward_limit}</span></div>)}</div><div><h3 className="mb-2 text-sm font-semibold">Employee policy assignments</h3>{assignments.map(item=><div key={item.id} className="mb-2 rounded-lg border border-slate-200 p-3 text-xs"><b>{item.employee_name}</b><span className="ml-2 text-slate-500">{item.policy_name} · {item.effective_from} to {item.effective_to||'ongoing'}</span></div>)}</div></section>
  </div>
}
