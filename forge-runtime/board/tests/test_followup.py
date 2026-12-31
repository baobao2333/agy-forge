import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import factory
import followup
import monitor


class FollowTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.app=factory.Factory(self.root/'ledger')
        self.app.projects=[dict(name=name,id=str(i),cwd='~/'+name) for i,name in
                           enumerate(('demo-frontend','demo_backend','demo-tools'))]
        for entry in self.app.projects:
            (self.root/entry['name']).mkdir()
        self.key=self.app.change(dict(action='new',project='Demo',stage='verify',title='流量上限检查'))['id']
        exe=self.root/'fakecli'
        exe.write_text('''#!/usr/bin/env python3
from pathlib import Path
import sys, json, time
root=Path(__file__).parent
mode=(root/'mode').read_text()
prompt=sys.stdin.read()
role='FOLLOW' if any(a.endswith('report.json') for a in sys.argv) else 'PROVE' if any(a.endswith('proof.json') for a in sys.argv) else 'BUILD'
with (root/'calls').open('a') as f:
    print(json.dumps([role,sys.argv,str(Path.cwd()),prompt]),file=f)
if mode=='pause':
    time.sleep(.2)
if mode=='exit':
    sys.exit(1)
print(json.dumps(dict(type='item.completed',item=dict(type='command_execution',exit_code=2 if mode=='error' else 0,status='completed'))))
if role=='FOLLOW':
    complete=mode=='complete' or (root/'demo-frontend'/'delivered').exists()
    text=json.dumps(dict(summary='限制已生效' if complete else '入口缺少限制',verdict='complete' if complete else 'incomplete',
                         evidence=[] if mode=='empty' else ['policy.check'],validation='local',done=[1],next='无' if complete else '增加入口检查',blocker='缺少依赖' if mode=='blocked' else ''))
elif role=='PROVE':
    text=json.dumps(dict(summary='检查结果',checks=[dict(name='上限',result='failed' if mode=='fail-proof' else 'passed',evidence='已拦截')]))
else:
    Path('delivered').write_text('ok')
    text='补全检查'
print(json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=text))))
''')
        exe.chmod(0o700)
        for name,val in [('CODEX',exe),('HOME',self.root),('working_dir',lambda v:self.root/Path(v).name)]:
            mocked=patch('factory.'+name,val)
            mocked.start()
            self.addCleanup(mocked.stop)

    def run_follow(self,mode='gap',develop=False):
        (self.root/'mode').write_text(mode)
        self.app.change(dict(action='start',role='FOLLOW',id=self.key,followMode='develop' if develop else 'inspect',
                             targetIds=['0','1']))

    def result(self):
        end=time.monotonic()+6
        while time.monotonic()<end:
            t=self.app.snapshot()['tickets'][0]
            if not t['running']:
                return t
            time.sleep(.025)
        self.fail('worker did not finish')

    def test_read_only_result_is_not_delivery(self):
        self.run_follow()
        t=self.result()
        self.assertEqual((t['stage'],t['status']),('build','unfinished'))
        self.assertTrue(t['brief'].startswith('未做完。'))
        self.assertEqual([r['role'] for r in t['runs']],['FOLLOW'])
        self.assertFalse(t['runs'][0]['write'])
        self.assertEqual([p['id'] for p in t['followProjects']],['0','1'])

    def test_complete_stops_before_writes_and_waits_for_user(self):
        self.run_follow('complete',True)
        t=self.result()
        self.assertEqual((t['stage'],len(t['runs'])),('confirm',1))
        self.assertTrue(t['brief'].startswith('已做完。'))
        self.assertFalse(t.get('accepted'))
        self.assertFalse((self.root/'demo-frontend'/'delivered').exists())

    def test_confirmed_gap_builds_once_then_independent_check_then_reports(self):
        self.run_follow('gap',True)
        t=self.result()
        calls=[json.loads(line) for line in (self.root/'calls').read_text().splitlines()]
        self.assertEqual([c[0] for c in calls],['FOLLOW','BUILD','PROVE','FOLLOW'])
        self.assertEqual([r['write'] for r in t['runs']],[False,True,False,False])
        self.assertEqual(calls[1][2],str(self.root/'demo-frontend'))
        args=calls[1][1]
        self.assertEqual(args[args.index('--add-dir')+1],str(self.root/'demo_backend'))
        self.assertIn('增加入口检查',calls[1][3])
        self.assertNotEqual(calls[2][2],calls[1][2])
        self.assertIn(str(self.root/'demo_backend'),calls[2][3])
        self.assertEqual((t['stage'],t['report']['verdict'],t['verification']['result']),('confirm','complete','passed'))
        self.assertIn('已拦截',t['proof'])

    def test_no_automatic_write_on_unsuccessful_tool_or_missing_evidence(self):
        for mode in ('error','empty','blocked'):
            with self.subTest(mode=mode):
                self.run_follow(mode,True)
                t=self.result()
                self.assertEqual(t['status'],'blocked')
                self.assertTrue(t['report']['blocker'])
                self.assertFalse(any(r['write'] for r in t['runs']))

    def test_failed_recheck_does_not_show_previous_success(self):
        self.run_follow('complete')
        self.result()
        self.run_follow('exit')
        t=self.result()
        self.assertEqual(t['status'],'blocked')
        self.assertNotIn('report',t)
        self.assertNotIn('已做完',t['brief'])

    def test_failed_proof_keeps_concrete_failure(self):
        self.run_follow('fail-proof',True)
        t=self.result()
        self.assertEqual([r['role'] for r in t['runs']],['FOLLOW','BUILD','PROVE'])
        self.assertEqual((t['stage'],t['status'],t['verification']['result']),('build','blocked','failed'))

    def test_scope_binding_must_match_before_and_after_check(self):
        with self.assertRaisesRegex(ValueError,'项目范围'):
            self.app.change(dict(action='start',role='FOLLOW',followMode='develop',targetIds=['0','2'],id=self.key))
        self.run_follow('pause',True)
        self.app.projects.pop(1)
        t=self.result()
        self.assertEqual(len(t['runs']),1)
        self.assertIn('范围已变化',t['report']['blocker'])

    def test_edited_ask_does_not_inherit_write_permission(self):
        self.run_follow('pause',True)
        self.app.change(dict(action='edit',id=self.key,ask='处理另一单'))
        t=self.result()
        self.assertEqual(len(t['runs']),1)
        self.assertIn('暂停接手',t['report']['blocker'])

    def test_recover_later_public_handoff_only(self):
        uid='00000000-0000-4000-8000-000000000001'
        path=self.root/'.gemini/antigravity-cli/brain'/uid/'.system_generated/logs/transcript.jsonl'
        path.parent.mkdir(parents=True)
        path.write_text('\n'.join(json.dumps(dict(type=kind,content=msg,tool_calls=calls)) for kind,msg,calls in [
            ('PLANNER_RESPONSE','流量上限检查已交付',[]),
            ('PLANNER_RESPONSE','流量上限检查调用',[{}]),
            ('USER_INPUT','流量上限检查用户问题',[]),
            ('PLANNER_RESPONSE','另一单完成',[])]))
        with patch.object(monitor,'HOME',self.root):
            self.assertEqual(followup.related_updates(dict(title='流量上限检查'),[dict(src='AGY',uid=uid)]),
                             ['流量上限检查已交付'])


    def test_codex_public_followup_is_limited_to_matching_replies_after_request(self):
        uid='00000000-0000-4000-8000-000000000001'
        turns={uid:[(1,'流量上限检查旧版本'),(4,'流量上限检查已交付'),(5,'完成另一单')]}
        notes=followup.related_updates(dict(title='流量上限检查'),
                [dict(src='Codex',uid=uid+'~2',conversation=uid,start=2)],turns)
        self.assertEqual(notes,['流量上限检查已交付'])

    def test_stop_prevents_development(self):
        self.run_follow('pause',True)
        self.app.change(dict(action='stop',id=self.key))
        t=self.result()
        self.assertEqual([r['state'] for r in t['runs']],['stopped'])
        self.assertFalse(t.get('report'))

    def test_no_project_and_pending_choice_are_read_only(self):
        self.app.projects=[]
        with self.assertRaisesRegex(ValueError,'项目范围'):
            self.run_follow('gap',True)
        self.app.change(dict(action='edit',id=self.key,stage='decide',risk='设计',decision='选择规则'))
        with self.assertRaisesRegex(ValueError,'待处理'):
            self.run_follow('gap',True)
