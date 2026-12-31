"""Read-only adapters. Only public messages and bounded metadata leave this module."""
import signals
import datetime as dt
import json
import os
import re
import shlex
import sqlite3
import subprocess
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from urllib.parse import unquote, urlparse

HOME = Path.home()
UUID = r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}"
HORIZON = 7 * 86400
FLAGS = dict(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
SOURCES = ('AGY', 'Codex', 'Forge', 'Pi', 'Claude', 'Gemini', 'Cursor', 'OpenCode')
_cache = {}
problems = set()


def cached(key, signature, fn):
    old = _cache.get(key)
    if not old or old[0] != signature:
        _cache[key] = (signature, fn())
    return _cache[key][1]


def command(*args, timeout=5):
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, errors="replace", timeout=timeout, env={**os.environ, **FLAGS}).stdout


def ts(val):
    try:
        if not val:
            return 0
        if isinstance(val, (float, int)):
            return int(val)
        return int(dt.datetime.fromisoformat(val.replace("Z", "+00:00")).timestamp())
    except (TypeError, ValueError, OverflowError):
        return 0


def mtime(p):
    try:
        return int(p.stat().st_mtime)
    except OSError:
        return 0


def read(p, limit=4096):
    try:
        if not p.is_file() or p.is_symlink():
            return ""
        with p.open(errors="replace") as f:
            return f.read(limit).strip()
    except OSError:
        return ""


def obj(s):
    try:
        return json.loads(s)
    except (ValueError, TypeError):
        return {}


def clean(s, length=500):
    s = str(s or '')[:10000].replace(str(HOME), '~')
    s = re.sub(r'(?is)-----BEGIN[^-]+-----.*|data:[^ ]+;base64,\S+', '[已隐藏]', s)
    s = re.sub(r'(?i)(?:https?://|file://)\S+', '[链接]', s)
    s = re.sub(r'(?i)(?:bearer\s+|(?:api[_-]?key|access[_-]?token|secret|password|token|cookie|密码|密钥|令牌)["\'\s:=：]+)\S+|(?:sk-|ghp_|glpat-|AIza|AKIA)\S+|[A-Za-z0-9+/_=-]{55,}', '[已隐藏]', s)
    s = re.sub(r'(?s)<!--.*?-->|<[^>]{1,300}>|[*#\x60]+', '', s)
    return re.sub(r'\s+', ' ', s).strip()[:length]


def label(text, fallback=''):
    s = clean(text, 180)
    s = re.sub(r'^(?:喵~\s*|我们|麻烦你|帮我|请你|请帮我|请注意|你先|你来|我想让你|请看一下|请)\s*', '', s)
    s = re.split(r'[。\n！？]|(?<=.{12})[，,]', s)[0].strip()
    if len(s) < 5 or s.startswith(('[链接]', '[已隐藏]', '##', 'http')):
        s = clean(fallback, 100) or s
    return s[:52] or '未命名会话'


def path_display(path):
    path = unquote(urlparse(path or "").path)
    return path.replace(str(HOME), "~") if path.startswith("/") else ""


def project(path):
    p = Path(unquote(urlparse(path or '').path))
    return '个人工作区' if str(p) == str(HOME) else clean(p.name, 64) or '未指定项目'


def rows(db, query, args=()):
    if not db.is_file():
        return []
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro', uri=True, timeout=0.35)) as c:
        c.row_factory = sqlite3.Row
        c.execute('pragma query_only=on')
        return [dict(r) for r in c.execute(query, args)]


def jsonlines(path, size=4_000_000, offset=None, codex_history=False):
    with path.open('rb') as f:
        tail=os.fstat(f.fileno()).st_size-size
        start = max(0, os.fstat(f.fileno()).st_size - size) if offset is None else offset
        f.seek(start)
        if start and offset is None:
            while True:
                chunk=f.readline(262144)
                if not chunk or chunk.endswith(b'\n'):
                    break
        while True:
            line=f.readline(2_000_000)
            if not line:
                break
            if not line.endswith(b'\n') and len(line)==2_000_000:
                while line and not line.endswith(b'\n'):
                    line=f.readline(262144)
                continue
            if codex_history and f.tell()<tail:
                # Large rollouts can have hundreds of MB of tool output between two requests.
                header=line[:320]
                if not (b'"event_msg"' in header or (b'"message"' in header and
                        (b'"user"' in header or b'"final_answer"' in header))):
                    continue
            data = obj(line.decode('utf-8', 'replace'))
            if isinstance(data, dict):
                yield data


def transcript(p, fn):
    if not p.is_file():
        return {}
    st = p.stat()
    return cached(('transcript', p), (st.st_mtime_ns, st.st_size), lambda: fn(p))


