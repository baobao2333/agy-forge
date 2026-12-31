"""Ticket transitions, independent of the UI and process liveness."""
import time

ACTIVE={'running','stopping'}


def review_state(t, sessions, managed):
    """Project transient waits over the saved stage so responding restores real progress."""
    runs=t.get('runs',[])
    active=[r for r in runs if r['state'] in ACTIVE]
    structured={r.get('uid') for r in runs if r.get('flow') or r['role'] in ('FOLLOW','INTAKE','PROVE')}
    needs=[c for c in sessions if c['status']=='wait' and c['src']!='Forge' and
           not (c['uid'] in structured and c.get('summary','').lstrip().startswith('{'))]
    needs.sort(key=lambda c:c.get('updated',0),reverse=True)
    proof=t.get('verification') or {}
    if proof:
        for check in proof['checks']:
            if check['evidence']:
                t['proof'].append(check['evidence'])
    t['requests']=[{'session':c['id'],'text':c.get('request') or '请打开会话处理'} for c in needs]
    t['actionSession']=needs[0]['id'] if needs else ''
    t['receipt']=0
    if any(r['role']=='INTAKE' for r in active):
        t.update(stage='plan',status='intake',brief='Codex 正在整理需求、匹配项目和拆分验收标准。')
        return
    if t.get('paused') and not active and not needs and not t.get('needsProject') and not t.get('accepted'):
        t.update(stage='decide',status='decision',brief=t['paused'])
        return
    if t.get('needsProject'):
        t.update(stage='decide',status='choose',brief=t.get('matchNote') or '请选择项目')
        return
    if needs:
        t.update(stage='decide',status='wait',brief=t['requests'][0]['text'],archived=False)
        return
    if t.get('accepted'):
        t.update(stage='complete',status='complete',busy=0)
        return
    # The user's explicit receipt is authoritative. A short assistant acknowledgement
    # may still be streaming. Do not wait for it unless other real work is in progress.
    confirming=[c for c in sessions if c.get('confirmed_at') and not c.get('parent')
                and c['status']=='busy' and c['id'] not in managed]
    if confirming and not active and len(confirming)==t['busy'] and not (t.get('stop') or t.get('blocker')):
        t.update(stage='confirm',status='confirm',busy=0)
    if t.get('matchNote') and t['stage']=='plan' and not t.get('stop'):
        t['brief']=t.get('ask') or t['brief']
    if t.get('pendingWork') and not t.get('busy') and not t.get('stop'):
        t.update(stage='build',status='busy',brief='等待执行排队中的补充要求')
        return
    if t['stage']=='decide' or t.get('stop'):
        return
    if t.get('busy'):
        if any(r['role']=='PROVE' for r in active):
            t.update(stage='verify',status='proving',brief='独立验收 Agent 正在检查交付物和验收项')
        elif active and all(r['role']=='FOLLOW' for r in active):
            t.update(status='reporting',brief='Codex 正在核对交付记录、项目代码和测试结果')
        elif t['stage'] not in ('build','verify'):
            t.update(stage='build',status='busy')
        return
    report=t.get('report') or {}
    verdict=report.get('verdict')
    if verdict and runs and runs[-1]['role']=='FOLLOW' and runs[-1]['state']=='done':
        t['brief']=report['summary']
        if verdict!='complete':
            blocked=verdict=='blocked' or report.get('blocker')
            t.update(stage='verify' if verdict=='blocked' else 'build',status='blocked' if blocked else 'unfinished')
            return
        if not t.get('blocker') and t['stage']!='merged':
            t.update(stage='confirm',status='confirm')
    if t['status'] in ('blocked','quiet','stopped','stopping','failed') or t.get('blocker'):
        return
    if t['stage']=='verify' and not t.get('manualVerify') and t['src']!='Forge':
        if any(c.get('delivered') and not c.get('parent') for c in sessions) or (
            runs and runs[-1]['state']=='done' and runs[-1]['role']!='FOLLOW'
        ):
            t['stage']='confirm'
    if t['stage'] in ('plan','build') and t['src']=='工单' and not runs and not t.get('manualStage'):
        if any(c.get('delivered') and not c.get('parent') for c in sessions):
            t['stage']='confirm'
    if t['stage']=='confirm':
        t['status']='confirm'
        if not proof and not verdict and t['checks'] and t['done']==len(t['checks']) and not runs:
            t['brief']=f"已完成 {t['done']}/{t['done']} 项检查，等你确认"
        if proof and not verdict:
            t['brief']=proof['summary']
    if t['stage'] not in ('confirm','merged','verify') or t.get('archived'):
        return
    # Only a real user's explicit acknowledgement of the latest delivery counts.
    # A child finishing, choosing an option or granting permission never signs off.
    roots=[c for c in sessions if not c.get('parent') and c['src']!='Forge']
    eligible=[c for c in roots if c.get('confirmed_at') and c['status'] in ('idle','busy')]
    if not eligible:
        return
    c=max(eligible,key=lambda s:s['confirmed_at'])
    stamp=c['confirmed_at']
    last_delivery=max([r.get('ended',0) for r in runs if r['role']!='FOLLOW']+[0])
    newest_ask=max([x.get('user_at',0) for x in roots if x['id'] not in managed]+[0])
    if stamp>max(t.get('reopened',0),t.get('created',0),last_delivery) and stamp>=newest_ask:
        t['receipt']=stamp
        t['receiptSession']=c['id']


