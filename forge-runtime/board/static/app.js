'use strict';
const $ = (s) => document.querySelector(s),
  $$ = (s) => Array.from(document.querySelectorAll(s));
const esc = (s) =>
  String(s ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const icons = {
  search: 'M20 20l-5-5 M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0',
  down: 'm5 9 7 7 7-7',
  plus: 'M12 5v14M5 12h14',
  folder: 'M3 6a2 2 0 0 1 2-2h5l3 3h6a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  layers: 'm12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  branch:
    'M6 3v12a3 3 0 1 0 0 6 3 3 0 0 0 0-6zm0 0v4a6 6 0 0 0 6 6h1a5 5 0 0 0 5-5M18 2a3 3 0 1 0 0 6 3 3 0 0 0 0-6',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
  chat: 'M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-8l-5 3v-3H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z M7 10h10M7 14h6',
  open: 'M14 4h6v6M20 4 10 14M10 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5',
  x: 'M6 6l12 12M6 18 18 6',
  inbox: 'M6 4h12l4 10v5H2v-5zM2 14h6l2 3h4l2-3h6',
  play: 'm7 4 13 8-13 8z',
  stop: 'M5 5h14v14H5z',
  check: 'm5 12 4 4 10-10',
  terminal: 'm5 6 6 6-6 6m8 0h6',
  agy: 'M3 18c5-1 5-12 9-12s4 11 9 12M9 14l3-3 3 3',
  flame: 'M12 3c1 6-7 7-7 13a7 7 0 0 0 14 0c0-4-1-6-3-8l-1 5z',
  calendar: 'M4 5h16v16H4zM4 10h16M8 3v4m8-4v4',
  send: 'm22 2-7 20-4-9-9-4 20-7ZM22 2 11 13',
  list: 'M9 6h11M9 12h11M9 18h11M4 6h1M4 12h1M4 18h1',
};
const icon = (n) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[n]}"/></svg>`;
const stages = {
  plan: '已计划',
  build: '开发中',
  verify: '验证中',
  merged: '已合并',
  decide: '等我决定',
  confirm: '待我确认',
  complete: '已完成',
};
const priorities = ['紧急', '重要', '常规'];
const stateNames = {
  busy: '执行中',
  idle: '已回复',
  intake: '整理中',
  choose: '选项目',
  quiet: '暂无更新',
  blocked: '受阻',
  wait: '等你操作',
  confirm: '待确认',
  complete: '已完成',
  proving: '独立验收中',
  reporting: '核查中',
  unfinished: '待继续开发',
  plan: '待启动',
  unknown: '待核对',
  merged: '已合并',
  ready: '待验收',
  stopping: '停止中',
  stopped: '已停止',
  decision: '待决策',
  done: '已返回',
  running: '执行中',
  lost: '待核对',
  failed: '失败',
};
const source = (s, label = s) =>
  `<span class="source"><i class="glyph ${esc(s)}">${s === 'Pi' ? 'π' : icon({ Codex: 'terminal', AGY: 'agy', Forge: 'flame' }[s] || 'list')}</i><span class="source-label" title="${esc(label)}">${esc(label)}</span></span>`;
const engineSource = (label = '工单') => source(label.includes('Forge') ? 'Forge' : label, label);
const badge = (s) => `<span class="state ${esc(s)}">${esc(stateNames[s] || stages[s] || s)}</span>`;
const btn = (act, txt, cls = '', id = '') =>
  `<button type="button" data-act="${act}" data-id="${esc(id)}" class="${cls}">${txt}</button>`;
const options = (pairs, val) =>
  Object.entries(pairs)
    .map(([k, v]) => `<option value="${esc(k)}" ${String(val) === k ? 'selected' : ''}>${esc(v)}</option>`)
    .join('');
const filter = (id, ic, pairs, val) =>
  `<label class="filter">${icon(ic)}<select data-filter="${id}" aria-label="${esc(Object.values(pairs)[0])}">${options(pairs, val)}</select>${icon('down')}</label>`;
const seg = (id, pairs, val) =>
  `<div class="seg">${Object.entries(pairs)
    .map(
      ([k, v]) => `<button data-seg="${id}" data-value="${k}" class="${val === k ? 'on' : ''}">${v}</button>`,
    )
    .join('')}</div>`;
const now = () => Math.floor(Date.now() / 1000),
  fmt = (t) =>
    t
      ? new Date(t * 1000).toLocaleString('zh-CN', {
          month: 'numeric',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
          hour12: false,
        })
      : '—';
function ago(t) {
  const s = now() - t;
  return s < 60
    ? '刚刚'
    : s < 3600
      ? Math.floor(s / 60) + ' 分钟前'
      : s < 86400
        ? Math.floor(s / 3600) + ' 小时前'
        : fmt(t).split(' ')[0];
}
const main = $('#main'),
  drawer = $('#drawer'),
  pop = $('#pop');
let data = null,
  page = 'board',
  active = '',
  tab = 'info',
  drag = '',
  timer,
  posting = false,
  pollId = 0;
const f = { project: '', src: '', range: '24', view: 'all', proc: 'all', psrc: '', q: '' },
  expanded = new Set(),
  drafts = new Map(),
  composing = new WeakSet();
let replyId = '',
  completeOpen = false;
const readStorage = (storage, key) => {
  try {
    return JSON.parse(window[storage].getItem(key));
  } catch {
    return null;
  }
};
const writeStorage = (storage, key, value) => {
  try {
    window[storage].setItem(key, JSON.stringify(value));
  } catch {}
};
const seenKey = 'factory-seen-cards';
const savedSeen = readStorage('localStorage', seenKey);
const seen = new Map(Array.isArray(savedSeen) ? savedSeen : []);
let recentCompletion = readStorage('sessionStorage', 'factory-last-completion');
const signature = (t) =>
  JSON.stringify([t.stage, t.status, t.done, t.verification?.result, t.report?.verdict, t.activity, t.attention, t.queued]);
function remember(t) {
  if (!t) return;
  seen.delete(t.id);
  seen.set(t.id, signature(t));
  writeStorage('localStorage', seenKey, [...seen].slice(-500));
}
const ticket = (id = active) => data?.tickets.find((t) => t.id === id);
const findOwner = (id) => data.tickets.find((t) => t.sessions.includes(id));
const forgeWorker = (c) => !!c.parent && !!data.sessions['Forge:' + c.parent];
const forgeNumber = (c) => '#' + c.uid.split('-')[0];
const sessionSearch = (c) => [c.id, c.title, c.src === 'Forge' ? forgeNumber(c) + ' ' + c.project : ''].join(' ');
function activeConversation(t) {
  const items = t.sessions.map((id) => data.sessions[id]);
  const live = items.find((c) => c.status === 'busy');
  const task = live && (forgeWorker(live) ? data.sessions['Forge:' + live.parent] : live);
  const owner = task?.src === 'Forge' ? data.sessions['AGY:' + task.parent] : live;
  const latest = items.filter((c) => c.taskSlice).sort((a, b) => b.user_at - a.user_at)[0];
  return data.sessions[t.actionSession] || owner || latest || items.find((c) => c.src !== 'Forge');
}
const matches = (s) => String(s).toLowerCase().includes(f.q.toLowerCase().trim());
const inRange = (t) =>
  t.busy ||
  t.stage === 'decide' ||
  t.status === 'blocked' ||
  t.src === '工单' ||
  data.at - t.updated <= Number(f.range) * 3600;
const affected = (t) =>
  t.stage !== 'complete' &&
  (t.attention || t.actionSession || t.needsProject || t.report?.blocker ||
    ['blocked', 'wait', 'decision', 'confirm', 'choose'].includes(t.status) || t.stage === 'confirm');
const getSrc = (arr) => Object.fromEntries(['', ...new Set(arr)].map((s) => [s, s || '全部来源']));
const visible = () =>
  data.tickets.filter(
    (t) =>
      (f.view === 'archive' ? t.archived : !t.archived) &&
      (!f.project || t.project === f.project) &&
      (!f.src || t.agents.includes(f.src)) &&
      (f.view === 'archive' || inRange(t)) &&
      (f.view !== 'attention' || affected(t)) &&
      (f.view !== 'busy' || t.busy) &&
      (!f.q ||
        matches(
          [
            t.id,
            t.title,
            t.ask,
            t.project,
            t.brief,
            t.activity,
            t.attention,
            t.executor,
            ...(t.pipeline || []).map((entry) => entry.taskId ? '#' + entry.taskId : ''),
            t.proof,
            ...t.sessions.map((s) => sessionSearch(data.sessions[s])),
          ].join(' '),
        )),
  );
$('#search').innerHTML =
  icon('search') + '<input type="search" placeholder="搜索工单、会话、项目" aria-label="搜索"><kbd>/</kbd>';
