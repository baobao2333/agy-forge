import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import autopilot
import factory
import monitor


# A subprocess fixture exercises the real scheduler, not just its rendering helpers.
WORKER='''#!/usr/bin/env python3
import json,os,sys,time
from pathlib import Path
root=Path(__file__).parent
prompt=sys.stdin.read()
schema=Path(sys.argv[sys.argv.index('--output-schema')+1]).stem
mode=(root/'mode').read_text()
with (root/'calls').open('a') as f:
    print(json.dumps([schema,sys.argv,prompt]),file=f)
def tool():
    print(json.dumps(dict(type='item.completed',item=dict(type='command_execution',status='completed',exit_code=0))))
if schema=='intake':
    intent='decision' if mode=='decision' and '最新交办' not in prompt else 'read' if mode=='read' else 'verify' if mode=='verify' else 'implement'
    result=dict(title='修复上限错误',checks=['触顶拦截'],priority=1,project='choose' if mode=='choose' else 'demo',
                intent=intent,reason='本地项目',candidates=['demo'],question='采用哪个阈值？')
elif schema=='proof':
    if mode!='no-tools': tool()
    bad=mode=='fail' or (mode=='repair' and not (root/'failed').exists())
    if bad: (root/'failed').touch()
    result=dict(summary='复测未通过' if bad else '触顶已拦截',checks=[dict(name='触顶拦截',result='failed' if bad else 'passed',evidence='入口仍可打开' if bad else '返回 false')])
elif schema=='report':
    tool()
    result=dict(summary='已确认',verdict='complete',evidence=['源码检查'],validation='local',done=[],next='确认',blocker='')
else:
    tool()
    if mode=='slow': time.sleep(.25)
    if mode=='exit': sys.exit(2)
    if 'workspace-write' in sys.argv:
        with open('changes','a') as f: print('edited',file=f)
    result=dict(state='need_input' if mode=='ask' else 'delivered',summary='已处理',question='选择哪个方案？')
print(json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(result)))))
'''


