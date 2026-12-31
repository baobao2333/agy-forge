"""Event-driven handoffs for the local board. Only an explicit assignment can start a writer."""
import hashlib
import re
import subprocess
import time

import forge_engine
import followup
import monitor
import projects

ACTIVE=('running','stopping')


def targets(card,catalog):
    # A standalone workspace belongs only to the ticket which created it.
    key=card['id']
    if (key.startswith('T-') and card.get('project')=='独立工作区'
            and card.get('cwd')=='~/Projects/工单工作区/'+key):
        return [dict(id='general',cwd=card['cwd'],name='独立工作区')]
    return followup.targets(card,catalog)


def baseline(paths):
    # Bound the cost and do not read credentials, untracked binaries or hidden files.
    snapshots=[]
    for path in paths:
        state={'project':path.name}
        snapshots.append(state)
        try:
            git=('/usr/bin/git','-C',str(path),'-c','core.fsmonitor=false')
            state['head']=monitor.command(*git,'rev-parse','--verify','HEAD',timeout=.8).strip()
            if state['head']:
                state['tracked_changes']=monitor.clean(monitor.command(*git,'status','--porcelain','-uno',timeout=1),1200)
                continue
            src={}
            for i,f in enumerate(path.iterdir()):
                if i>=40:
                    state['partial']=True
                    break
                if f.is_symlink() or f.name.startswith('.') or not f.is_file() or f.suffix not in (
                        '.py','.ts','.tsx','.js','.css','.html','.kt','.java','.go','.rs','.c','.cpp') or f.stat().st_size>65536:
                    state['partial']=True
                    continue
                with f.open('rb') as source:
                    src[f.name]=hashlib.sha256(source.read(65536)).hexdigest()
            state['root_source_sha256']=src
        except (OSError,subprocess.TimeoutExpired):
            state['partial']=True
    return snapshots


def guard(card):
    return [card.get(k) for k in ('title','ask','steer','project','blocker')]


def short(value):
    return re.sub(r'^(喵[~～]\s*|好的[，。]\s*)+', '',monitor.clean(value,220))


def present(t,catalog):
    """Use facts from the current run before older free-form chat summaries."""
    t['followProjects']=targets(t,catalog)
    runs=t.get('runs') or []
    last=runs[-1] if runs else {}
    pending=t.get('pendingWork') or []
    t['queued']=len(pending)
    t['autopilot']=bool(t.get('autopilot'))
    t['attention']=''
    t['quick']=''
    report=t.get('report') or {}
    proof=t.get('verification') or {}
    brief=short(t.get('brief'))
    activity=brief
    if t.get('accepted') or t.get('archived'):
        pass
    elif t.get('actionSession') or t.get('needsProject'):
        t['attention']=brief
    elif t.get('running'):
        role=last.get('role')
        if last.get('state')=='stopping':
            activity='正在停止，后续接力已取消'
        elif role=='INTAKE':
            activity='正在整理补充要求' if last.get('flow',{}).get('direction') else '正在匹配项目和拆分验收项'
        elif role=='PROVE':
            activity='修复后正在复验' if last.get('flow',{}).get('repair') else '独立验收中'
            if t['checks']:
                activity+=' · 逐项核对 '+str(len(t['checks']))+' 项要求'
        elif role=='FOLLOW':
            activity='正在核对代码、测试和交付记录'
        elif role in ('BUILD','LEAD'):
            label='正在修复验收发现的问题' if last.get('flow',{}).get('repair') else '正在开发' if last.get('write') else '正在只读分析'
            activity=last.get('progress') or label
            if last.get('tools') and not last.get('progress'):
                activity+=' · 已完成 '+str(last['tools'])+' 次工具操作'
    elif t.get('busy'):
        t['quick']='inspect'
    elif t.get('paused') or t['stage']=='decide':
        t['attention']=activity=t.get('paused') or brief
    elif t.get('stop'):
        activity='已停止，未继续派工'
        t['quick']='continue' if t['followProjects'] else 'inspect'
    elif t['status']=='quiet':
        t['quick']='inspect'
        activity='暂时没有新进展，可核查执行情况'
    elif t.get('blocker') or t['status']=='blocked':
        t['attention']=activity=short(t.get('blocker') or report.get('blocker') or brief)
        t['quick']='continue' if t['followProjects'] and proof.get('result')=='failed' else 'inspect'
    elif t['stage']=='confirm':
        if report.get('verdict'):
            activity=report['summary']
        elif proof:
            activity=proof['summary']
        elif t['checks'] and t['done']==len(t['checks']):
            activity=f"已完成 {t['done']}/{t['done']} 项检查，等你确认"
        elif not brief or brief==t.get('title'):
            activity='已收到交付回复，尚未独立验收'
    elif t['stage']=='plan':
        t['quick']='start'
        activity=short(t.get('ask') or brief)
    elif t['stage']=='verify' and t['followProjects']:
        t['quick']='verify'
    elif t['stage']=='build':
        t['quick']='continue' if t['followProjects'] else 'inspect'
    if t.get('running') or t.get('busy'):
        # Earlier sign-off totals describe a previous delivery, never the current batch.
        t['showProgress']=False
    if pending and not t['running'] and not t['busy'] and not t['attention']:
        activity='已收到补充，等待前一轮结束'
    t['activity']=activity
    if not t.get('busy') and t['stage']=='confirm':
        t['brief']=activity


