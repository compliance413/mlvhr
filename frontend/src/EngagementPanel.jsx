import { useEffect, useState } from 'react'
import { Award, Cake, Megaphone, MessageSquareHeart, Plus, Send, Sparkles } from 'lucide-react'

const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
const control = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100'
const tabs = [['announcements','Announcements'],['surveys','Pulse surveys'],['recognition','Recognition'],['celebrations','Celebrations']]

async function call(path, token, tenant, options = {}) {
  const response = await fetch(`${API}${path}`, { ...options, headers: { Authorization: `Bearer ${token}`, 'X-MLVHR-Tenant': tenant, ...(options.body instanceof FormData ? {} : options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers } })
  if (!response.ok) { let message = `Request failed (${response.status})`; try { const body = await response.json(); message = body.detail || Object.values(body).flat().join(' ') || message } catch {}; throw new Error(message) }
  return response.status === 204 ? null : response.json()
}
function Button({ children, ...props }) { return <button {...props} className={`inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-[#172442] px-3 text-xs font-semibold text-white hover:bg-[#22345c] disabled:opacity-50 ${props.className || ''}`}>{children}</button> }
function Card({ children, className = '' }) { return <div className={`rounded-xl border border-slate-200 bg-white p-4 ${className}`}>{children}</div> }

export default function EngagementPanel({ token, tenant, role, onError }) {
  const isAdmin = ['hr_admin','payroll_admin'].includes(role)
  const [tab, setTab] = useState('announcements')
  const [announcements, setAnnouncements] = useState([])
  const [surveys, setSurveys] = useState([])
  const [responses, setResponses] = useState([])
  const [recognitions, setRecognitions] = useState([])
  const [celebrations, setCelebrations] = useState([])
  const [colleagues, setColleagues] = useState([])
  const [departments, setDepartments] = useState([])
  const [busy, setBusy] = useState(false)

  async function refresh() {
    try {
      onError('')
      const [news, poll, answers, praise, events, people, depts] = await Promise.all([
        call('/api/engagement/announcements/',token,tenant), call('/api/engagement/surveys/',token,tenant),
        call('/api/engagement/survey-responses/',token,tenant), call('/api/engagement/recognitions/',token,tenant),
        call('/api/engagement/celebrations/',token,tenant), call('/api/engagement/colleagues/',token,tenant),
        call('/api/organization/departments/',token,tenant),
      ])
      setAnnouncements(news);setSurveys(poll);setResponses(answers);setRecognitions(praise);setCelebrations(events);setColleagues(people);setDepartments(depts)
    } catch(error) { onError(error.message) }
  }
  useEffect(()=>{refresh()},[tab,token,tenant])

  async function create(event,path) {
    event.preventDefault();const form=event.currentTarget;setBusy(true);onError('')
    const values=Object.fromEntries(new FormData(form).entries());for(const key of Object.keys(values))if(values[key]==='')delete values[key]
    try { await call(path,token,tenant,{method:'POST',body:JSON.stringify(values)});form.reset();await refresh() }
    catch(error){onError(error.message)}finally{setBusy(false)}
  }
  async function action(path,body={}) {
    setBusy(true);onError('')
    try { await call(path,token,tenant,{method:'POST',body:JSON.stringify(body)});await refresh() }
    catch(error){onError(error.message)}finally{setBusy(false)}
  }
  async function addQuestion(event,survey) {
    event.preventDefault();const form=event.currentTarget;setBusy(true);onError('')
    const values=Object.fromEntries(new FormData(form).entries())
    values.survey=survey.id;values.options=values.question_type==='choice'?values.options.split(',').map(item=>item.trim()).filter(Boolean):[]
    try { await call('/api/engagement/survey-questions/',token,tenant,{method:'POST',body:JSON.stringify(values)});form.reset();await refresh() }
    catch(error){onError(error.message)}finally{setBusy(false)}
  }
  async function respond(event,survey) {
    event.preventDefault();const form=event.currentTarget;setBusy(true);onError('')
    const data=new FormData(form);const answers=Object.fromEntries(survey.questions.map(question=>[question.id,data.get(question.id)]).filter(([,value])=>value!==null&&value!==''))
    try { await call(`/api/engagement/surveys/${survey.id}/respond/`,token,tenant,{method:'POST',body:JSON.stringify({answers})});await refresh() }
    catch(error){onError(error.message)}finally{setBusy(false)}
  }

  return <div className="p-4 sm:p-5">
    <nav className="mb-5 flex flex-wrap gap-1 border-b border-slate-100 pb-3">{tabs.map(([key,label])=><button key={key} onClick={()=>setTab(key)} className={`rounded-lg px-3 py-2 text-xs font-semibold ${tab===key?'bg-emerald-50 text-emerald-800':'text-slate-500 hover:bg-slate-50'}`}>{label}</button>)}</nav>
    {tab==='announcements'&&<div className="space-y-4">{isAdmin&&<Card><h2 className="mb-3 flex items-center gap-2 font-semibold"><Megaphone size={17}/>Create announcement</h2><form onSubmit={event=>create(event,'/api/engagement/announcements/')} className="grid gap-2 sm:grid-cols-2"><input className={control} name="title" placeholder="Announcement title" required/><select className={control} name="department"><option value="">All employees</option>{departments.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select><textarea className="min-h-24 rounded-lg border border-slate-200 p-3 text-sm sm:col-span-2" name="body" placeholder="Write the announcement" required/><input className={control} name="starts_at" type="datetime-local"/><input className={control} name="ends_at" type="datetime-local"/><label className="flex items-center gap-2 text-xs"><input name="pinned" type="checkbox"/>Pin announcement</label><Button disabled={busy}><Plus size={14}/>Save draft</Button></form></Card>}{announcements.map(item=><Card key={item.id}><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold text-emerald-800">{item.status} · {item.department_name||'Company wide'}{item.pinned?' · Pinned':''}</p><h3 className="mt-1 font-semibold">{item.title}</h3><p className="mt-1 text-xs text-slate-500">{item.author_name} · {new Date(item.created_at).toLocaleDateString()}</p></div>{isAdmin&&<div className="flex gap-2">{item.status==='draft'&&<Button disabled={busy} onClick={()=>action(`/api/engagement/announcements/${item.id}/publish/`)}>Publish</Button>}{item.status==='published'&&<button disabled={busy} onClick={()=>action(`/api/engagement/announcements/${item.id}/archive/`)} className="rounded-lg border border-slate-200 px-3 text-xs font-semibold">Archive</button>}</div>}</div><p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-slate-700">{item.body}</p>{item.ends_at&&<p className="mt-2 text-xs text-slate-400">Until {new Date(item.ends_at).toLocaleString()}</p>}</Card>)}{!announcements.length&&<p className="py-8 text-center text-sm text-slate-500">No announcements to show.</p>}</div>}

    {tab==='surveys'&&<div className="space-y-4">{isAdmin&&<Card><h2 className="mb-3 font-semibold">Create a pulse survey</h2><form onSubmit={event=>create(event,'/api/engagement/surveys/')} className="grid gap-2 sm:grid-cols-2"><input className={control} name="title" placeholder="Survey title" required/><select className={control} name="department"><option value="">All employees</option>{departments.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select><textarea className="min-h-20 rounded-lg border border-slate-200 p-3 text-sm sm:col-span-2" name="description" placeholder="What is this survey about?"/><input className={control} name="starts_at" type="datetime-local"/><input className={control} name="ends_at" type="datetime-local"/><label className="flex items-center gap-2 text-xs"><input name="anonymous" type="checkbox" defaultChecked/>Anonymous responses</label><Button disabled={busy}><Plus size={14}/>Save draft survey</Button></form></Card>}{surveys.map(survey=><Card key={survey.id}><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">{survey.status} · {survey.anonymous?'Anonymous':'Named'} · {survey.department_name||'All employees'}</p><h3 className="mt-1 font-semibold">{survey.title}</h3><p className="mt-1 text-xs text-slate-500">{survey.question_count} questions · {survey.response_count} response(s){survey.ends_at?` · Closes ${new Date(survey.ends_at).toLocaleString()}`:''}</p></div>{isAdmin&&<div className="flex gap-2">{survey.status==='draft'&&<Button disabled={busy} onClick={()=>action(`/api/engagement/surveys/${survey.id}/open/`)}>Open survey</Button>}{survey.status==='active'&&<button disabled={busy} onClick={()=>action(`/api/engagement/surveys/${survey.id}/close/`)} className="rounded-lg border border-slate-200 px-3 text-xs font-semibold">Close</button>}</div>}</div>{survey.description&&<p className="mt-2 text-sm text-slate-600">{survey.description}</p>}{isAdmin&&survey.status==='draft'&&<form onSubmit={event=>addQuestion(event,survey)} className="mt-4 grid gap-2 rounded-lg bg-slate-50 p-3 sm:grid-cols-[1fr_150px_1fr_auto]"><input className={control} name="prompt" placeholder="Question" required/><select className={control} name="question_type"><option value="text">Free text</option><option value="rating">Rating 1–5</option><option value="choice">Single choice</option></select><input className={control} name="options" placeholder="Choice options, comma separated"/><Button disabled={busy}><Plus size={13}/>Add question</Button></form>}{survey.questions.map(question=><div key={question.id} className="mt-3 rounded-lg bg-slate-50 p-3"><p className="text-sm font-medium">{question.prompt}{question.required?' *':''}</p>{!isAdmin&&survey.status==='active'&&!survey.has_responded&&<div className="mt-2">{question.question_type==='text'?<textarea name={question.id} form={`survey-${survey.id}`} className="min-h-16 w-full rounded-lg border border-slate-200 p-3 text-sm"/>:question.question_type==='rating'?<select name={question.id} form={`survey-${survey.id}`} className={`${control} max-w-48`}><option value="">Choose rating</option>{[1,2,3,4,5].map(n=><option key={n} value={n}>{n}</option>)}</select>:<select name={question.id} form={`survey-${survey.id}`} className={control}><option value="">Choose one</option>{question.options.map(option=><option key={option} value={option}>{option}</option>)}</select>}</div>}</div>)}{!isAdmin&&survey.status==='active'&&!survey.has_responded&&survey.questions.length>0&&<form id={`survey-${survey.id}`} onSubmit={event=>respond(event,survey)} className="mt-3"><Button disabled={busy}><Send size={14}/>Submit response</Button></form>}{!isAdmin&&survey.has_responded&&<p className="mt-3 text-sm font-medium text-emerald-800">Your response has been recorded.</p>}{!survey.questions.length&&<p className="mt-3 text-sm text-slate-500">No questions have been added.</p>}</Card>)}{!surveys.length&&<p className="py-8 text-center text-sm text-slate-500">No surveys available.</p>}{isAdmin&&responses.length>0&&<Card><h3 className="font-semibold">Recent survey responses</h3><div className="mt-3 space-y-2">{responses.slice(0,8).map(response=><div key={response.id} className="rounded-lg bg-slate-50 p-3"><p className="text-xs font-semibold">{response.survey_title} · {new Date(response.submitted_at).toLocaleString()}</p>{response.answers.map(answer=><p key={answer.question} className="mt-1 text-xs text-slate-600">{answer.question_prompt}: {String(answer.answer)}</p>)}</div>)}</div></Card>}</div>}

    {tab==='recognition'&&<div className="grid gap-4 xl:grid-cols-[0.8fr_1.2fr]">{<Card><h2 className="mb-3 flex items-center gap-2 font-semibold"><MessageSquareHeart size={17}/>Recognize a colleague</h2><form onSubmit={event=>create(event,'/api/engagement/recognitions/')} className="grid gap-2"><select className={control} name="recipient" required><option value="">Colleague</option>{colleagues.map(person=><option key={person.id} value={person.id}>{person.name}{person.department?` · ${person.department}`:''}</option>)}</select><input className={control} name="badge" defaultValue="Thank you" placeholder="Recognition badge"/><select className={control} name="visibility"><option value="company">Share with company</option><option value="private">Private to recipient</option></select><textarea className="min-h-24 rounded-lg border border-slate-200 p-3 text-sm" name="message" placeholder="What would you like to thank them for?" required/><Button disabled={busy}><Sparkles size={14}/>Send recognition</Button></form></Card>}<Card><h2 className="mb-3 font-semibold">Recognition wall</h2><div className="space-y-3">{recognitions.map(item=><div key={item.id} className="rounded-lg bg-slate-50 p-3"><div className="flex items-center gap-2"><span className="grid h-8 w-8 place-items-center rounded-full bg-emerald-100 text-emerald-800"><Award size={16}/></span><div><p className="text-sm font-semibold">{item.recipient_name} <span className="font-normal text-slate-500">· {item.badge}</span></p><p className="text-[11px] text-slate-500">From {item.sender_name} · {new Date(item.created_at).toLocaleDateString()}</p></div></div><p className="mt-2 text-sm text-slate-700">{item.message}</p></div>)}{!recognitions.length&&<p className="text-sm text-slate-500">No recognition has been shared yet.</p>}</div></Card></div>}

    {tab==='celebrations'&&<Card><h2 className="mb-3 flex items-center gap-2 font-semibold"><Cake size={17}/>Upcoming birthdays and work anniversaries</h2><p className="mb-3 text-xs text-slate-500">The next 30 days across your company.</p><div className="grid gap-2 sm:grid-cols-2">{celebrations.map((item,index)=><div key={`${item.employee_id}-${item.event_type}-${index}`} className="flex items-center justify-between rounded-lg bg-slate-50 p-3"><div><p className="text-sm font-semibold">{item.employee_name}</p><p className="text-xs capitalize text-slate-500">{item.department_name||'Employee'} · {item.event_type.replace('_',' ')}{item.years?` · ${item.years} years`:''}</p></div><div className="text-right"><p className="text-sm font-semibold">{new Date(`${item.event_date}T00:00:00`).toLocaleDateString(undefined,{month:'short',day:'numeric'})}</p><p className="text-[11px] text-slate-500">{item.days_until===0?'Today':`In ${item.days_until} day(s)`}</p></div></div>)}{!celebrations.length&&<p className="text-sm text-slate-500">No celebrations in the next 30 days.</p>}</div></Card>}
  </div>
}