def msgtext(parts):
    if isinstance(parts, str):
        return parts
    return ' '.join(t.get('text') or '' for t in parts or [] if isinstance(t, dict)
                    and t.get('type') in ('input_text', 'text', 'output_text'))


def prompt(s):
    s = s.split('## My request:')[-1].strip()
    if s.startswith(('<', '# AGENTS.md', 'You are ', 'This session is being continued', 'Base directory for this skill')):
        return ''
    return clean(s, 340)


def codex_log(p):
    st=p.stat()
    previous=_cache.get(('cursor',p))
    out,offset,turns={},0,[]
    if previous and previous[0]==st.st_ino and previous[1]<st.st_size:
        out,offset=dict(previous[2]),previous[1]
        turns=previous[3]
        turns=turns[:-1]+[dict(turns[-1])] if turns else []
    def record_request(q,at):
        if not q or q==out.get('last'):
            return
        signals.user(out,q,at,out.pop('prior',None))
        if at:
            step=max(at,turns[-1]['step']+1 if turns else 0)
            turns.append(dict(step=step,at=at,ask=q,reply='',updated=at,children=[],forge=[],
                              confirmed=bool(out.get('confirmed_at'))))
    def delivery(at):
        if turns:
            turns[-1].update(reply=out.get('reply',''),updated=at or turns[-1]['at'])
    for row in jsonlines(p, 24_000_000, offset, codex_history=True):
        data = row.get('payload') or {}
        if not isinstance(data, dict):
            continue
        kind = data.get('type')
        at = ts(row.get('timestamp'))
        if row.get('type') == 'event_msg':
            if kind == 'task_started':
                out = dict(status='busy', prior=signals.previous(out), start=at, token=data.get('turn_id') or at, steps=0)
            elif kind in ('turn_aborted', 'task_aborted', 'task_failed'):
                out['status'] = 'blocked'
                out.pop('pending',None)
                out.pop('question',None)
                out.pop('confirmed_at',None)
            elif kind == 'task_complete':
                out['status'] = 'idle'
                out.pop('pending',None)
                if data.get('last_agent_message'):
                    signals.assistant(out,data['last_agent_message'],clean)
                    delivery(at)
            elif kind in ('exec_approval_request','apply_patch_approval_request','request_permissions','request_user_input','elicitation_request'):
                out['pending']={'id':data.get('call_id') or data.get('id'), 'text':'请回到会话处理选择或授权'}
            elif kind in ('exec_command_end','patch_apply_end','request_user_input_response','approval_response','elicitation_response'):
                if out.get('pending',{}).get('id')==(data.get('call_id') or data.get('id')):
                    out.pop('pending',None)
            elif kind == 'user_message':
                record_request(prompt(data.get('message') or ''),at)
        if row.get('type') != 'response_item':
            continue
        if kind == 'message':
            text = msgtext(data.get('content'))
            if data.get('role') == 'user':
                if text.strip().startswith('<send_user_message_question_reply>'):
                    out.pop('pending',None)
                    out.pop('question',None)
                    out.pop('prior',None)
                record_request(prompt(text),at)
            elif data.get('role') == 'assistant' and data.get('phase') in (None, 'commentary', 'final_answer') and text:
                signals.assistant(out,text,clean)
                if data.get('phase')!='commentary':
                    delivery(at)
        if kind in ('function_call_output','custom_tool_call_output') and out.get('pending'):
            request=out['pending']
            if request['id']==data.get('call_id') and not request.get('async'):
                out.pop('pending',None)
        if kind in ('function_call', 'custom_tool_call'):
            out['steps'] = out.get('steps', 0) + 1
            name = (data.get('name') or '').split('.')[-1]
            if name in ('request_user_input','request_user_input_async','request_permissions','send_message_to_user_async'):
                args=obj(data.get('arguments'))
                args=args if isinstance(args,dict) else {}
                questions=args.get('questions') or []
                first=questions[0] if isinstance(questions,list) and questions and isinstance(questions[0],dict) else {}
                question=first.get('title') or first.get('question') or signals.question(args.get('message'))
                if question or name!='send_message_to_user_async':
                    out['pending']={'id':data.get('call_id'),'text':clean(question or '等待你的选择或授权',160),'async':name.endswith('_async')}
            if data.get('name') == 'update_plan':
                parsed = obj(data.get('arguments'))
                plan = parsed.get('plan') if isinstance(parsed, dict) else None
                if isinstance(plan, list):
                    out['plan'] = [[clean(t.get('step'), 90), t.get('status') == 'completed']
                                   for t in plan[:18] if isinstance(t, dict)]
    with p.open('rb') as f:
        f.seek(max(0,st.st_size-1))
        if f.read(1)==b'\n':
            _cache[('cursor',p)]=(st.st_ino,st.st_size,dict(out),turns)
        else:
            _cache.pop(('cursor',p),None)
    if turns:
        out['turns']=turns
    return out


