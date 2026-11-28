import { useEffect, useState } from 'react'
import { Check, ClipboardCheck, Download, FileText, Plus, ShieldCheck } from 'lucide-react'

const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
const control = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100'
const tabs = [['cases', 'Onboarding cases'], ['setup', 'Templates & tasks'], ['documents', 'Documents']]

async function call(path, token, tenant, options = {}) {
  const response = await fetch(`${API}${path}`, { ...options, headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant, ...(options.body instanceof FormData ? {} : options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers } })
  if (!response.ok) { let message = `Request failed (${response.status})`; try { const body = await response.json(); message = body.detail || Object.values(body).flat().join(' ') || message } catch {}; throw new Error(message) }
  return response.status === 204 ? null : response.json()
}
function Button({ children, ...props }) { return <button {...props} className={`inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-[#172442] px-3 text-xs font-semibold text-white hover:bg-[#22345c] disabled:opacity-50 ${props.className || ''}`}>{children}</button> }
function Card({ children, className = '' }) { return <div className={`rounded-xl border border-slate-200 bg-white p-4 ${className}`}>{children}</div> }

export default function OnboardingPanel({ token, tenant, role, employees, onError }) {
  const isAdmin = ['hr_admin', 'payroll_admin'].includes(role)
  const [tab, setTab] = useState('cases')
  const [templates, setTemplates] = useState([])
  const [templateTasks, setTemplateTasks] = useState([])
  const [cases, setCases] = useState([])
  const [tasks, setTasks] = useState([])
  const [documents, setDocuments] = useState([])
  const [busy, setBusy] = useState(false)

  async function refresh() {
    try {
      onError('')
      const results = await Promise.all([
        call('/api/onboarding/cases/', token, tenant), call('/api/onboarding/tasks/', token, tenant), call('/api/onboarding/documents/', token, tenant),
        isAdmin ? call('/api/onboarding/templates/', token, tenant) : Promise.resolve([]),
        isAdmin ? call('/api/onboarding/template-tasks/', token, tenant) : Promise.resolve([]),
      ])
      setCases(results[0]); setTasks(results[1]); setDocuments(results[2]); setTemplates(results[3]); setTemplateTasks(results[4])
    } catch (error) { onError(error.message) }
  }
  useEffect(() => { refresh() }, [tab, token, tenant])

  async function create(event, path, multipart = false) {
    event.preventDefault(); const form = event.currentTarget; setBusy(true); onError('')
    const data = multipart ? new FormData(form) : Object.fromEntries(new FormData(form).entries())
    if (!multipart) for (const key of Object.keys(data)) if (data[key] === '') delete data[key]
    try { await call(path, token, tenant, { method: 'POST', body: multipart ? data : JSON.stringify(data) }); form.reset(); await refresh() }
    catch (error) { onError(error.message) } finally { setBusy(false) }
  }
  async function action(path, body = {}) {
    setBusy(true); onError('')
    try { await call(path, token, tenant, { method: 'POST', body: JSON.stringify(body) }); await refresh() }
    catch (error) { onError(error.message) } finally { setBusy(false) }
  }
  async function download(document) {
    try {
      const response = await fetch(`${API}/api/onboarding/documents/${document.id}/download/`, { headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant } })
      if (!response.ok) throw new Error('Document download failed.')
      const url = URL.createObjectURL(await response.blob()); const anchor = window.document.createElement('a'); anchor.href = url; anchor.download = document.display_name; anchor.click(); URL.revokeObjectURL(url)
    } catch (error) { onError(error.message) }
  }

  const visibleTabs = isAdmin ? tabs : [['cases', 'My onboarding'], ['documents', 'Documents']]
  const currentCase = cases.find(item => item.status === 'in_progress') || cases[0]
  return <div className="p-4 sm:p-5">
    <nav className="mb-5 flex flex-wrap gap-1 border-b border-slate-100 pb-3">{visibleTabs.map(([key, label]) => <button key={key} onClick={() => setTab(key)} className={`rounded-lg px-3 py-2 text-xs font-semibold ${tab === key ? 'bg-emerald-50 text-emerald-800' : 'text-slate-500 hover:bg-slate-50'}`}>{label}</button>)}</nav>
    {tab === 'cases' && <div className="space-y-4">
      {isAdmin && <Card><h2 className="mb-3 flex items-center gap-2 font-semibold"><ClipboardCheck size={17}/>Start employee onboarding</h2><form onSubmit={event=>create(event,'/api/onboarding/cases/')} className="grid gap-2 sm:grid-cols-3"><select className={control} name="employee" required><option value="">Employee</option>{employees.map(person=><option key={person.id} value={person.id}>{person.legal_name} · {person.employee_number}</option>)}</select><select className={control} name="template" required><option value="">Template</option>{templates.filter(item=>item.active).map(item=><option key={item.id} value={item.id}>{item.name} · {item.task_count} tasks</option>)}</select><input className={control} name="start_date" type="date" required/><Button disabled={busy}><Plus size={14}/>Start onboarding</Button></form></Card>}
      {cases.map(item=>{const caseTasks=tasks.filter(task=>task.onboarding_case===item.id); const pct=item.task_count?Math.round(item.completed_task_count*100/item.task_count):0; return <Card key={item.id}><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">{item.status.replace('_',' ')}</p><h3 className="mt-1 font-semibold">{item.employee_name} · {item.employee_number}</h3><p className="mt-1 text-xs text-slate-500">{item.template_name} · Starts {item.start_date}</p></div><span className="text-sm font-semibold text-slate-700">{item.completed_task_count}/{item.task_count} complete</span></div><div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-emerald-600" style={{width:`${pct}%`}}/></div><div className="mt-3 space-y-2">{caseTasks.map(task=><div key={task.id} className="flex flex-wrap items-center gap-2 rounded-lg bg-slate-50 p-3"><span className={`grid h-7 w-7 place-items-center rounded-full ${task.status==='completed'?'bg-emerald-100 text-emerald-800':'bg-white text-slate-400'}`}><Check size={15}/></span><div className="min-w-0 flex-1"><p className="text-sm font-medium">{task.title}</p><p className="text-xs text-slate-500">{task.task_type} · {task.assigned_role} · Due {task.due_date || '—'}{task.description?` · ${task.description}`:''}</p></div>{task.status!=='completed'&&<div className="flex gap-1">{task.status==='pending'&&<button disabled={busy} onClick={()=>action(`/api/onboarding/tasks/${task.id}/start/`)} className="rounded-md border border-slate-200 bg-white px-2 py-1.5 text-xs">Start</button>}<Button disabled={busy} onClick={()=>action(`/api/onboarding/tasks/${task.id}/complete/`)}>Complete</Button></div>}</div>)}{!caseTasks.length&&<p className="text-sm text-slate-500">No checklist tasks on this case.</p>}</div></Card>})}
      {!cases.length&&<p className="py-10 text-center text-sm text-slate-500">No onboarding cases found.</p>}
    </div>}

    {tab === 'setup' && isAdmin && <div className="grid gap-4 xl:grid-cols-2"><Card><h2 className="mb-3 font-semibold">Create onboarding template</h2><form onSubmit={event=>create(event,'/api/onboarding/templates/')} className="grid gap-2"><input className={control} name="name" placeholder="Template name" required/><input className={control} name="description" placeholder="Description"/><label className="flex items-center gap-2 text-xs"><input type="checkbox" name="active" defaultChecked/>Active</label><Button disabled={busy}><Plus size={14}/>Save template</Button></form><div className="mt-4 space-y-2">{templates.map(item=><p key={item.id} className="rounded-lg bg-slate-50 p-3 text-sm"><b>{item.name}</b> · {item.task_count} tasks <span className="text-xs text-slate-500">· {item.active?'Active':'Inactive'}</span></p>)}</div></Card><Card><h2 className="mb-3 font-semibold">Add template task</h2><form onSubmit={event=>create(event,'/api/onboarding/template-tasks/')} className="grid gap-2"><select className={control} name="template" required><option value="">Template</option>{templates.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select><input className={control} name="title" placeholder="Task title" required/><input className={control} name="description" placeholder="Instructions"/><div className="grid grid-cols-2 gap-2"><select className={control} name="task_type"><option value="checklist">Checklist</option><option value="document">Document collection</option><option value="asset">Asset allocation</option><option value="induction">Induction</option></select><select className={control} name="assigned_role"><option value="employee">Employee</option><option value="hr">HR</option><option value="manager">Manager</option></select></div><div className="grid grid-cols-2 gap-2"><label className="text-xs text-slate-500">Due after (days)<input className={`${control} mt-1`} name="due_offset_days" type="number" min="0" defaultValue="7"/></label><label className="text-xs text-slate-500">Order<input className={`${control} mt-1`} name="sort_order" type="number" min="0" defaultValue="0"/></label></div><Button disabled={busy}><Plus size={14}/>Add checklist item</Button></form><div className="mt-4 space-y-2">{templateTasks.map(item=><p key={item.id} className="rounded-lg bg-slate-50 p-3 text-xs"><b>{item.template_name}</b> · {item.title} · {item.task_type} · {item.assigned_role} · {item.due_offset_days} days</p>)}</div></Card></div>}

    {tab === 'documents' && <div className="grid gap-4 xl:grid-cols-[0.8fr_1.2fr]">{currentCase && <Card><h2 className="mb-3 flex items-center gap-2 font-semibold"><FileText size={17}/>Submit onboarding document</h2><form onSubmit={event=>create(event,'/api/onboarding/documents/',true)} className="grid gap-2"><select className={control} name="onboarding_case" required><option value="">Onboarding case</option>{cases.filter(item=>item.status==='in_progress').map(item=><option key={item.id} value={item.id}>{item.employee_name} · {item.start_date}</option>)}</select><input className={control} name="document_type" placeholder="Document type (e.g. PAN, bank proof)" required/><input className={control} name="display_name" placeholder="Display name" required/><input name="file" type="file" accept=".pdf,.png,.jpg,.jpeg,.docx" required className="text-xs"/><p className="text-[11px] text-slate-500">PDF, PNG, JPG, JPEG, DOCX · 10 MB maximum · stored privately</p><Button disabled={busy}><Plus size={14}/>Upload document</Button></form></Card>}{!currentCase&&<Card><h2 className="font-semibold">Documents</h2><p className="mt-2 text-sm text-slate-500">An active onboarding case is needed to submit documents.</p></Card>}<Card><h2 className="mb-3 flex items-center gap-2 font-semibold"><ShieldCheck size={17}/>Collected documents</h2><div className="space-y-2">{documents.map(doc=><div key={doc.id} className="rounded-lg bg-slate-50 p-3"><div className="flex flex-wrap items-center justify-between gap-2"><div><p className="text-sm font-semibold">{doc.display_name}</p><p className="text-xs text-slate-500">{doc.employee_name} · {doc.document_type} · <span className="capitalize">{doc.status.replace('_',' ')}</span></p>{doc.review_note&&<p className="mt-1 text-xs text-slate-500">Review: {doc.review_note}</p>}</div><button onClick={()=>download(doc)} className="text-xs font-semibold text-emerald-800"><Download size={14} className="mr-1 inline"/>Download</button></div>{isAdmin&&doc.status==='pending'&&<div className="mt-2 flex gap-2"><button disabled={busy} onClick={()=>action(`/api/onboarding/documents/${doc.id}/review/`,{decision:'accept'})} className="rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white">Accept</button><button disabled={busy} onClick={()=>action(`/api/onboarding/documents/${doc.id}/review/`,{decision:'reject'})} className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-semibold">Request correction</button></div>}</div>)}{!documents.length&&<p className="text-sm text-slate-500">No onboarding documents submitted.</p>}</div></Card></div>}
  </div>
}
