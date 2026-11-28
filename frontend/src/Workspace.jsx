import { useCallback, useEffect, useMemo, useState } from 'react'
import { Award, BarChart3, Building2, BriefcaseBusiness, ChevronDown, CircleUserRound, Clock3, DollarSign, DoorOpen, FileText, GraduationCap, Layers3, Leaf, LogOut, MapPin, MessageSquareHeart, Plus, Search, UsersRound, X } from 'lucide-react'
import AttendancePanel from './AttendancePanel.jsx'
import LeavePanel from './LeavePanel.jsx'
import PayrollPanel from './PayrollPanel.jsx'
import SelfServicePanel from './SelfServicePanel.jsx'
import RecruitmentPanel from './RecruitmentPanel.jsx'
import OnboardingPanel from './OnboardingPanel.jsx'
import PerformancePanel from './PerformancePanel.jsx'
import LearningPanel from './LearningPanel.jsx'
import EngagementPanel from './EngagementPanel.jsx'
import ExitPanel from './ExitPanel.jsx'
import AnalyticsPanel from './AnalyticsPanel.jsx'

const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
const resources = {
  employees: { label: 'Employees', endpoint: 'employees', icon: UsersRound },
  departments: { label: 'Departments', endpoint: 'departments', icon: Layers3 },
  designations: { label: 'Designations', endpoint: 'designations', icon: BriefcaseBusiness },
  locations: { label: 'Locations', endpoint: 'locations', icon: MapPin },
  attendance: { label: 'Attendance', endpoint: 'attendance', icon: Clock3 },
  leave: { label: 'Leave', endpoint: 'leave', icon: Leaf },
  payroll: { label: 'Payroll', endpoint: 'payroll', icon: DollarSign },
  selfservice: { label: 'My MLVHR', endpoint: 'organization', icon: CircleUserRound },
  recruitment: { label: 'Recruitment', endpoint: 'recruitment', icon: BriefcaseBusiness },
  onboarding: { label: 'Onboarding', endpoint: 'onboarding', icon: FileText },
  performance: { label: 'Performance', endpoint: 'performance', icon: Award },
  learning: { label: 'Learning', endpoint: 'learning', icon: GraduationCap },
  engagement: { label: 'Engagement', endpoint: 'engagement', icon: MessageSquareHeart },
  exits: { label: 'Exit Management', endpoint: 'exits', icon: DoorOpen },
  analytics: { label: 'Analytics', endpoint: 'analytics', icon: BarChart3 },
}

function sectionUrl(section) { return section === 'attendance' ? '/api/attendance/records/' : section === 'leave' ? '/api/leave/balances/' : section === 'payroll' ? '/api/payroll/payslips/' : section === 'recruitment' ? '/api/recruitment/requisitions/' : section === 'onboarding' ? '/api/onboarding/cases/' : section === 'performance' ? '/api/performance/cycles/' : section === 'learning' ? '/api/learning/courses/' : section === 'engagement' ? '/api/engagement/announcements/' : section === 'exits' ? '/api/exits/cases/' : section === 'analytics' ? '/api/analytics/dashboard/' : `/api/organization/${section === 'selfservice' ? 'employees' : resources[section].endpoint}/` }

async function api(path, token, tenantId, options = {}) {
  const headers = { Authorization: `Bearer ${token}` }
  if (tenantId) headers['X-MLVHR-Tenant'] = tenantId
  if (!(options.body instanceof FormData)) headers['Content-Type'] = 'application/json'
  const response = await fetch(`${API}${path}`, { ...options, headers: { ...headers, ...options.headers } })
  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try { const body = await response.json(); detail = body.detail || Object.values(body).flat().join(' ') || detail } catch {}
    throw new Error(detail)
  }
  return response.status === 204 ? null : response.json()
}

function Field({ label, children }) { return <label className="block"><span className="mb-1.5 block text-xs font-semibold text-slate-600">{label}</span>{children}</label> }
const inputClass = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100'
function Button({ children, ...props }) { return <button {...props} className={`inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-[#172442] px-4 text-sm font-semibold text-white hover:bg-[#22345c] disabled:opacity-50 ${props.className || ''}`}>{children}</button> }