def command(value):
    s=value.strip().rstrip('。！!，,？?').strip()
    if re.fullmatch(r'(?:这个|这单|本单)?(?:请|帮我)?(?:先)?(?:停|停止|暂停|取消执行)(?:一下|掉|执行|任务|吧)?',s):
        return 'stop',None
    p=re.fullmatch(r'(?:这个|这单)?(?:改成|改为|设为|调到|提高到|降为|优先级)?\s*(?:P([012])|(最高|紧急|重要|常规)(?:优先级)?)',s,re.I)
    if p:
        return 'priority',int(p[1]) if p[1] else {'最高':0,'紧急':0,'重要':1,'常规':2}[p[2]]
    if re.fullmatch(r'(?:请|帮我)?(?:查下进度|查进度|催一下|进度如何|追问进度|做完了吗|做完没|什么进度|现在啥进度|跟进一下|查一下进度)',s):
        return 'inspect',None
    if re.fullmatch(r'(?:让)?(?:codex\s*)?(?:接手|继续开发|接着做|继续修复|接手开发|继续|继续做|重试)',s,re.I):
        return 'continue',None
    if re.fullmatch(r'(?:请|再|重新|独立|帮我|发起|派人)?(?:验收|复验|复测|验证)(?:一遍|一下)?',s):
        return 'verify',None
    return 'direction',None


def pause(rec,reason):
    rec.update(paused=monitor.clean(reason,400) or '需要补充信息才能继续',stage='decide',updated=int(time.time()))


def resolve_intent(rec,answer):
    answer=answer if isinstance(answer,dict) else {}
    intent=answer.get('intent')
    rec['intent']=intent if intent in ('implement','verify','read','decision') else 'read'
    if rec['intent']=='decision':
        rec['question']=monitor.clean(answer.get('question'),320) or '需要你明确本次可执行的本地范围。'
    else:
        rec.pop('question',None)


def current(app,key):
    view=app.view()
    return next(t for t in view['tickets'] if t['id']==key),view


