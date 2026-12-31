import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import factory
import monitor
import signals
import workflow


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app=factory.Factory(self.tmp.name)
        self.file=Path(self.tmp.name)/'events.jsonl'
        self.i=1700000000

    def event(self,kind,entry='response_item',**data):
        self.i+=1
        payload=dict(type=kind,**data)
        with self.file.open('a') as f:
            print(json.dumps(dict(timestamp=self.i,type=entry,payload=payload)),file=f)

    def say(self,who,text):
        self.event('message',role=who,content=[dict(type='text',text=text)])

    def turn(self,task,answer):
        self.event('task_started','event_msg')
        self.say('user',task)
        self.event('task_complete','event_msg',last_agent_message=answer)

    def card(self,uid='main',parent=''):
        info=monitor.codex_log(self.file)
        return monitor.session('Codex',uid,'',int(factory.CLOCK()),info,info.get('status'),parent=parent)

    def refresh(self,*cards):
        with patch('factory.mon.scan',return_value=dict(cards=list(cards),procs=[],warnings=[],at=self.i)):
            self.app.refresh()
        return self.app.snapshot()['tickets'][0]

    def test_confirmation_from_actual_user_reopens_for_new_request(self):
        self.turn('检查测试入口','已验证，测试正常。')
        t=self.refresh(self.card())
        self.assertEqual(t['stage'],'confirm')
        self.turn('确认。','收到')
        t=self.refresh(self.card())
        self.assertEqual(t['stage'],'complete')
        self.assertEqual(t['acceptedVia'],'chat')
        self.assertIn('检查测试入口',t['title'])
        self.assertFalse(t['archived'])
        self.app=factory.Factory(self.tmp.name)
        self.assertEqual(self.refresh(self.card())['stage'],'complete')
        self.event('task_started','event_msg')
        self.say('user','请开始新的工作')
        self.assertEqual(self.refresh(self.card())['stage'],'build')
        self.event('task_complete','event_msg',last_agent_message='交付第二份结果')
        self.assertEqual(self.refresh(self.card())['stage'],'confirm')

    def test_signoff_does_not_need_reply_from_model(self):
        self.turn('检查任务','已完成')
        self.event('task_started','event_msg')
        self.say('user','确认')
        self.assertEqual(self.refresh(self.card())['stage'],'complete')
        self.say('user','还有一处需要修改')
        self.assertEqual(self.refresh(self.card())['stage'],'build')

    def test_board_completion_no_manual_work_and_no_faked_pass(self):
        self.turn('写一段说明','已写好')
        t=self.refresh(self.card())
        self.app.change(dict(action='accept',id=t['id']))
        t=self.refresh(self.card())
        self.assertEqual((t['stage'],t['acceptedVia'],t['proof']),('complete','board',[]))
        self.assertFalse(t['archived'])
        self.assertEqual(self.app.data.get('streak',0),0)
        self.app.change(dict(action='reopen',id=t['id']))
        self.assertEqual(self.refresh(self.card())['stage'],'confirm')

    def test_no_accidental_signoff(self):
        for s in ('确认一下价格','我不确认','确认，然后继续改','没确认','好的','同意','继续','确认付款','他说确认','确认是否有问题？'):
            self.assertFalse(signals.confirmed(s),s)
        for s in ('确认','确认完成！','验收通过','已确认','可以结单'):
            self.assertTrue(signals.confirmed(s),s)
        self.turn('帮我做一项修改','请确认是否可以继续部署？')
        self.assertEqual(self.refresh(self.card())['stage'],'decide')
        self.turn('确认','已处理')
        self.assertEqual(self.refresh(self.card())['stage'],'confirm')

    def test_board_help_is_a_delivery_not_a_request(self):
        # Regression from the actual handoff. An incorrect wait also swallowed 确认.
        self.turn('增加高亮和会话跳转',
                  '喵~ 已经改好了。\n- **等我决定**用橙色边框高亮，点击直达需要你操作的会话。')
        t=self.refresh(self.card())
        self.assertEqual((t['stage'], t['actionSession'], t['requests']), ('confirm', '', []))
        self.turn('确认','收到')
        self.assertEqual(self.refresh(self.card())['stage'],'complete')

    def test_mentions_of_user_actions_are_not_prompts(self):
        for message in (
            '高亮需要你选择的卡片，点击可以跳转。',
            '当需要你操作时，会在侧栏提醒。',
            '打开后可以看见「等待授权」和「等待用户输入」两种状态。',
            '回复中写了“请在浏览器中点击允许后继续”。',
            '修复了 \x60需要用户操作\x60 状态残留。',
            '例如：请确认是否可以继续部署？',
            '提示文案改成了“请登录后继续”。',
            '已解决，无需你操作。',
        ):
            with self.subTest(message=message):
                self.assertEqual(signals.question(message), '')

    def test_direct_prompts_survive_descriptions_and_styled_buttons(self):
        for message in (
            '还有一步需要你操作，请在浏览器中点击“允许”。',
            '请点「同意」继续。',
            '需要你提供的是本次任务的目标项目。',
            '请确认是否可以继续部署？',
            '当前等待授权。',
            '本次只差登录。**请扫码**后继续。',
            'Please choose an option to continue.',
        ):
            with self.subTest(message=message):
                self.assertTrue(signals.question(message))
        self.assertIn('请登录',signals.question('需要你操作的会话会高亮。请登录后继续。'))

    def test_real_child_request_takes_priority_over_parent_description(self):
        self.turn('完善看板','看板会显示需要你操作的会话。')
        parent=self.card()
        child=monitor.session('AGY','subtask','',self.i,{},'wait',parent='main')
        t=self.refresh(parent,child)
        self.assertEqual((t['stage'],t['actionSession'],len(t['requests'])),('decide','AGY:subtask',1))
        child=monitor.session('AGY','subtask','',self.i,{'reply':'已处理'},'idle',parent='main')
        self.assertEqual(self.refresh(parent,child)['stage'],'confirm')

    def test_wait_in_specific_child_then_answer(self):
        root=monitor.session('Codex','top','',self.i,{'reply':'已交付'},'idle')
        self.event('task_started','event_msg')
        self.event('function_call',name='request_user_input_async',arguments=json.dumps(
            dict(questions=[dict(title='选择蓝色还是绿色？')])),call_id='call')
        self.event('function_call_output',call_id='call',output='{"accepted":true}')
        t=self.refresh(root,self.card('child','top'))
        self.assertEqual((t['stage'],t['actionSession']),('decide','Codex:child'))
        self.assertIn('蓝色',t['brief'])
        with self.assertRaises(ValueError):
            self.app.change(dict(action='accept',id=t['id']))
        self.say('user','<send_user_message_question_reply>[{"answer":"确认"}]</send_user_message_question_reply>')
        t=self.refresh(root,self.card('child','top'))
        self.assertEqual((t['stage'],t['actionSession']),('build',''))
        self.event('task_complete','event_msg',last_agent_message='使用蓝色')
        self.assertEqual(self.refresh(root,self.card('child','top'))['stage'],'confirm')

    def test_approval_is_not_completion(self):
        self.event('task_started','event_msg')
        self.event('exec_approval_request','event_msg',call_id='x')
        self.assertEqual(self.refresh(self.card())['status'],'wait')
        self.event('exec_command_end','event_msg',call_id='x')
        self.assertEqual(self.refresh(self.card())['status'],'busy')
        self.assertFalse(signals.question('不需要你操作，不用你选择。'))
        self.assertTrue(signals.question('请在浏览器中点击允许后继续。'))

    def test_agy_and_pi_confirmation(self):
        for source in ('AGY','Pi'):
            with self.subTest(source=source):
                rows=[]
                for text in ('请验证功能','确认完成'):
                    if source=='AGY':
                        rows.extend([dict(type='USER_INPUT',created_at=self.i,content='<USER_REQUEST>'+text+'</USER_REQUEST>'),
                                     dict(type='PLANNER_RESPONSE',content='已完成')])
                    else:
                        rows.extend([dict(type='message',timestamp=self.i,message=dict(role='user',content=text)),
                                     dict(type='message',timestamp=self.i,message=dict(role='assistant',content='已完成',stopReason='stop'))])
                    self.i+=1
                self.file.write_text(''.join(json.dumps(x)+'\n' for x in rows))
                out=(monitor.agy_log if source=='AGY' else monitor.pi_log)(self.file)
                self.assertEqual(out.get('confirmed_at'),self.i-1)
                self.assertIn('验证功能',out['ask'])

    def test_proof_must_be_independent(self):
        report={'summary':'通过','checks':[{'name':'正常路径','result':'passed','evidence':'实际返回 200'}]}
        for tools,want in [(0,'unchecked'),(1,'passed')]:
            self.assertEqual(workflow.proof_report(report,[],tools,monitor.clean)['result'],want)
        report['checks'][0]['result']='failed'
        self.assertEqual(workflow.proof_report(report,[],1,monitor.clean)['result'],'failed')
        report['checks'][0]['result']='passed'
        self.assertEqual(workflow.proof_report(report,[['a',False],['b',False]],1,monitor.clean)['result'],'unchecked')

    def test_terminal_focus_uses_matching_live_lock_only(self):
        c=dict(src='AGY',id='AGY:x',uid='00000000-0000-4000-8000-000000000002',pids=[24])
        with patch('monitor.lock_map',return_value={c['uid']:[24]}),patch('monitor.command',side_effect=['ttys008','focused']) as cmd:
            self.assertTrue(self.app.open_thread(c)['focused'])
            self.assertEqual(cmd.call_args.args[-1],'/dev/ttys008')

    def test_no_conversation_can_be_closed_by_bot_text(self):
        self.turn('测试流程','确认完成')
        self.assertEqual(self.refresh(self.card())['stage'],'confirm')
        self.turn('确认完成','确认完成')
        t=self.refresh(self.card())
        self.app.change(dict(action='reopen',id=t['id']))
        self.assertEqual(self.refresh(self.card())['stage'],'confirm')