class Autopilot(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.project=self.base/'demo'
        self.project.mkdir()
        self.bin=self.base/'codex'
        self.bin.write_text(WORKER)
        self.bin.chmod(0o700)
        for k,v in [('CODEX',self.bin),('HOME',self.base)]:
            mock=patch('factory.'+k,v)
            mock.start()
            self.addCleanup(mock.stop)
        self.app=factory.Factory(self.base/'ledger')
        self.app.projects=[dict(id='demo',name='demo',cwd=str(self.project))]
        self.mode('pass')

    def mode(self,name):
        (self.base/'mode').write_text(name)

    def begin(self,mode='pass',auto=True):
        self.mode(mode)
        self.key=self.app.change(dict(action='intake',ask='修复上限错误',autopilot=auto))['id']

    def act(self,action,**kwargs):
        return self.app.change(dict(action=action,id=self.key,**kwargs))

    def card(self):
        return next(x for x in self.app.snapshot()['tickets'] if x['id']==self.key)

    def wait(self,role=None):
        until=time.monotonic()+6
        while time.monotonic()<until:
            t=self.card()
            if not t['running'] or (role and t['runs'][-1]['role']==role):
                return t
            time.sleep(.012)
        self.fail('run did not settle')

    def roles(self):
        return [x['role'] for x in self.card()['runs']]

    def test_automatic_development_proves_and_waits_for_user(self):
        self.begin()
        t=self.wait()
        self.assertEqual(self.roles(),['INTAKE','BUILD','PROVE'])
        self.assertEqual(t['stage'],'confirm')
        self.assertEqual(t['done'],1)
        self.assertTrue(t['activity'].startswith('已做完'))
        self.assertFalse(t.get('accepted'))
        self.assertEqual(t['proof'],['返回 false'])
        self.assertEqual([r['write'] for r in t['runs']],[False,True,False])
        self.assertNotEqual(t['runs'][1]['pid'],t['runs'][2]['pid'])
        self.act('accept',revision=t['updated'])
        self.assertEqual(self.card()['stage'],'complete')

    def test_repair_then_verify_once(self):
        self.begin('repair')
        t=self.wait()
        self.assertEqual(self.roles(),['INTAKE','BUILD','PROVE','BUILD','PROVE'])
        self.assertEqual((t['stage'],t['verification']['result']),('confirm','passed'))
        calls=[json.loads(x) for x in (self.base/'calls').read_text().splitlines()]
        self.assertIn('入口仍可打开',calls[3][2])
        self.assertEqual(len(t['errors']),1)

    def test_repeated_failure_requires_decision(self):
        self.begin('fail')
        t=self.wait()
        self.assertEqual(len(t['runs']),5)
        self.assertEqual(t['stage'],'decide')
        self.assertIn('复验仍未通过',t['attention'])
        self.assertIn('入口仍可打开',t['attention'])
        with self.assertRaises(ValueError):
            self.act('accept')

    def test_does_not_repair_no_evidence_or_executor_crashes(self):
        for mode in ('no-tools','exit','ask'):
            with self.subTest(mode=mode):
                self.begin(mode)
                t=self.wait()
                self.assertEqual(t['stage'],'decide')
                self.assertTrue(t['attention'])
                self.assertEqual(self.roles().count('BUILD'),1)
                self.assertFalse(t.get('accepted'))

    def test_read_only_and_verify_only_have_no_automatic_write_grant(self):
        for mode,role in [('read','LEAD'),('verify','PROVE')]:
            self.begin(mode)
            t=self.wait()
            self.assertEqual(self.roles(),['INTAKE',role])
            self.assertFalse(any(r['write'] for r in t['runs']))
            self.assertEqual(t['stage'],'confirm')
            self.assertFalse((self.project/'changes').exists())

    def test_choose_project_resumes_only_new_automatic_work(self):
        self.begin('choose')
        self.assertTrue(self.wait()['needsProject'])
        self.act('assign',projectId='demo')
        self.assertEqual(self.wait()['stage'],'confirm')
        self.begin('choose',False)
        self.wait()
        self.act('assign',projectId='demo')
        self.assertEqual(self.wait()['stage'],'plan')
        self.assertEqual(self.roles(),['INTAKE'])

    def test_reply_to_critical_decision(self):
        self.begin('decision')
        self.assertIn('阈值',self.wait()['attention'])
        self.act('direct',text='按 7 次上限实现')
        t=self.wait()
        self.assertEqual(t['stage'],'confirm')
        self.assertEqual(self.roles(),['INTAKE','INTAKE','BUILD','PROVE'])
        self.assertIn('按 7 次上限实现',t['runs'][2]['task'])

    def test_priority_and_pending_directive_run_serially(self):
        self.begin('slow')
        t=self.wait('BUILD')
        self.assertTrue(t['running'])
        self.act('direct',text='这个改成最高优先级')
        self.assertEqual(self.card()['pri'],0)
        for i in range(2):
            self.act('direct',text='也要处理跨零点重置')
        self.assertEqual(self.card()['queued'],1)
        t=self.wait()
        self.assertEqual(self.roles(),['INTAKE','BUILD','PROVE']*2)
        self.assertEqual(t['queued'],0)
        self.assertEqual(t['stage'],'confirm')

    def test_stop_cancels_all_pending(self):
        self.begin('slow')
        self.wait('BUILD')
        self.act('direct',text='再加一个检查')
        self.act('direct',text='这个先停一下')
        t=self.wait()
        self.assertEqual(t['queued'],0)
        self.assertEqual(t['status'],'stopped')
        self.assertEqual(self.roles(),['INTAKE','BUILD'])

    def test_quick_rejects_stale_click(self):
        self.begin(auto=False)
        t=self.wait()
        self.assertEqual(t['quick'],'start')
        with self.assertRaises(ValueError):
            self.act('quick',kind='start',revision=t['updated']-1)
        self.act('quick',kind='start',revision=t['updated'])
        self.assertEqual(self.wait()['stage'],'confirm')

    def test_target_switched_during_build_cancels_handoff(self):
        self.begin('slow')
        self.wait('BUILD')
        self.app.projects.clear()
        t=self.wait()
        self.assertEqual(t['stage'],'decide')
        self.assertIn('范围',t['attention'])
        self.assertNotIn('PROVE',self.roles())

    def test_external_delivery_only_observed_once_and_read_only(self):
        self.app.observe_external=True
        self.mode('fail')
        c=monitor.session('AGY','unit',str(self.project),int(time.time()),
                dict(user_at=1,ask='修复上限错误',reply='已修复上限错误'),'idle')
        self.key=c['id']
        self.app.raw['cards']=[c]
        def observe():
            with self.app.lock:
                return autopilot.observe(self.app,self.app.view())
        self.assertFalse(observe())
        c.update(status='busy',stage='build',delivered=False,user_at=2)
        self.assertFalse(observe())
        c.update(status='idle',stage='confirm',delivered=True)
        self.assertTrue(observe())
        self.assertFalse(observe())
        self.assertEqual(self.wait()['stage'],'decide')
        self.assertFalse(observe())
        self.assertEqual(self.roles(),['PROVE'])
        self.assertFalse((self.project/'changes').exists())