def dispatch(app,key,kind,request='',*,flow=None,force_forge=False):
    """Called under Factory.lock. Each successful dispatch creates exactly one child process."""
    rec=app.data['tickets'][key]
    card,view=current(app,key)
    if card.get('archived') or card.get('accepted') or card.get('running') or card.get('actionSession'):
        raise ValueError('当前工单正在执行、已结束或有待处理的会话')
    if card.get('needsProject'):
        raise ValueError('请先确定项目')
    if kind=='inspect':
        app.start(key,card,dict(role='FOLLOW'),view)
        return
    if card['busy'] or card.get('stage') in ('complete','merged'):
        raise ValueError('请先等当前执行结束或重新打开工单')
    if card['stage']=='decide' and not rec.get('paused') and kind!='direction':
        raise ValueError('请先回复待决定的问题')
    if kind=='start':
        kind=rec.get('intent','implement')
    if kind=='decision':
        pause(rec,rec.get('question'))
        return
    if kind=='continue':
        if card['src']!='工单' and not rec.get('forgeDelivery') and not rec.get('paused') and targets(card,app.projects):
            chosen=targets(card,app.projects)
            app.start(key,card,dict(role='FOLLOW',followMode='develop',autopilot=True,
                                   targetIds=[p['id'] for p in chosen]),view)
            return
        kind=rec.get('intent','implement')
        if kind=='decision':
            raise ValueError('请先回复待决定的问题')
    bound=[p['cwd'] for p in targets(card,app.projects)]
    if flow and (bound!=flow['scope'] or guard(card)!=flow['guard']):
        raise ValueError('工单要求或项目范围已变化，已停止自动接力。请确认下一步。')
    if kind!='direction' and not bound:
        rec.update(needsProject=True,autopilot=True,intent=kind,stage='decide',matchNote='未匹配到本机项目，选择后继续。')
        return
    if kind=='direction':
        # Clarification is read-only. The planner cannot change an existing workspace.
        state=dict(direction=request,scope=bound,guard=guard(card))
        app.start(key,card,dict(role='INTAKE',task=request),view,flow=state)
        return
    paths=app.checked_paths(bound)
    if not flow:
        flow=dict(scope=bound,guard=guard(card),repair=0,write=kind=='implement',request=request)
        if rec.get('forgeDelivery'):
            flow['forge']=forge_engine.delivery(rec,bound)
    if kind=='implement' and not flow.get('write'):
        raise ValueError('当前仅授权核查，不得自动修改项目')
    prior=flow.get('forge')
    if prior:
        if prior['queue'] and kind=='verify':
            raise ValueError('还有未交付的开发项，不能提前验收。')
        paths=forge_engine.paths_for(prior)
    if kind=='implement' and (prior or forge_engine.route(card,paths,flow,force_forge)):
        if prior:
            # Keep every earlier receipt. Resolve new scopes against the actual last delivery.
            if forge_engine.IN_PLACE.search(request):
                raise ValueError('已有隔离分支交付，不能改写原工作区。')
            flow['forge']['queue']=[]
        flow['request']=request or flow.get('request','')
        if not flow.get('repair'):
            app.baselines[key]=baseline(paths)
        flow['guard'][-1]=''
        if rec.get('paused') and card['stage']=='decide':
            card=dict(card,stage='plan')
        app.start(key,card,dict(role='FRAME',task=request or card.get('ask') or card['title']),view,scoped=paths,flow=flow)
        rec.update(autopilot=True,intent='implement')
        return
    if kind=='implement' and not flow.get('repair'):
        app.baselines[key]=baseline(paths)
    if kind=='verify':
        d=dict(role='PROVE',task=request or '独立验收本单最新交付')
    elif kind=='read':
        d=dict(role='LEAD',task=request or card.get('ask') or card['title'])
    elif kind=='implement':
        d=dict(role='BUILD',write=True,task=request or card.get('ask') or card['title'])
    else:
        raise ValueError('未识别的工单动作')
    if rec.get('paused') and card['stage']=='decide':
        card=dict(card,stage='plan')
    rec.pop('paused',None)
    rec.update(autopilot=True)
    # Starting a worker clears the prior blocker. Do not accept a later edit as part of this grant.
    flow['guard'][-1]=''
    app.start(key,card,d,view,scoped=paths,flow=flow)


def enqueue(app,card,kind,value):
    rec=app.data['tickets'][card['id']]
    if rec.get('archived') or card['stage']=='merged':
        raise ValueError('请先恢复工单或重新打开开发范围')
    if card.get('actionSession') or card.get('needsProject'):
        raise ValueError('请先处理当前选择')
    if card['stage']=='decide' and kind=='continue':
        kind='direction'
    if kind=='inspect' and card['running']:
        present(card,app.projects)
        return card['activity']
    if card['busy'] and kind!='inspect':
        if any(r['state']=='stopping' for r in rec['runs']):
            raise ValueError('正在停止，请稍后再试')
        pending=rec.setdefault('pendingWork',[])
        if any(p['text']==value for p in pending):
            return '这条补充已在队列中'
        pending.append(dict(kind=kind,text=value,project=card['project'],title=card['title'],
                            scope=[p['cwd'] for p in targets(card,app.projects)],at=int(time.time()),
                            intake=card['status']=='intake',external=not card['running']))
        return '已排队，当前工作结束后接着处理'
    dispatch(app,card['id'],kind,value if kind=='direction' else '')
    return {'inspect':'正在核查进度','verify':'已派独立验收','direction':'收到，正在处理补充要求'}.get(kind,'已交给 Codex 继续执行')


