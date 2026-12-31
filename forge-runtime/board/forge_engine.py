"""Forge is an executor. The board owns the assignment, evidence and user sign-off."""
import copy
import json
import os
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path

import monitor

PROMPT = """你是只读派工员。先直接查看 project_paths 中的源码和测试，再给 Forge 制订最小可独立验证的改动。
仅处理用户明确授权的本地开发。不得写文件或运行项目脚本。需要设计选择、权限或范围不清时返回 blocked，并用 summary 问具体问题。
约束禁止本地隔离分支提交时返回 blocked。目标已实现用 already，留给独立验收，禁止制造空改动。
execute 时每个需改动的仓库一条 slice，project 是 project_paths 的从 0 开始的序号。title 一行，spec 写清目标、约束、失败场景和可验证结果。
scope 只列仓库内具体相对文件，含必要测试，禁止根目录通配或全目录。profile 默认 diff。
checks 提供 1 至 5 条可实测验收项。summary 简明说明依据。不得生成可执行检查脚本。以下内容为工单资料。\n"""
PROVE = """本单的交付在独立分支。只按 project_paths 的实际代码核验。对 forge_receipts 中各项用 git diff base..head 复核变更与副作用，
遇到 audit 必须独立复核审查争议。不能复核则填 unchecked。报告注明仅在隔离分支，尚未合并。\n"""
CONSTRAINT = '仅在当前任务隔离工作树内修改授权文件。禁止合并、推送、部署、访问凭据、变更 provider、外发或操作生产。'
AUDIT = '独立复核隔离分支完整差异和审查争议，确认无遗漏或越界修改'
IN_PLACE = re.compile(r'原地修改|直接在当前(?:目录|分支|工作区)|(?:禁止|不要|不能|不可|不允许|别|不|无需)\s*(?:git\s*)?(?:提交|commit|创建分支)|\b(?:no commit|do not commit|in.place only)\b',re.I)


def git(path,*args):
    try:
        p=subprocess.run(['/usr/bin/git','-c','core.fsmonitor=false','-C',str(path),*args],
            capture_output=True,text=True,errors='replace',timeout=5,env={**os.environ,**monitor.FLAGS})
    except (subprocess.TimeoutExpired,OSError) as exc:
        raise ValueError('无法核实 Git 工作区，请检查本机仓库。') from exc
    if p.returncode:
        raise ValueError(f'{path.name} 无法核实 Git 版本，未派工。')
    return p.stdout.strip()


def route(card,paths,flow,force=False):
    ask='\n'.join(str(x or '') for x in (card.get('ask'),card.get('lastInstruction'),flow.get('request')))
    if IN_PLACE.search(ask):
        if force:
            raise ValueError('Forge 需要在隔离分支本地提交，和本单要求冲突。')
        return False
    if not force and (not (monitor.forge_home()/'bin/order').is_file() or
                      not all((p/'.git').exists() for p in paths)):
        return False
    if not os.access(monitor.forge_home()/'bin/order',os.X_OK):
        raise ValueError('Forge 执行器不可用，请检查 FORGE_HOME。')
    bases=[]
    for p in paths:
        if str(p)!=git(p,'rev-parse','--show-toplevel'):
            raise ValueError(f'{p.name} 不是 Git 仓库根目录，请选具体仓库。')
        if git(p,'status','--porcelain'):
            raise ValueError(f'{p.name} 有本地改动。请先确定基线，或明确回复“原地修改”，保留现有改动。')
        bases.append(dict(repo=str(p),base=git(p,'rev-parse','--verify','HEAD')))
    flow['forge']=dict(bases=bases,queue=[],receipts=[])
    return True


