import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import factory
import monitor
import topics
import workflow


def turn(n,request,forge=(),confirmed=False):
    return dict(step=n,at=100+n,updated=101+n,ask=request,reply='交付 '+request,
                forge=list(forge),confirmed=confirmed,children=[])


def group(steps,title,forge=(),previous=-1):
    return dict(session=0,steps=steps,title=title,project='Demo',summary='进度 '+title,
                previous=previous,forge=list(forge))


class Topics(unittest.TestCase):
    def setUp(self):
        self.turns=[turn(0,'印度放量',['21-release']),turn(5,'检查扫描',['22-query']),
                    turn(9,'印度进度如何'),turn(12,'启动崩溃',['23-crash'])]
        self.source=monitor.session('AGY','abcde','',130,{'reply':'已交付','user_at':112},'idle')
        cards=[self.source]
        for t in self.turns:
            for name in t['forge']:
                cards.append(monitor.session('Forge',name,'',t['updated'],{},'merged',parent='abcde'))
        cards.append(monitor.session('Pi','worker','',111,{},'idle',parent='22-query'))
        self.raw=dict(agy_turns={'abcde':self.turns},cards=cards,procs=[],warnings=[],at=140)
        self.jobs=topics.inputs(self.raw,{})
        self.output=[group([0,9],'印度放量',['21-release']),group([5],'优化扫描',['22-query']),
                     group([12],'修复崩溃',['23-crash'])]
        self.data=dict(tickets={'AGY:abcde':dict(accepted=135,stage='complete',runs=[])},links={})
        self.index=topics.merge(self.jobs,self.output,{},self.data['tickets'])

    def view(self):
        return factory.compose(topics.project(copy.deepcopy(self.raw),self.index),self.data)

    def test_three_goals_one_conversation_one_receipt(self):
        v=self.view()
        by_title={t['title']:t for t in v['tickets']}
        self.assertEqual(len(by_title),3)
        self.assertEqual(by_title['修复崩溃']['id'],'AGY:abcde')
        self.assertEqual(by_title['修复崩溃']['stage'],'complete')
        self.assertEqual(by_title['印度放量']['stage'],'confirm')
        self.assertEqual(by_title['印度放量']['steer'],'印度进度如何')
        self.assertEqual(set(by_title['优化扫描']['sessions']),{'AGY:abcde~5','Forge:22-query','Pi:worker'})
        self.assertEqual(by_title['优化扫描']['updated'],111)
        self.assertNotIn('agy_turns',v)
        self.assertFalse(workflow.sync(self.data,v))
        self.assertEqual({v['sessions'][t['id']]['conversation'] for t in v['tickets']},{'abcde'})
        with tempfile.TemporaryDirectory() as folder:
            f=factory.Factory(folder)
            with patch('factory.subprocess.run') as run,patch('factory.Path.is_file',return_value=True):
                run.return_value.returncode=0
                f.open_thread(v['sessions']['AGY:abcde~5'])
                script=next(Path(folder).glob('*.command')).read_text()
                self.assertIn('--conversation abcde',script)
                self.assertNotIn('abcde~',script)

    def test_one_message_can_have_two_tasks_but_each_child_one_owner(self):
        self.turns[0]['forge'].append('24-guard')
        self.output.append(group([0],'启动保护',['24-guard']))
        self.index=topics.merge(topics.inputs(self.raw,{}),self.output,{},self.data['tickets'])
        self.raw['cards'].append(monitor.session('Forge','24-guard','',101,{},'merged',parent='abcde'))
        v=self.view()
        self.assertEqual(len(v['tickets']),4)
        self.assertEqual([t['title'] for t in v['tickets'] if 'Forge:24-guard' in t['sessions']],['启动保护'])
        self.assertEqual([t['title'] for t in v['tickets'] if 'Forge:21-release' in t['sessions']],['印度放量'])

    def test_incremental_followup_and_only_current_task_waits(self):
        self.assertFalse(topics.inputs(self.raw,self.index))
        self.turns.append(turn(40,'扫描的结果呢'))
        self.source.update(status='wait',request='怎么选？',user_at=140,updated=141,pids=[77])
        jobs=topics.inputs(self.raw,self.index)
        self.assertEqual([r['step'] for r in jobs['abcde']['turns']],[40])
        self.index=topics.merge(jobs,[group([40],'追问',previous=5)],self.index,self.data['tickets'])
        self.raw['procs']=[dict(pid=77,tasks=['AGY:abcde'])]
        v=self.view()
        self.assertEqual(v['procs'][0]['tasks'],['AGY:abcde~5'])
        self.assertEqual([t['title'] for t in v['tickets'] if t['stage']=='decide'],['优化扫描'])
        self.assertFalse(workflow.sync(self.data,v))
        self.assertEqual(self.data['tickets']['AGY:abcde']['accepted'],135)
        self.source.update(status='idle',request='',confirmed_at=155,user_at=155)
        self.turns.append(turn(55,'确认',confirmed=True))
        self.assertFalse(topics.inputs(self.raw,self.index))
        self.assertTrue(workflow.sync(self.data,self.view()))
        self.assertEqual(self.data['tickets']['AGY:abcde~5']['accepted'],155)
        self.assertNotIn('AGY:abcde~0',self.data['tickets'])

    def test_untrusted_classification_never_moves_foreign_or_omitted_work(self):
        bad=[self.output[:-1],self.output+[group([99],'无效')],self.output+[group([0],'重复',['21-release'])],
             [group([0,9],'甲',['22-query']),group([5,12],'乙',['21-release','23-crash'])],
             [group([0,5,9,12],'甲',previous=44)]]
        for items in bad:
            with self.assertRaises(ValueError):
                topics.merge(self.jobs,items,{},{})

    def test_cached_jobs_dont_recur_and_new_goal_does_not_reopen_last_one(self):
        with tempfile.TemporaryDirectory() as folder:
            organizer=topics.Organizer(Path(folder),'fake')
            with patch('topics.classify',return_value=self.output) as cli:
                organizer.run(self.jobs,self.data['tickets'])
                self.assertEqual(cli.call_count,1)
                reloaded=topics.Organizer(Path(folder),'fake')
                self.assertFalse(topics.inputs(self.raw,reloaded.index))
                self.turns.append(turn(50,'新任务'))
                self.source.update(user_at=150,updated=151)
                view=factory.compose(reloaded.apply(copy.deepcopy(self.raw),self.data),self.data)
                self.assertFalse(workflow.sync(self.data,view))
                self.assertEqual(self.data['tickets']['AGY:abcde']['accepted'],135)
                self.assertEqual(cli.call_count,1)