def forge_home():
    bundled=Path(__file__).resolve().parents[1]
    default=bundled if HOME==Path.home() and (bundled/'bin/order').is_file() else HOME/'forge'
    return Path(os.environ.get("FORGE_HOME") or default).expanduser().resolve()


def forge_dispatch(call, specs, runs):
    """Keep only IDs from AGY writing a spec or directly launching a Forge command."""
    args = call.get('args')
    if not isinstance(args,dict):
        return
    def arg(key):
        value = args.get(key)
        if not isinstance(value,str):
            return ''
        value = obj(value) if value.startswith('"') else value
        return value if isinstance(value,str) else ''
    if call.get('name') == 'write_file':
        path = arg('Path').replace('~/forge/',str(forge_home())+'/',1)
        spec = re.fullmatch(re.escape(str(forge_home()/'tasks'))+r'/(\d+-[\w.-]+)/spec\.md',path)
        if spec:
            specs.add(spec[1])
    elif call.get('name') == 'run_command':
        command_line = arg('CommandLine')
        if '/forge/bin/' not in command_line and str(forge_home()/'bin')+'/' not in command_line:
            return
        try:
            words = shlex.split(command_line)
        except ValueError:
            return
        if words and words[0] in ('bash','sh','/bin/bash','/bin/sh'):
            words = words[1:]
        if len(words) < 2 or words[0] not in (str(forge_home()/'bin/run'),str(forge_home()/'bin/batch'),
                                              '~/forge/bin/run','~/forge/bin/batch'):
            return
        ids = words[1:]
        if words[0].endswith('/batch') and len(ids)>2 and ids[0]=='--jobs' and ids[1].isdigit():
            ids = ids[2:]
        if words[0].endswith('/run') and len(ids)!=1:
            return
        if all(re.fullmatch(r'\d+-[\w.-]+',uid) for uid in ids):
            runs.update(ids)


def agy_log(p):
    # A spec can predate several user turns and the normal transcript tail.
    # Resume only on a complete line, keeping IDs, never raw tool arguments.
    st = p.stat()
    cursor = _cache.get(('agy-cursor',p))
    out, task, specs, runs, offset, turns = {}, '', set(), set(), 0, []
    if cursor and cursor[0] == st.st_ino and cursor[1] < st.st_size:
        _, offset, prior_info, task, prior_specs, prior_runs, turns = cursor
        turns = turns[:-1] + [dict(turns[-1])] if turns else []
        out, specs, runs = dict(prior_info), set(prior_specs), set(prior_runs)
    for row in jsonlines(p, offset=offset):
        if row.get('type') == 'SYSTEM_MESSAGE' and row.get('step_index') == 0:
            # Native AGY workers can take a Forge spec without starting a Forge runner.
            dispatch = row.get('content') or ''
            # Native AGY specs can live under a distribution's forge-runtime directory.
            task_root = re.escape(str(forge_home()/'tasks'))
            specs = set(re.findall(r'(?:'+task_root+r'|/forge/tasks)/(\d+-[\w.-]+)/spec\.md\b', dispatch))
            branches = set(re.findall(r'\btask/(\d+-[\w.-]+)', dispatch))
            if len(specs) == 1 and specs == branches:
                task = next(iter(specs))
        if row.get('type') == 'USER_INPUT':
            q = re.search(r'<USER_REQUEST>(.*?)</USER_REQUEST>', row.get('content') or '', re.S)
            if q and prompt(q[1]):
                prior=signals.previous(out)
                at=ts(row.get('created_at'))
                out = {'start':at}
                signals.user(out,prompt(q[1]),at,prior)
                step = row.get('step_index')
                if isinstance(step,int) and at and not re.fullmatch(r'/(restart|resume|clear|compact)\b.*',q[1].strip()):
                    turns.append(dict(step=step,at=at,ask=out['last'],reply='',updated=at,forge=[],children=[],
                                      confirmed=bool(out.get('confirmed_at'))))
        if turns and row.get('type')=='GENERIC':
            created = re.search(r'Created the following subagent:\s*\{\s*"conversationId":\s*"('+UUID+r')"',
                                row.get('content') or '')
            if created:
                turns[-1]['children'] = turns[-1]['children'] + [created[1]]
        if row.get('type') == 'PLANNER_RESPONSE':
            for call in row.get('tool_calls') or []:
                if not isinstance(call,dict):
                    continue
                created, dispatched = set(), set()
                forge_dispatch(call,created,dispatched)
                if turns and (created or dispatched):
                    new = (created | dispatched) - (specs | runs)
                    turns[-1]['forge'] = turns[-1]['forge'] + sorted(new)
                specs.update(created)
                runs.update(dispatched)
                if task and call.get('name') == 'send_message':
                    args = call.get('args')
                    if not isinstance(args, dict):
                        continue
                    message = str(args.get('Message') or '').replace('\x60','').replace('*','')
                    if not re.search(r'\bHEAD\s+SHA\b', message, re.I):
                        continue
                    # A revised handoff supersedes the previous commit, even if ambiguous.
                    out.pop('forge_delivery', None)
                    heads = re.findall(r'\bHEAD\s+SHA\s*[:：]\s*([a-f0-9]{40}(?:[a-f0-9]{24})?)\b', message, re.I)
                    if len(heads) == 1 and set(re.findall(r'\btask/(\d+-[\w.-]+)', message)) == {task}:
                        recipient = str(args.get('Recipient') or '').strip('"')
                        out['forge_delivery'] = (task, heads[0].lower(), recipient)
            out['acting']=bool(row.get('tool_calls'))
            if row.get('content'):
                signals.assistant(out,row['content'],clean)
                if turns and not out['acting'] and turns[-1]['at']==out.get('start'):
                    turns[-1].update(reply=out['reply'],updated=ts(row.get('created_at')) or turns[-1]['at'])
            if out['acting']:
                out.pop('question',None)
            if row.get('model'):
                out['model'] = clean(row['model'], 72)
    with p.open('rb') as f:
        f.seek(max(0,st.st_size-1))
        if f.read(1)==b'\n':
            _cache[('agy-cursor',p)] = (st.st_ino,st.st_size,dict(out),task,specs,runs,turns)
        else:
            _cache.pop(('agy-cursor',p),None)
    if specs or runs:
        out['forge_dispatch'] = (sorted(specs),sorted(runs))
    if turns:
        out['turns'] = turns
    return out