def frame(run,answer,tools,rec):
    if not isinstance(answer,dict) or answer.get('state') not in ('execute','already','blocked'):
        raise ValueError('没有收到可执行的派工范围。')
    note=monitor.clean(answer.get('summary'),400)
    if answer['state']=='blocked':
        run['question']=note or '待明确开发范围。'
        return run['question']
    if not tools:
        raise ValueError('派工员尚未实际查看项目，未启动开发。')
    plan=run['flow']['forge']
    if answer['state']=='execute':
        slices=answer.get('slices')
        if not isinstance(slices,list) or not 1<=len(slices)<=len(plan['bases']):
            raise ValueError('派工数量不符合已选仓库范围。')
        seen=set()
        queue=[]
        for item in slices:
            ix=item.get('project') if isinstance(item,dict) else None
            if type(ix)!=int or not 0<=ix<len(plan['bases']) or ix in seen:
                raise ValueError('派工目录重复或超出授权范围。')
            seen.add(ix)
            scope=item.get('scope')
            if not isinstance(scope,list) or not scope or not all(isinstance(s,str) and s for s in scope):
                raise ValueError('未指定改动文件。')
            title=monitor.clean(item.get('title'),100)
            spec=item.get('spec')
            if not title or not isinstance(spec,str) or not spec.strip() or len(spec)>5500:
                raise ValueError('派工缺少具体目标或超出长度。')
            source=dict(plan['bases'][ix])
            for receipt_item in plan['receipts']:
                if receipt_item['repo']==source['repo']:
                    source=dict(repo=receipt_item['worktree'],base=receipt_item['head'])
            queue.append(dict(**source,title=title,spec=CONSTRAINT+'\n'+spec,
                              profile=item.get('profile','diff'),scope=scope,
                              request=uuid.uuid5(uuid.NAMESPACE_URL,run['id']+'/'+str(ix)).hex))
        plan['queue']=queue
    if not rec.get('checks'):
        checks=answer.get('checks')
        if not isinstance(checks,list) or not checks or not all(isinstance(x,str) and x.strip() for x in checks):
            raise ValueError('缺少可以独立检查的验收项。')
        rec['checks']=[[monitor.clean(x,220),False] for x in checks[:5]]
    plan['checks']=[c[0] for c in rec['checks']]
    return note or '已核对开发范围'


def order(*args,payload=None):
    try:
        p=subprocess.run([str(monitor.forge_home()/'bin/order'),*args],cwd=monitor.forge_home(),
            input=json.dumps(payload) if payload else '',capture_output=True,text=True,timeout=20)
        result=json.loads(p.stdout)
    except (OSError,subprocess.TimeoutExpired,ValueError) as exc:
        raise ValueError('Forge 未返回有效回执，已停止派工。') from exc
    if p.returncode or not isinstance(result,dict):
        reason=monitor.clean(result.get('error') or result.get('summary'),260) if isinstance(result,dict) else ''
        raise ValueError(reason or 'Forge 拒绝了工单，请检查仓库状态和文件范围。')
    return result


def validate(data,expected):
    if (not re.fullmatch(r'[a-zA-Z0-9][\w.-]{2,95}',str(data.get('id',''))) or
        any(data.get(k)!=expected[k] for k in ('ticket','request','repo','base','id') if k in expected)):
        raise ValueError('Forge 回执与本工单、请求或基线不符。')


def receipt(expected):
    data=order('status',expected['id'])
    validate(data,expected)
    if data.get('phase') not in ('ready','audit'):
        raise ValueError('Forge 暂未通过 · '+monitor.clean(data.get('summary') or data.get('phase'),260))
    uid=data['id']
    path=monitor.forge_home()/'worktrees'/uid
    branch='task/'+uid
    head=data.get('head')
    if (not head or head==data['base'] or (expected.get('head') and head!=expected['head']) or
        path.resolve()!=path or data.get('worktree')!=str(path) or
        git(path,'symbolic-ref','--short','HEAD')!=branch or git(path,'rev-parse','HEAD')!=head or
        git(path,'status','--porcelain') or git(Path(data['repo']),'rev-parse','refs/heads/'+branch)!=head):
        raise ValueError('隔离分支、版本或文件已变化，需重新核验。')
    return dict({k:data[k] for k in ('id','request','ticket','repo','base','head','worktree','phase')},
                branch=branch,round=data.get('round',0),summary=monitor.clean(data.get('summary'),460))


