import { useEffect, useState } from 'react'
import { Award, BookOpenCheck, Check, Download, ExternalLink, Plus } from 'lucide-react'

const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
const control = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100'

async function call(path, token, tenant, options = {}) {
  const response = await fetch(`${API}${path}`, { ...options, headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant, ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers } })
  if (!response.ok) { let message = `Request failed (${response.status})`; try { const body = await response.json(); message = body.detail || Object.values(body).flat().join(' ') || message } catch {}; throw new Error(message) }
  return response.status === 204 ? null : response.json()
}
function Button({ children, ...props }) { return <button {...props} className={`inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-[#172442] px-3 text-xs font-semibold text-white hover:bg-[#22345c] disabled:opacity-50 ${props.className || ''}`}>{children}</button> }
function Card({ children, className = '' }) { return <div className={`rounded-xl border border-slate-200 bg-white p-4 ${className}`}>{children}</div> }

export default function LearningPanel({ token, tenant, role, employees, onError }) {
  const isAdmin = ['hr_admin', 'payroll_admin'].includes(role)
  const canAssign = isAdmin || role === 'manager'
  const [courses, setCourses] = useState([])
  const [assignments, setAssignments] = useState([])
  const [busy, setBusy] = useState(false)

  async function refresh() {
    try {
      onError('')
      const [courseRows, assignmentRows] = await Promise.all([
        call('/api/learning/courses/', token, tenant), call('/api/learning/assignments/', token, tenant),
      ])
      setCourses(courseRows); setAssignments(assignmentRows)
    } catch (error) { onError(error.message) }
  }
  useEffect(() => { refresh() }, [token, tenant])

  async function create(event, path) {
    event.preventDefault(); const form = event.currentTarget; setBusy(true); onError('')
    const values = Object.fromEntries(new FormData(form).entries())
    for (const key of Object.keys(values)) if (values[key] === '') delete values[key]
    try { await call(path, token, tenant, { method: 'POST', body: JSON.stringify(values) }); form.reset(); await refresh() }
    catch (error) { onError(error.message) } finally { setBusy(false) }
  }
  async function action(path, body = {}) {
    setBusy(true); onError('')
    try { await call(path, token, tenant, { method: 'POST', body: JSON.stringify(body) }); await refresh() }
    catch (error) { onError(error.message) } finally { setBusy(false) }
  }
  async function certificate(assignment) {
    try {
      const response = await fetch(`${API}/api/learning/assignments/${assignment.id}/certificate/`, { headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant } })
      if (!response.ok) throw new Error('Certificate download failed.')
      const url = URL.createObjectURL(await response.blob()); const anchor = document.createElement('a'); anchor.href = url; anchor.download = `MLVHR-certificate-${assignment.employee_number}-${assignment.course_code}.pdf`; anchor.click(); URL.revokeObjectURL(url)
    } catch (error) { onError(error.message) }
  }

  return <div className="space-y-5 p-4 sm:p-5">
    {isAdmin && <Card><h2 className="mb-3 flex items-center gap-2 font-semibold"><BookOpenCheck size={17}/>Create learning course</h2><form onSubmit={event=>create(event,'/api/learning/courses/')} className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4"><input className={control} name="code" placeholder="Course code" required/><input className={control} name="title" placeholder="Course title" required/><input className={control} name="category" placeholder="Category"/><input className={control} name="provider" placeholder="Provider"/><input className={control} name="duration_hours" type="number" min="0" step="0.5" placeholder="Duration (hours)"/><select className={control} name="delivery_mode"><option value="self_paced">Self paced</option><option value="instructor_led">Instructor led</option><option value="external">External</option></select><input className={control} name="course_url" type="url" placeholder="Course URL (optional)"/><label className="flex items-center gap-2 text-xs"><input type="checkbox" name="certificate_awarded"/>Award completion certificate</label><textarea className="min-h-20 rounded-lg border border-slate-200 p-3 text-sm sm:col-span-2" name="description" placeholder="Course description"/><Button disabled={busy}><Plus size={14}/>Save course</Button></form></Card>}
    {canAssign && <Card><h2 className="mb-3 font-semibold">Assign a course</h2><form onSubmit={event=>create(event,'/api/learning/assignments/')} className="grid gap-2 sm:grid-cols-3"><select className={control} name="course" required><option value="">Active course</option>{courses.filter(item=>item.active).map(item=><option key={item.id} value={item.id}>{item.code} · {item.title}</option>)}</select><select className={control} name="employee" required><option value="">Employee</option>{employees.map(item=><option key={item.id} value={item.id}>{item.legal_name} · {item.employee_number}</option>)}</select><input className={control} name="due_date" type="date"/><Button disabled={busy}><Plus size={14}/>Assign course</Button></form><p className="mt-2 text-xs text-slate-500">Managers can assign learning only to direct reports.</p></Card>}
    {isAdmin && <div className="grid gap-3 md:grid-cols-2">{courses.map(course=><Card key={course.id}><div className="flex items-start justify-between gap-3"><div><p className="text-xs font-semibold text-emerald-800">{course.code} · {course.category||'Learning'} · {course.active?'Active':'Inactive'}</p><h3 className="mt-1 font-semibold">{course.title}</h3><p className="mt-1 text-xs text-slate-500">{course.provider||'MLVHR'} · {course.duration_hours||'—'} hours · {course.assignment_count} assigned</p></div>{course.certificate_awarded&&<Award size={18} className="text-emerald-700"/>}</div><p className="mt-2 text-sm text-slate-600">{course.description||'No description provided.'}</p>{course.course_url&&<a href={course.course_url} target="_blank" rel="noreferrer" className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-emerald-800">Open course <ExternalLink size={13}/></a>}</Card>)}</div>}
    {!isAdmin && <Card><h2 className="mb-3 flex items-center gap-2 font-semibold"><BookOpenCheck size={17}/>Course catalog</h2><div className="grid gap-3 md:grid-cols-2">{courses.map(course=><div key={course.id} className="rounded-lg bg-slate-50 p-3"><div className="flex items-start justify-between"><div><p className="text-xs font-semibold text-emerald-800">{course.code} · {course.category||'Learning'}</p><p className="mt-1 text-sm font-semibold">{course.title}</p><p className="mt-1 text-xs text-slate-500">{course.provider||'MLVHR'} · {course.duration_hours||'—'} hours</p></div>{course.certificate_awarded&&<Award size={17} className="text-emerald-700"/>}</div><p className="mt-2 text-sm text-slate-600">{course.description||'No description provided.'}</p>{course.course_url&&<a href={course.course_url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-emerald-800">Open course <ExternalLink size={13}/></a>}</div>)}{!courses.length&&<p className="text-sm text-slate-500">No active courses are available.</p>}</div></Card>}
    <Card><h2 className="mb-3 font-semibold">{isAdmin?'Assignments and completion':'My learning'}</h2><div className="space-y-3">{assignments.map(item=><div key={item.id} className="rounded-lg bg-slate-50 p-3"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">{item.status.replace('_',' ')} · {item.progress}%</p><h3 className="mt-1 font-semibold">{item.course_title}</h3><p className="mt-1 text-xs text-slate-500">{item.employee_name} · {item.employee_number} · Due {item.due_date||'—'}{item.score!==null?` · Score ${item.score}`:''}</p></div>{item.certificate_available&&<button onClick={()=>certificate(item)} className="text-xs font-semibold text-emerald-800"><Download size={14} className="mr-1 inline"/>Certificate</button>}</div><div className="mt-3 flex flex-wrap items-center gap-2">{item.status==='assigned'&&<Button disabled={busy} onClick={()=>action(`/api/learning/assignments/${item.id}/start/`)}>Start course</Button>}{item.status!=='completed'&&item.status!=='cancelled'&&<><label className="flex items-center gap-2 text-xs text-slate-500">Progress <input aria-label="Course progress" type="number" min="0" max="99" defaultValue={item.progress} onBlur={event=>{const progress=Number(event.target.value);if(progress!==item.progress)action(`/api/learning/assignments/${item.id}/progress/`,{progress})}} className="h-8 w-16 rounded border border-slate-200 bg-white px-2"/>%</label><Button disabled={busy} onClick={()=>action(`/api/learning/assignments/${item.id}/complete/`)}><Check size={14}/>Mark complete</Button></>}</div></div>)}{!assignments.length&&<p className="text-sm text-slate-500">No learning assignments yet.</p>}</div></Card>
  </div>
}