def pi_log(p):
    out = {}
    for row in jsonlines(p, 1_500_000):
        data = row.get('message') or {}
        if row.get('cwd'):
            out['cwd'] = row['cwd']
        if not isinstance(data, dict):
            continue
        if data.get('role') == 'user':
            q = prompt(msgtext(data.get('content')))
            if q:
                prior=signals.previous(out)
                at=ts(row.get('timestamp')) or ts(data.get('timestamp'))
                if at>10**12:
                    at//=1000
                out=dict(cwd=out.get('cwd'),token=at,start=at,status='busy')
                signals.user(out,q,at,prior)
        if data.get('role') == 'assistant':
            reason = data.get('stopReason') or data.get('stop_reason')
            out['status'] = 'idle' if reason in ('stop', 'end_turn') else 'blocked' if reason in ('error','aborted') else 'busy'
            text = msgtext(data.get('content'))
            if text:
                signals.assistant(out,text,clean)
            out['model'] = clean(data.get('model'), 72)
    return out


def session(src, uid, path, updated, info, status, title='', parent='', model='', token='', steps=0):
    if status == 'busy' and time.time() - updated > 900:
        status = 'quiet'
    ask = info.get('ask') or ''
    last = info.get('last') or ''
    text = info.get('reply') or last or ask
    request = info.get('pending',{}).get('text') or (info.get('question') if status=='idle' else '')
    if status=='wait' and not request:
        request='需要你回到原会话处理选择或授权'
    if request and status!='blocked':
        status='wait'
    delivered=bool(status=='idle' and info.get('reply') and not info.get('acting'))
    stage = 'confirm' if delivered else 'verify' if status in ('idle','unknown') else 'build'
    if info.get('confirmed_reply'):
        text=info['confirmed_reply']
    return dict(user_at=info.get('user_at',0), confirmed_at=info.get('confirmed_at',0),
                request=request or '', delivered=delivered, id=f'{src}:{uid}', turn=token or info.get("token") or "", uid=uid, cwd=path_display(path),
                src=src, stage=stage, pri=1 if stage == 'build' else 2, status=status,
                start=info.get('start') or 0, title=label(ask, title) if ask else clean(title, 90) or '会话 '+uid[:8],
                original=clean(title, 90), project=project(path), updated=updated,
                ask=ask, steer=last if last != ask else '', summary=text,
                steps=steps or info.get('steps') or 0, model=info.get('model') or clean(model, 72),
                parent=parent or '', plan=info.get('plan') or [], proof=[])