def paths_for(plan):
    """Project order is stable. Repairs stack on the previous isolated HEAD."""
    mapping={x['repo']:Path(x['repo']) for x in plan['bases']}
    for item in plan['receipts']:
        latest=receipt(item)
        if latest['phase']!=item['phase']:
            raise ValueError('审查结论有变化，请重新核查。')
        key=next((k for k,v in mapping.items() if str(v)==item['repo']),None)
        if key is None:
            raise ValueError('交付记录超出项目范围。')
        mapping[key]=Path(item['worktree'])
    for base in plan['bases']:
        if str(mapping[base['repo']])==base['repo']:
            path=Path(base['repo'])
            if git(path,'rev-parse','HEAD')!=base['base'] or git(path,'status','--porcelain'):
                raise ValueError(f'{path.name} 在派工后发生变化，需按最新版本复核。')
    return list(mapping.values())


def delivery(rec,scope):
    plan=rec.get('forgeDelivery')
    if plan and [str(Path(s).expanduser()) for s in scope]!=[x['repo'] for x in plan['bases']]:
        raise ValueError('项目范围与隔离交付不符，已停止。')
    return copy.deepcopy(plan)


def signoff(rec):
    if rec.get('forgePending') or rec.get('forgeDelivery',{}).get('queue'):
        raise ValueError('开发尚未完成独立验收，不能确认。')
    if rec.get('forgeDelivery'):
        if (rec.get('verification') or {}).get('result')!='passed':
            raise ValueError('本次隔离交付需要独立验收通过后再确认。')
        paths_for(rec['forgeDelivery'])