def drain(app,key):
    rec=app.data['tickets'][key]
    if not rec.get('pendingWork') or rec.get('paused') or rec.get('stop') or rec.get('accepted') or rec.get('archived'):
        return False
    card,_=current(app,key)
    if card['busy'] or card.get('actionSession') or card.get('needsProject'):
        return False
    if rec['pendingWork'][0].get('external'):
        view=app.view()
        external=[view['sessions'][sid] for sid in card['sessions'] if view['sessions'][sid].get('status') in ('quiet','unknown','blocked')]
        if external:
            pause(rec,'外部执行还未确认结束，已保留补充要求。')
            return True
    item=rec['pendingWork'][0]
    if not item['intake'] and (item['scope']!=[p['cwd'] for p in targets(card,app.projects)] or
            item['project']!=card['project'] or item['title']!=card['title']):
        pause(rec,'排队期间工单范围变化，请确认补充要求是否继续。')
        return True
    dispatch(app,key,item['kind'],item['text'] if item['kind']=='direction' else '')
    rec['pendingWork'].pop(0)
    return True


def intake(rec,key,answer,catalog,flow):
    """The first assignment may choose a known project. A later instruction never switches it."""
    if not flow.get('direction'):
        note=projects.resolve(rec,key,answer,catalog)
        resolve_intent(rec,answer)
        return note
    if not isinstance(answer,dict) or answer.get('intent') not in ('read','verify','implement','decision'):
        raise ValueError('未能识别补充要求，请重试。')
    resolve_intent(rec,answer)
    if not flow['scope']:
        flow['project']=answer.get('project')
    flow['checks']=[[monitor.clean(c,220),False] for c in (answer.get('checks') or [])[:5]
                    if isinstance(c,str) and c.strip()]
    return '已收到补充要求 · '+short(flow['direction'])


def finish(app,key,run):
    """Advance on completion only, never by polling a successful process exit."""
    rec=app.data['tickets'][key]
    flow=run['flow']
    role=run['role']
    if rec.get('stop') or run['state']=='stopped' or rec.get('archived') or rec.get('accepted'):
        return
    if rec.get('needsProject'):
        return
    proof=rec.get('verification') or {}
    if run['state']!='done' and not (role=='PROVE' and proof.get('result')=='failed'):
        pause(rec,run.get('note') or '执行中断，请确认是否重试')
        return
    card,_=current(app,key)
    if card['busy'] or card.get('actionSession'):
        pause(rec,'关联会话仍有新工作或待处理操作，处理后可以继续。')
        return
    if role=='INTAKE':
        extra=flow.get('direction')
        if extra:
            if flow['guard']!=guard(card) or flow['scope']!=[p['cwd'] for p in targets(card,app.projects)]:
                pause(rec,'补充期间项目或目标已变化，请确认新的范围。')
                return
            if rec['intent']=='decision':
                pause(rec,rec.get('question'))
                return
            if rec['intent'] in ('implement','verify') and flow.get('checks'):
                existing=[c[0] for c in card['checks']]
                merged=list(dict.fromkeys(existing+[c[0] for c in flow['checks']]))
                rec['checks']=[[item,False] for item in merged[:60]]
            if not flow['scope'] and any(p['id']==flow.get('project') for p in app.projects):
                projects.assign(rec,key,flow['project'],app.projects)
            rec['lastInstruction']=extra
            rec['answeredQuestion']=rec.get('paused') or rec.get('decision') or ''
            rec.pop('paused',None)
            rec.update(stage='plan',blocker='',decision='',requestedDecision=False)
        if rec.get('requestedDecision'):
            return
        dispatch(app,key,'start',extra or '')
        return
    if run.get('question'):
        pause(rec,run['question'])
        return
    if guard(card)!=flow['guard'] or flow['scope']!=[p['cwd'] for p in targets(card,app.projects)]:
        pause(rec,'本轮期间工单要求或范围已变化，请确认下一步。')
        return
    if role in ('FRAME','BUILD'):
        if flow.get('forge') and flow['forge']['checks']!=[c[0] for c in card['checks']]:
            pause(rec,'验收要求已修改，已停止自动接力。')
            return
        if flow.get('forge',{}).get('queue'):
            forge_engine.launch(app,key,run)
            return
        dispatch(app,key,'verify',flow=flow)
        return
    if role=='PROVE':
        if proof.get('result')=='failed':
            failures=[c['name']+' · '+c['evidence'] for c in proof['checks'] if c['result']=='failed']
            if flow.get('write') and not flow.get('repair'):
                retry=dict(flow,repair=1,failed=failures)
                dispatch(app,key,'implement','修复独立验收已复现的问题，保留其他改动并重新测试。',flow=retry)
            else:
                pause(rec,('修复后复验仍未通过。' if flow.get('repair') else '验收未通过。')+failures[0])
            return
        if proof.get('result')!='passed':
            item=next((c for c in proof.get('checks',[]) if c['result']=='unchecked'),{})
            pause(rec,'尚未验证 · '+(item.get('evidence') or proof.get('summary') or item.get('name') or '缺少实测依据'))
            return
        # PROVE already checked every criterion. Avoid an extra model round to restate it.
        isolated=bool(flow.get('forge',{}).get('receipts'))
        if isolated:
            count=len(proof['checks'])
            summary=f'已做完，独立验收通过 {count}/{count} 项。隔离分支已提交，尚未合并。'
        else:
            summary='已做完。'+short(proof['summary'])
        rec['report']=dict(verdict='complete',summary=summary,
                           evidence=[c['evidence'] for c in proof['checks']][:4],tools=proof['tools'],
                           validation=f"独立验收 {len(proof['checks'])} 项全部通过。",next='等待你确认。',blocker='',
                           at=int(time.time()))
    rec.update(stage='confirm',blocker='')
    if role=='PROVE' and proof.get('result')=='passed' and flow.get('write'):
        while rec.get('pendingWork') and rec['pendingWork'][0]['kind']=='continue':
            rec['pendingWork'].pop(0)
    drain(app,key)


