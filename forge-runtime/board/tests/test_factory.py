import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import monitor
import factory
from factory import Factory


def conversation(uid, parent='', status='idle'):
    return monitor.session('Codex', uid, str(Path.home()), int(time.time()), {}, status, 'session '+uid, parent)


class Project(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.app=Factory(self.folder)
        self.app.raw['cards']=[conversation('one'),conversation('child','one'),conversation('grandchild','child'),conversation('two')]
        self.key=self.app.change(dict(action='new',title='one task',stage='plan',checks=[['alpha',False]]))['id']

    def change(self,a,**kw):
        return self.app.change(dict(action=a,id=self.key,**kw))

    def card(self):
        return next(t for t in self.app.snapshot()['tickets'] if t['id']==self.key)

    def test_group_tree_no_double_count(self):
        self.change('attach',session='Codex:one')
        self.change('attach',session='Codex:two')
        self.assertEqual(len(self.card()['sessions']),4)
        self.assertEqual(len(self.app.snapshot()['tickets']),1)
        self.assertEqual(self.card()['done'],0)
        self.change('detach',session='Codex:one')
        self.assertEqual(len(self.card()['sessions']),1)
        self.assertEqual(len(self.app.snapshot()['tickets']),2)

    def test_agy_owner_status_wins_over_newer_idle_mirror(self):
        uid='12345678-1234-1234-1234-123456789abc'
        def rows(db,sql):
            owner=db.parent.name=='antigravity-cli'
            if sql.startswith('pragma'):
                return [{'name':'status'}]
            if db.parent.name=='antigravity-ide':
                return []
            return [dict(conversation_id=uid,title='a',app_data_dir='antigravity-cli',
                         status='CASCADE_RUN_STATUS_RUNNING' if owner else 'CASCADE_RUN_STATUS_IDLE',
                         step_count=402 if owner else 411,last_modified_time=int(time.time())-(40 if owner else 1))]
        with patch('monitor.rows',rows):
            sessions=list(monitor.agy(0,{}))
            self.assertEqual(len(sessions),1)
            self.assertEqual(sessions[0]['status'],'busy')
            self.assertEqual(sessions[0]['steps'],411)

    def test_ledger_durable_and_private(self):
        self.change('move',pri=0)
        self.change('error',reason='回归失败')
        app=Factory(self.folder)
        self.assertEqual(app.data['tickets'][self.key]['pri'],0)
        self.assertEqual(app.data['tickets'][self.key]['errors'][0]['reason'],'回归失败')
        self.assertEqual(app.path.stat().st_mode & 0o777,0o600)

    def test_bad_state_changes_do_not_mutate(self):
        for stage in ('merged','decide','invalid'):
            with self.assertRaises(ValueError):
                self.change('move',stage=stage,pri=0)
        self.assertEqual(self.card()['pri'],1)
        self.assertEqual(self.card()['stage'],'plan')
        self.change('move',stage='decide',risk='数据',decision='是否迁移')
        self.assertEqual(self.card()['status'],'decision')
        with self.assertRaises(ValueError):
            self.change('start',role='BUILD',cwd='~/Projects/agent-factory')
        self.change('move',stage='merged',merge='abcdef2')
        self.assertEqual(self.card()['proof'],['手工登记 · abcdef2'])

    def test_no_external_signal(self):
        with patch('factory.os.killpg') as kill:
            with self.assertRaises(ValueError):
                self.app.change(dict(action='stop',id='Codex:one'))
            kill.assert_not_called()

    def test_cli_argument_and_path_limits(self):
        for args in [dict(engine='user_shell'),dict(role='shell'),dict(cwd='/'),dict(cwd='~'),dict(engine='AGY',role='BUILD',write=True,cwd='~/Projects')]:
            with self.assertRaises(ValueError):
                self.change('start',**args)

    def test_two_verified_rounds_import_once(self):
        with self.assertRaises(ValueError):
            self.change('collect',value=True)
        for idx in range(2):
            self.key=self.app.change(dict(action='new',title='Task',checks=[['check',True]],evidence='录像',stage='verify'))['id']
            self.change('accept')
            with self.assertRaises(ValueError):
                self.change('accept')
        self.change('collect',value=True)
        inbox=self.app.inbox/'feedback.txt'
        inbox.write_text('test content')
        os.utime(inbox,(1,1))
        (self.app.inbox/'link.md').symlink_to(self.app.path)
        with patch('factory.mon.scan',return_value=self.app.raw):
            self.app.refresh()
            self.app.refresh()
            self.assertEqual(len(self.app.data['feedback']),1)
            self.change('reopen')
            self.change('error',reason='failure')
            self.assertEqual(self.app.data['streak'],0)

    def test_progress_is_not_guesswork(self):
        self.change('attach',session='Codex:one')
        self.app.data['tickets'][self.key]['report']=dict(summary='ok',done=[1],blocker='',next='')
        self.assertEqual(self.card()['done'],0)
        self.change('edit',checks=[['alpha',True]])
        self.assertEqual(self.card()['done'],1)

    def test_parser_does_not_read_reasoning_or_tools(self):
        f=self.folder/'log'
        f.write_text('\n'.join(json.dumps(x) for x in [
            dict(type='event_msg',payload=dict(type='task_started',turn_id='test')),
            dict(type='response_item',payload=dict(type='message',role='user',content=[dict(type='input_text',text='## My request:\n测试公开输入')])),
            dict(type='response_item',payload=dict(type='message',role='assistant',phase='commentary',content=[dict(type='output_text',text='reviewing')])),
            dict(type='response_item',payload=dict(type='reasoning',content=[dict(type='output_text',text='SECRET')])),
            dict(type='response_item',payload=dict(type='function_call_output',output='SECRET')),
        ])+'\n')
        result=monitor.codex_log(f)
        self.assertEqual(result['ask'],'测试公开输入')
        self.assertNotIn('SECRET',str(result))
        with f.open('a') as g:
            g.write('{"type":"event_msg","payload":{"type":"task_complete"}}\n')
        self.assertEqual(monitor.codex_log(f)['status'],'idle')
        self.assertNotIn('sensitive',monitor.clean('token=sensitive'))

    def test_stop_only_owned_group(self):
        # Local stand-in with the same event shape. No model, network or existing agent involved.
        exe=self.folder/'fake'
        exe.write_text('#!'+sys.executable+'\nimport json,time,sys\nsys.stdin.read()\nprint(json.dumps({"type":"thread.started","thread_id":"00000000-0000-0000-0000-000000000001"}),flush=True)\ntime.sleep(30)\n')
        exe.chmod(0o700)
        with patch('factory.CODEX',exe),patch('factory.working_dir',return_value=self.folder):
            with self.assertRaises(ValueError):
                self.change('stop')
            one=self.key
            self.change('start',task='A')
            self.change('start',task='B',parallel=True)
            two=self.app.change(dict(action='new',title='other'))['id']
            self.app.change(dict(action='start',id=two))
            try:
                self.assertEqual(self.card()['running'],2)
                self.change('stop')
                for _ in range(60):
                    if self.card()['running']==0:
                        break
                    time.sleep(.04)
                self.assertEqual(self.card()['status'],'stopped')
                self.assertEqual(self.card()['stage'],'plan')
                self.assertEqual(len(self.app.process),1)
                self.assertIsNone(next(iter(self.app.process.values())).poll())
            finally:
                self.app.change(dict(action='stop',id=two))
                for _ in range(60):
                    if not self.app.process:
                        break
                    time.sleep(.04)
                self.assertFalse(self.app.process)


if __name__=='__main__':
    unittest.main()