$('#add').innerHTML = icon('plus') + '新建工单';
function hint(s) {
  clearTimeout(timer);
  $('#hint').textContent = s;
  timer = setTimeout(() => ($('#hint').textContent = ''), 3200);
}
function error(s) {
  const el = pop.open ? $('#pop .error') : drawer.open ? $('#drawer .error') : null;
  if (el) el.textContent = s;
  else hint(s);
}
// Protect the target while aiming or clicking. A parked cursor must not freeze live updates.
let lastPointerMove = -Infinity;
document.addEventListener('pointermove', () => { lastPointerMove = performance.now(); }, { passive: true });
async function refresh(force = false) {
  const n = ++pollId;
  try {
    const r = await fetch('/api/board', { cache: 'no-store' });
    if (!r.ok) throw Error();
    const result = await r.json();
    if (n !== pollId) return;
    if (!data && !savedSeen) {
      for (const t of result.tickets) seen.set(t.id, signature(t));
      writeStorage('localStorage', seenKey, [...seen].slice(-500));
    }
    data = result;
    const stale = now() - data.at > 45;
    $('#live').className = stale || data.warnings.length ? 'bad' : '';
    $('#live').textContent = stale ? '更新延迟' : data.warnings.length ? '部分离线' : '实时';
    $('#live').title = '本机采样于 ' + fmt(data.at) + ' · ' + data.warnings.join('、');
    if (
      !force &&
      (drag ||
        pop.open ||
        document.activeElement?.closest('.cardreply,select') ||
        (page === 'board' && !drawer.open && (performance.now() - lastPointerMove < 1200 || $('.card:active')) && $('.card:hover')) ||
        page === 'rules' ||
        window.getSelection()?.toString())
    )
      return;
    render();
    if (drawer.open && !pop.open) renderDrawer();
  } catch (e) {
    $('#live').textContent = '连接断开';
    $('#live').className = 'bad';
    if (!data) main.innerHTML = '<div class="loading">暂时无法连接本机工厂，正在重试…</div>';
    console.warn(e);
  }
}
async function action(d, msg = '已保存', close = true) {
  if (posting) return;
  posting = true;
  try {
    const r = await fetch('/api/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Factory-Request': 'local' },
      body: JSON.stringify(d),
    });
    const result = await r.json();
    if (!r.ok) throw Error(result.error || '操作失败');
    if (close && pop.open) pop.close();
    await refresh(true);
    if (result.message || msg) hint(result.message || msg);
    return result;
  } catch (e) {
    if (d.revision) await refresh(true);
    error(e.message);
  } finally {
    posting = false;
  }
}
const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
function animate(node, frames, duration = 280) {
  if (node && !reducedMotion() && typeof node.animate === 'function')
    return node.animate(frames, { duration, easing: 'cubic-bezier(.22,.75,.24,1)' });
}
function reveal(node) {
  animate(
    node,
    [
      { opacity: 0.72, transform: 'translateY(7px)' },
      { opacity: 1, transform: 'translateY(0)' },
    ],
    205,
  );
}
function replaceChanged(el, next) {
  if (el.isEqualNode(next)) return;
  if (el.nodeType === Node.TEXT_NODE) {
    el.nodeValue = next.nodeValue;
    return;
  }
  if (el.nodeType !== Node.ELEMENT_NODE || el.tagName !== next.tagName) {
    el.replaceWith(next.cloneNode(true));
    return;
  }
  for (const a of [...el.attributes]) if (!next.hasAttribute(a.name)) el.removeAttribute(a.name);
  for (const a of next.attributes) if (el.getAttribute(a.name) !== a.value) el.setAttribute(a.name, a.value);
  if (el.childNodes.length !== next.childNodes.length) {
    el.replaceChildren(...[...next.childNodes].map((n) => n.cloneNode(true)));
    return;
  }
  [...el.childNodes].forEach((n, i) => replaceChanged(n, next.childNodes[i]));
}
// Keep the board, scroll container and surviving card elements alive across polls.
// Measure before and after one synchronous commit, then animate the difference.
function patchBoard(html) {
  const tmp = document.createElement('template');
  tmp.innerHTML = html;
  const next = tmp.content;
  const oldCards = new Map($$('[data-card]').map((c) => [c.dataset.card, c]));
  const before = new Map([...oldCards].map(([id, c]) => [id, c.getBoundingClientRect()]));
  const oldCells = $$('.cell'),
    newCells = [...next.querySelectorAll('.cell')];
  const previousY = oldCells.map((c) => c.getBoundingClientRect().top);
  const toolbar = $('.toolbar');
  if (!toolbar.isEqualNode(next.querySelector('.toolbar'))) {
    const left = toolbar.scrollLeft;
    toolbar.replaceWith(next.querySelector('.toolbar'));
    $('.toolbar').scrollLeft = left;
  }
  const oldWarning = $('.notice'),
    warning = next.querySelector('.notice');
  if (!warning) oldWarning?.remove();
  else if (!oldWarning) $('#viewport').before(warning);
  else replaceChanged(oldWarning, warning);
  $('.grid').className = next.querySelector('.grid').className;
  const names = [...next.querySelectorAll('.stagehead,.axis')];
  $$('.stagehead,.axis').forEach((head, i) => replaceChanged(head, names[i]));
  // Children may move in either direction between cells. References in oldCards stay valid.
  oldCells.forEach((cell, i) => {
    cell.className = newCells[i].className;
    const desired = [...newCells[i].children];
    desired.forEach((item, n) => {
      const id = item.dataset.card;
      let target = id ? oldCards.get(id) : null;
      if (target) {
        replaceChanged(target, item);
      } else if (!id && cell.children[n]?.isEqualNode(item)) target = cell.children[n];
      else target = item;
      if (cell.children[n] !== target) cell.insertBefore(target, cell.children[n] || null);
    });
    while (cell.children.length > desired.length) cell.lastElementChild.remove();
  });
  if (reducedMotion()) return;
  const after = $$('[data-card]').map((c) => [c, c.getBoundingClientRect()]);
  const delta = oldCells.map((c, i) => previousY[i] - c.getBoundingClientRect().top);
  for (const [node, to] of after) {
    const from = before.get(node.dataset.card);
    if (!from) {
      reveal(node);
      continue;
    }
    const dx = from.left - to.left,
      dy = from.top - to.top;
    if (Math.abs(dx) + Math.abs(dy) < 1) continue;
    node
      .getAnimations()
      .filter((a) => a.id === 'move-card')
      .forEach((a) => a.cancel());
    const motion = animate(
      node,
      [
        { transform: `translate(${dx}px, ${dy}px)`, zIndex: 2, boxShadow: '0 9px 25px #15337325' },
        { transform: 'translate(0,0)', zIndex: 2, boxShadow: '0 2px 4px #1533730c' },
      ],
      dx ? 410 : 300,
    );
    if (motion) motion.id = 'move-card';
  }
  $$('.axis').forEach((a, n) => {
    const offset = delta[n * Object.keys(stages).length];
    if (offset) animate(a, [{ transform: `translateY(${offset}px)` }, { transform: 'translateY(0)' }], 300);
  });
}
function render() {
  if (!data) return;
  const html = { board, processes, review, rules }[page]();
  if (main._html === html && main._page === page) return;
  if (main._page === page && page === 'board' && $('.grid')) patchBoard(html);
  else {
    const changed = main._page !== page,
      scroll = changed ? 0 : $('.sheet')?.scrollTop || 0;
    main.innerHTML = html;
    if ($('.sheet')) $('.sheet').scrollTop = scroll;
    if (changed) reveal(main.firstElementChild);
  }
  main._page = page;
  main._html = html;
}
function progress(t) {
  return t.checks.length
    ? `<div class="checkline"><progress value="${t.done}" max="${t.checks.length}"></progress><span>${t.done}/${t.checks.length}</span></div>`
    : '';
}
const quickActions = {
  start: ['开始开发', '允许 Codex 修改本地项目并自动验收'],
  continue: ['继续开发', '允许 Codex 补齐本地项目并自动验收'],
  verify: ['交给验收', '启动独立验收'],
  inspect: ['查进度', '只读核对当前开发结果'],
};
function primaryAction(t) {
  if (t.archived || t.accepted) return '';
  if (t.needsProject) return btn('choose', icon('folder') + '选项目', 'respond', t.id);
  if (t.actionSession) {
    const count = t.requests?.length || 1;
    return btn('open', icon('chat') + '打开会话' + (count > 1 ? ' · ' + count + ' 项' : '') + icon('open'),
      'respond', t.actionSession);
  }
  if (t.attention) return btn('reply', icon('chat') + '回复', 'respond', t.id);
  if (t.stage === 'confirm' && !t.busy && !t.forgePending)
    return btn('accept', icon('check') + '确认完成', 'signoff', t.id);
  const shortcut = quickActions[t.quick];
  if (!shortcut) return '';
  const worksOnProject = ['start', 'continue'].includes(t.quick);
  const readOnlyAction = worksOnProject && {
    read: [t.quick === 'start' ? '开始分析' : '继续分析', '只读分析这项任务'],
    verify: [t.quick === 'start' ? '开始验收' : '继续验收', '启动独立验收'],
  }[t.intent];
  const [label, help] = readOnlyAction || shortcut;
  const writes = worksOnProject && !readOnlyAction;
  return `<button type="button" class="quick" data-act="quick" data-id="${esc(t.id)}" data-kind="${esc(t.quick)}" title="${esc(help)}">${label}${writes ? '<small>改本地</small>' : ''}</button>`;
}
function card(t) {
  const body = (t.attention || t.activity || t.brief || '').replace(/^喵[~～]\s*/, '');
  const recent = activeConversation(t);
  const title = t.title;
  const waiting = Boolean(t.actionSession || t.needsProject || t.attention);
  const unread = !waiting && !t.archived && t.stage !== 'complete' && seen.get(t.id) !== signature(t);
  const canReply = !t.accepted && !t.archived && !['complete', 'merged'].includes(t.stage) && !t.actionSession && !t.needsProject;
  const replying = canReply && replyId === t.id;
  const verifyText = { passed: '独立验收通过', failed: '验收未通过', unchecked: '有未检查项' }[
    t.verification?.result
  ];
  const primary = replying ? '' : primaryAction(t);
  return `<article class="card${waiting ? ' act-now' : ''}" data-card="${esc(t.id)}" data-revision="${esc(t.updated)}" role="button" tabindex="0" draggable="${!replying}" aria-label="${esc(title)}">
  <div class="cardtop">${engineSource(t.executor || (t.src === '工单' && t.runs?.length ? t.runs.at(-1).engine : t.src))}${badge(t.status)}
  ${unread ? '<span class="unread-dot" title="有新进展" aria-label="有新进展"></span>' : ''}
  ${waiting ? btn('select', '详情', 'link viewinfo', t.id) : recent ? `<button class="icon" title="打开原会话" data-act="open" data-id="${esc(recent.id)}">${icon('open')}</button>` : ''}</div>
  <h3 class="clamp" title="${esc(title)}">${esc(title)}</h3>
  ${body && body !== title ? `<p class="clamp" title="${esc(body)}">${esc(body)}</p>` : ''}
  ${t.showProgress !== false && t.verification ? `<div class="verdict ${t.verification.result}">${esc(verifyText)}</div>` : ''}
  ${t.showProgress !== false ? progress(t) : ''}
  <div class="foot"><span title="${fmt(t.updated)}">${icon('clock')}${ago(t.updated)}</span><span class="project" title="${esc(t.project)}">${icon('folder')}<b class="ellipsis">${esc(t.project)}</b></span><span title="关联会话数">${icon('chat')}${t.sessions.filter((s) => data.sessions[s].src !== 'Forge').length}</span></div>
  ${t.queued ? `<div class="cardcounts">${Number(t.queued)} 条补充待处理</div>` : ''}
  ${primary || (canReply && !replying) ? `<div class="cardactions">${primary}${canReply && !replying && !t.attention ? `<button type="button" class="${primary ? 'icon reply-toggle' : 'quick reply-toggle'}" data-act="reply" data-id="${esc(t.id)}" title="补充一句" aria-label="补充一句">${icon('chat')}${primary ? '' : '补充一句'}</button>` : ''}</div>` : ''}
  ${replying ? `<form class="cardreply" data-reply="${esc(t.id)}">
    <div class="replyfield"><input aria-label="给工单补充一句" name="text" maxlength="2000" value="${esc(drafts.get(t.id) || '')}" placeholder="补充一句…" autocomplete="off" required />
    <button type="submit" class="primary" aria-label="发送补充" title="发送补充">${icon('send')}</button></div>
    <small>${t.busy ? '运行中，补充要求会排队执行。' : '按补充要求执行，开发仅改本地。'}</small>
  </form>` : ''}
  ${t.stage === 'complete' ? `<div class="closedstamp">${icon('check')}${t.acceptedVia === 'chat' ? '会话已确认' : '看板已确认'} · ${fmt(t.accepted)}</div>` : ''}
  </article>`;
}
function board() {
  const cards = visible();
  const projects = Object.fromEntries(
    ['', ...new Set(data.tickets.map((t) => t.project))].map((s) => [s, s || '全部项目']),
  );
  const sources = getSrc(data.tickets.flatMap((t) => t.agents));
  const countByStage = Object.fromEntries(Object.keys(stages).map((s) => [s, cards.filter((t) => t.stage === s).length]));
  const showCompleted = completeOpen || !!f.q.trim() || f.view === 'archive';
  // A just-closed card moves visibly to its destination, then joins the collapsed history.
  const pinnedCompletion = !showCompleted && recentCompletion?.until > now() &&
    cards.find((t) => t.id === recentCompletion.id && t.stage === 'complete');
  const foldCompleted = !showCompleted && !pinnedCompletion;
  const activeCounts = cards.filter((t) => t.stage !== 'complete');
  let html = `<div class="toolbar">${filter('project', 'layers', projects, f.project)}${filter('src', 'branch', sources, f.src)}${filter('range', 'calendar', { 24: '近 24 小时', 72: '近 3 天', 168: '近 7 天' }, f.range)}
  <span class="sep"></span>${seg('view', { all: '全部', busy: '执行中', attention: '需要我', archive: '归档' }, f.view)}<span class="grow"></span>
  <div class="counts"><span><b>${activeCounts.length}</b> 未结单</span><span><i class="dot busy"></i><b>${cards.filter((t) => t.busy).length}</b> 执行中</span><span><i class="dot wait"></i><b>${cards.filter(affected).length}</b> 需要我</span></div>
  <span class="sep"></span>${btn('feedback', icon('inbox') + '反馈池' + (data.feedback.length ? ' · ' + data.feedback.length : ''))}<button class="icon how" data-act="guide" aria-label="看板用法" title="看板用法">?</button></div>`;
  if (data.warnings.length) html += `<div class="notice">采集异常 · ${esc(data.warnings.join('、'))}</div>`;
  html += '<div id="viewport"><div class="grid"><div class="corner">优先级</div>';
  for (const [s, name] of Object.entries(stages)) {
    const canCreate = s === 'plan' || s === 'decide';
    const count = countByStage[s];
    const compact = s === 'complete' ? foldCompleted || !count : !count;
    const completion = s === 'complete' && count && !f.q.trim() && f.view !== 'archive'
      ? `<button data-act="toggle-complete" type="button" class="icon complete-toggle" aria-expanded="${showCompleted}" aria-label="${showCompleted ? '收起已完成' : '展开已完成'}" title="${showCompleted ? '收起已完成' : '展开已完成'}">${icon('down')}</button>`
      : '';
    html += `<div class="stagehead ${s}${compact ? ' compact' : ''}"><i class="dot"></i><span>${name}</span><strong>${count}</strong>${completion || (canCreate ? `<button data-act="new" data-id="${s}" class="icon" title="新建${name}工单">${icon('plus')}</button>` : '')}</div>`;
  }
  priorities.forEach((name, i) => {
    const lane = cards.filter((t) => t.pri === i);
    const hasCards = lane.some((t) => t.stage !== 'complete' || showCompleted || t.id === pinnedCompletion?.id);
    html += `<div class="axis p${i}${hasCards ? '' : ' empty-lane'}"><b>P${i}</b><span>${name}</span><small>${lane.length} 单</small></div>`;
    for (const s of Object.keys(stages)) {
      const list = lane
        .filter((t) => t.stage === s)
        .sort(
          (a, b) =>
            Number(!!affected(b)) - Number(!!affected(a)) ||
            Number(!!b.busy) - Number(!!a.busy) ||
            (s === 'complete' ? b.updated - a.updated : (b.created || b.start || 0) - (a.created || a.start || 0)) ||
            a.id.localeCompare(b.id),
        );
      const key = s + i;
      const open = expanded.has(key);
      const limit = Math.max(2, list.filter((t) => t.busy || affected(t)).length);
      const shown = s === 'complete' && !showCompleted
        ? list.filter((t) => t.id === pinnedCompletion?.id)
        : list.slice(0, open || f.q.trim() ? list.length : limit);
      html += `<div class="cell ${s}${hasCards ? '' : ' empty-lane'}" data-stage="${s}" data-pri="${i}">`;
      html += shown.map(card).join('');
      if (!list.length && ['plan', 'decide'].includes(s))
        html += `<button class="empty" data-act="empty" aria-label="在 P${i} ${stages[s]} 添加工单" title="添加工单">${icon('plus')}<span>添加工单</span></button>`;
      if (s === 'complete' && !showCompleted && list.length > shown.length) {
        html += btn('toggle-complete', `${list.length - shown.length} 单`, 'complete-count');
      } else if (!f.q.trim() && list.length > limit) {
        html += btn('expand', open ? '收起' : '展开其余 ' + (list.length - limit) + ' 单 ' + icon('down'), 'more', key);
      }
      html += '</div>';
    }
  });
  return html + '</div></div>';
}
function processes() {
  const list = data.procs.filter(
    (p) =>
      (!f.psrc || f.psrc === p.src) &&
      (f.proc === 'all' || (f.proc === 'root' ? !p.child : p.tasks.length || p.ticket)) &&
      matches([p.src, p.pid, p.ppid, p.name, ...p.tasks.map((t) => data.sessions[t]?.title)].join(' ')),
  );
  return `<div class="sheet"><div class="wrap"><div class="between"><div><h1>本机进程</h1><p class="muted">${list.length} 个进程 · 已关联 ${list.filter((p) => p.tasks.length || p.ticket).length} 个 · 内存合计 ${(list.reduce((a, b) => a + b.mb, 0) / 1024).toFixed(2)} GB</p></div>
  <div class="row">${filter('psrc', 'branch', getSrc(data.procs.map((p) => p.src)), f.psrc)}${seg('proc', { all: '含子进程', root: '主进程', linked: '已关联' }, f.proc)}</div></div>
  <div class="section tablewrap"><table><thead><tr><th>来源</th><th>进程</th><th>PID / 父 PID</th><th>CPU</th><th>内存</th><th>运行时长</th><th>关联工单</th></tr></thead><tbody>${list
    .sort((a, b) => b.tasks.length - a.tasks.length || a.src.localeCompare(b.src) || b.cpu - a.cpu)
    .map((p) => {
      const owners = [...new Set([...p.tasks.map(findOwner), ticket(p.ticket || '')].filter(Boolean))];
      return `<tr><td>${source(p.src)}</td><td><span class="ellipsis" title="${esc(p.name)}">${p.child ? '↳ ' : ''}${esc(p.name)}</span></td><td>${p.pid} / ${p.ppid}</td><td>${p.cpu.toFixed(1)}%</td><td>${p.mb} MB</td><td>${esc(p.elapsed)}</td><td>${owners.map((t) => btn('select', esc(t.title), 'link', t.id)).join('<br>') || '<span class="muted">未关联</span>'}</td></tr>`;
    })
    .join('')}</tbody></table>${list.length ? '' : '<p class="emptylist">没有符合条件的进程</p>'}</div>
    <p class="muted space">只展示能识别的本机 Agent 及其子进程。多个会话可以共享进程，进程存活不代表任务在执行。内存按进程 RSS 相加。</p></div></div>`;
}
function review() {
  const list = data.tickets.filter(
    (t) =>
      (!t.archived || t.accepted) &&
      data.at - t.updated <= 86400 &&
      matches([t.title, t.brief, t.project].join(' ')),
  );
  const issues = Object.create(null);
  for (const t of data.tickets)
    for (const e of t.errors || []) {
      const k = e.reason.trim().toLowerCase();
      (issues[k] ??= []).push(t);
    }
  const repeated = Object.entries(issues).filter(([, v]) => v.length > 1);
  const group = (title, arr, detail) =>
    `<section class="section"><h2>${title}　${arr.length}</h2>${arr.map((t) => `<div class="rowitem"><div class="between">${btn('select', esc(t.title.slice(0, 42)), 'link', t.id)}${badge(t.status)}</div><p>${esc(detail(t))}</p></div>`).join('') || '<p>暂无记录</p>'}</section>`;
  return `<div class="sheet"><div class="wrap"><div class="between"><div><h1>工厂晨报</h1><p class="muted">过去 24 小时 · ${list.length} 张工单 · 采样于 ${fmt(data.at)}</p></div>${btn('copyreport', '复制晨报')}</div><div id="digest" class="twocol">
  ${group(
    '已合并与已完成',
    list.filter((t) => t.stage === 'merged' || t.accepted),
    (t) => t.proof.join(' · ') || (t.accepted ? '已确认完成 · 无独立验收记录' : '无合并记录'),
  )}
  ${group(
    '等我决定',
    list.filter((t) => t.stage === 'decide'),
    (t) => (t.actionSession || t.needsProject ? t.brief : t.risk + ' · ' + t.decision),
  )}
  ${group(
    '停滞与卡点',
    list.filter((t) => !['decide', 'confirm'].includes(t.stage) && affected(t)),
    (t) => t.blocker || t.report?.blocker || t.brief,
  )}
  ${group(
    '待我确认',
    list.filter((t) => t.stage === 'confirm'),
    (t) => t.proof.join(' · ') || '未检查 · ' + t.brief.slice(0, 100),
  )}
  <section class="section"><h2>重复错误　${repeated.length}</h2>${repeated.map(([k, a]) => `<div class="rowitem">${btn('select', esc(k.slice(0, 32)) + ' × ' + a.length, 'link', a[0].id)}<p>${esc(a.find((x) => x.fix)?.fix || '先检查设计，再补一条能拦住错误的检查。')}</p></div>`).join('') || '<p>还没有出现两次的相同错误。</p>'}</section>
  ${group(
    '进行中的工作',
    list.filter((t) => t.busy),
    (t) => t.brief.slice(0, 120),
  )}
  </div></div></div>`;
}
function field(name, title, val = '', placeholder = '', kind = 'text', rows = 3) {
  const spec = `name="${name}" placeholder="${esc(placeholder)}"`;
  return `<label class="field">${title}${kind === 'area' ? `<textarea ${spec} rows="${rows}">${esc(val)}</textarea>` : `<input ${spec} value="${esc(val)}">`}</label>`;
}
const select = (name, title, pairs, val) =>
  `<label class="field">${title}<select name="${name}">${options(pairs, val)}</select></label>`;
