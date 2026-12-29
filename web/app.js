const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const stages = {new:'Новый',contacted:'Контакт',qualified:'Квалификация',proposal:'Предложение',negotiation:'Переговоры',won:'Выигран',lost:'Проигран'};
const priorities = {low:'Низкий',medium:'Средний',high:'Высокий'};
const taskStatuses = {pending:'Ожидает',in_progress:'В работе',completed:'Завершена',cancelled:'Отменена'};
const taskTypes = {call:'Позвонить',proposal:'Отправить предложение',meeting:'Назначить встречу',reminder:'Напомнить о себе',documents:'Подготовить документы',other:'Другое'};
const interactionTypes = {call:'Звонок',email:'Email',meeting:'Встреча',message:'Сообщение',note:'Заметка'};
const icons = {
  dashboard:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  leads:'<path d="M4 6h16M4 12h16M4 18h11"/>',
  pipeline:'<path d="M4 5h16l-6 7v6l-4 2v-8z"/>',
  contacts:'<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6m2 3a5 5 0 0 1 3 5"/>',
  tasks:'<rect x="4" y="4" width="16" height="17" rx="2"/><path d="m8 12 3 3 5-6"/>',
  managers:'<circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',
  sources:'<circle cx="12" cy="12" r="3"/><path d="M12 2v4m0 12v4M2 12h4m12 0h4"/>',
  reports:'<path d="M4 20V5m0 15h17M8 16v-4m5 4V8m5 8V4"/>',
  exchange:'<path d="M4 8h15l-4-4m4 4-4 4M20 16H5l4-4m-4 4 4 4"/>'
};
const pages = {dashboard:'Обзор',leads:'Лиды',pipeline:'Воронка',tasks:'Задачи',contacts:'Контакты',managers:'Менеджеры',sources:'Источники',reports:'Отчёты',exchange:'Импорт и экспорт'};
let state = {page:'dashboard', data:null, analytics:null, filters:{}, reportFilters:{}, leadFilters:{}, selected:new Set(), taskFilter:'all', importFile:null, importInfo:null};
let toastTimer;
function toast(message, error=false) {
  const t=$('#toast'); t.textContent=message; t.className=error?'error':''; t.style.display='block';
  clearTimeout(toastTimer); toastTimer=setTimeout(()=>t.style.display='none',4000);
}
async function api(path, method='GET', body) {
  const r=await fetch('/workspace/api'+path,{method,headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
  if(!r.ok){let e=await r.json().catch(()=>({}));let d=e.detail;throw Error(Array.isArray(d)?d.map(x=>x.msg).join('; '):d||'Не удалось выполнить действие');}
  return r;
}
async function refresh() {
  state.data=await (await api('/data')).json();
  if(['dashboard','reports'].includes(state.page)) {
    const f=state.page==='dashboard'?state.filters:state.reportFilters;
    const q=new URLSearchParams(Object.entries(f).filter(([,v])=>v));
    state.analytics=await (await api('/analytics?'+q)).json();
  }
  render();
}
const money = n => new Intl.NumberFormat('ru-RU',{maximumFractionDigits:0}).format(n||0)+' ₽';
const num = n => new Intl.NumberFormat('ru-RU').format(n||0);
const date = v => v?new Date(v).toLocaleDateString('ru-RU',{day:'2-digit',month:'short',year:'numeric'}):'—';
const dateTime = v => v?new Date(v).toLocaleString('ru-RU',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'}):'—';
const dtInput = v => v?String(v).slice(0,16):'';
const byId = (list,id) => state.data[list].find(x=>x.id===Number(id));
const managerName = id => byId('managers',id)?.name || 'Не назначен';
const pill = (v,labels) => `<span class="pill ${esc(v)}">${esc(labels[v]||v)}</span>`;
const btn = (label,action,id='',cls='') => `<button type="button" class="btn ${cls}" data-action="${action}" data-id="${esc(id)}">${label}</button>`;
const opt = (obj,selected='',empty=null) => (empty===null?'':`<option value="">${esc(empty)}</option>`)+Object.entries(obj).map(([k,v])=>`<option value="${esc(k)}" ${String(k)===String(selected)?'selected':''}>${esc(v)}</option>`).join('');
const choices = (list,filter=()=>true) => Object.fromEntries(state.data[list].filter(filter).map(x=>[x.id,x.name||x.title]));
const sourceChoices = () => Object.fromEntries(state.data.sources.map(x=>[x.name,x.name]));
const head = (title,sub,actions='',eyebrow='Рабочее место') => `<div class="page-head"><div><div class="eyebrow">${eyebrow}</div><h1>${title}</h1><p class="sub">${sub}</p></div><div class="actions">${actions}</div></div>`;
const panel = (title,sub,body,extra='') => `<section class="panel"><div class="panel-head"><div><h2>${title}</h2>${sub?`<p class="sub">${sub}</p>`:''}</div>${extra}</div>${body}</section>`;
const table = (headers,rows) => rows.length?`<div class="table-wrap"><table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:'<div class="empty">Пока нет записей</div>';
const field = (label,name,value='',type='text',attrs='') => `<label class="field"><span>${label}</span><input name="${name}" type="${type}" value="${esc(value)}" ${attrs}></label>`;
const select = (label,name,options,value='',empty=null) => `<label class="field"><span>${label}</span><select name="${name}">${opt(options,value,empty)}</select></label>`;
const area = (label,name,value='') => `<label class="field wide"><span>${label}</span><textarea name="${name}">${esc(value)}</textarea></label>`;
function filterBar(f,kind='analytics') {
  return `<div class="filters" data-filter-group="${kind}">
    <label class="field"><span>С даты</span><input type="date" name="start" value="${esc(f.start)}"></label>
    <label class="field"><span>По дату</span><input type="date" name="end" value="${esc(f.end)}"></label>
    ${select('Менеджер','manager',choices('managers'),f.manager,'Все менеджеры')}
    ${select('Источник','source',sourceChoices(),f.source,'Все источники')}
    ${select('Этап','status',stages,f.status,'Все этапы')}
    <button class="btn" data-action="reset-filter" data-id="${kind}">Сбросить</button></div>`;
}
function metric(label,value,symbol,tone='') {
  return `<div class="metric ${tone}"><div class="metric-top">${label}<span class="metric-icon">${symbol}</span></div><strong>${value}</strong></div>`;
}
function chart(days) {
  const entries=Object.entries(days);
  if(!entries.length)return '<div class="empty">Нет данных за выбранный период</div>';
  const max=Math.max(...entries.map(x=>x[1]),1), w=520,h=175,left=32,right=10,top=10,bottom=30;
  const points=entries.map(([d,n],i)=>[left+(w-left-right)*(entries.length===1?.5:i/(entries.length-1)),top+(h-top-bottom)*(1-n/max)]);
  const line=points.map(p=>p.join(',')).join(' ');
  const area=`${points[0][0]},${h-bottom} ${line} ${points.at(-1)[0]},${h-bottom}`;
  const grid=Array.from({length:5},(_,i)=>{const y=top+(h-top-bottom)*i/4;return `<line class="chart-grid" x1="${left}" x2="${w-right}" y1="${y}" y2="${y}"/><text x="2" y="${y+4}">${Math.round(max*(1-i/4))}</text>`;}).join('');
  const labels=[...new Set([0,Math.floor((entries.length-1)/2),entries.length-1])].map(i=>`<text x="${points[i][0]}" y="171" text-anchor="middle">${esc(entries[i][0].slice(5).split('-').reverse().join('.'))}</text>`).join('');
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="Динамика поступления лидов"><defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#3b82f6" stop-opacity=".48"/><stop offset="1" stop-color="#3b82f6" stop-opacity=".02"/></linearGradient></defs>${grid}<polygon points="${area}" fill="url(#area)"/><polyline points="${line}" fill="none" stroke="#60a5fa" stroke-width="2.5" stroke-linejoin="round"/>${labels}</svg>`;
}
function bars(items) {
  const max=Math.max(...items.map(x=>x[1]),1);
  return items.length?items.map(([label,n])=>`<div class="bar-row"><span>${esc(label)}</span><div class="track"><div class="fill" style="width:${n/max*100}%"></div></div><b>${num(n)}</b></div>`).join(''):'<div class="empty">Нет данных</div>';
}
function funnel(a) {
  const max=Math.max(...Object.values(a.stages),1);
  return Object.entries(stages).map(([s,label])=>`<div class="funnel-row"><span>${label}</span><div class="track"><div class="fill" style="width:${a.stages[s]/max*100}%"></div></div><b>${a.stages[s]}</b></div>`).join('');
}
function leadRows(leads) {
  return leads.map(l=>[`<button class="link-btn" data-action="detail" data-id="${l.id}">${esc(l.name)}</button><div class="muted">${esc(l.company||'')}</div>`,pill(l.status,stages),esc(l.source),esc(managerName(l.assigned_to)),money(l.deal_value)]);
}
function filteredLeads(f) {
  return state.data.leads.filter(l=>(!f.start||l.created_at.slice(0,10)>=f.start)&&(!f.end||l.created_at.slice(0,10)<=f.end)&&(!f.manager||l.assigned_to===Number(f.manager))&&(!f.source||l.source===f.source)&&(!f.status||l.status===f.status)&&(!f.search||[l.name,l.company,l.email,l.phone].some(v=>String(v||'').toLowerCase().includes(f.search.toLowerCase()))));
}
function dashboard() {
  const a=state.analytics;
  return head('Обзор продаж','Заявки, сделки и следующие действия в одном месте.',btn('+ Новый лид','new-lead','','primary'),'Панель управления')+
    filterBar(state.filters)+
    `<div class="metrics">${metric('Всего лидов',num(a.total),'▤')}${metric('Активные',num(a.active),'◈')}${metric('Выиграно',num(a.won),'✓','green')}${metric('Конверсия',a.conversion+'%','↗','green')}${metric('Выручка',money(a.revenue),'₽','amber')}</div>
    <div class="notice">Новые за период: <b>${num(a.total)}</b> · Проиграно: <b>${num(a.lost)}</b> · Потенциал: <b>${money(a.potential)}</b> · Просрочено задач: <b>${a.overdue}</b> · Контакты к сроку: <b>${a.followups}</b></div>
    <div class="grid2">${panel('Динамика заявок','Количество новых лидов по дням',chart(a.days))}${panel('Воронка продаж','Текущие этапы сделок',funnel(a),'<button class="link-btn" data-action="go" data-id="pipeline">Открыть →</button>')}</div>
    <div class="grid2">${panel('Источники','Лиды по каналу поступления',bars(Object.entries(a.sources).sort((x,y)=>y[1].total-x[1].total).slice(0,6).map(([k,v])=>[k,v.total])))}${panel('Задачи к сроку','Просроченные и ближайшие',dueList())}</div>
    ${panel('Последние заявки','Недавно добавленные лиды',table(['Клиент','Этап','Источник','Менеджер','Сумма'],leadRows(filteredLeads(state.filters).sort((a,b)=>b.created_at.localeCompare(a.created_at)).slice(0,6))),'<button class="link-btn" data-action="go" data-id="leads">Все лиды →</button>')}
    <div class="grid2 section-gap">${panel('Результаты менеджеров','Выигранные сделки',bars(Object.entries(a.managers).map(([k,v])=>[managerName(['null','None'].includes(k)?null:k),v.won])))}${panel('Причины проигрыша','Количество сделок',bars(Object.entries(a.losses)))}</div>`;
}
function dueList() {
  const now=new Date().toISOString().slice(0,16);
  const tasks=state.data.tasks.filter(t=>['pending','in_progress'].includes(t.status)&&t.due_date).sort((a,b)=>a.due_date.localeCompare(b.due_date)).slice(0,5);
  return tasks.length?tasks.map(t=>`<div class="bar-row" style="grid-template-columns:1fr auto"><span>${esc(t.title)}</span>${t.due_date<now?pill('overdue',{overdue:'Просрочена'}):`<span class="muted">${date(t.due_date)}</span>`}</div>`).join(''):'<div class="empty">Нет задач со сроком</div>';
}
function leadsPage() {
  const f=state.leadFilters, leads=filteredLeads(f).slice().sort((a,b)=>f.sort==='value'?b.deal_value-a.deal_value:f.sort==='priority'?Object.keys(priorities).indexOf(b.priority)-Object.keys(priorities).indexOf(a.priority):b.created_at.localeCompare(a.created_at));
  const rows=leadRows(leads).map((row,i)=>[`<input type="checkbox" data-select-lead="${leads[i].id}" aria-label="Выбрать лид" ${state.selected.has(leads[i].id)?'checked':''}>`,...row]);
  return head('Лиды','Все заявки и сделки с поиском и фильтрами.',btn('+ Новый лид','new-lead','','primary'))+
    filterBar(f,'leads')+`<div class="filters"><label class="field"><span>Поиск</span><input name="search" data-search value="${esc(f.search)}" placeholder="Имя, компания, телефон, email"></label>${select('Сортировка','sort',{date:'По дате',priority:'По приоритету',value:'По сумме'},f.sort||'date')}</div>`+
    panel('Список лидов',`Найдено: ${leads.length}`,table(['','Клиент','Этап','Источник','Менеджер','Сумма'],rows),
      `<div class="actions">${state.selected.size?btn('Изменить этап ('+state.selected.size+')','bulk-stage'):''}${btn('CSV','export','leads:csv')}${btn('Excel','export','leads:xlsx')}</div>`);
}
function pipelinePage() {
  const leads=filteredLeads(state.leadFilters);
  return head('Воронка продаж','Переводите сделки между этапами прямо в карточках.',btn('+ Новый лид','new-lead','','primary'))+
    filterBar(state.leadFilters,'pipeline')+`<div class="pipeline">${Object.entries(stages).map(([s,label])=>{
      const group=leads.filter(l=>l.status===s);
      return `<section class="lane"><h3>${label}<span class="pill">${group.length}</span></h3><p class="sub">${money(group.reduce((n,l)=>n+l.deal_value,0))}</p>${group.map(l=>`<div class="deal"><button class="link-btn" data-action="detail" data-id="${l.id}">${esc(l.name)}</button><p class="sub">${esc(managerName(l.assigned_to))}</p><b>${money(l.deal_value)}</b><select data-stage="${l.id}" aria-label="Этап сделки">${opt(stages,s)}</select></div>`).join('')}</section>`;
    }).join('')}</div>`;
}
function contactsPage() {
  const q=(state.contactSearch||'').toLowerCase();
  const contacts=state.data.contacts.filter(c=>[c.name,c.company,c.email,c.phone].some(v=>String(v||'').toLowerCase().includes(q)));
  return head('Контакты','Контактные данные и связанные сделки.',btn('+ Контакт','new-contact','','primary'))+
    `<div class="filters"><label class="field"><span>Поиск</span><input data-contact-search value="${esc(state.contactSearch)}" placeholder="Имя, компания, телефон, email"></label></div>`+
    panel('База контактов',`Записей: ${contacts.length}`,table(['Контакт','Компания','Телефон','Email','Сделки',''],contacts.map(c=>[
      esc(c.name),esc(c.company||'—'),esc(c.phone||'—'),esc(c.email||'—'),
      state.data.leads.filter(l=>l.contact_id===c.id).length,btn('Открыть','contact-detail',c.id)
    ])),`<div class="actions">${btn('CSV','export','contacts:csv')}${btn('Excel','export','contacts:xlsx')}</div>`);
}
function tasksPage() {
  const now=new Date().toISOString().slice(0,16), today=now.slice(0,10);
  const tasks=state.data.tasks.filter(t=>(!state.taskManager||t.assigned_to===Number(state.taskManager))&&(!state.taskStatus||t.status===state.taskStatus)&&
    (state.taskFilter==='all'||(state.taskFilter==='overdue'&&t.due_date&&t.due_date<now&&['pending','in_progress'].includes(t.status))||
    (state.taskFilter==='today'&&t.due_date?.slice(0,10)===today)||(state.taskFilter==='upcoming'&&t.due_date>=now&&['pending','in_progress'].includes(t.status))));
  return head('Задачи','Контроль сроков и повторных контактов.',btn('+ Задача','new-task','','primary'))+
    `<div class="filters"><label class="field"><span>Срок</span><select data-task-filter>${opt({all:'Все',today:'Сегодня',upcoming:'Предстоящие',overdue:'Просроченные'},state.taskFilter)}</select></label>
    <label class="field"><span>Менеджер</span><select data-task-manager>${opt(choices('managers'),state.taskManager,'Все')}</select></label>
    <label class="field"><span>Статус</span><select data-task-status>${opt(taskStatuses,state.taskStatus,'Все')}</select></label></div>`+
    panel('Список задач',`Записей: ${tasks.length}`,table(['Задача','Лид','Менеджер','Срок','Статус',''],tasks.map(t=>{
      const overdue=t.due_date&&t.due_date<now&&['pending','in_progress'].includes(t.status);
      return [esc(t.title),`<button class="link-btn" data-action="detail" data-id="${t.lead_id}">${esc(byId('leads',t.lead_id)?.name||'—')}</button>`,esc(managerName(t.assigned_to)),overdue?pill('overdue',{overdue:dateTime(t.due_date)}):dateTime(t.due_date),pill(t.status,taskStatuses),btn('Изменить','edit-task',t.id)];
    })),`<div class="actions">${btn('CSV','export','tasks:csv')}${btn('Excel','export','tasks:xlsx')}</div>`);
}
function managersPage() {
  return head('Менеджеры','Ответственные за заявки и результаты продаж.',btn('+ Менеджер','new-manager','','primary'))+
    panel('Команда','Показатели по всем сделкам',table(['Имя','Email','Лиды','Выиграно','Проиграно','Статус',''],state.data.managers.map(m=>{
      const leads=state.data.leads.filter(l=>l.assigned_to===m.id);
      return [esc(m.name),esc(m.email),leads.length,leads.filter(l=>l.status==='won').length,leads.filter(l=>l.status==='lost').length,m.is_active?'Активен':'Отключён',btn('Изменить','edit-manager',m.id)];
    })));
}
function sourcesPage() {
  return head('Источники','Каналы поступления заявок и их результаты.',btn('+ Источник','new-source','','primary'))+
    panel('Справочник','Отключённые источники сохраняются в истории',table(['Источник','Лиды','Выиграно','Конверсия','Выручка','Статус',''],state.data.sources.map(s=>{
      const leads=state.data.leads.filter(l=>l.source===s.name), won=leads.filter(l=>l.status==='won');
      return [esc(s.name),leads.length,won.length,(leads.length?(100*won.length/leads.length).toFixed(1):0)+'%',money(won.reduce((a,l)=>a+l.deal_value,0)),s.is_active?'Активен':'Отключён',btn('Изменить','edit-source',s.id)];
    })));
}
function reportsPage() {
  const a=state.analytics;
  const groups=(g,manager=false)=>table(['Название','Лиды','Выиграно','Проиграно','Выручка'],Object.entries(g).map(([k,v])=>[esc(manager?managerName(['null','None'].includes(k)?null:k):k),v.total,v.won,v.lost,money(v.revenue)]));
  return head('Отчёты','Аналитика продаж по выбранной группе заявок.',btn('CSV','export','report:csv')+btn('Excel','export','report:xlsx'))+
    filterBar(state.reportFilters,'reports')+
    `<div class="metrics">${metric('Новые лиды',num(a.total),'▤')}${metric('Выиграно',num(a.won),'✓','green')}${metric('Проиграно',num(a.lost),'×','red')}${metric('Средний чек',money(a.average),'₽','amber')}${metric('Выручка',money(a.revenue),'↗','green')}</div>
    <div class="grid2">${panel('Динамика','Новые лиды по дням',chart(a.days))}${panel('Достигнутые этапы','По сохранённой истории и текущему этапу',bars(Object.entries(a.reached).map(([s,n])=>[stages[s],n])))}</div>
    <div class="grid2">${panel('По источникам','Конверсия = выигранные / все лиды',groups(a.sources))}${panel('По менеджерам','Результаты назначенных заявок',groups(a.managers,true))}</div>
    ${panel('Причины проигрыша','Количество закрытых без продажи',bars(Object.entries(a.losses)))}`;
}
function exchangePage() {
  return head('Импорт и экспорт','Перенос заявок и выгрузка данных.')+
    `<div class="grid2">${panel('Импорт лидов','CSV в UTF-8 или Excel .xlsx, до 5 МБ',
      `<label class="field"><span>Выберите файл</span><input type="file" id="import-file" accept=".csv,.xlsx"></label><div id="import-area"></div>`,
      btn('Шаблон Excel','export','template:xlsx'))}
      ${panel('Экспорт','Выгрузите данные в удобном формате',`<div class="actions">${['leads','contacts','tasks'].map(r=>`<div class="notice"><b>${pages[r]}</b><div class="actions">${btn('CSV','export',r+':csv')}${btn('Excel','export',r+':xlsx')}</div></div>`).join('')}</div>`)}</div>`;
}
function render() {
  $('#nav').innerHTML=Object.entries(pages).map(([key,label])=>`<button class="${key===state.page?'active':''}" data-action="go" data-id="${key}"><svg viewBox="0 0 24 24">${icons[key]}</svg>${label}</button>`).join('');
  $('#crumb').textContent=pages[state.page];
  if(!state.data)return;
  const views={dashboard,leads:leadsPage,pipeline:pipelinePage,tasks:tasksPage,contacts:contactsPage,managers:managersPage,sources:sourcesPage,reports:reportsPage,exchange:exchangePage};
  $('#content').innerHTML=views[state.page]();
  if(state.page==='exchange'&&state.importInfo) renderImport();
}
function modal(title,body) {
  $('#modal-title').textContent=title; $('#modal-body').innerHTML=body;
  if(!$('#modal').open)$('#modal').showModal();
}
function formBody(fields,action,id='',extra='') {
  return `<form data-form="${action}" data-id="${id}"><div class="form-grid">${fields}</div>${extra}<p class="form-error" role="alert"></p><div class="form-foot"><button type="button" class="btn" data-close>Отмена</button><button class="btn primary" type="submit">Сохранить</button></div></form>`;
}
function contactForm(id) {
  const c=id?byId('contacts',id):{};
  modal(id?'Редактирование контакта':'Новый контакт',formBody(field('Имя *','name',c.name,'text','required maxlength="120"')+field('Компания','company',c.company)+field('Email','email',c.email,'email')+field('Телефон','phone',c.phone,'tel'),'contact',id));
}
function leadForm(id) {
  const l=id?byId('leads',id):{}, sources=Object.fromEntries(state.data.sources.filter(s=>s.is_active||s.name===l.source).map(s=>[s.name,s.name]));
  const contactOptions=Object.fromEntries(state.data.contacts.map(c=>[c.id,c.name+(c.company?' · '+c.company:'')]));
  modal(id?'Редактирование лида':'Новый лид',formBody(
    `<div class="wide">${select('Существующий контакт','contact_id',contactOptions,l.contact_id,'Создать контакт')}</div>`+
    field('Имя *','name',l.name,'text','required maxlength="120"')+field('Компания','company',l.company)+
    field('Email','email',l.email,'email')+field('Телефон','phone',l.phone,'tel')+
    field('Услуга *','service',l.service,'text','required maxlength="150"')+select('Источник *','source',sources,l.source||Object.keys(sources)[0])+
    select('Этап','status',stages,l.status||'new')+select('Приоритет','priority',priorities,l.priority||'medium')+
    select('Менеджер','assigned_to',choices('managers',m=>m.is_active||m.id===l.assigned_to),l.assigned_to,'Не назначен')+
    field('Сумма, ₽','deal_value',l.deal_value||0,'number','min="0" step="0.01"')+
    field('Вероятность, %','probability',l.probability||0,'number','min="0" max="100"')+
    field('Следующий контакт','next_follow_up',dtInput(l.next_follow_up),'datetime-local')+
    field('Причина проигрыша','loss_reason',l.loss_reason)+area('Запрос','message',l.message)+area('Заметки','notes',l.notes),'lead',id,
    '<p class="sub">Укажите телефон или email либо выберите существующий контакт.</p>'));
  syncContactFields();
}
function syncContactFields() {
  const form=$('form[data-form="lead"]'); if(!form)return;
  const c=byId('contacts',form.elements.contact_id.value);
  for(const key of ['name','company','email','phone']){
    form.elements[key].readOnly=!!c;
    if(c)form.elements[key].value=c[key]||'';
  }
}
function taskForm(id,leadId) {
  const t=id?byId('tasks',id):{};
  modal(id?'Редактирование задачи':'Новая задача',formBody(
    field('Название *','title',t.title,'text','required')+select('Лид *','lead_id',choices('leads'),t.lead_id||leadId,'Выберите лид')+
    select('Менеджер','assigned_to',choices('managers',m=>m.is_active||m.id===t.assigned_to),t.assigned_to,'Не назначен')+
    field('Срок','due_date',dtInput(t.due_date),'datetime-local')+select('Статус','status',taskStatuses,t.status||'pending')+
    select('Приоритет','priority',priorities,t.priority||'medium')+select('Тип','task_type',taskTypes,t.task_type||'other')+area('Описание','description',t.description),'task',id,
    id?`<div class="section-gap">${btn('Удалить задачу','delete-task',id,'danger')}</div>`:''));
}
function managerForm(id) {
  const m=id?byId('managers',id):{};
  modal(id?'Редактирование менеджера':'Новый менеджер',formBody(field('Имя *','name',m.name,'text','required')+field('Email *','email',m.email,'email','required')+field('Телефон','phone',m.phone,'tel')+
    select('Статус','is_active',{true:'Активен',false:'Отключён'},String(m.is_active??true)),'manager',id));
}
function sourceForm(id) {
  const s=id?byId('sources',id):{};
  modal(id?'Редактирование источника':'Новый источник',formBody(field('Название *','name',s.name,'text','required maxlength="50"')+
    select('Статус','is_active',{true:'Активен',false:'Отключён'},String(s.is_active??true)),'source',id));
}
function detail(id) {
  const l=byId('leads',id); if(!l)return;
  const acts=state.data.interactions.filter(a=>a.lead_id===l.id&&Object.keys(interactionTypes).includes(a.activity_type)).reverse();
  const history=state.data.history.filter(h=>h.lead_id===l.id).reverse();
  const tasks=state.data.tasks.filter(t=>t.lead_id===l.id);
  modal('Карточка лида',`<div class="panel-head"><div><h1>${esc(l.name)}</h1><p class="sub">${esc(l.company||'')}</p></div>${pill(l.status,stages)}</div>
    <div class="detail-grid"><div><span class="muted">Контакты</span><p>${esc(l.email||'—')} · ${esc(l.phone||'—')}</p></div>
    <div><span class="muted">Менеджер</span><p>${esc(managerName(l.assigned_to))}</p></div>
    <div><span class="muted">Услуга</span><p>${esc(l.service)}</p></div><div><span class="muted">Сумма</span><p>${money(l.deal_value)}</p></div>
    <div><span class="muted">Источник</span><p>${esc(l.source)}</p></div><div><span class="muted">Следующий контакт</span><p>${dateTime(l.next_follow_up)}</p></div></div>
    <p class="section-gap">${esc(l.message||'')}</p><p class="muted">${esc(l.notes||'')}</p>
    <div class="actions section-gap">${btn('Изменить','edit-lead',id)}${btn('+ Взаимодействие','interaction',id,'primary')}${btn('+ Задача','lead-task',id)}${btn('Удалить','delete-lead',id,'danger')}</div>
    <h2 class="section-gap">Взаимодействия</h2><div class="timeline">${acts.map(a=>`<div><b>${esc(interactionTypes[a.activity_type]||a.activity_type)}</b> · ${esc(a.description)}<br><small>${dateTime(a.created_at)} · ${esc(managerName(a.manager_id))}</small></div>`).join('')||'<p class="muted">Нет записей</p>'}</div>
    <h2>Задачи</h2>${tasks.map(t=>`<div class="bar-row" style="grid-template-columns:1fr auto"><button class="link-btn" data-action="edit-task" data-id="${t.id}">${esc(t.title)}</button>${pill(t.status,taskStatuses)}</div>`).join('')||'<p class="muted">Нет задач</p>'}
    <h2 class="section-gap">История этапов</h2><div class="timeline">${history.map(h=>`<div>${esc(stages[h.old_status]||'Создание')} → ${esc(stages[h.new_status])}<br><small>${dateTime(h.created_at)}</small></div>`).join('')||'<p class="muted">История до обновления не записывалась</p>'}</div>`);
}
function contactDetail(id) {
  const c=byId('contacts',id), leads=state.data.leads.filter(l=>l.contact_id===c.id), ids=leads.map(l=>l.id);
  modal('Карточка контакта',`<h1>${esc(c.name)}</h1><p class="sub">${esc(c.company||'')}</p><p>${esc(c.email||'—')} · ${esc(c.phone||'—')}</p>
    <div class="actions section-gap">${btn('Изменить','edit-contact',id)}</div><h2 class="section-gap">Связанные сделки</h2>
    ${table(['Клиент','Этап','Источник','Менеджер','Сумма'],leadRows(leads))}
    <h2 class="section-gap">История взаимодействий</h2><div class="timeline">${state.data.interactions.filter(a=>ids.includes(a.lead_id)&&interactionTypes[a.activity_type]).reverse().map(a=>`<div>${esc(interactionTypes[a.activity_type])} · ${esc(a.description)}<br><small>${dateTime(a.created_at)}</small></div>`).join('')||'<p class="muted">Нет записей</p>'}</div>`);
}
function interactionForm(id) {
  const l=byId('leads',id);
  modal('Записать взаимодействие',formBody(select('Тип','activity_type',interactionTypes,'call')+
    select('Менеджер','manager_id',choices('managers'),l.assigned_to,'Не указан')+
    field('Дата и время','created_at',new Date().toISOString().slice(0,16),'datetime-local')+area('Результат *','description'),'interaction',id));
}
function confirmDelete(resource,id) {
  modal('Подтверждение удаления',`<p>Удалить ${resource==='leads'?'лид вместе с его задачами и историей':'задачу'}? Отменить действие нельзя.</p><div class="form-foot"><button class="btn" data-close>Отмена</button>${btn('Удалить','confirm-delete',resource+':'+id,'danger')}</div>`);
}
const importFields={name:'Имя',company:'Компания',email:'Email',phone:'Телефон',service:'Услуга',source:'Источник',message:'Запрос',deal_value:'Сумма'};
function renderImport() {
  const box=$('#import-area'); if(!box||!state.importInfo)return;
  const info=state.importInfo;
  const mapping=Object.fromEntries(Object.keys(importFields).map(k=>[k,info.headers.find(h=>h.toLowerCase()===k)||'']));
  box.innerHTML=`<p class="sub section-gap">Строк в файле: ${info.total}. Сопоставьте колонки.</p>
    <form id="mapping-form"><div class="form-grid section-gap">${Object.entries(importFields).map(([k,label])=>select(label+(k==='name'?' *':''),k,Object.fromEntries(info.headers.map(h=>[h,h])),mapping[k],'Не импортировать')).join('')}
    ${select('Источник по умолчанию','default_source',Object.fromEntries(state.data.sources.filter(s=>s.is_active).map(s=>[s.name,s.name])),'Другое')}</div>
    <div class="form-foot"><button class="btn primary" type="submit">Проверить строки</button></div></form><div class="section-gap">
    ${table(info.headers.map(esc),info.preview.map(r=>info.headers.map(h=>esc(r[h]))))}</div><div id="import-result"></div>`;
}
async function fileBase64(file) {
  return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);});
}
async function inspectFile(file) {
  if(!file)return;
  if(file.size>5*1024*1024)throw Error('Файл больше 5 МБ');
  const content=await fileBase64(file);
  state.importFile={filename:file.name,content};
  state.importInfo=await (await api('/import','POST',{...state.importFile,action:'inspect'})).json();
  renderImport();
}
function formValues(form) {
  const values=Object.fromEntries(new FormData(form));
  for(const key of ['contact_id','assigned_to','manager_id','lead_id','deal_value','probability']){
    if(key in values)values[key]=values[key]===''?null:Number(values[key]);
  }
  for(const key of ['email','phone','company','message','notes','next_follow_up','loss_reason','due_date','description','created_at']){
    if(key in values && values[key]==='')values[key]=null;
  }
  if('is_active' in values)values.is_active=values.is_active==='true';
  return values;
}
async function submitForm(form) {
  const type=form.dataset.form,id=form.dataset.id,values=formValues(form);
  if(type==='stage'){
    await api('/leads/'+id+'/stage','PATCH',values);
  }else if(type==='bulk'){
    await api('/bulk-stage','PATCH',{...values,ids:[...state.selected]});state.selected.clear();
  }else if(type==='interaction'){
    await api('/interactions','POST',{...values,lead_id:Number(id)});
  }else{
    const resource={lead:'leads',contact:'contacts',task:'tasks',manager:'managers',source:'sources'}[type];
    await api('/'+resource+(id?'/'+id:''),id?'PUT':'POST',values);
  }
  $('#modal').close(); await refresh(); toast('Изменения сохранены');
}
function stageReason(id) {
  modal('Причина проигрыша',formBody(`<input type="hidden" name="status" value="lost">`+field('Причина *','loss_reason','','text','required maxlength="200"'),'stage',id));
}
async function download(spec) {
  const [resource,format]=spec.split(':');
  let ids=null, filters={};
  if(resource==='leads'&&state.page==='leads')ids=filteredLeads(state.leadFilters).map(l=>l.id);
  if(resource==='contacts'&&state.page==='contacts'){
    const q=(state.contactSearch||'').toLowerCase();
    ids=state.data.contacts.filter(c=>[c.name,c.company,c.email,c.phone].some(v=>String(v||'').toLowerCase().includes(q))).map(c=>c.id);
  }
  if(resource==='tasks'&&state.page==='tasks'){
    const now=new Date().toISOString().slice(0,16),today=now.slice(0,10);
    ids=state.data.tasks.filter(t=>(!state.taskManager||t.assigned_to===Number(state.taskManager))&&(!state.taskStatus||t.status===state.taskStatus)&&
      (state.taskFilter==='all'||(state.taskFilter==='overdue'&&t.due_date&&t.due_date<now&&['pending','in_progress'].includes(t.status))||
      (state.taskFilter==='today'&&t.due_date?.slice(0,10)===today)||(state.taskFilter==='upcoming'&&t.due_date>=now&&['pending','in_progress'].includes(t.status)))).map(t=>t.id);
  }
  if(resource==='report')filters=Object.fromEntries(Object.entries(state.reportFilters).filter(([,value])=>value));
  const response=await api('/export','POST',{resource,format,ids,...filters});
  const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
  a.href=url;a.download=resource+'.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  toast('Файл подготовлен');
}
async function clickAction(action,id) {
  switch(action){
    case 'go': state.page=id; if(id==='pipeline')state.leadFilters={}; await refresh(); window.scrollTo(0,0); break;
    case 'reset-filter':
      if(id==='analytics')state.filters={};
      else if(id==='reports')state.reportFilters={};
      else state.leadFilters={};
      await refresh();break;
    case 'new-lead':leadForm();break;
    case 'edit-lead':leadForm(id);break;
    case 'detail':detail(id);break;
    case 'new-contact':contactForm();break;
    case 'edit-contact':contactForm(id);break;
    case 'contact-detail':contactDetail(id);break;
    case 'new-task':taskForm();break;
    case 'lead-task':taskForm(null,id);break;
    case 'edit-task':taskForm(id);break;
    case 'new-manager':managerForm();break;
    case 'edit-manager':managerForm(id);break;
    case 'new-source':sourceForm();break;
    case 'edit-source':sourceForm(id);break;
    case 'interaction':interactionForm(id);break;
    case 'bulk-stage':
      modal('Изменить этап выбранных лидов',formBody(select('Новый этап','status',stages,'contacted')+
        field('Причина проигрыша','loss_reason'),'bulk', '', '<p class="sub">Изменение будет применено ко всем выбранным лидам.</p>'));break;
    case 'delete-lead':confirmDelete('leads',id);break;
    case 'delete-task':confirmDelete('tasks',id);break;
    case 'confirm-delete':{
      const [resource,key]=id.split(':');await api('/'+resource+'/'+key,'DELETE');$('#modal').close();await refresh();toast('Запись удалена');break;
    }
    case 'export':await download(id);break;
    case 'commit-import':{
      const result=await (await api('/import','POST',{...state.importFile,...state.importMapping,action:'commit'})).json();
      state.importInfo=null;state.importFile=null;await refresh();toast('Импортировано: '+result.imported);break;
    }
  }
}
document.addEventListener('click',async e=>{
  if(e.target.closest('[data-close]')){$('#modal').close();return;}
  const b=e.target.closest('[data-action]');if(!b)return;
  try{await clickAction(b.dataset.action,b.dataset.id);}catch(err){toast(err.message,true);}
});
document.addEventListener('submit',async e=>{
  const form=e.target;
  if(!form.dataset.form&&form.id!=='mapping-form')return;
  e.preventDefault();
  try{
    if(form.id==='mapping-form'){
      const mapping=Object.fromEntries(new FormData(form)),default_source=mapping.default_source;delete mapping.default_source;
      state.importMapping={mapping,default_source};
      const result=await (await api('/import','POST',{...state.importFile,...state.importMapping,action:'validate'})).json();
      $('#import-result').innerHTML=`<div class="notice">Готово к импорту: <b>${result.valid}</b> из ${result.total}. Ошибок: ${result.errors.length}. Строки с ошибками будут пропущены.</div>
      ${result.errors.length?table(['Строка','Ошибка'],result.errors.map(x=>[x.row,esc(x.error)])):''}
      ${result.valid?btn('Подтвердить импорт','commit-import','','primary'):''}`;
    }else await submitForm(form);
  }catch(err){const error=form.querySelector('.form-error');if(error)error.textContent=err.message;else toast(err.message,true);}
});
document.addEventListener('change',async e=>{
  const el=e.target;
  try{
    if(el.name==='contact_id'){syncContactFields();return;}
    if(el.dataset.selectLead){const id=Number(el.dataset.selectLead);if(el.checked)state.selected.add(id);else state.selected.delete(id);render();return;}
    if(el.id==='import-file'){await inspectFile(el.files[0]);return;}
    if(el.dataset.stage){
      if(el.value==='lost'){stageReason(el.dataset.stage);return;}
      await api('/leads/'+el.dataset.stage+'/stage','PATCH',{status:el.value});await refresh();toast('Этап изменён');return;
    }
    const group=el.closest('[data-filter-group]');
    if(group){
      const target=group.dataset.filterGroup==='analytics'?state.filters:group.dataset.filterGroup==='reports'?state.reportFilters:state.leadFilters;
      target[el.name]=el.value;
      if(['dashboard','reports'].includes(state.page))await refresh();else render();return;
    }
    if(el.name==='sort'&&el.closest('#content')){state.leadFilters.sort=el.value;render();}
    if(el.hasAttribute('data-task-filter')){state.taskFilter=el.value;render();}
    if(el.hasAttribute('data-task-manager')){state.taskManager=el.value;render();}
    if(el.hasAttribute('data-task-status')){state.taskStatus=el.value;render();}
  }catch(err){toast(err.message,true);render();}
});
document.addEventListener('input',e=>{
  const el=e.target;
  if(!el.hasAttribute('data-search')&&!el.hasAttribute('data-contact-search'))return;
  const selector=el.hasAttribute('data-search')?'[data-search]':'[data-contact-search]';
  if(selector==='[data-search]')state.leadFilters.search=el.value;else state.contactSearch=el.value;
  const pos=el.selectionStart;render();const next=$(selector);next.focus();next.setSelectionRange(pos,pos);
});
$('#modal').addEventListener('close',()=>{if(state.data&&state.page==='pipeline')render();});
refresh().catch(err=>{$('#content').innerHTML='<div class="empty">Не удалось загрузить рабочее место. Обновите страницу.</div>';toast(err.message,true);});