def codex(since, linked):
    root = HOME/'.codex'
    dbs = sorted(root.glob('state_[0-9]*.sqlite'), key=mtime, reverse=True)
    if not dbs:
        return
    for r in rows(dbs[0], 'select id,rollout_path,created_at,updated_at,source,cwd,title,name,agent_nickname,model from threads where archived=0 order by updated_at desc'):
        uid = r['id']
        f = Path(r['rollout_path'] or '')
        if not f.is_relative_to(root) or not f.is_file():
            continue
        updated = mtime(f)
        if updated < since and uid not in linked:
            continue
        a = transcript(f, codex_log)
        sub = obj(r['source'])
        parent = (sub.get('subagent', {}) if isinstance(sub, dict) else {})
        parent = parent.get('thread_spawn', {}).get('parent_thread_id') if isinstance(parent, dict) else None
        card=session('Codex', uid, r['cwd'], updated, a, a.get('status', 'unknown'),
                      r.get('name') or r.get('agent_nickname') or r.get('title'), parent, r['model'])
        if parent:
            card['_spawned']=ts(r['created_at'])
        elif a.get('turns') and not sub and not a['turns'][0]['ask'].startswith(
                ('软件工厂工单 ','你是工单的 Codex 主负责人','你是独立 PROVE','你负责软件工厂的需求整理','你是软件工厂的 Codex 任务归类员')):
            card['_turns']=a['turns']
        yield card


def agy(since, linked):
    base = HOME/'.gemini'
    allrows = {}
    counts=defaultdict(int)
    stamps=defaultdict(int)
    apps = ('antigravity-cli','antigravity','antigravity-ide')
    for app in apps:
        try:
            db=base/app/'conversation_summaries.db'
            fields={c['name'] for c in rows(db,'pragma table_info(conversation_summaries)')}
            if not fields:
                continue
            keys='conversation_id title step_count last_modified_time workspace_uris status agent_name parent_conversation_id nesting_depth not_fully_idle killed last_user_input_time app_data_dir has_waiting_steps spawner_conversation_id non_top_level'.split()
            sql='select '+','.join(k for k in keys if k in fields)+' from conversation_summaries'
            result=rows(db,sql)
        except sqlite3.Error:
            problems.add('AGY / '+app)
            continue
        for r in result:
            uid = r['conversation_id']
            if not re.fullmatch(UUID, uid):
                continue
            stamp = ts(r['last_modified_time'])
            busy = (r.get('status') or '').endswith(('RUNNING','BUSY')) or r.get('not_fully_idle')
            if stamp < since and uid not in linked and not busy:
                continue
            # The desktop mirror can rewrite its timestamp after every CLI tool call,
            # while reporting IDLE. Use status from the owning client and merge counters.
            counts[uid]=max(counts[uid],r.get('step_count') or 0)
            stamps[uid]=max(stamps[uid],stamp)
            rank = (app == r.get('app_data_dir'), stamp, 'has_waiting_steps' in r)
            if uid not in allrows or rank > allrows[uid][0]:
                allrows[uid] = (rank, r, app)
    for uid, (_, r, app) in allrows.items():
        stamp=stamps[uid]
        home = r.get('app_data_dir')
        p = base/(home if home in apps else app)/'brain'/uid/'.system_generated/logs/transcript.jsonl'
        a = transcript(p, agy_log)
        status = r.get('status') or ''
        state = ('blocked' if r.get('killed') else 'wait' if r.get('has_waiting_steps')
                 else 'busy' if r.get('not_fully_idle') or status.endswith(('RUNNING','BUSY'))
                 else 'idle' if status.endswith('IDLE') else 'unknown')
        path = obj(r.get('workspace_uris')) or ['']
        card = session('AGY', uid, path[0] if isinstance(path,list) else '', max(stamp,mtime(p)), a, state,
                      r['title'], r.get('parent_conversation_id') or r.get('spawner_conversation_id') or
                      ('sub' if r.get('nesting_depth') or r.get('non_top_level') else ''), r.get('agent_name'),
                      ts(r.get('last_user_input_time')), counts[uid])
        if card['parent'] and a.get('forge_delivery'):
            card['_forge_delivery'] = a['forge_delivery']
        if a.get('forge_dispatch'):
            card['_forge_dispatch'] = a['forge_dispatch']
        if not card['parent'] and a.get('turns'):
            card['_turns'] = a['turns']
        yield card


def other(src, since, keep):
    root = HOME/('.pi/agent/sessions' if src == 'Pi' else '.claude/projects')
    for p in root.glob('**/*.jsonl'):
        updated = mtime(p)
        if updated < since and p.stem not in keep:
            continue
        info = transcript(p, pi_log)
        if info:
            item=session(src, p.stem, info.get('cwd'), updated, info, info.get('status','unknown'),
                         parent='sub' if 'subagents' in p.parts else '')
            item['file']=path_display(str(p))
            yield item


