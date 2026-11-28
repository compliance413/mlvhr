import { useEffect, useState } from 'react'
import { Award, BarChart3, Check, Plus, Send, UsersRound } from 'lucide-react'

const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
const control = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100'
const tabs = [['cycles', 'Review cycles'], ['goals', 'Goals & OKRs'], ['reviews', 'Reviews'], ['feedback', '360 feedback']]

async function call(path, token, tenant, options = {}) {
  const response = await fetch(`${API}${path}`, { ...options, headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant, ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers } })
  if (!response.ok) { let message = `Request failed (${response.status})`; try { const body = await response.json(); message = body.detail || Object.values(body).flat().join(' ') || message } catch {}; throw new Error(message) }
  return response.status === 204 ? null : response.json()
}
function Button({ children, ...props }) { return <button {...props} className={`inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-[#172442] px-3 text-xs font-semibold text-white hover:bg-[#22345c] disabled:opacity-50 ${props.className || ''}`}>{children}</button> }
function Card({ children, className = '' }) { return <div className={`rounded-xl border border-slate-200 bg-white p-4 ${className}`}>{children}</div> }

export default function PerformancePanel({ token, tenant, role, employees, onError }) {
  const isAdmin = ['hr_admin', 'payroll_admin'].includes(role)
  const isManager = role === 'manager'
  const [tab, setTab] = useState('cycles')
  const [me, setMe] = useState(null)
  const [cycles, setCycles] = useState([])
  const [goals, setGoals] = useState([])
  const [reviews, setReviews] = useState([])
  const [requests, setRequests] = useState([])
  const [members, setMembers] = useState([])
  const [busy, setBusy] = useState(false)

  async function refresh() {
    try {
      onError('')
      const values = await Promise.all([
        call('/api/performance/cycles/', token, tenant), call('/api/performance/goals/', token, tenant),
        call('/api/performance/reviews/', token, tenant), call('/api/performance/feedback-requests/', token, tenant),
        call('/api/performance/members/', token, tenant), me ? Promise.resolve(me) : call('/api/auth/me/', token),
      ])
      setCycles(values[0]); setGoals(values[1]); setReviews(values[2]); setRequests(values[3]); setMembers(values[4]); if (!me) setMe(values[5])
    } catch (error) { onError(error.message) }
  }
  useEffect(() => { refresh() }, [tab, token, tenant])

  async function create(event, path) {
    event.preventDefault(); const form=event.currentTarget; setBusy(true); onError('')
    const body=Object.fromEntries(new FormData(form).entries()); for(const key of Object.keys(body)) if(body[key]==='') delete body[key]
    try { await call(path,token,tenant,{method:'POST',body:JSON.stringify(body)}); form.reset(); await refresh() }
    catch(error){onError(error.message)} finally{setBusy(false)}
  }
  async function action(path, body = {}, method = 'POST') {
    setBusy(true); onError('')
    try { await call(path,token,tenant,{method,body:JSON.stringify(body)}); await refresh() }
    catch(error){onError(error.message)} finally{setBusy(false)}
  }
  async function submitReview(event, review) {
    event.preventDefault(); const form=event.currentTarget; setBusy(true); onError('')
    const body=Object.fromEntries(new FormData(form).entries()); if(body.rating==='') delete body.rating
    try { await call(`/api/performance/reviews/${review.id}/`,token,tenant,{method:'PATCH',body:JSON.stringify(body)}); await call(`/api/performance/reviews/${review.id}/submit/`,token,tenant,{method:'POST',body:'{}'}); await refresh() }
    catch(error){onError(error.message)} finally{setBusy(false)}
  }
  async function respond(event, request) {
    event.preventDefault(); const form=event.currentTarget; setBusy(true); onError('')
    const body=Object.fromEntries(new FormData(form).entries()); if(body.rating==='') delete body.rating
    try { await call(`/api/performance/feedback-requests/${request.id}/respond/`,token,tenant,{method:'POST',body:JSON.stringify(body)}); form.reset(); await refresh() }
    catch(error){onError(error.message)} finally{setBusy(false)}
  }

  const visibleTabs = tabs
  return <div className="p-4 sm:p-5">
    <nav className="mb-5 flex flex-wrap gap-1 border-b border-slate-100 pb-3">{visibleTabs.map(([key,label])=><button key={key} onClick={()=>setTab(key)} className={`rounded-lg px-3 py-2 text-xs font-semibold ${tab===key?'bg-emerald-50 text-emerald-800':'text-slate-500 hover:bg-slate-50'}`}>{label}</button>)}</nav>
    {tab==='cycles'&&<div className="space-y-4">{isAdmin&&<Card><h2 className="mb-3 flex items-center gap-2 font-semibold"><BarChart3 size={17}/>Create a review cycle</h2><form onSubmit={event=>create(event,'/api/performance/cycles/')} className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5"><input name="name" className={control} placeholder="Cycle name" required/><input name="start_date" type="date" className={control} required/><input name="end_date" type="date" className={control} required/><input name="self_review_due" type="date" className={control}/><input name="manager_review_due" type="date" className={control}/><Button disabled={busy}><Plus size={14}/>Create cycle</Button></form></Card>}{cycles.map(cycle=><Card key={cycle.id}><div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">{cycle.status}</p><h3 className="mt-1 font-semibold">{cycle.name}</h3><p className="mt-1 text-xs text-slate-500">{cycle.start_date} — {cycle.end_date} · {cycle.review_count} review(s)</p></div>{isAdmin&&<div className="flex flex-wrap gap-2">{cycle.status==='planned'&&<Button disabled={busy} onClick={()=>action(`/api/performance/cycles/${cycle.id}/open/`)}>Open cycle</Button>}{cycle.status==='open'&&<><Button disabled={busy} onClick={()=>action(`/api/performance/cycles/${cycle.id}/initialize/`)}><UsersRound size={14}/>Generate reviews</Button><button disabled={busy} onClick={()=>action(`/api/performance/cycles/${cycle.id}/close/`)} className="rounded-lg border border-slate-200 px-3 text-xs font-semibold">Close</button></>}</div>}</div></Card>)}{!cycles.length&&<p className="py-8 text-center text-sm text-slate-500">No review cycles set up yet.</p>}</div>}

    {tab==='goals'&&<div className="space-y-4">{(isAdmin||isManager||role==='employee')&&<Card><h2 className="mb-3 font-semibold">Add goal or OKR</h2><form onSubmit={event=>create(event,'/api/performance/goals/')} className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4"><select name="cycle" className={control} required><option value="">Open cycle</option>{cycles.filter(item=>item.status==='open').map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select>{role==='employee'?<input type="hidden" name="employee" value={employees.find(item=>item.user_email===me?.email)?.id||''}/>:<select name="employee" className={control} required><option value="">Employee</option>{employees.map(item=><option key={item.id} value={item.id}>{item.legal_name} · {item.employee_number}</option>)}</select>}<input className={control} name="title" placeholder="Goal / objective" required/><input className={control} name="success_measure" placeholder="Success measure"/><input className={control} name="target_value" placeholder="Target value"/><input className={control} name="weight" type="number" min="0" max="100" placeholder="Weight %"/><input className={control} name="due_date" type="date"/><textarea className="min-h-20 rounded-lg border border-slate-200 p-3 text-sm lg:col-span-2" name="description" placeholder="Description"/><Button disabled={busy}><Plus size={14}/>Add goal</Button></form></Card>}<div className="grid gap-3 lg:grid-cols-2">{goals.map(goal=><Card key={goal.id}><div className="flex items-start justify-between gap-3"><div><p className="text-xs font-semibold text-emerald-800">{goal.cycle_name} · {goal.status}</p><h3 className="mt-1 font-semibold">{goal.title}</h3><p className="mt-1 text-xs text-slate-500">{goal.employee_name} · {goal.weight}% weight · Due {goal.due_date||'—'}</p></div><Award className="text-emerald-700" size={18}/></div><p className="mt-2 text-sm text-slate-600">{goal.description||goal.success_measure||'No additional details.'}</p><div className="mt-3 flex items-center gap-3"><div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-emerald-600" style={{width:`${goal.progress}%`}}/></div><span className="text-xs font-semibold">{goal.progress}%</span>{goal.cycle_status!=='closed'&&<input aria-label="Goal progress" type="number" min="0" max="100" defaultValue={goal.progress} onBlur={event=>{const value=Number(event.target.value);if(value!==goal.progress)action(`/api/performance/goals/${goal.id}/`,{progress:value},'PATCH')}} className="h-8 w-16 rounded border border-slate-200 px-2 text-xs"/>}</div></Card>)}</div>{!goals.length&&<p className="py-8 text-center text-sm text-slate-500">No goals recorded for your view.</p>}</div>}

    {tab==='reviews'&&<div className="space-y-3">{reviews.map(review=><Card key={review.id}><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">{review.review_type} · {review.status}</p><h3 className="mt-1 font-semibold">{review.employee_name} · {review.cycle_name}</h3><p className="mt-1 text-xs text-slate-500">Reviewer: {review.reviewer_name}{review.rating?` · Rating ${review.rating}/5`:''}</p></div>{isAdmin&&review.status==='submitted'&&<Button disabled={busy} onClick={()=>action(`/api/performance/reviews/${review.id}/approve/`)}><Check size={14}/>Approve review</Button>}</div>{review.status==='draft'&&(review.reviewer===me?.id||isAdmin)&&<form onSubmit={event=>submitReview(event,review)} className="mt-3 grid gap-2">{review.review_type==='self'?<textarea className="min-h-24 rounded-lg border border-slate-200 p-3 text-sm" name="self_reflection" defaultValue={review.self_reflection} placeholder="Reflect on outcomes, strengths and development goals" required/>:<><textarea className="min-h-24 rounded-lg border border-slate-200 p-3 text-sm" name="manager_feedback" defaultValue={review.manager_feedback} placeholder="Manager feedback" required/><label className="max-w-44 text-xs text-slate-500">Overall rating (1–5)<input className={`${control} mt-1`} type="number" name="rating" min="1" max="5" step="0.5" defaultValue={review.rating||''} required/></label></>}<Button disabled={busy}><Send size={14}/>Submit review</Button></form>}{review.self_reflection&&review.status!=='draft'&&<p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm">Self reflection: {review.self_reflection}</p>}{review.manager_feedback&&review.status!=='draft'&&<p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm">Manager feedback: {review.manager_feedback}</p>}</Card>)}{!reviews.length&&<p className="py-8 text-center text-sm text-slate-500">No reviews yet. HR can open a cycle and generate reviews.</p>}</div>}

    {tab==='feedback'&&<div className="space-y-4">{(isAdmin||isManager)&&<Card><h2 className="mb-3 font-semibold">Request 360 feedback</h2><form onSubmit={event=>create(event,'/api/performance/feedback-requests/')} className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4"><select className={control} name="review" required><option value="">Review to support</option>{reviews.filter(item=>item.review_type==='manager'&&item.status!=='approved').map(item=><option key={item.id} value={item.id}>{item.employee_name} · {item.cycle_name}</option>)}</select><select className={control} name="requested_from" required><option value="">Ask a colleague</option>{members.filter(item=>item.id!==me?.id).map(item=><option key={item.id} value={item.id}>{item.full_name} · {item.role.replace('_',' ')}</option>)}</select><input className={control} name="due_date" type="date"/><label className="flex items-center gap-2 text-xs"><input type="checkbox" name="anonymous" defaultChecked/>Anonymous to employee</label><Button disabled={busy}><Plus size={14}/>Request feedback</Button></form></Card>}{requests.map(request=><Card key={request.id}><div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">{request.status} · {request.anonymous?'Anonymous':'Named'} feedback</p><h3 className="mt-1 font-semibold">{request.employee_name} · {request.review_type} review</h3><p className="mt-1 text-xs text-slate-500">Due {request.due_date||'—'} · For {request.requested_from_label}</p></div>{request.feedback?.rating&&<span className="text-sm font-semibold">{request.feedback.rating}/5</span>}</div>{request.feedback&&<div className="mt-3 grid gap-2 sm:grid-cols-2"><p className="rounded-lg bg-slate-50 p-3 text-sm"><b>Strengths</b><br/>{request.feedback.strengths||'—'}</p><p className="rounded-lg bg-slate-50 p-3 text-sm"><b>Development areas</b><br/>{request.feedback.development_areas||'—'}</p></div>}{request.status==='pending'&&request.requested_from===me?.id&&<form onSubmit={event=>respond(event,request)} className="mt-3 grid gap-2 sm:grid-cols-3"><input className={control} name="rating" type="number" min="1" max="5" step="0.5" placeholder="Rating (optional)"/><textarea className="min-h-16 rounded-lg border border-slate-200 p-3 text-sm" name="strengths" placeholder="Strengths"/><textarea className="min-h-16 rounded-lg border border-slate-200 p-3 text-sm" name="development_areas" placeholder="Development areas"/><Button disabled={busy}>Submit peer feedback</Button></form>}</Card>)}{!requests.length&&<p className="py-8 text-center text-sm text-slate-500">No 360 feedback requests.</p>}</div>}
  </div>
}