export default function Workspace({ onSignOut }) {
  const token = localStorage.getItem('mlvhr.access')
  const [user, setUser] = useState(null)
  const [tenant, setTenant] = useState('')
  const [section, setSection] = useState('employees')
  const [rows, setRows] = useState([])
  const [employees, setEmployees] = useState([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [modal, setModal] = useState(false)
  const [selected, setSelected] = useState(null)
  const [companyName, setCompanyName] = useState('')
  const [creating, setCreating] = useState(false)

  useEffect(() => { api('/api/auth/me/', token).then(setUser).catch(err => setError(err.message)).finally(() => setLoading(false)) }, [token])
  useEffect(() => { if (!tenant && user?.memberships?.length) setTenant(user.memberships[0].tenant_id) }, [user, tenant])
  useEffect(() => { if (!tenant) return; setLoading(true); setError(''); api(sectionUrl(section), token, tenant).then(setRows).catch(err => setError(err.message)).finally(() => setLoading(false)) }, [tenant, section, token])
  useEffect(() => { if (!tenant) return; api('/api/organization/employees/', token, tenant).then(setEmployees).catch(() => setEmployees([])) }, [tenant, section, token])

  const activeTenant = useMemo(() => user?.memberships?.find(item => item.tenant_id === tenant), [user, tenant])
  const navResources = Object.entries(resources).filter(([key]) => key === 'recruitment' ? ['hr_admin', 'payroll_admin', 'recruiter', 'manager'].includes(activeTenant?.role) : ['onboarding','performance','learning','exits'].includes(key) ? ['hr_admin', 'payroll_admin', 'manager', 'employee'].includes(activeTenant?.role) : key === 'analytics' ? ['hr_admin','payroll_admin','recruiter','manager'].includes(activeTenant?.role) : (!['attendance', 'leave', 'payroll'].includes(key) || activeTenant?.role !== 'recruiter'))
  const filtered = useMemo(() => rows.filter(row => JSON.stringify(row).toLowerCase().includes(query.toLowerCase())), [rows, query])
  const reload = useCallback(() => api(sectionUrl(section), token, tenant).then(setRows).catch(err => setError(err.message)), [section, tenant, token])

  async function createTenant(event) {
    event.preventDefault(); setCreating(true); setError('')
    try { await api('/api/tenants/', token, null, { method: 'POST', body: JSON.stringify({ name: companyName }) }); const refreshed = await api('/api/auth/me/', token); setUser(refreshed); setTenant(refreshed.memberships[0]?.tenant_id || ''); }
    catch (err) { setError(err.message) } finally { setCreating(false) }
  }

  if (loading && !user) return <div className="grid min-h-screen place-items-center text-sm text-slate-500">Loading your MLVHR workspace…</div>
  if (!user) return <div className="grid min-h-screen place-items-center p-6"><div className="max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center"><h1 className="text-xl font-semibold text-slate-900">Session expired</h1><p className="mt-2 text-sm text-slate-500">{error || 'Sign in again to continue.'}</p><Button className="mt-5" onClick={onSignOut}>Return to sign in</Button></div></div>
  if (!user.memberships.length) return <main className="grid min-h-screen place-items-center bg-[#f5f7fb] p-5"><form onSubmit={createTenant} className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-8 shadow-sm"><span className="grid h-11 w-11 place-items-center rounded-xl bg-emerald-50 text-emerald-700"><Building2 size={22}/></span><h1 className="mt-5 text-2xl font-semibold text-slate-900">Create your company workspace</h1><p className="mt-2 text-sm leading-6 text-slate-500">Set up your organization to start building its MLVHR people directory.</p><Field label="Company name"><input className={`${inputClass} mt-2`} value={companyName} onChange={e=>setCompanyName(e.target.value)} placeholder="Acme India Pvt Ltd" required/></Field>{error&&<p className="mt-3 text-sm text-rose-600">{error}</p>}<Button className="mt-5 w-full" disabled={creating}>{creating?'Creating…':'Create company'}</Button></form></main>

  const spec = resources[section]
  const canManage = ['hr_admin', 'payroll_admin'].includes(activeTenant?.role)
  return <div className="min-h-screen bg-[#f5f7fb] text-slate-800">
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-slate-200 bg-white px-4 sm:px-7"><div className="flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-xl bg-[#172442] text-[#7ee0bc]"><Layers3 size={19}/></span><strong className="text-lg tracking-tight text-[#15203d]">MLVHR</strong><span className="hidden h-6 border-l border-slate-200 sm:block"/><span className="hidden text-sm text-slate-500 sm:block">People workspace</span></div><div className="flex items-center gap-3"><label className="relative"><span className="sr-only">Company</span><Building2 className="absolute left-3 top-2.5 text-slate-400" size={16}/><select className="h-10 max-w-[190px] appearance-none rounded-lg border border-slate-200 bg-white pl-9 pr-8 text-sm font-medium outline-none" value={tenant} onChange={e=>setTenant(e.target.value)}>{user.memberships.map(m=><option key={m.tenant_id} value={m.tenant_id}>{m.tenant_name}</option>)}</select><ChevronDown size={14} className="pointer-events-none absolute right-2.5 top-3 text-slate-400"/></label><button title="Sign out" className="grid h-9 w-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-100" onClick={onSignOut}><LogOut size={17}/></button></div></header>
    <div className="mx-auto flex max-w-[1440px]">
      <aside className="sticky top-16 hidden h-[calc(100vh-4rem)] w-60 shrink-0 border-r border-slate-200 bg-white p-4 md:block"><p className="mb-3 px-3 pt-3 text-[11px] font-bold uppercase tracking-wider text-slate-400">People</p><nav className="space-y-1">{navResources.map(([key,item])=>{const Icon=item.icon;return <button key={key} onClick={()=>{setSection(key);setQuery('')}} className={`flex h-10 w-full items-center gap-3 rounded-lg px-3 text-left text-sm font-medium ${section===key?'bg-emerald-50 text-emerald-800':'text-slate-600 hover:bg-slate-50'}`}><Icon size={17}/>{item.label}</button>})}</nav><div className="absolute bottom-4 left-4 right-4 rounded-xl bg-[#f5f7fb] p-3"><div className="flex items-center gap-2"><CircleUserRound size={18} className="text-emerald-700"/><span className="truncate text-xs font-semibold">{user.full_name || user.email}</span></div><p className="mt-1 truncate pl-6 text-[11px] capitalize text-slate-500">{activeTenant?.role?.replace('_',' ')}</p></div></aside>
      <main className="min-w-0 flex-1 p-4 sm:p-7 lg:p-9"><div className="mx-auto max-w-6xl"><div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><p className="text-sm text-slate-500">{activeTenant?.tenant_name} <span className="px-1">/</span> Organization</p><h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#15203d]">{spec.label}</h1><p className="mt-1 text-sm text-slate-500">Manage your company’s {spec.label.toLowerCase()} and reporting structure.</p></div>{canManage&&!['attendance','leave','payroll','selfservice','recruitment','onboarding','performance','learning','engagement','exits','analytics'].includes(section)&&<Button onClick={()=>setModal(true)}><Plus size={17}/>Add {section==='employees'?'employee':section.slice(0,-1)}</Button>}</div>
        {error&&<div role="alert" className="mb-4 flex items-center justify-between rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}<button onClick={()=>setError('')}><X size={16}/></button></div>}
        {!['selfservice','recruitment','onboarding','performance','learning','engagement','exits','analytics'].includes(section) && <div className="mb-5 grid gap-3 sm:grid-cols-3"><Stat icon={UsersRound} label="Employees" value={employees.length}/><Stat icon={Layers3} label="Departments" value={section==='departments'?rows.length:'—'}/><Stat icon={Building2} label="Workspace" value={activeTenant?.tenant_name || 'Company'}/></div>}
        {section === 'selfservice' ? <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">{loading?<p className="p-8 text-center text-sm text-slate-500">Loading…</p>:<SelfServicePanel token={token} tenant={tenant} role={activeTenant?.role} onError={setError} onSection={setSection}/>}</section> : section === 'recruitment' ? <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">{loading?<p className="p-8 text-center text-sm text-slate-500">Loading…</p>:<RecruitmentPanel token={token} tenant={tenant} role={activeTenant?.role} onError={setError}/>}</section> : section === 'onboarding' ? <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">{loading?<p className="p-8 text-center text-sm text-slate-500">Loading…</p>:<OnboardingPanel token={token} tenant={tenant} role={activeTenant?.role} employees={employees} onError={setError}/>}</section> : section === 'performance' ? <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">{loading?<p className="p-8 text-center text-sm text-slate-500">Loading?</p>:<PerformancePanel token={token} tenant={tenant} role={activeTenant?.role} employees={employees} onError={setError}/>}</section> : section === 'learning' ? <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">{loading?<p className="p-8 text-center text-sm text-slate-500">Loading?</p>:<LearningPanel token={token} tenant={tenant} role={activeTenant?.role} employees={employees} onError={setError}/>}</section> : section === 'engagement' ? <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">{loading?<p className="p-8 text-center text-sm text-slate-500">Loading?</p>:<EngagementPanel token={token} tenant={tenant} role={activeTenant?.role} onError={setError}/>}</section> : section === 'exits' ? <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">{loading?<p className="p-8 text-center text-sm text-slate-500">Loading...</p>:<ExitPanel token={token} tenant={tenant} role={activeTenant?.role} onError={setError}/>}</section> : section === 'analytics' ? <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">{loading?<p className="p-8 text-center text-sm text-slate-500">Loading...</p>:<AnalyticsPanel token={token} tenant={tenant} role={activeTenant?.role} onError={setError}/>}</section> : <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm"><div className="flex flex-col justify-between gap-3 border-b border-slate-100 p-4 sm:flex-row sm:items-center"><div><h2 className="font-semibold text-slate-800">{spec.label} directory</h2><p className="mt-0.5 text-xs text-slate-500">{filtered.length} {filtered.length===1?'record':'records'}</p></div><label className="relative block sm:w-64"><Search size={16} className="absolute left-3 top-2.5 text-slate-400"/><input className="h-9 w-full rounded-lg border border-slate-200 pl-9 pr-3 text-sm outline-none focus:border-emerald-600" placeholder={`Search ${spec.label.toLowerCase()}…`} value={query} onChange={e=>setQuery(e.target.value)}/></label></div>
          <div className="overflow-x-auto">{loading?<p className="p-8 text-center text-sm text-slate-500">Loading…</p>:section==='attendance'?<AttendancePanel token={token} tenant={tenant} canManage={canManage} role={activeTenant?.role} employees={employees} rows={filtered} onRefresh={reload} onError={setError}/>:section==='leave'?<LeavePanel token={token} tenant={tenant} role={activeTenant?.role} canManage={canManage} employees={employees} balances={filtered} onRefresh={reload} onError={setError}/>:section==='payroll'?<PayrollPanel token={token} tenant={tenant} role={activeTenant?.role} canManage={canManage} employees={employees} onError={setError}/>:filtered.length===0?<div className="p-12 text-center"><span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-slate-50 text-slate-400"><spec.icon size={21}/></span><p className="mt-4 font-medium text-slate-700">No {spec.label.toLowerCase()} yet</p><p className="mt-1 text-sm text-slate-500">{canManage?'Add the first record to get started.':'Your company directory will show here.'}</p></div>:section==='employees'?<EmployeeTable rows={filtered} onSelect={setSelected}/>:<OrgTable section={section} rows={filtered}/>}</div></section>}
        <nav className="fixed inset-x-0 bottom-0 z-10 flex justify-around border-t border-slate-200 bg-white p-2 md:hidden">{navResources.map(([key,item])=>{const Icon=item.icon;return <button key={key} onClick={()=>{setSection(key);setQuery('')}} className={`flex flex-col items-center gap-1 rounded-lg px-3 py-1.5 text-[10px] ${section===key?'text-emerald-800':'text-slate-500'}`}><Icon size={18}/>{item.label}</button>})}</nav>
      </div></main>
    </div>
    {modal&&<CreateModal section={section} employees={employees} token={token} tenant={tenant} onClose={()=>setModal(false)} onCreated={()=>{setModal(false);reload()}} onError={setError}/>}
    {selected&&<EmployeeProfile employee={selected} token={token} tenant={tenant} canManage={canManage} canUploadDocuments={canManage||activeTenant?.role==='employee'} onClose={()=>setSelected(null)}/>}
  </div>
}

function Stat({ icon: Icon, label, value }) { return <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-4"><span className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-50 text-emerald-700"><Icon size={18}/></span><div><p className="text-xs text-slate-500">{label}</p><p className="mt-0.5 font-semibold text-slate-800">{value}</p></div></div> }

function EmployeeTable({ rows, onSelect }) { return <table className="w-full min-w-[700px] text-left text-sm"><thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500"><tr>{['Employee','Department','Designation','Manager','Status'].map(x=><th key={x} className="px-5 py-3">{x}</th>)}</tr></thead><tbody className="divide-y divide-slate-100">{rows.map(emp=><tr key={emp.id} onClick={()=>onSelect(emp)} className="cursor-pointer hover:bg-slate-50"><td className="px-5 py-3.5"><div className="flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-full bg-[#edf2fa] text-xs font-bold text-[#41577c]">{emp.legal_name.split(/\s+/).map(p=>p[0]).slice(0,2).join('').toUpperCase()}</span><div><p className="font-semibold text-slate-800">{emp.preferred_name||emp.legal_name}</p><p className="mt-0.5 text-xs text-slate-500">{emp.employee_number} · {emp.work_email||emp.user_email||'No work email'}</p></div></div></td><td className="px-5 py-3.5 text-slate-600">{emp.department_name||'—'}</td><td className="px-5 py-3.5 text-slate-600">{emp.designation_title||'—'}</td><td className="px-5 py-3.5 text-slate-600">{emp.manager_name||'—'}</td><td className="px-5 py-3.5"><span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium capitalize text-emerald-800">{emp.status.replace('_',' ')}</span></td></tr>)}</tbody></table> }

function OrgTable({ section, rows }) { const keys = section==='departments'?['name','code','parent']:section==='designations'?['title','code','level']:['name','code','city','state']; const titles = {name:'Name',title:'Title',code:'Code',parent:'Parent department',level:'Level',city:'City',state:'State'}; return <table className="w-full text-left text-sm"><thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500"><tr>{keys.map(k=><th key={k} className="px-5 py-3">{titles[k]}</th>)}</tr></thead><tbody className="divide-y divide-slate-100">{rows.map(row=><tr key={row.id} className="hover:bg-slate-50">{keys.map(k=><td key={k} className="px-5 py-3.5 text-slate-700">{k==='parent'?(row.parent||'—'):row[k]||'—'}</td>)}</tr>)}</tbody></table> }

function CreateModal({ section, employees, token, tenant, onClose, onCreated, onError }) {
  const [lookups, setLookups] = useState({ departments: [], designations: [], locations: [] })
  const [busy, setBusy] = useState(false)
  useEffect(()=>{Promise.all(Object.keys(lookups).map(async key=>[key,await api(`/api/organization/${key}/`,token,tenant)])).then(items=>setLookups(Object.fromEntries(items))).catch(()=>{})},[])
  async function submit(event) {
    event.preventDefault(); setBusy(true); onError('')
    const data=Object.fromEntries(new FormData(event.currentTarget).entries())
    for(const key of ['department','designation','location','manager','parent','date_of_birth']) if(data[key]==='') delete data[key]
    try { await api(`/api/organization/${resources[section].endpoint}/`,token,tenant,{method:'POST',body:JSON.stringify(data)}); onCreated() }
    catch(err){onError(err.message)} finally{setBusy(false)}
  }
  return <div className="fixed inset-0 z-40 grid place-items-center bg-slate-950/40 p-4" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}><form onSubmit={submit} className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl"><div className="mb-5 flex items-start justify-between"><div><h2 className="text-lg font-semibold text-slate-900">Add {section==='employees'?'employee':section.slice(0,-1)}</h2><p className="mt-1 text-sm text-slate-500">Record will be added to the selected company.</p></div><button type="button" className="rounded-lg p-2 text-slate-400 hover:bg-slate-100" onClick={onClose}><X size={18}/></button></div>
    {section==='employees'?<div className="grid gap-4 sm:grid-cols-2"><Field label="Employee number"><input name="employee_number" className={inputClass} required/></Field><Field label="Legal name"><input name="legal_name" className={inputClass} required/></Field><Field label="Preferred name"><input name="preferred_name" className={inputClass}/></Field><Field label="Work email"><input name="work_email" type="email" className={inputClass}/></Field><Field label="Phone"><input name="phone" className={inputClass}/></Field><Field label="Date of birth"><input name="date_of_birth" type="date" className={inputClass}/></Field><Field label="Hire date"><input name="hire_date" type="date" className={inputClass} required/></Field><Field label="Employment type"><select name="employment_type" className={inputClass}><option value="full_time">Full time</option><option value="part_time">Part time</option><option value="contract">Contract</option><option value="intern">Intern</option></select></Field><Field label="Department"><select name="department" className={inputClass}><option value="">Unassigned</option>{lookups.departments.map(r=><option key={r.id} value={r.id}>{r.name}</option>)}</select></Field><Field label="Designation"><select name="designation" className={inputClass}><option value="">Unassigned</option>{lookups.designations.map(r=><option key={r.id} value={r.id}>{r.title}</option>)}</select></Field><Field label="Location"><select name="location" className={inputClass}><option value="">Unassigned</option>{lookups.locations.map(r=><option key={r.id} value={r.id}>{r.name}</option>)}</select></Field><Field label="Reports to"><select name="manager" className={inputClass}><option value="">No manager</option>{employees.map(r=><option key={r.id} value={r.id}>{r.legal_name} ({r.employee_number})</option>)}</select></Field><Field label="Home address"><textarea name="address" className="min-h-20 w-full rounded-lg border border-slate-200 p-3 text-sm outline-none focus:border-emerald-600"/></Field></div>:section==='departments'?<div className="grid gap-4 sm:grid-cols-2"><Field label="Department name"><input name="name" className={inputClass} required/></Field><Field label="Code"><input name="code" className={inputClass} required/></Field><Field label="Parent department"><select name="parent" className={inputClass}><option value="">No parent</option>{lookups.departments.map(r=><option key={r.id} value={r.id}>{r.name}</option>)}</select></Field></div>:section==='designations'?<div className="grid gap-4 sm:grid-cols-2"><Field label="Title"><input name="title" className={inputClass} required/></Field><Field label="Code"><input name="code" className={inputClass} required/></Field><Field label="Level"><input name="level" className={inputClass} placeholder="e.g. L3"/></Field></div>:<div className="grid gap-4 sm:grid-cols-2"><Field label="Location name"><input name="name" className={inputClass} required/></Field><Field label="Code"><input name="code" className={inputClass} required/></Field><Field label="City"><input name="city" className={inputClass}/></Field><Field label="State"><input name="state" className={inputClass}/></Field><Field label="Postal code"><input name="postal_code" className={inputClass}/></Field><Field label="Timezone"><input name="timezone" className={inputClass} defaultValue="Asia/Kolkata"/></Field><Field label="Address"><textarea name="address" className="min-h-20 w-full rounded-lg border border-slate-200 p-3 text-sm"/></Field></div>}
    <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-4"><button type="button" onClick={onClose} className="h-10 rounded-lg px-4 text-sm font-medium text-slate-600 hover:bg-slate-100">Cancel</button><Button disabled={busy}>{busy?'Saving…':'Save record'}</Button></div></form></div>
}

function EmployeeProfile({ employee, token, tenant, canManage, canUploadDocuments, onClose }) {
  const [history, setHistory] = useState([])
  const [documents, setDocuments] = useState([])
  const [error, setError] = useState('')
  const load = useCallback(() => Promise.all([
    api(`/api/organization/employees/${employee.id}/history/`, token, tenant),
    api(`/api/organization/employees/${employee.id}/documents/`, token, tenant),
  ]).then(([h, d]) => { setHistory(h); setDocuments(d) }).catch(err => setError(err.message)), [employee.id, tenant, token])
  useEffect(() => { load() }, [load])

  async function upload(event) {
    event.preventDefault()
    const form = event.currentTarget
    try {
      await api(`/api/organization/employees/${employee.id}/documents/`, token, tenant, { method: 'POST', body: new FormData(form) })
      form.reset()
      load()
    } catch (err) { setError(err.message) }
  }

  async function download(doc) {
    try {
      const response = await fetch(`${API}/api/organization/employees/${employee.id}/documents/${doc.id}/download/`, {
        headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant },
      })
      if (!response.ok) throw new Error('Could not download document')
      const url = URL.createObjectURL(await response.blob())
      const anchor = document.createElement('a')
      anchor.href = url; anchor.download = doc.display_name; anchor.click(); URL.revokeObjectURL(url)
    } catch (err) { setError(err.message) }
  }

  return <div className="fixed inset-0 z-30 flex justify-end bg-slate-950/35" onMouseDown={event => { if (event.target === event.currentTarget) onClose() }}>
    <section className="h-full w-full max-w-xl overflow-y-auto bg-white p-6 shadow-2xl sm:p-8">
      <div className="flex justify-between"><span className="grid h-12 w-12 place-items-center rounded-2xl bg-[#edf2fa] text-sm font-bold text-[#41577c]">{employee.legal_name.split(/\s+/).map(part => part[0]).slice(0, 2).join('').toUpperCase()}</span><button onClick={onClose} className="h-9 rounded-lg p-2 text-slate-400 hover:bg-slate-100"><X size={18}/></button></div>
      <h2 className="mt-5 text-2xl font-semibold text-[#15203d]">{employee.legal_name}</h2><p className="mt-1 text-sm text-slate-500">{employee.employee_number} · {employee.designation_title || 'Employee'}</p>
      <div className="mt-6 grid grid-cols-2 gap-3">{[['Department', employee.department_name], ['Location', employee.location_name], ['Manager', employee.manager_name], ['Work email', employee.work_email], ['Phone', employee.phone], ['Hire date', employee.hire_date]].map(([key, value]) => <div key={key} className="rounded-xl bg-slate-50 p-3"><p className="text-[11px] text-slate-500">{key}</p><p className="mt-1 text-sm font-medium text-slate-800">{value || '—'}</p></div>)}</div>
      {error && <p className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
      <h3 className="mt-8 font-semibold text-slate-800">Employment history</h3>
      <div className="mt-3 space-y-2">{history.map(item => <div key={item.id} className="rounded-xl border border-slate-200 p-3"><p className="text-sm font-medium">{item.designation_title || 'Role'} · {item.department_name || 'No department'}</p><p className="mt-1 text-xs text-slate-500">From {item.effective_from}{item.effective_to ? ` to ${item.effective_to}` : ' · Current'}</p></div>)}{history.length === 0 && <p className="text-sm text-slate-500">No history recorded.</p>}</div>
      <div className="mt-8 flex items-center justify-between"><h3 className="font-semibold text-slate-800">Documents</h3><span className="text-xs text-slate-500">Private employee files</span></div>
      {canUploadDocuments && <form onSubmit={upload} className="mt-3 grid gap-2 rounded-xl bg-slate-50 p-3">
        <div className="grid gap-2 sm:grid-cols-2"><input name="display_name" className={inputClass} placeholder="Document name" required/><select name="document_type" className={inputClass}><option value="identity">Identity</option><option value="contract">Contract</option><option value="education">Education</option><option value="other">Other</option></select></div>
        <div className="flex flex-wrap items-center gap-2"><input name="file" type="file" accept=".pdf,.png,.jpg,.jpeg,.docx" className="min-w-0 flex-1 text-xs" required/>{canManage&&<select name="visibility" className={`${inputClass} w-auto`}><option value="hr_only">HR only</option><option value="employee">Employee can view</option></select>}<Button><Plus size={15}/>Upload</Button></div><p className="text-[11px] text-slate-500">PDF, PNG, JPG, JPEG, DOCX · 10 MB maximum</p>
      </form>}
      <div className="mt-3 space-y-2">{documents.map(doc => <button key={doc.id} onClick={() => download(doc)} className="flex w-full items-center gap-3 rounded-xl border border-slate-200 p-3 text-left hover:bg-slate-50"><FileText size={18} className="text-emerald-700"/><span className="min-w-0 flex-1 truncate text-sm font-medium">{doc.display_name}</span><span className="text-xs capitalize text-slate-500">{doc.document_type}</span></button>)}{documents.length === 0 && <p className="text-sm text-slate-500">No employee-visible documents.</p>}</div>
      <p className="mt-2 text-xs text-slate-400">Documents are stored privately and require authorization to download.</p>
    </section>
  </div>
}