def finish(record, card, data, via, when):
    record.update(stage='complete',status='complete',accepted=when,acceptedVia=via,
                  archived=False,updated=when)
    if via=='chat':
        record['receiptSession']=card['receiptSession']
    # A personal sign-off alone is not an independently verified delivery.
    proof=card.get('verification')
    if (proof and proof['result']=='passed') or (
        not proof and card['checks'] and card['done']==len(card['checks']) and card.get('proof')
    ):
        data['streak']=data.get('streak',0)+1


def reopen(record, when):
    for k in ('accepted','acceptedVia','receiptSession','status'):
        record.pop(k,None)
    record.update(stage='confirm',archived=False,reopened=when,updated=when)


def sync(data,view):
    """Record chat sign-off once and reopen on a subsequent request, including across restarts."""
    changed=False
    for card in view['tickets']:
        key=card['id']
        if any(view['sessions'][sid].get('classifying') for sid in card['sessions']):
            continue
        record=data['tickets'].get(key,{})
        if record.get('accepted'):
            newer=[view['sessions'][sid] for sid in card['sessions']
                   if not view['sessions'][sid].get('parent') and
                   view['sessions'][sid].get('user_at',0)>record['accepted'] and
                   not view['sessions'][sid].get('confirmed_at')]
            if newer:
                reopen(record,record['accepted'])
                record.pop('stage',None)
                if record.get('src')=='工单':
                    record['stage']='build' if card['busy'] else 'confirm'
                record.pop('report',None)
                record.pop('verification',None)
                record['updated']=max(c['user_at'] for c in newer)
                changed=True
        elif card['receipt']:
            if record.get('forgeDelivery') or record.get('forgePending'):
                import forge_engine
                try:
                    forge_engine.signoff(record)
                except (ValueError,OSError) as exc:
                    record.update(stage='decide',paused=str(exc))
                    changed=True
                    continue
            if not record:
                record=dict(snapshot=dict(view['sessions'][key]),runs=[])
                data['tickets'][key]=record
            finish(record,card,data,'chat',card['receipt'])
            changed=True
    return changed


def proof_report(report, expected, tools, clean):
    """Validate structured output. Only independently observed checks can turn green."""
    if not isinstance(report,dict) or not isinstance(report.get('checks'),list):
        raise ValueError('独立验收没有返回可用的检查记录')
    results=[]
    supplied=report['checks'][:60]
    for i in range(len(expected) or len(supplied)):
        item=supplied[i] if i<len(supplied) and isinstance(supplied[i],dict) else {}
        label=expected[i][0] if expected else clean(item.get('name'),250)
        if not label:
            continue
        evidence=clean(item.get('evidence'),450)
        result=item.get('result')
        if result not in ('passed','failed','unchecked') or not tools or not evidence:
            result='unchecked'
        results.append(dict(name=label,result=result,evidence=evidence if tools else ''))
    if not results:
        results=[dict(name='交付物核验',result='unchecked',evidence='')]
    failed=any(c['result']=='failed' for c in results)
    passed=all(c['result']=='passed' for c in results)
    result='failed' if failed else 'passed' if passed else 'unchecked'
    summary=clean(report.get('summary'),360) if tools else ''
    if not summary:
        summary='未取得独立实测证据，相关项目保留为未检查。'
    return dict(result=result,summary=summary,checks=results,at=int(time.time()),tools=tools)