function rules() {
  const r = data.rules;
  return `<div class="sheet"><div class="wrap"><form id="rulesForm"><div class="between"><div><h1>工厂规则</h1><p class="muted">从这里派出的任务会带上以下背景和约束。修改只保存在本机看板。</p></div><button class="primary">保存规则</button></div>
  <div class="twocol">${[
    ['context', '项目背景', '给谁用？代码在哪，怎么运行？反馈来自哪里？什么绝不能出错？'],
    ['principles', '设计原则 · design-principles', '用五行写明反复做决定时要遵守的原则。'],
    ['goals', '成功标准 · project-goals', '写明指标、目标值和验收入口。'],
    ['research', '实测记录 · empirical-research', '记录方案 A / B、实测结果和取舍理由。'],
  ]
    .map(([k, name, p]) => `<div class="section">${field(k, name, r[k], p, 'area', 4)}</div>`)
    .join('')}</div></form>
  <section class="section"><h2>角色与权限</h2><p>COLLECT 只读收集反馈　·　LEAD 拆分与检查　·　BUILD 处理一个问题　·　PROVE 独立验收</p>
  <p class="space">看板派发的 BUILD 完成后默认启动独立 PROVE 会话，只读验收并记录证据。Codex 汇总结果，使用本机账户额度。你在会话中单独回复「确认」或点击「确认完成」即可结单。拖动只改变看板记录，进入开发中时可确认派工。合并列仅登记证据。</p>
  <p class="space">需要选择或授权的会话自动进入「等我决定」，橙色卡片可直达请求所在会话。夜间执行需手动选择，失败两次后禁止继续夜间派工。没有自动推送、合并或生产发布。</p></section>
  <section class="section"><div class="between"><h2>自动收集反馈</h2><div class="row">${btn('folder', '打开反馈箱', 'smallbtn')}${btn('collect', data.collect ? '关闭收集' : '启用收集', 'smallbtn')}</div></div>
  <p>已连续验收 ${data.streak} 单 · ${data.collect ? (data.streak >= 2 ? '正在收集' : '等待连续通过两单') : '未启用'}。连续两单通过后可开启。只读取本机反馈箱新增的 .txt 和 .md 文件，每份最多 2,000 字，按内容去重。每天模型调用费用为 0。记录失败后暂停，重新连续通过两单后恢复。</p></section>
  <section class="section"><h2>信号来源</h2><p>AGY 会话摘要与公开回复、Codex 本地会话、Pi 和 Claude 会话、Forge 任务与本地 Git 引用。读取最近 7 天及仍关联的会话。Codex 按交付目标拆分 AGY 和 Codex 的会话，并将多条会话里的同一任务归到一张工单。可在「关联会话」里查看原因或解除关联。Forge 子任务随对应目标归单，搜索 #编号 可定位原单。已交付的会话进入待我确认，15 分钟没有新信号的执行标作「暂无更新」。原始命令、推理内容和工具输出不展示。</p></section></div></div>`;
}