def git_evidence(repo, head, base):
    if not re.fullmatch(r'[0-9a-f]{40,64}', head) or not Path(repo).resolve().is_relative_to(HOME):
        return '', ''
    git = ('/usr/bin/git', '--no-pager', '-C', repo, '-c', 'core.fsmonitor=false')
    refs = command(*git, 'for-each-ref', '--contains='+head, '--format=%(refname:short)',
                   'refs/remotes/origin/develop', 'refs/remotes/origin/master', 'refs/remotes/origin/main').splitlines()
    if base.startswith('origin/'):
        refs = [s for s in refs if s == base]
    else:
        refs = [s for s in refs if s in ('origin/develop','origin/main','origin/master')]
    subject = command(*git,'show','-s','--format=%s', head)
    return ', '.join(refs), clean(re.sub(r'^(\w+)(\([^)]*\))?:\s*','',subject), 105)


def order_progress(log):
    if not (log/'order.claim').exists() or (log/'order.exit').exists():
        return {}
    sched=max(log.glob('exec-*.sched.json'),key=mtime,default=None)
    meta=obj(read(sched)) if sched else {}
    n=meta.get('round') or 1
    if (log/'audit.json').exists():
        note='复核架构风险'
    elif (log/f'arbiter-{n}.json').exists() or (log/f'arbiter-{n}.raw.json').exists():
        note='仲裁审查意见'
    elif (log/f'review-{n}.json').exists():
        note='核对逻辑和代码质量'
    elif (log/f'round-{n}.txt').exists():
        note='检查改动范围和测试结果'
    elif meta.get('pi_started'):
        note='Pi 正在隔离分支开发' if n==1 else 'Pi 正在根据审查意见返修'
    else:
        note='等待 Forge 执行槽位'
    return dict(stepNote=note,stepRound=n)


def forge(since, running, keep):
    for task in (forge_home()/'tasks').glob('*'):
        if task.name.startswith('.prepare-') or not task.is_dir() or task.is_symlink() or not (task/'spec.md').is_file():
            continue
        uid = task.name
        log = forge_home()/'logs'/uid
        stamp = max(mtime(task), mtime(log), mtime(task/'spec.md'), mtime(task/'status.json'), mtime(log/'metrics.json'))
        if stamp < since and uid not in running and uid not in keep:
            continue
        repo = read(task/'repo')
        base = read(task/'base_ref')
        head = read(log/'approved_head')
        status = obj(read(task/'status.json'))
        metrics = obj(read(log/'metrics.json', 65536))
        outcome = metrics.get('outcome','')
        rounds = sorted(log.glob('round-*.txt'), key=mtime)
        report = read(rounds[-1], 16000) if rounds else ''
        ref, subject = cached(('git',uid), (repo, head, base, int(time.time()/60)), lambda:git_evidence(repo,head,base))
        proof = []
        if 'check.sh passed' in report:
            proof.append('check.sh 通过')
        if 'review: pass' in report:
            proof.append('代码审查通过')
        if ref:
            proof.append('本机 Git 记录 · '+ref+' 包含 '+head[:10])
        spec = read(task/'spec.md')
        goal = re.split(r'(?im)^##\s*(?:目标|goal|任务目的).*\n', spec)[-1].strip()
        goal = re.sub(r'^## .*\n', '', goal).strip()
        title = (subject or (spec.split('\n')[0].lstrip('# ') if spec.startswith('# ') else '') or
                 re.sub(r'^\d+-','',uid).replace('-', ' '))
        title = re.sub(r'^(?:Task |任务 ?)?\d+[:： ]*','', title, flags=re.I)
        if ref:
            stage, state = 'merged','merged'
        elif uid in running:
            stage, state = ('verify' if running[uid] == 'review' else 'build'), 'busy'
        elif outcome in ('ESCALATE', 'BLOCKED', 'FAIL', 'FAILED') or status.get('state') in ('failed','blocked'):
            stage, state = 'build','blocked'
        elif head or outcome == 'READY' or status.get('state') == 'done':
            stage, state = 'verify','ready'
        elif log.is_dir() or status:
            stage, state = 'build','quiet'
        else:
            stage, state = 'plan','plan'
        progress=order_progress(log) if uid.startswith('order-') else {}
        yield dict(**progress,id='Forge:'+uid, uid=uid, src='Forge', stage=stage, pri=2 if ref else 1,
                   cwd=path_display(repo), status=state, title=clean(title, 85), project=project(repo), updated=stamp, ask=clean(goal,450),
                   summary=clean(status.get('note') or goal,320), proof=proof, parent='', model=clean(metrics.get('exec_model'),60),
                   base=clean(base,48), head=clean(head,64), rounds=metrics.get('rounds') or len(rounds), outcome=clean(outcome,32))