def observe(app,view):
    """Only react to new deliveries from observed external work. Never sweep historical tickets."""
    changed=False
    running=set()
    for t in view['tickets']:
        key=t['id']
        rec=app.data['tickets'].get(key,{})
        if t.get('archived') or t.get('accepted') or t.get('stop') or t.get('paused') or t.get('actionSession') or t['running']:
            continue
        if rec.get('pendingWork') and not t['busy'] and not t.get('needsProject'):
            try:
                changed=drain(app,key) or changed
            except (ValueError,OSError) as e:
                pause(rec,str(e))
                changed=True
            continue
        if not app.observe_external or t['stage'] in ('plan','decide','merged') or t.get('blocker'):
            continue
        owned={r.get('uid') for r in t.get('runs',[])}
        for sid in t['sessions']:
            c=view['sessions'][sid]
            if (c['src'] not in ('AGY','Codex') or c.get('parent') or c['uid'] in owned or
                    c.get('confirmed_at') or not c.get('user_at')):
                continue
            token=(c.get('conversation') or c['uid'],c['user_at'])
            if c['status']=='busy' or (c.get('classifying') and token in app.watching):
                running.add(token)
            if c.get('classifying'):
                continue
            if t['busy'] and token in app.watching and c.get('delivered'):
                running.add(token)
            if t['busy'] or token not in app.watching or not c.get('delivered') or c['status']!='idle':
                continue
            # Only a concrete local development delivery warrants spending a verification run.
            if not targets(t,app.projects) or not re.search(
                    r'已(?:修复|实现|修改|完成开发|更新代码|改好|落地)|单测|测试通过|修改了|修复了|tests? passed|implemented',
                    c.get('summary',''),re.I):
                continue
            if not re.search(r'修复|开发|实现|新增|修改|调整|优化|改造|重构|功能|代码|\b(?:fix|implement|build)\b',
                             t['title']+' '+str(c.get('ask','')),re.I):
                continue
            if rec.get('lastDelivery')==list(token):
                continue
            if key not in app.data['tickets']:
                rec=app.data['tickets'][key]=dict(snapshot=dict(view['sessions'][key]),runs=[])
            rec['lastDelivery']=list(token)
            try:
                dispatch(app,key,'verify','对刚刚交付的改动做独立只读验收')
            except (ValueError,OSError) as e:
                pause(rec,str(e))
            changed=True
            break
    app.watching=running
    return changed