function activateCard(id) {
  const t = ticket(id);
  if (t?.needsProject) return chooseProject(t);
  if (t?.actionSession) return action({ action: 'open', id: t.actionSession }, '已请求打开对应会话');
  show(id);
}
function show(id, which = 'info') {
  active = id;
  tab = which;
  if (!ticket()) return hint('工单已变更');
  remember(ticket());
  render();
  renderDrawer();
  if (!drawer.open) {
    drawer.showModal();
    animate(
      drawer,
      [
        { transform: 'translateX(45px)', opacity: 0.7 },
        { transform: 'translateX(0)', opacity: 1 },
      ],
      230,
    );
  }
}
function handoffs(t, subtasks) {
  const steps = t.pipeline || [];
  if (!steps.length) return '';
  const isolated = steps.some((step) => step.branch && step.head);
  const merged = t.merge || t.stage === 'merged';
  const row = (step) => {
    const involved = step.taskId && subtasks.find((s) => s.uid === step.taskId || s.id === step.taskId);
    const task = step.taskId ? 'Forge #' + step.taskId.replace(/^Forge:/, '').replace(/^order-(.{8}).+$/, '$1') : '';
    return `<li class="handoff-step">
      <div class="handoff-head"><b>${esc(step.role)}</b><span>${esc(step.agent)}</span>${badge(step.state)}<time>${fmt(step.at)}</time></div>
      ${step.note ? `<p>${esc(step.note)}</p>` : ''}
      ${task || step.branch || step.head || step.base ? `<div class="handoff-meta">
        ${involved ? btn('subtasks', esc(task), 'link', involved.uid) : task ? `<span>${esc(task)}</span>` : ''}
        ${step.branch ? `<code title="${esc(step.worktree || step.branch)}">${esc(step.branch)}</code>` : ''}
        ${step.head || step.base ? `<span title="${esc([step.base, step.head].filter(Boolean).join(' → '))}">${step.head ? '提交 ' + esc(step.head.slice(0, 8)) : '基线 ' + esc(step.base.slice(0, 8))}</span>` : ''}
        ${step.round > 0 ? `<span>第 ${Number(step.round)} 轮</span>` : ''}
      </div>` : ''}
    </li>`;
  };
  return `<section class="block handoffs"><div class="between"><h3>执行接力</h3><small>${esc(t.project)}</small></div>
    ${isolated ? `<p class="branch-notice">${icon('branch')}${merged ? '已登记合并凭证' : '交付在 Forge 隔离分支，尚未合并'}</p>` : ''}
    ${steps.length > 3 ? `<details class="handoff-history" data-handoff-history><summary>查看早先 ${steps.length - 3} 步</summary><ol>${steps.slice(0, -3).map(row).join('')}</ol></details>` : ''}
    <ol>${steps.slice(-3).map(row).join('')}</ol>
    ${t.proof?.length ? btn('delivery-proof', '查看 ' + t.proof.length + ' 项凭证', 'link') : ''}
  </section>`;
}
function renderDrawer() {
  const t = ticket();
  if (!t) {
    drawer.close();
    return;
  }
  const scroll = drawer.querySelector('.body')?.scrollTop || 0;
  const sessions = t.sessions.map((id) => data.sessions[id]);
  const subtasks = sessions.filter((c) => c.src === 'Forge');
  const runs = t.runs || [];
  const checks = t.checks
    .map(([name, ok], i) => {
      const line = t.verification?.checks?.[i],
        result = line?.result || (ok ? 'passed' : 'unchecked');
      return `<div class="checkproof"><span class="verdict ${result}">${{ passed: '通过', unchecked: '未检查', failed: '未通过' }[result]}</span><div>${esc(name)}${line?.evidence ? `<small>${esc(line.evidence)}</small>` : ''}</div></div>`;
    })
    .join('');
  const requests = (t.requests || [])
    .map(
      (r) =>
        `<div class="soft warn">${esc(r.text)}<br>${btn('open', icon('open') + '到 ' + esc(data.sessions[r.session]?.src) + ' 会话操作', 'link', r.session)}</div>`,
    )
    .join('');
  const canReview = !t.busy && !t.accepted && !t.archived && !['decide', 'plan'].includes(t.stage);
  const canComplete = !t.forgePending && !t.busy && !t.archived && !t.attention && ['confirm', 'merged'].includes(t.stage);
  const activity = t.activity || t.brief;
  const result = t.report;
  const showReport = result && !(t.forgeDelivery && t.stage === 'confirm' && result.verdict === 'complete' && runs.at(-1)?.role === 'PROVE');
  const report = showReport
    ? `<section class="block follow-result"><div class="between"><h3>${result.verdict ? '开发结论' : '历史摘要'} </h3><small>${fmt(result.at)}</small></div>
    <p><strong>${esc(result.summary)}</strong></p>
    ${result.blocker ? `<div class="soft warn">卡点 · ${esc(result.blocker)}</div>` : ''}
    ${result.validation ? `<p>验证情况 · ${esc(result.validation)}</p>` : ''}
    ${result.next ? `<p>下一步 · ${esc(result.next)}</p>` : ''}
    ${result.evidence?.length ? `<details><summary>查看 ${result.evidence.length} 条依据</summary>${result.evidence.map((item) => `<p>${esc(item)}</p>`).join('')}</details>` : ''}</section>`
    : '';
  let content = '';
  if (tab === 'info') {
    content = `${requests}${t.accepted ? `<div class="soft">${t.acceptedVia === 'chat' ? '在原会话确认完成' : '在看板确认完成'} · ${fmt(t.accepted)}</div>` : ''}${handoffs(t, subtasks)}${report}<section class="block"><div class="between"><h3>当前进度</h3>${badge(t.status)}</div>
    ${t.attention ? `<div class="soft warn">${esc(t.attention)}</div>` : ''}
    ${showReport && result?.summary && result.summary === activity ? '' : `<p>${esc(activity || '已登记，等待派工。')}</p>`}
    <div class="row space"><span class="pill">${sessions.length - subtasks.length} 条对话</span>${subtasks.length ? btn('subtasks', subtasks.length + ' 个子任务', 'link') : ''}<span class="pill">${t.busy} 执行中</span><span class="pill">${t.proof.length} 项证据</span></div></section>
    <section class="block"><div class="between"><h3>${t.checks.length ? '验收项　' + t.done + ' / ' + t.checks.length : '独立验收'}</h3>${canReview ? btn('prove', t.verification ? '重新独立验收' : '派独立 Agent 验收', 'link') : ''}</div>${checks || '<small>还没有独立验收记录。交给验收 Agent 后会自动检查并登记结果。</small>'}${progress(t)}</section>
    <section class="block"><h3>任务说明</h3><p>${esc(t.ask || t.title)}</p>${t.steer ? `<p>补充要求 · ${esc(t.steer)}</p>` : ''}<p class="muted">${esc(t.cwd || t.project)}</p>${t.matchNote ? `<small>${esc(t.matchNote)}</small>` : ''}${t.src === '工单' && !t.busy && !t.accepted ? btn('choose', '切换项目', 'link', t.id) : ''}</section>
    ${t.decision ? `<div class="soft warn">${esc(t.risk)} · ${esc(t.decision)}</div>` : ''}
    <section class="block" id="delivery-proof"><div class="between"><h3>验收证据</h3>${t.verification ? 'PROVE · ' + t.verification.tools + ' 次工具检查' : ''}</div>${t.proof.map((p) => `<p>${esc(p)}</p>`).join('') || '<small>未检查</small>'}
    ${t.rounds ? `<p>Forge · 第 ${t.rounds} 轮 · ${esc(t.outcome || '待审查')}</p>` : ''}${t.head ? `<small>${esc(t.head)}</small>` : ''}</section>
    <section class="block"><div class="between"><h3>失败与防复发</h3>${!t.accepted ? btn('error', '记录失败', 'link') : ''}</div>${(t.errors || []).map((e) => `<p>${fmt(e.at)}　${esc(e.reason)}</p>`).join('') || '<small>暂无失败记录</small>'}${t.fix ? `<p>新增检查 · ${esc(t.fix)}</p>` : ''}</section>
    <div class="buttons space">${t.accepted ? btn('reopen', '重新打开', 'smallbtn') : ''}${btn('archive', t.archived ? '恢复工单' : '归档工单', 'quiet')}${btn('copy', '复制工单摘要', 'quiet')}</div>`;
  } else if (tab === 'sessions') {
    const row = (c) => `<section class="block ${c.parent ? 'nested' : ''}"><div class="sessiontitle">${source(c.src)}${badge(c.status)}<small>${c.src === 'Forge' ? '子任务 · ' : c.parent ? '子对话 · ' : ''}${fmt(c.updated)}</small></div>
      <h4>${esc(c.title)}</h4><p>${esc(c.summary)}</p><small>${[c.model, c.steps ? c.steps + (c.taskSlice ? ' 轮相关对话' : c.src === 'AGY' ? ' 步' : ' 次工具调用') : '', c.pids?.length ? 'PID ' + c.pids.join('、') : ''].filter(Boolean).map(esc).join(' · ')}</small><br><small>${esc(c.conversation || c.uid)}</small>
      ${c.matchReason ? `<div class="soft">Codex 自动关联 · ${esc(c.matchReason)}</div>` : ''}
      ${c.src === 'Forge' ? (c.proof || []).map((line) => `<p>${esc(line)}</p>`).join('') : ''}
      ${c.accepted ? `<p>已确认 · ${fmt(c.accepted)}</p>` : ''}
      <div class="buttons">${btn('open', icon('open') + (c.src === 'Forge' ? '打开任务目录' : '打开原会话'), 'smallbtn', c.id)}${btn('copyid', '复制 ID', 'quiet smallbtn', c.id)}${t.attached.includes(c.id) ? btn('detach', '解除关联', 'quiet smallbtn', c.id) : ''}</div></section>`;
    const workers = new Map(subtasks.map((s) => [s.uid, []]));
    for (const c of sessions) workers.get(c.parent)?.push(c);
    const hit = (s) => !!f.q.trim() && [s, ...workers.get(s.uid)].some((c) => matches(sessionSearch(c)));
    subtasks.sort((a, b) => Number(hit(b)) - Number(hit(a)) || b.updated - a.updated);
    content =
      `<div class="between space"><small>主对话与子对话共用工单进度</small>${t.accepted ? '' : btn('attach', icon('plus') + '关联会话', 'smallbtn')}</div>` +
      sessions.filter((c) => c.src !== 'Forge' && !workers.has(c.parent))
        .sort((a, b) => Number(!!b.taskSlice) - Number(!!a.taskSlice)).map(row).join('') +
      (subtasks.length ? `<h3 class="space" id="subtasks">Forge 子任务 · ${subtasks.length}</h3>` : '') +
      subtasks.map((s) => `<details class="block" data-subtask="${esc(s.uid)}" ${hit(s) ? 'open' : ''}>
        <summary>${esc(forgeNumber(s))} · ${esc(s.project)}　${badge(s.status)}${s.accepted ? '　已确认' : ''}</summary>
        ${row(s)}${workers.get(s.uid).map(row).join('')}</details>`).join('') +
      (sessions.length ? '' : '<p class="emptylist">派工后，新会话会自动挂到这里。</p>');
  } else {
    content =
      `${handoffs(t, subtasks)}${report}<section class="block"><h3>Codex 主负责人</h3><p>核对真实进展，按需求分派开发和独立验收。适合的开发交给 Forge 在隔离分支完成。</p>
    <div class="buttons">${t.accepted || t.running ? '' : btn('follow', '让 Codex 跟进', 'smallbtn') + btn('launch', icon('plus') + '派一个子任务', 'smallbtn')}</div></section>` +
      [...runs]
        .reverse()
        .map(
          (
            r,
          ) => `<section class="block"><div class="sessiontitle">${source(r.engine)}<b>${esc(r.role === 'FOLLOW' ? '主负责人' : r.role)}</b>${badge(r.state)}${r.night ? '<span class="pill">夜间</span>' : ''}</div>
    <p>${esc(r.task)}</p>${r.note ? `<div class="soft">${esc(r.note)}</div>` : ''}<small>${fmt(r.started)}${r.pid ? ' · PID ' + Number(r.pid) : ''} · ${r.engine === 'Forge' ? '隔离分支' : r.write ? '工作区写入' : '只读'}</small>
    ${r.uid && data.sessions[r.engine + ':' + r.uid] ? btn('open', '打开会话', 'link', r.engine + ':' + r.uid) : ''}</section>`,
        )
        .join('') +
      (runs.length ? '' : '<p class="emptylist">本单暂无看板发起的执行。</p>');
  }
  const html = `<div class="dhead"><div class="between"><div class="row">${source(t.src)}<span class="pill">P${t.pri} · ${stages[t.stage]}</span><span class="muted">${ago(t.updated)}</span></div>${btn('close', icon('x'), 'icon')}</div><h2>${esc(t.title)}</h2><small>${esc(t.project)}　·　负责人 Codex</small></div>
  <div class="tabline">${Object.entries({
    info: '工单详情',
    sessions: '关联会话 ' + sessions.filter((s) => s.src !== 'Forge').length,
    runs: '派工与跟进',
  })
    .map(([k, v]) => btn('tab', v, k === tab ? 'on' : '', k))
    .join('')}</div>
  <div class="body">${content}</div><div class="error"></div>
  <div class="dfoot">${t.accepted ? btn('reopen', '重新打开工单') : btn('edit', '编辑工单') + btn('attach', '关联会话')}<span class="grow"></span>
    ${
      t.needsProject
        ? btn('choose', '选项目', 'primary', t.id)
        : t.actionSession
          ? btn('open', icon('open') + '去会话处理', 'primary', t.actionSession)
          : t.running
            ? btn('stop', icon('stop') + '停止执行', 'danger')
            : t.accepted
              ? ''
              : btn('follow', 'Codex 跟进')
    }
    ${canComplete ? btn('accept', icon('check') + '确认完成', 'primary', t.id) : !t.archived && !['merged', 'decide', 'complete'].includes(t.stage) && !['proving', 'reporting', 'intake'].includes(t.status) ? btn('launch', icon('play') + (t.running ? '派子任务' : '派工'), 'primary') : ''}</div>`;
  if (drawer._html !== html) {
    const changed = drawer._tab !== tab || drawer._key !== t.id;
    if (changed) drawer.innerHTML = html;
    else {
      const tmp = document.createElement('template');
      tmp.innerHTML = html;
      const opened = new Map([...drawer.querySelectorAll('[data-subtask]')].map((el) => [el.dataset.subtask,el.open]));
      for (const el of tmp.content.querySelectorAll('[data-subtask]'))
        if (opened.has(el.dataset.subtask)) el.open = opened.get(el.dataset.subtask);
      const evidence = drawer.querySelector('.follow-result details');
      if (evidence?.open && drawer._reportAt === result?.at) tmp.content.querySelector('.follow-result details')?.setAttribute('open', '');
      if (drawer.querySelector('[data-handoff-history]')?.open)
        tmp.content.querySelector('[data-handoff-history]')?.setAttribute('open', '');
      [...drawer.children].forEach((node, i) => replaceChanged(node, tmp.content.children[i]));
    }
    drawer._html = html;
    drawer._revision = t.updated;
    drawer._reportAt = result?.at;
    drawer._tab = tab;
    drawer._key = t.id;
    drawer.querySelector('.body').scrollTop = changed ? 0 : scroll;
    if (changed) reveal(drawer.querySelector('.body'));
  }
}
function dialog(title, body, submit, cb, danger = false, secondary = '') {
  pop.innerHTML = `<form><div class="between formtitle"><h2>${title}</h2>${btn('cancel', icon('x'), 'icon')}</div>${body}<div class="error"></div><div class="buttons formend">${btn('cancel', '取消')}${secondary ? `<button type="submit" value="secondary">${secondary}</button>` : ''}<button class="${danger ? 'danger' : 'primary'}">${submit}</button></div></form>`;
  pop.querySelector('form').onsubmit = async (e) => {
    e.preventDefault();
    if (!posting) await cb(Object.fromEntries(new FormData(e.target)), e.target, e.submitter);
  };
  if (!pop.open) {
    pop.showModal();
    reveal(pop);
  }
  pop.scrollTop = 0;
}
const riskFields = (t) =>
  select(
    'risk',
    '要决定的事项',
    {
      '': '选择风险类型',
      设计: '设计',
      资金: '资金',
      登录: '登录',
      数据: '数据',
      不可撤销操作: '不可撤销操作',
    },
    t.risk,
  ) + field('decision', '需要你决定的问题', t.decision, '例如两个设计方向该选哪个', 'area', 2);