def link_forge_tasks(cards):
    """Prefer the spec author to the runner. Never infer ownership from mentions or time."""
    agy = {c['uid']:c for c in cards if c['src']=='AGY'}
    writers, runners = defaultdict(set), defaultdict(set)
    for c in agy.values():
        dispatch = c.pop('_forge_dispatch',None)
        if not dispatch:
            continue
        owner, seen = c, set()
        while owner and owner['parent'] and owner['uid'] not in seen:
            seen.add(owner['uid'])
            owner = agy.get(owner['parent'])
        if owner and not owner['parent']:
            for index, tasks in zip((writers,runners),dispatch):
                for uid in tasks:
                    index[uid].add(owner['uid'])
    for c in cards:
        if c['src']!='Forge':
            continue
        candidates = writers.get(c['uid']) or runners.get(c['uid'])
        if candidates and len(candidates)==1:
            c['parent'] = next(iter(candidates))


def link_agy_deliveries(cards):
    """Fold an unused Forge spec into its AGY owner only after a verified handoff."""
    owners = {c['uid'] for c in cards if c['src'] == 'AGY' and not c['parent']}
    claims = defaultdict(list)
    linked = set()
    for c in cards:
        delivery = c.pop('_forge_delivery', None)
        if delivery:
            uid, head, recipient = delivery
            if recipient == c['parent']:
                claims[uid].append((c, head))
    for task in cards:
        if task['src'] != 'Forge' or task['stage'] != 'plan' or len(claims[task['uid']]) != 1:
            continue
        worker, head = claims[task['uid']][0]
        if task['parent'] and task['parent'] != worker['parent']:
            continue
        if worker['parent'] not in owners or worker['status'] not in ('idle','blocked') or worker.get('request'):
            continue
        base = task['base']
        if not task['cwd'] or base not in ('origin/main','origin/master','origin/develop'):
            continue
        repo = str(Path(task['cwd']).expanduser())
        try:
            ref, _ = cached(('agy-delivery',task['uid']), (repo,head,base,int(time.time()/60)),
                            lambda: git_evidence(repo,head,base))
        except (OSError, subprocess.TimeoutExpired):
            problems.add('AGY · Git')
            continue
        if ref != base:
            continue
        number = task['uid'].split('-')[0]
        task.update(parent=worker['parent'], stage='merged', status='merged', head=head,
                    title=f"#{number} · {task['project']} 内部任务",
                    summary=f"AGY 子会话已完成，提交 {head[:10]} 已合入 {ref}。",
                    proof=[f'本机 Git 记录 · {ref} 包含 {head[:10]}'])
        worker.update(title=f'#{number} · 执行回报', status='merged', stage='merged', parent=task['uid'])
        linked.update((task['id'], worker['id']))
    return linked


def lock_map(ids):
    links = defaultdict(list)
    pid = None
    if ids:
        lines = command('/usr/sbin/lsof','-nP','-a','-p',','.join(map(str,ids)), '-Fpn').splitlines()
        for line in lines:
            if line.startswith('p') and line[1:].isdigit():
                pid = int(line[1:])
            elif line.startswith('n') and pid:
                m = re.search(r'/(?:thread-writer-locks|presence)/('+UUID+r')\.lock$|/rollout-[^/]*-('+UUID+r')\.jsonl$',line)
                if m:
                    uid = m[1] or m[2]
                    if pid not in links[uid]:
                        links[uid].append(pid)
    return links


