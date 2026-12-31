import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import factory
import monitor
import topics
import workflow


def message(step,ask):
    return dict(step=step,at=step,updated=step+1,ask=ask,reply='交付 '+ask,
                forge=[],children=[],confirmed=False)


def group(chat,step,title):
    return dict(session=chat,previous=-1,steps=[step],title=title,project='Demo',summary=title+'交付',forge=[])


class CrossTopics(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.app=factory.Factory(self.path)
        self.agy=monitor.session('AGY','alpha','',110,{'reply':'修复','user_at':100},'idle')
        self.codex=monitor.session('Codex','bravo','',150,{'reply':'复核','user_at':140},'idle')
        self.worker=monitor.session('Codex','worker','',133,{},'idle',parent='sub')
        self.worker['_previous_parent']='bravo'
        older=message(120,'打包脚本')
        older['children']=['worker']
        self.raw=dict(cards=[self.agy,self.codex,self.worker],procs=[],warnings=[],at=165,
                      agy_turns={'alpha':[message(100,'定位投放下降')]},
                      codex_turns={'bravo':[older,message(140,'复核之前的投放下降归因')]})
        self.jobs=topics.inputs(self.raw,{})
        self.output=[group(0,100,'投放下滑'),group(1,120,'打包'),group(1,140,'复核投放下滑')]
        self.index=topics.merge(self.jobs,self.output,{},self.app.data['tickets'])
        self.catalog=topics.catalog(self.raw,self.index)
        self.clusters=[dict(members=[0,2],reason='明确复核上次投放下滑的原因')]
        self.joined=topics.combine(self.index,self.catalog,self.clusters)

    def render(self):
        self.app.raw=topics.project(copy.deepcopy(self.raw),self.joined)
        return self.app.snapshot()

    def test_two_sources_one_delivery_but_sibling_retains_worker(self):
        v=self.render()
        self.assertEqual(len(v['tickets']),2)
        tasks={t['id']:t for t in v['tickets']}
        self.assertEqual(tasks['AGY:alpha']['agents'],['AGY','Codex'])
        self.assertEqual(tasks['AGY:alpha']['brief'],'复核投放下滑交付')
        self.assertEqual(tasks['Codex:bravo']['sessions'],['Codex:bravo','Codex:worker'])
        self.assertEqual(tasks['AGY:alpha']['sessions'],['AGY:alpha','Codex:bravo~140'])
        self.assertNotIn('codex_turns',v)
        self.codex.update(status='wait',request='请选择')
        v=self.render()
        self.assertEqual([(t['id'],t['actionSession']) for t in v['tickets'] if t['stage']=='decide'],
                         [('AGY:alpha','Codex:bravo~140')])

    def test_unlink_persists_and_does_not_clear_receipt(self):
        self.render()
        self.app.change(dict(action='accept',id='AGY:alpha'))
        self.app.change(dict(action='detach',id='AGY:alpha',session='Codex:bravo~140'))
        self.app=factory.Factory(self.path)
        v=self.render()
        self.assertEqual(len(v['tickets']),3)
        self.assertEqual([t['id'] for t in v['tickets'] if t.get('accepted')],['AGY:alpha'])
        self.assertNotIn('matchReason',v['sessions']['Codex:bravo~140'])

    def test_protected_and_invalid_groups(self):
        existing={'AGY:alpha','Codex:bravo~140'}
        protected=topics.combine(self.index,self.catalog,self.clusters,existing)
        self.assertFalse(any(g.get('sameAs') for groups in protected.values() for g in groups))
        for members in ([0,0],[0,5],[1,2],[-1,2]):
            with self.assertRaises(ValueError):
                topics.combine(self.index,self.catalog,[dict(members=members,reason='invalid')])
        self.assertFalse(topics.inputs(self.raw,{},['Codex:bravo','AGY:alpha']))
        self.assertFalse(any(g.get('sameAs') for groups in self.index.values() for g in groups))

    def test_codex_automatic_confirmation_and_original_deep_link(self):
        self.codex.update(confirmed_at=160,user_at=160)
        self.raw['codex_turns']['bravo'].append(dict(message(160,'确认'),confirmed=True))
        with patch('factory.subprocess.run') as opened,patch('factory.re.fullmatch',return_value=True):
            opened.return_value.returncode=0
            view=self.render()
            self.app.change(dict(action='open',id='Codex:bravo~140'))
            self.assertEqual(opened.call_args.args[0][-1],'codex://threads/bravo')
        self.assertTrue(workflow.sync(self.app.data,view))
        self.assertEqual(list(self.app.data['tickets']),['AGY:alpha'])
        self.assertEqual(self.app.data['tickets']['AGY:alpha']['receiptSession'],'Codex:bravo~140')

    def test_organizer_separate_passes_and_no_infinite_polling(self):
        o=topics.Organizer(self.path,'fake')
        with patch('topics.classify',side_effect=[self.output,self.clusters]) as cli:
            o.run(self.jobs,{})
            self.assertFalse(topics.inputs(self.raw,o.index))
            o.run({}, {}, topics.catalog(self.raw,o.index))
            self.assertEqual(cli.call_count,2)
            reloaded=topics.Organizer(self.path,'fake')
            self.assertEqual(reloaded.index,self.joined)
            self.assertFalse(any(c['fresh'] for c in topics.catalog(self.raw,reloaded.index).values()))
            self.assertEqual(len(o.apply(copy.deepcopy(self.raw),self.app.data)['matches']),1)

    def test_codex_history_keeps_only_user_requests_and_final_messages(self):
        p=self.path/'rollout.jsonl'
        def emit(typ,kind,at,**kw):
            with p.open('a') as f:
                print(json.dumps(dict(type=typ,timestamp=at,payload=dict(type=kind,**kw))),file=f)
        emit('event_msg','task_started',100)
        emit('response_item','message',100,role='user',content='原始请求')
        emit('event_msg','user_message',100,message='原始请求')
        emit('response_item','message',101,role='assistant',phase='commentary',content='进行中')
        emit('response_item','function_call_output',102,output='SECRET')
        emit('response_item','reasoning',102,content='SECRET')
        emit('event_msg','task_complete',103,last_agent_message='交付结果')
        before=monitor.codex_log(p)
        emit('event_msg','task_started',120)
        emit('response_item','message',121,role='user',content='另一个需求')
        emit('response_item','message',122,role='assistant',phase='final_answer',content='另一次交付')
        after=monitor.codex_log(p)
        self.assertEqual([t['reply'] for t in after['turns']],['交付结果','另一次交付'])
        self.assertEqual(len(before['turns']),1)
        self.assertNotIn('SECRET',str(after))
        self.assertNotIn('进行中',str(after['turns']))
        monitor._cache.pop(('cursor',p),None)
        self.assertEqual(monitor.codex_log(p)['turns'],after['turns'])