class Dispatch(unittest.TestCase):
    def test_intake_only_allows_known_directories(self):
        import projects
        project={'id':'known','name':'example','cwd':'~/Projects/example'}
        record={}
        projects.resolve(record,'T-test',dict(project='/private/unknown',candidates=['unknown','known']),[project])
        self.assertTrue(record['needsProject'])
        self.assertEqual(record['candidates'],['known'])
        self.assertNotIn('cwd',record)
        projects.resolve(record,'T-test',dict(title='整理需求',priority=1,checks=['核对输出'],project='known'),[project])
        self.assertEqual((record['project'],record['cwd'],record['stage']),('example','~/Projects/example','plan'))
        self.assertEqual(record['checks'],[['核对输出',False]])

    def test_choice_when_intake_is_not_available(self):
        with tempfile.TemporaryDirectory() as tmp,patch('factory.CODEX',Path(tmp)/'missing'):
            a=factory.Factory(tmp)
            a.projects=[dict(name='Test',id='test',cwd='~/Projects/test')]
            k=a.change(dict(action='intake',ask='测试新建入口'))['id']
            t=a.snapshot()['tickets'][0]
            self.assertEqual((t['stage'],t['status']),('decide','choose'))
            a.change(dict(action='assign',id=k,projectId='test'))
            t=a.snapshot()['tickets'][0]
            self.assertEqual((t['stage'],t['cwd']),('plan','~/Projects/test'))

    def test_independent_proof_is_only_for_managed_build(self):
        with tempfile.TemporaryDirectory() as tmp,patch('factory.working_dir',return_value=Path(tmp)):
            script=Path(tmp)/'codex'
            script.write_text('#!/usr/bin/env python3\n'+"""
import json,sys
sys.stdin.read()
kind='PROVE' if any(x.endswith('proof.json') for x in sys.argv) else 'BUILD'
if kind=='PROVE':
    print(json.dumps(dict(type='item.completed',item=dict(type='command_execution',status='completed'))))
    text=json.dumps(dict(summary='checked',checks=[dict(name='observed',result='passed',evidence='returned 200')]))
else:
    text='implemented'
print(json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=text))))
""")
            script.chmod(0o700)
            with patch('factory.CODEX',script):
                a=factory.Factory(tmp)
                k=a.change(dict(action='new',title='test'))['id']
                a.change(dict(action='start',id=k,role='BUILD'))
                for i in range(120):
                    t=a.snapshot()['tickets'][0]
                    if not t['running']:
                        break
                    factory.time.sleep(.05)
                self.assertEqual([r['role'] for r in t['runs']],['BUILD','PROVE'])
                self.assertNotEqual(t['runs'][0]['pid'],t['runs'][1]['pid'])
                self.assertEqual((t['stage'],t['done']),('confirm',1))
                self.assertIn('returned 200',t['proof'])