def processes():
    cmds = {}
    for line in command('/bin/ps','-ww','-U',str(os.getuid()),'-o','pid=,args=').splitlines():
        parts = line.strip().split(None,1)
        if len(parts) == 2 and parts[0].isdigit():
            cmds[int(parts[0])] = parts[1][:1500]
    bypid, sources, jobs, direct, roots = {}, {}, {}, defaultdict(list), []
    for row in command('/bin/ps','-U',str(os.getuid()),'-o','pid=,ppid=,pcpu=,rss=,etime=,stat=,comm=').splitlines():
        fields = row.strip().split(None,6)
        if len(fields)!=7:
            continue
        pid,ppid,cpu,rss,elapsed,stat,exe = fields
        pid,ppid = int(pid),int(ppid)
        if pid == os.getpid() or ppid == os.getpid():
            continue
        name = Path(exe).name
        cmd = cmds.get(pid,'')
        key = name.lower()
        src = {'codex':'Codex','agy':'AGY','claude':'Claude','gemini':'Gemini','opencode':'OpenCode',
               'pi':'Pi','antigravity':'AGY','cursor':'Cursor'}.get(key)
        job = re.match(r'^(?:\S*(?:bash|sh|zsh|python[0-9.]*)\s+)?(?:\S*/)?(?:forge|forge-runtime)/bin/(order|run|batch|review|stage1-audit|mr-review|arbiter|audit|sched|gate|merge)\b(.*)',cmd)
        if job:
            src = 'Forge'
            name = job[1]
            for uid in re.findall(r'\b(?:\d{2,}|order)-[\w.-]+',job[2]):
                jobs[uid] = 'review' if job[1] in ('review','arbiter','audit','gate') else 'run'
                direct[uid].append(pid)
        elif '/Antigravity' in exe and '.app/' in exe:
            src = 'AGY'
        elif '/Codex.app/' in exe or '/CodexCLI.app/' in exe or '/Codex Framework.framework/' in exe or '/.codex/computer-use/' in exe:
            src = 'Codex'
        elif '/Cursor.app/' in exe:
            src = 'Cursor'
        elif '/Claude.app/' in exe:
            src = 'Claude'
        elif key in ('node','bun','deno') or key.startswith(('node ', 'pi ')):
            m = re.match(r'^(?:\S*/)?(?:node|bun|deno)\s+(?:--\S+\s+)*(?:\S*/)?(codex|claude|gemini|pi|opencode)(?:\.[cm]?js)?(?:\s|$)',cmd)
            if m:
                src = {'codex':'Codex','claude':'Claude','gemini':'Gemini','pi':'Pi','opencode':'OpenCode'}[m[1]]
                name = m[1]
        if src:
            sources[pid] = src
            if key in ('agy','codex','antigravity','language_server') or name in ('pi','claude'):
                roots.append(pid)
        bypid[pid] = dict(pid=pid, ppid=ppid, cpu=float(cpu), mb=round(int(rss)/1024,1),
                          elapsed=elapsed, state=stat, name=clean(name,64))
    links = cached('locks',(tuple(sorted(roots)),int(time.time()/8)),lambda:lock_map(roots)).copy()
    links.update(direct)
    result = []
    for pid, proc in bypid.items():
        ancestor = pid
        depth = 0
        while ancestor not in sources and ancestor in bypid and depth<48:
            ancestor = bypid[ancestor]['ppid']
            depth += 1
        if ancestor in sources:
            proc.update(src=sources[ancestor], child=depth>0 or proc['ppid'] in sources, tasks=[])
            result.append(proc)
    return result, links, jobs


def scan(retain=()):
    problems.clear()
    procs, links, jobs = [], {}, {}
    try:
        procs, links, jobs = processes()
    except Exception as e:
        problems.add('进程 · '+type(e).__name__)
    since = int(time.time())-HORIZON
    cards = []
    keep=set(links)|set(retain)
    for name, feed in [('Codex',codex(since,keep)), ('AGY',agy(since,keep)), ('Forge',forge(since,jobs,keep)),
                       ('Pi',other('Pi',since,keep)),('Claude',other('Claude',since,keep))]:
        try:
            for card in feed:
                card['pids'] = links.get(card['uid'], [])
                cards.append(card)
                if name == 'Forge':
                    for p in (forge_home()/'logs'/card['uid']/'sessions').glob('*.jsonl'):
                        if not p.is_file() or p.is_symlink():
                            continue
                        info = transcript(p,pi_log)
                        child = session('Pi',p.stem,info.get('cwd') or '',mtime(p), info,
                                        info.get('status','unknown'),parent=card['uid'])
                        child.update(title='Forge 执行 · '+p.stem.split('-')[-1],pids=[],file=str(p).replace(str(HOME),'~'))
                        cards.append(child)
        except Exception as e:
            problems.add(name+' · '+type(e).__name__)
    indexed = {p['pid']:p for p in procs}
    # A Forge assignment stays with its owner across later follow-ups.
    link_forge_tasks(cards)
    linked = link_agy_deliveries(cards)
    turns = {c['uid']:c.pop('_turns') for c in cards if c['src']=='AGY' and '_turns' in c}
    codex_turns = {c['uid']:list(c.pop('_turns')) for c in cards if c['src']=='Codex' and '_turns' in c}
    starts={c['uid']:c.get('start',0) for c in cards}
    for c in cards:
        spawned=c.pop('_spawned',0)
        if spawned and c['parent'] in codex_turns:
            history=codex_turns[c['parent']]
            for i in range(len(history)-1,-1,-1):
                if history[i]['at']<=spawned:
                    history[i]=dict(history[i],children=history[i]['children']+[c['uid']])
                    break
        if c['src']!='Forge' and c['id'] not in linked and c['parent'] and c['updated']<starts.get(c['parent'],0) and c['status']!='busy':
            if c['parent'] in turns or c['parent'] in codex_turns:
                c['_previous_parent'] = c['parent']
            c['parent']='sub'
    for card in cards:
        for pid in card['pids']:
            if pid in indexed:
                indexed[pid]['tasks'].append(card['id'])
    return dict(cards=cards, procs=procs, warnings=sorted(problems), at=int(time.time()),
                agy_turns=turns,codex_turns=codex_turns)