function capture(t = {}, feedback = '') {
  const decision = t.stage === 'decide';
  dialog(
    '新建工单',
    `<label class="field requestfield">想做什么？<textarea autofocus required maxlength="6000" name="ask" rows="5" placeholder="例如，给软件工厂的晨报加一个按项目筛选的入口。">${esc(t.ask || '')}</textarea></label>
    <div class="intakehint">${source('Codex')}<span>${decision ? '先登记你要决定的事。' : '自动找项目和分工。合适的开发任务在 Forge 隔离分支完成，其他任务在本机执行。'}<br>合并和发布由你决定。</span></div>`,
    decision ? '登记待决定' : '创建并执行',
    async (v, form, submitter) => {
      const autopilot = !decision && submitter?.value !== 'secondary';
      const controls = [...form.querySelectorAll('button[type=submit],button.primary')];
      controls.forEach((b) => (b.disabled = true));
      if (submitter) submitter.textContent = '创建中…';
      const r = await action(
        { action: 'intake', ask: v.ask, stage: t.stage, pri: t.pri, projectHint: f.project, feedback, autopilot },
        '已创建，Codex 正在整理',
      );
      if (!r) {
        if (submitter) submitter.textContent = autopilot ? '创建并执行' : decision ? '登记待决定' : '只列入计划';
        controls.forEach((b) => (b.disabled = false));
        return;
      }
      f.view = 'all';
      f.project = f.src = f.q = '';
      $('#search input').value = '';
      page = 'board';
      $('#search').hidden = false;
      $$('nav button').forEach((b) => b.classList.toggle('on', b.dataset.page === page));
      render();
      const node = $$('[data-card]').find((c) => c.dataset.card === r.id);
      node?.scrollIntoView({
        behavior: reducedMotion() ? 'instant' : 'smooth',
        block: 'nearest',
        inline: 'nearest',
      });
    },
    false,
    decision ? '' : '只列入计划',
  );
}
function projectList(t) {
  const featured = new Set(t.candidates || []);
  return [...(data.projects || [])].sort((a, b) => Number(featured.has(b.id)) - Number(featured.has(a.id)));
}
function chooseProject(t) {
  const choices = projectList(t);
  const pick = (id) => action({ action: 'assign', id: t.id, projectId: id }, '已匹配项目');
  dialog(
    '这张工单属于哪个项目？',
    `<p class="muted">${esc(t.title)}</p><div class="choicegrid">${choices
      .filter((x) => t.candidates?.includes(x.id))
      .map((x) => btn('pickproject', icon('folder') + esc(x.name), 'projectchoice', x.id))
      .join('')}</div>` +
      select(
        'projectId',
        '项目',
        {
          '': '选择项目',
          ...Object.fromEntries(choices.map((x) => [x.id, x.name])),
          general: '独立工作区（无需现有项目）',
        },
        '',
      ),
    '使用这个项目',
    (v) => (v.projectId ? pick(v.projectId) : error('请选择项目')),
  );
  $$('#pop [data-act=pickproject]').forEach((b) => (b.onclick = () => pick(b.dataset.id)));
}
function workspace(t) {
  const known = !!t.cwd && t.cwd !== '~' && !t.cwd.startsWith('~/Library/');
  const opts = Object.fromEntries(
    projectList(t)
      .filter((x) => x.cwd !== t.cwd)
      .map((x) => [x.id, x.name]),
  );
  return (
    select(
      'projectId',
      '执行项目',
      { '': known ? t.project + ' · 当前项目' : '请选择项目', ...opts, general: '独立工作区' },
      '',
    ) + `<small class="muted workspacepath">${esc(known ? t.cwd : '')}</small>`
  );
}
function editor(t = {}, feedback = '') {
  if (!t.id) return capture(t, feedback);
  const stage = t.stage || 'plan';
  const choices = Object.fromEntries(Object.entries(stages).filter(([k]) => k !== 'complete'));
  dialog(
    '编辑工单',
    field('title', '工单标题', t.title, '一句话说清要解决的问题') +
      `<div class="formrow">${select('pri', '优先级', { 0: 'P0 紧急', 1: 'P1 重要', 2: 'P2 常规' }, t.pri ?? 1)}${select('stage', '阶段', choices, stage)}</div>` +
      field('ask', '任务说明', t.ask, '背景、要做什么、哪些地方不能动', 'area') +
      field(
        'checks',
        '验收标准 · 可留空，由 PROVE 拆分',
        t.checks?.map((c) => c[0]).join('\n'),
        '例如在真实入口完成一次正常流程',
        'area',
        3,
      ) +
      `<div id="riskbox">${riskFields(t)}</div><div id="mergebox">${field('merge', '合并凭证', t.merge, '提交号或 PR 链接')}</div>` +
      (field('blocker', '当前卡点', t.blocker, '解除后清空') +
        field('evidence', '补充资料 · 可选', t.evidence, '测试结果、录像路径、PR 或提交记录', 'area', 2) +
        field('fix', '防复发检查', t.fix, '下次用什么检查提前发现')),
    '保存修改',
    async (v) => {
      const checks = v.checks
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean)
        .map((s) => [s, !!t.checks?.some((a) => a[0] === s && a[1])]);
      const req = { ...v, action: 'edit', id: t.id, pri: Number(v.pri), checks, feedback };
      if (v.stage === t.stage) delete req.stage;
      if (v.stage === 'build' && v.stage !== t.stage) delete req.stage;
      const r = await action(req, '已保存');
      if (r && v.stage === 'build' && v.stage !== t.stage) launch(ticket(t.id));
    },
  );
  const stageEl = $('#pop select[name=stage]');
  stageEl.onchange = () => {
    $('#riskbox').hidden = stageEl.value !== 'decide';
    $('#mergebox').hidden = stageEl.value !== 'merged';
  };
  stageEl.onchange();
}
function launch(t, pri = t.pri, lead = false, prove = false) {
  if (lead) {
    const targets = t.followProjects || [];
    const lock = t.busy || t.running ? '工单正在执行，结束后可以接手。'
      : t.actionSession || t.stage === 'decide' ? '需先处理待决定的事项。'
      : ['merged', 'complete'].includes(t.stage) ? '已合并或已完成的工单仅可核查。'
      : !targets.length ? '暂未匹配到本机项目，只能核查关联记录。' : '';
    return dialog(
      '让 Codex 跟进',
      `<p>${esc(t.title)}</p>
      <div class="choices follow-options">
        <label class="choice"><input type="radio" name="followMode" value="inspect" checked><b>只查进度</b><small>${targets.length ? '核对代码、提交和测试记录，告诉你做完没有。' : '核对关联会话和交付记录，说明还缺什么证据。'}</small></label>
        <label class="choice"><input type="radio" name="followMode" value="develop" ${lock ? 'disabled' : ''}><b>没做完就继续开发</b><small>${lock || '已做完就停。有明确缺口才开发，适合的项目交给 Forge 隔离提交，再独立验收。'}</small></label>
      </div>
      <div class="soft">${targets.length ? '项目范围 · ' + targets.map((p) => esc(p.name)).join('、') + '<br>' : ''}使用本机 Codex 额度。不会自动确认、合并或发布。</div>`,
      '开始跟进',
      async (v) => {
        const r = await action(
          { action: 'start', id: t.id, role: 'FOLLOW', engine: 'Codex', followMode: v.followMode, autopilot: v.followMode === 'develop', targetIds: targets.map((p) => p.id) },
          'Codex 正在核查开发结果',
        );
        if (r) show(t.id, 'runs');
      },
    );
  }
  dialog(
    prove ? '派独立 Agent 验收' : t.running ? '新增并行子任务' : '派工到开发阶段',
    `<p class="muted">${esc(t.title)} · P${pri}</p><div class="formrow space">${select('engine', '执行器', { Codex: 'Codex', AGY: 'AGY · 规划', Forge: 'Pi · Forge 隔离开发' }, 'Codex')}${select('role', '角色', { BUILD: 'BUILD · 开发', PROVE: 'PROVE · 独立验收', LEAD: 'LEAD · 拆分', COLLECT: 'COLLECT · 收集' }, prove || t.stage === 'verify' ? 'PROVE' : 'BUILD')}</div>` +
      workspace(t) +
      field(
        'task',
        t.running ? '子任务范围 · 必填' : '本轮指令',
        prove ? '独立核实交付物和已列验收标准，未能验证的项目如实标注。' : t.running ? '' : t.ask || t.title,
        '限定一个明确任务',
        'area',
        4,
      ) +
      `<label class="check" id="writebox"><input name="write" type="checkbox">允许修改工作区文件</label>
    <label class="check" id="provebox"><input name="prove" type="checkbox" checked>开发后由独立 PROVE 会话验收并记录证据</label>\n    <label class="check"><input name="auto" type="checkbox" checked>本批结束后由 Codex 汇总一次</label>
    <label class="check"><input name="night" type="checkbox">夜间任务 · 单问题，失败两次停派</label>
    <div class="soft" id="cli-note">发起真实 CLI 会话，使用当前账户额度。默认只读。停止仅作用于本单从看板发起的执行。</div>
    <div class="soft" id="forge-note" hidden>Codex 先核对需求和改动范围。Forge 在独立分支开发并本地提交，再由独立 Agent 验收。不会自动合并或发布。</div>`,
    '确认启动',
    async (v) => {
      if (!v.projectId && (!t.cwd || t.cwd === '~' || t.cwd.startsWith('~/Library/')))
        return error('请选择项目');
      const r = await action(
        {
          ...v,
          action: 'start',
          id: t.id,
          pri,
          parallel: !!t.running,
          write: !!v.write,
          auto: !!v.auto,
          prove: !!v.prove,
          night: !!v.night,
        },
        '已启动',
      );
      if (r) show(t.id, 'runs');
    },
  );
  const availability = () => {
    const selected = $('#pop select[name=projectId]').value;
    $('#pop .workspacepath').textContent =
      selected === 'general'
        ? '为本单单独创建目录'
        : (data.projects || []).find((x) => x.id === selected)?.cwd || (t.cwd !== '~' ? t.cwd : '');
    const rolePicker = $('#pop select[name=role]');
    const engine = $('#pop select[name=engine]');
    engine.querySelector('option[value="Forge"]').disabled = !!t.running || prove;
    const isolated = engine.value === 'Forge';
    if (isolated) rolePicker.value = 'BUILD';
    const general = $('#pop select[name=projectId] option[value="general"]');
    if (general) {
      general.disabled = isolated;
      if (isolated && selected === 'general') {
        $('#pop select[name=projectId]').value = '';
        $('#pop .workspacepath').textContent = t.cwd !== '~' ? (t.cwd || '') : '';
      }
    }
    for (const option of rolePicker.options) option.disabled = isolated && option.value !== 'BUILD';
    const role = rolePicker.value;
    for (const name of ['auto', 'night', 'prove']) {
      const field = $('#pop input[name=' + name + ']');
      field.closest('label').hidden = isolated;
      field.disabled = isolated;
    }
    $('#cli-note').hidden = isolated;
    $('#forge-note').hidden = !isolated;
    $('#pop button.primary').textContent = isolated ? '启动隔离开发' : '确认启动';
    if (role === 'PROVE') engine.value = 'Codex';
    engine.querySelector('option[value="AGY"]').disabled = role === 'PROVE';
    $('#provebox').hidden = isolated || role !== 'BUILD';
    const b = $('#writebox');
    b.hidden =
      $('#pop select[name=engine]').value !== 'Codex' || $('#pop select[name=role]').value !== 'BUILD';
    if (b.hidden) b.querySelector('input').checked = false;
  };
  $$('#pop select').forEach((e) => (e.onchange = availability));
  availability();
}
function stop(t) {
  dialog(
    '停止这张工单的执行？',
    `<p>「${esc(t.title)}」当前有 ${t.running} 个看板派出的执行。停止会中断这些执行，保留工作区改动、任务记录和已有证据。</p><div class="soft warn">外部会话和共享 Agent 服务会继续运行。</div>`,
    '确认停止',
    () => action({ action: 'stop', id: t.id }, '已发送停止请求'),
    true,
  );
}
function move(t, stage, pri) {
  if (!t) return;
  if (t.archived) return hint('请先恢复工单');
  if (t.needsProject) return chooseProject(t);
  if (stage === t.stage) {
    if (pri !== t.pri) action({ action: 'move', id: t.id, pri }, '优先级已更新');
    return;
  }
  if (t.accepted) return hint('请先重新打开工单');
  if (stage === 'complete') {
    if (!['confirm', 'merged'].includes(t.stage) || t.busy) return hint('请等待交付后确认');
    return dialog('确认完成', `<p>将「${esc(t.title)}」移入已完成，保留所有验收记录。</p>`, '确认完成', () =>
      action({ action: 'accept', id: t.id, pri, revision: t.updated }, '已完成'),
    );
  }
  if (t.running) {
    if (stage === 'plan' || stage === 'stop') return stop(t);
    return hint('执行中，拖到已计划可停止本单执行');
  }
  if (t.busy && stage === 'plan') {
    const live = activeConversation(t)?.id;
    return dialog(
      '在原会话中停止',
      `<p>这条执行由外部客户端启动。为避免中断同进程的其他会话，请在原会话内停止。</p>`,
      '打开原会话',
      () => action({ action: 'open', id: live }, '已请求打开原会话'),
    );
  }
  if (stage === 'verify') return launch(t, pri, false, true);
  if (stage === 'build') return launch({ ...t, stage: 'build' }, pri);
  const save = (extra) =>
    action({ action: 'move', id: t.id, stage, pri, ...extra }, '已移至' + stages[stage]);
  if (stage === 'merged')
    return dialog(
      '登记合并凭证',
      field('merge', '提交号或 PR 链接', t.merge) +
        '<p class="muted">这里只登记已完成的合并，代码仓库保持原状。</p>',
      '登记已合并',
      save,
    );
  if (stage === 'decide') return dialog('等我决定', riskFields(t), '移入决策栏', save);
  save({});
}
function attach(t) {
  const candidates = Object.values(data.sessions)
    .filter((c) => !t.sessions.includes(c.id) && !c.attachLocked &&
      (c.src !== 'Forge' || t.agents.includes('AGY')))
    .sort((a, b) => b.updated - a.updated);
  dialog(
    '关联已有会话',
    field('search', '搜索会话', '', '标题、来源或会话 ID') +
      `<div class="choices">${candidates.map((c) => `<label class="choice"><input type="radio" name="session" value="${esc(c.id)}">${esc(c.title)}<small>${esc(c.src)} · ${fmt(c.updated)} · ${esc(c.uid.slice(0, 12))} ${c.parent ? '· 子对话' : ''}</small></label>`).join('')}</div><p class="muted space">关联已拆分的任务时，只移入这个任务及其子对话。原始对话和文件保持不变。</p>`,
    '关联到本单',
    async (v) => {
      if (!v.session) return error('请选择一条会话');
      const r = await action({ action: 'attach', id: t.id, session: v.session }, '已关联');
      if (r) show(t.id, 'sessions');
    },
  );
  $('#pop input[name=search]').oninput = (e) =>
    $$('.choice').forEach(
      (el) =>
        (el.hidden = !(el.textContent + el.querySelector('input').value)
          .toLowerCase()
          .includes(e.target.value.toLowerCase())),
    );
}
function feedback() {
  dialog(
    '反馈池',
    field('body', '记录新反馈', '', '问题、出现条件和影响范围', 'area') +
      `<div class="choices">${data.feedback.map((x) => `<div class="rowitem"><p>${esc(x.body)}</p><div class="between"><small>${fmt(x.at)}</small>${btn('convert', '选为工单', 'link', x.id)}</div></div>`).join('') || '<p class="muted">收集后由你选择哪些反馈进入已计划。</p>'}</div>`,
    '收集反馈',
    async (v) => {
      const r = await action({ action: 'feedback', body: v.body }, '反馈已收集');
      if (r) feedback();
    },
  );
}