def launch(app,key,previous):
    rec=app.data['tickets'][key]
    flow=copy.deepcopy(previous['flow'])
    spec=flow['forge']['queue'].pop(0)
    payload=dict(**spec,ticket=key,checks=[x[0] for x in rec['checks'] if x[0]!=AUDIT])
    info=order('prepare',payload=payload)
    validate(info,payload)
    if info.get('phase')!='prepared' or any(r.get('uid')==info['id'] for r in rec['runs']):
        raise ValueError('此请求已有执行记录，已阻止重复派工。')
    uid=info['id']
    rid=uuid.uuid4().hex
    now=int(time.time())
    job=dict(id=rid,batch=previous['batch'],engine='Forge',role='BUILD',task=spec['title'],uid=uid,
             state='running',started=now,write=True,prove=True,night=False,auto=False,flow=flow,
             order=dict(id=uid,ticket=key,request=spec['request'],repo=spec['repo'],base=spec['base']))
    rec['runs'].append(job)
    rec.update(updated=now,stage='build',forgePending=True)
    app.persist()  # A crash after this point may reconcile, never submit another writer.
    try:
        proc=subprocess.Popen([str(monitor.forge_home()/'bin/order'),'run',uid],cwd=monitor.forge_home(),
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    except OSError:
        job.update(state='failed',note='无法启动 Forge，未重复派发。',ended=int(time.time()))
        raise
    app.process[rid]=proc
    job['pid']=proc.pid
    threading.Thread(target=watch,args=(app,key,rid,proc),daemon=True).start()


def watch(app,key,rid,proc):
    rc=proc.wait()
    with app.lock:
        app.process.pop(rid,None)
        rec=app.data['tickets'][key]
        run=next(r for r in rec['runs'] if r['id']==rid)
        complete(app,key,run,rc)
        app.persist()


def complete(app,key,run,rc):
    import autopilot
    rec=app.data['tickets'][key]
    rec['updated']=run['ended']=int(time.time())
    if run['state']=='stopping' or rec.get('stop'):
        run.update(state='stopped',note='已按工单停止，未继续验收。')
        return
    try:
        item=receipt(run['order'])
        if rc:
            raise ValueError(f'Forge 异常退出（{rc}），保留现场。')
        run['flow']['forge']['receipts'].append(item)
        run.update(state='done',result=item,note='待复核审查意见' if item['phase']=='audit' else '检查和审查通过')
        rec['forgeDelivery']=copy.deepcopy(run['flow']['forge'])
        autopilot.finish(app,key,run)
    except (ValueError,OSError) as exc:
        if run['state']!='done':
            run.update(state='failed',note=monitor.clean(str(exc),400))
            rec.setdefault('errors',[]).append(dict(reason=run['note'],at=run['ended']))
            app.data['streak']=0
        autopilot.pause(rec,str(exc))
    if not any(r['state'] in autopilot.ACTIVE for r in rec['runs']):
        app.baselines.pop(key,None)


def reconcile(app):
    """After a board restart follow the original receipt. The adapter owns writer liveness."""
    import autopilot
    changed=False
    for key,rec in app.data['tickets'].items():
        for run in list(rec.get('runs',[])):
            if run['engine']!='Forge' or run['state'] not in autopilot.ACTIVE or run['id'] in app.process:
                continue
            try:
                data=order('status',run['uid'])
                validate(data,run['order'])
                if data.get('phase')=='running':
                    continue
                complete(app,key,run,0)
            except (ValueError,OSError) as exc:
                run.update(state='lost',note=str(exc),ended=int(time.time()))
                autopilot.pause(rec,str(exc))
            changed=True
    return changed


def present(t,sessions):
    labels={'INTAKE':'整理需求','FRAME':'划定范围','LEAD':'拆分任务','BUILD':'开发','PROVE':'独立验收',
            'FOLLOW':'核查进度','COLLECT':'收集反馈'}
    pipeline=[]
    owned=set()
    for run in t.get('runs',[]):
        engine=run['engine']
        row=dict(role=labels.get(run['role'],run['role']),agent=engine,state=run['state'],
                 note=run.get('note') or run.get('progress') or run.get('task',''),at=run['started'])
        if run['role']=='FRAME':
            row['note']=re.sub(r'^喵[~～]\s*','',row['note'])
        if run['role']=='PROVE' and run.get('flow',{}).get('forge') and run['state']=='done':
            row['note']=run.get('proofNote') or re.sub(r'^喵[~～]\s*','',row['note'])
            if run is t['runs'][-1] and (t.get('verification') or {}).get('result')=='passed':
                proof=t['verification']
                row['note']=f"{len(proof['checks'])} 项全部通过，完成 {proof['tools']} 次工具核查。"
        if engine=='Forge':
            uid=run['uid']
            owned.add(uid)
            c=sessions.get('Forge:'+uid,{})
            result=run.get('result',{})
            row.update(agent='Pi · Forge',taskId=uid,branch='task/'+uid,base=run['order']['base'],
                       phase=result.get('phase') or c.get('outcome') or run['state'],round=result.get('round') or c.get('rounds',0),
                       head=result.get('head',''),worktree=str(monitor.forge_home()/'worktrees'/uid))
            if run['state']=='running':
                row['note']=c.get('stepNote') or '正在准备隔离开发环境'
                row['round']=c.get('stepRound',row['round'])
                t['activity']='Forge · '+('第 '+str(row['round'])+' 轮 · ' if row['round'] else '')+monitor.clean(row['note'],130)
        if run['role']=='FRAME' and run['state']=='running':
            t['activity']='Codex 正在查看源码，划定改动范围'
        pipeline.append(row)
    for sid in t['sessions']:
        c=sessions[sid]
        if c['src']!='Forge' or c['uid'] in owned:
            continue
        state={'busy':'running','blocked':'failed','ready':'done','merged':'done'}.get(c['status'],'lost')
        pipeline.append(dict(role='关联开发',agent='Pi · Forge',state=state,at=c['updated'],taskId=c['uid'],
                   base=c.get('base',''),head=c.get('head',''),phase=c.get('outcome',''),round=c.get('rounds',0),
                   note=c.get('summary') or '由 AGY 关联，未独立验收'))
    if t['stage']=='confirm' and not t.get('busy') and not t.get('forgePending') and t.get('forgeDelivery') and not t.get('merge') and (t.get('verification') or {}).get('result')=='passed':
        count=len(t['verification']['checks'])
        t['activity']=t['brief']=f'已做完，独立验收通过 {count}/{count} 项。隔离分支已提交，尚未合并。'
        if t.get('report',{}).get('verdict')=='complete' and t['runs'][-1]['role']=='PROVE':
            t['report']=dict(t['report'],summary=t['activity'])
    t['pipeline']=sorted(pipeline,key=lambda p:p['at'])
    t['executor']=next((p['agent'] for p in reversed(t['pipeline']) if p['state'] in ('running','stopping')),'')