async function copy(s) {
  try {
    await navigator.clipboard.writeText(s);
    hint('已复制');
  } catch {
    error('无法访问剪贴板');
  }
}
function replyTo(id) {
  replyId = id;
  remember(ticket(id));
  render();
  $$('form.cardreply').find((f) => f.dataset.reply === id)?.elements.text.focus();
}
document.addEventListener('click', async (e) => {
  const b = e.target.closest('button');
  if (e.target === drawer || e.target === pop) {
    const r = e.target.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)
      e.target.close();
    return;
  }
  if (!b) {
    if (e.target.closest('.cardreply')) return;
    const c = e.target.closest('[data-card]');
    if (c) activateCard(c.dataset.card);
    return;
  }
  const { id, act } = b.dataset,
    t = ticket();
  if (b.dataset.page) {
    page = b.dataset.page;
    $('#search').hidden = page === 'rules';
    $$('nav button').forEach((x) => x.classList.toggle('on', x === b));
    f.q = '';
    $('#search input').value = '';
    render();
    return;
  }
  if (b.dataset.seg) {
    f[b.dataset.seg] = b.dataset.value;
    render();
    return;
  }
  switch (act) {
    case 'guide':
      dialog(
        '如何监工',
        `<div class="block"><h3>交代任务，等结果</h3><p>写一句需求，选「创建并执行」。Codex 自动找项目，按需求分析、开发或验收。有卡点会请你处理。选「只列入计划」可以稍后再启动。</p></div><div class="block"><h3>在卡片上补一句</h3><p>点「补充一句」，直接补要求、改优先级或催进度。开发中的补充会在当前执行结束后处理。</p></div><div class="block"><h3>横看阶段，竖看优先级</h3><p>用「需要我」找待处理和待确认的任务；到「已完成」展开历史。拖动可改阶段，正在执行的卡可拖到停止区。外部会话可打开原客户端处理。</p></div><div class="block"><h3>查看证据，确认结单</h3><p>详情里有进展、验收证据和关联对话。点「确认完成」，或在交付会话回复「确认」。合并、发布由你决定。</p></div>`,
        '知道了',
        () => pop.close(),
      );
      break;
    case 'choose':
      chooseProject(ticket(id));
      break;
    case 'new':
      editor({ stage: id || 'plan' });
      break;
    case 'empty': {
      const c = b.closest('.cell').dataset;
      editor({ stage: c.stage === 'decide' ? 'decide' : 'plan', pri: Number(c.pri) });
      break;
    }
    case 'expand':
      expanded.has(id) ? expanded.delete(id) : expanded.add(id);
      render();
      break;
    case 'toggle-complete':
      completeOpen = !completeOpen;
      recentCompletion = null;
      writeStorage('sessionStorage', 'factory-last-completion', null);
      render();
      break;
    case 'reply':
      replyTo(id);
      break;
    case 'quick': {
      const revision = Number(b.closest('[data-card]')?.dataset.revision);
      if (!revision || posting) return;
      const label = b.innerHTML;
      b.disabled = true;
      b.textContent = '正在启动…';
      await action({ action: 'quick', id, kind: b.dataset.kind, revision }, '已安排');
      if (b.isConnected && b.disabled) {
        b.innerHTML = label;
        b.disabled = false;
      }
      break;
    }
    case 'select':
      show(id);
      break;
    case 'delivery-proof':
      show(active, 'info');
      drawer.querySelector('#delivery-proof')?.scrollIntoView({ block: 'start' });
      break;
    case 'subtasks': {
      show(active, 'sessions');
      const child = id && drawer.querySelector('[data-subtask="' + CSS.escape(id) + '"]');
      if (child) child.open = true;
      (child || drawer.querySelector('#subtasks'))?.scrollIntoView({ block: 'start' });
      break;
    }
    case 'tab':
      show(active, id);
      drawer.querySelector('.body').scrollTop = 0;
      break;
    case 'cancel':
      pop.close();
      break;
    case 'close':
      drawer.close();
      break;
    case 'edit':
      editor(t);
      break;
    case 'launch':
      launch(t);
      break;
    case 'follow':
      launch(t, t.pri, true);
      break;
    case 'stop':
      stop(t);
      break;
    case 'attach':
      attach(t);
      break;
    case 'detach':
      await action({ action: 'detach', id: t.id, session: id }, '会话已解绑');
      break;
    case 'open':
      await action({ action: 'open', id }, '已请求本机客户端打开');
      break;
    case 'folder':
      await action({ action: 'folder' }, '已请求打开本机反馈箱');
      break;
    case 'collect':
      await action({ action: 'collect', value: !data.collect }, data.collect ? '已关闭' : '已启用');
      break;
    case 'reopen':
      await action({ action: 'reopen', id: t.id }, '已重新打开');
      break;
    case 'prove':
      launch(t, t.pri, false, true);
      break;
    case 'accept':
      {
        const current = ticket(id || active);
        if (!current || posting) return;
        const revision = Number(b.closest('[data-card]')?.dataset.revision || drawer._revision || current.updated);
        recentCompletion = { id: current.id, until: now() + 90 };
        const result = await action({ action: 'accept', id: current.id, revision }, '已移入已完成');
        if (result) {
          writeStorage('sessionStorage', 'factory-last-completion', recentCompletion);
          drawer.close();
        } else {
          recentCompletion = null;
        }
      }
      break;
    case 'archive':
      if (await action({ action: 'archive', id: t.id, value: !t.archived }, t.archived ? '已恢复' : '已归档'))
        drawer.close();
      break;
    case 'error':
      dialog(
        '记录失败',
        field('reason', '失败原因', '', '同一错误再次出现时会在晨报中提示', 'area'),
        '记录并标记受阻',
        (v) => action({ action: 'error', id: t.id, reason: v.reason }),
      );
      break;
    case 'copy':
      copy(
        [
          t.title,
          'P' + t.pri + ' · ' + stages[t.stage],
          t.ask,
          t.brief,
          ...t.checks.map(([s, v]) => (v ? '☑ ' : '☐ ') + s),
          ...t.proof,
        ].join('\n'),
      );
      break;
    case 'copyid':
      copy(data.sessions[id].conversation || data.sessions[id].uid);
      break;
    case 'copyreport':
      copy('软件工厂晨报 · ' + fmt(data.at) + '\n' + $('#digest').innerText);
      break;
    case 'feedback':
      feedback();
      break;
    case 'convert': {
      const x = data.feedback.find((a) => a.id === id);
      editor({ title: x.body.slice(0, 42), ask: x.body }, id);
      break;
    }
  }
});
document.addEventListener('change', async (e) => {
  const el = e.target;
  if (el.dataset.filter) {
    f[el.dataset.filter] = el.value;
    render();
  }
});
document.addEventListener('submit', async (e) => {
  if (e.target.matches('.cardreply')) {
    e.preventDefault();
    const form = e.target, input = form.elements.text;
    const id = form.dataset.reply, text = input.value.trim();
    if (!text || posting || composing.has(input)) return;
    const send = form.querySelector('button');
    send.disabled = true;
    input.readOnly = true;
    form.setAttribute('aria-busy', 'true');
    const r = await action({ action: 'direct', id, text }, '已发送补充', false);
    if (r) {
      drafts.delete(id);
      if (replyId === id) replyId = '';
      render();
    } else {
      send.disabled = false;
      input.readOnly = false;
      form.removeAttribute('aria-busy');
    }
    return;
  }
  if (e.target.id === 'rulesForm') {
    e.preventDefault();
    await action({ action: 'rules', ...Object.fromEntries(new FormData(e.target)) }, '规则已保存');
  }
});
document.addEventListener('input', (e) => {
  const form = e.target.closest('.cardreply');
  if (form) drafts.set(form.dataset.reply, e.target.value);
});
document.addEventListener('compositionstart', (e) => {
  if (e.target.closest('.cardreply')) composing.add(e.target);
});
document.addEventListener('compositionend', (e) => composing.delete(e.target));
$('#search input').oninput = (e) => {
  f.q = e.target.value;
  if (page !== 'rules') render();
};
document.addEventListener('keydown', (e) => {
  if (e.target.closest('.cardreply')) {
    if (e.isComposing || e.keyCode === 229 || composing.has(e.target)) {
      if (e.key === 'Enter') e.preventDefault();
      return;
    }
    if (e.key === 'Escape' && !posting) {
      const card = e.target.closest('[data-card]');
      replyId = '';
      render();
      card?.focus();
    }
    return;
  }
  if (
    e.key === '/' &&
    !pop.open &&
    !drawer.open &&
    !['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)
  ) {
    e.preventDefault();
    $('#search input').focus();
  }
  if (e.key === 'Enter' && e.target.dataset.card) activateCard(e.target.dataset.card);
});
document.addEventListener('dragstart', (e) => {
  const node = e.target.closest('[data-card]');
  if (!node) return;
  if (e.target.closest('.cardreply') || node.draggable === false) {
    e.preventDefault();
    return;
  }
  drag = node.dataset.card;
  e.dataTransfer.setData('text/plain', drag);
  e.dataTransfer.effectAllowed = 'move';
  node.classList.add('dragging');
  node.closest('.grid').classList.add('drop-ready');
  if (ticket(drag).running) $('#shutdown').hidden = false;
});
function endDrag() {
  $$('.over,.dragging').forEach((c) => c.classList.remove('over', 'dragging'));
  $('#shutdown').hidden = true;
  $('.grid')?.classList.remove('drop-ready');
  drag = '';
}
document.addEventListener('dragover', (e) => {
  if (!drag) return;
  const zone = e.target.closest('.cell,#shutdown');
  if (!zone) return;
  e.preventDefault();
  e.dataTransfer.dropEffect = 'move';
  $$('.over').forEach((x) => x.classList.remove('over'));
  zone.classList.add('over');
  const v = $('#viewport');
  if (e.clientX > innerWidth - 50) v.scrollLeft += 18;
  if (e.clientX < 75) v.scrollLeft -= 18;
});
document.addEventListener('drop', (e) => {
  if (!drag) return;
  e.preventDefault();
  const zone = e.target.closest('.cell,#shutdown');
  const t = ticket(drag);
  endDrag();
  if (zone?.id === 'shutdown') stop(t);
  else if (zone) move(t, zone.dataset.stage, Number(zone.dataset.pri));
});
document.addEventListener('dragend', endDrag);
drawer.addEventListener('close', () => (active = ''));
refresh(true).then(() => {
  const id = new URLSearchParams(location.search).get('ticket');
  if (id && data) show(id);
});
let lastPoll = 0;
setInterval(() => {
  if (document.hidden || posting) return;
  const delay = data?.tickets.some((t) => t.running) ? 1000 : 4000;
  if (Date.now() - lastPoll < delay - 100) return;
  lastPoll = Date.now();
  refresh();
}, 1000);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) refresh();
});
