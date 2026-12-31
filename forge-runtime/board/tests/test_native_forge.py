import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import factory
import monitor


class NativeForge(unittest.TestCase):
    task = '123-fix-monitor'
    head = 'a' * 40

    def delivery(self, source='SYSTEM_MESSAGE', branch=None, root='/forge'):
        def report(branch, sha):
            message = f"task/{branch} updated **HEAD SHA**: \x60{sha}\x60"
            args = dict(Recipient='"owner"', Message=json.dumps(message))
            return dict(type='PLANNER_RESPONSE', tool_calls=[dict(name='send_message', args=args)])
        rows = [
            dict(type=source, step_index=0, content=f"{root}/tasks/{self.task}/spec.md task/{self.task}"),
            report(self.task, 'b' * 40), report(branch or self.task, self.head)
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'log.jsonl'
            path.write_text(''.join(json.dumps(row)+'\n' for row in rows))
            return monitor.agy_log(path).get('forge_delivery')

    def setUp(self):
        self.owner = monitor.session('AGY','owner','',200,{'start':200},'idle')
        self.worker = monitor.session('AGY','worker','',100,{},'blocked',parent='owner')
        self.worker['_forge_delivery'] = self.delivery()
        self.spec = monitor.session('Forge',self.task,'/tmp/project',90,{},'plan')
        self.spec.update(stage='plan',base='origin/main',head='')
        self.cards = [self.owner, self.worker, self.spec]
        self.cache = patch('monitor._cache', {})
        self.cache.start()
        self.addCleanup(self.cache.stop)

    def test_only_exact_dispatch_and_latest_report_count(self):
        self.assertEqual(self.delivery(), (self.task, self.head, 'owner'))
        self.assertIsNone(self.delivery(source='USER_INPUT'))
        self.assertIsNone(self.delivery(branch=self.task+'-other'))

    def test_packaged_runtime_recognizes_its_own_task_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()/'code checkout'/'forge-runtime'
            with patch('monitor.forge_home',return_value=root):
                self.assertEqual(self.delivery(root=root),(self.task,self.head,'owner'))
                self.assertIsNone(self.delivery(root=root,branch=self.task+'-other'))
                self.assertIsNone(self.delivery(root='/unrelated/forge-runtime'))

    def test_handoff_survives_later_request_without_changing_receipt(self):
        with patch('monitor.processes',return_value=([],{},{})), patch('monitor.codex',return_value=[]), \
             patch('monitor.agy',return_value=self.cards[:2]), patch('monitor.forge',return_value=[self.spec]), \
             patch('monitor.other',return_value=[]), patch('monitor.git_evidence',return_value=('origin/main','')) as git:
            raw = monitor.scan()
            git.assert_called_once_with('/tmp/project', self.head, 'origin/main')
        self.assertNotIn('_forge_delivery',self.worker)
        self.assertEqual(self.spec['status'],'merged')
        self.assertEqual(self.spec['head'],self.head)
        ledger = dict(tickets={'AGY:owner':dict(accepted=300,acceptedVia='board')},links={})
        ticket, = factory.compose(raw,ledger)['tickets']
        self.assertCountEqual(ticket['sessions'],[c['id'] for c in self.cards])
        self.assertEqual((ticket['stage'],ticket['accepted']),('complete',300))
        ledger['tickets'][self.spec['id']] = dict(stage='complete',accepted=250,acceptedVia='board')
        view = factory.compose(raw,ledger)
        self.assertEqual(len(view['tickets']),1)
        self.assertEqual(view['sessions'][self.spec['id']]['accepted'],250)
        self.assertEqual(view['tickets'][0]['accepted'],300)
        self.assertEqual(self.worker['parent'],self.task)
        self.assertNotIn('accepted',self.spec)

    def test_owner_comes_from_creation_or_dispatch_not_mentions(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/'transcript.jsonl'
            path = json.dumps(str(monitor.forge_home()/'tasks'/self.task/'spec.md'))
            calls = [
                dict(name='read_file',args=dict(Path=path)),
                dict(name='write_file',args=dict(Path=path,Content='PRIVATE')),
                dict(name='write_file',args=dict(Path='/tmp/forge/tasks/321-other/spec.md')),
                dict(name='run_command',args=dict(CommandLine='echo ~/forge/bin/run 321-other')),
                dict(name='run_command',args=dict(CommandLine='bash ~/forge/bin/run 124-direct')),
                dict(name='run_command',args=dict(CommandLine='"~/forge/bin/batch --jobs 2 125-a 126-b"')),
            ]
            log.write_text(json.dumps(dict(type='PLANNER_RESPONSE',tool_calls=calls))+'\n')
            info = monitor.agy_log(log)
            self.assertEqual(info['forge_dispatch'],([self.task],['124-direct','125-a','126-b']))
            self.assertNotIn('PRIVATE',str(info))
            with log.open('a') as f:
                print(json.dumps(dict(type='USER_INPUT',content='<USER_REQUEST>看 321-other</USER_REQUEST>')),file=f)
            self.assertEqual(monitor.agy_log(log)['forge_dispatch'],info['forge_dispatch'])
            monitor._cache.clear()
            self.assertEqual(monitor.agy_log(log)['forge_dispatch'],info['forge_dispatch'])

    def test_parent_owns_every_stage_and_all_execution_sessions(self):
        self.worker.pop('_forge_delivery')
        self.worker['_forge_dispatch'] = ([self.task],[])
        reviewer = monitor.session('AGY','other','',190,{},'idle')
        reviewer['_forge_dispatch'] = ([],[self.task])
        pi = monitor.session('Pi','exec','',120,{},'idle',parent=self.task)
        cards = [*self.cards,reviewer,pi]
        monitor.link_forge_tasks(cards)
        self.assertEqual(self.spec['parent'],'owner')
        self.assertNotIn('_forge_dispatch',str(cards))
        raw = dict(cards=cards,procs=[],warnings=[],at=210)
        ledger = dict(tickets={self.spec['id']:dict(accepted=100)}, links={})
        for state, stage in [('plan','plan'),('busy','build'),('ready','verify'),('merged','merged'),('blocked','build')]:
            self.spec.update(status=state,stage=stage)
            view = factory.compose(raw,ledger)
            self.assertEqual({t['id'] for t in view['tickets']},{'AGY:owner','AGY:other'})
            parent = next(t for t in view['tickets'] if t['id']=='AGY:owner')
            self.assertIn(self.spec['id'],parent['sessions'])
            self.assertIn(pi['id'],parent['sessions'])
            self.assertEqual(bool(parent['busy']),state=='busy')
            self.assertNotIn('accepted',parent)
        pi.update(status='wait',request='请选择')
        parent = next(t for t in factory.compose(raw,ledger)['tickets'] if t['id']=='AGY:owner')
        self.assertEqual((parent['stage'],parent['actionSession']),('decide','Pi:exec'))

    def test_orphan_and_conflicting_claims_do_not_create_extra_tickets(self):
        rival = monitor.session('AGY','other','',190,{},'idle')
        self.owner['_forge_dispatch'] = rival['_forge_dispatch'] = ([self.task],[])
        self.spec.update(status='busy',stage='build')
        pi = monitor.session('Pi','exec','',120,{},'busy',parent=self.task)
        cards = [self.owner,self.spec,rival,pi]
        monitor.link_forge_tasks(cards)
        self.assertFalse(self.spec['parent'])
        ledger = dict(tickets={self.spec['id']:dict(stage='complete',accepted=140)},links={})
        raw = dict(cards=cards,procs=[],warnings=[],at=210)
        view = factory.compose(raw,ledger)
        self.assertEqual({t['id'] for t in view['tickets']},{'AGY:owner','AGY:other'})
        self.assertIn(self.spec['id'],view['sessions'])
        self.assertFalse(any(self.spec['id'] in t['sessions'] for t in view['tickets']))
        self.owner['_forge_dispatch'] = ([],[self.task])
        monitor.link_forge_tasks(cards)
        self.assertEqual(self.spec['parent'],'owner')
        ledger['links']['AGY:owner']='T-manual'
        ledger['tickets']['T-manual']=dict(stage='build',src='工单',status='busy')
        view = factory.compose(raw,ledger)
        self.assertIn(pi['id'],next(t for t in view['tickets'] if t['id']=='T-manual')['sessions'])

    def test_missing_or_different_target_branch_does_not_close_task(self):
        with patch('monitor.git_evidence',return_value=('origin/develop','')):
            self.assertFalse(monitor.link_agy_deliveries(self.cards))
        self.assertEqual(self.spec['stage'],'plan')
        self.assertEqual(self.worker['status'],'blocked')

    def test_no_grouping_for_live_work_or_ambiguous_ownership(self):
        for case in ('running','waiting','duplicate','wrong_recipient','no_owner'):
            with self.subTest(case=case), patch('monitor.git_evidence') as git:
                owner, worker, spec = [dict(c) for c in self.cards]
                cards = [owner,worker,spec]
                if case == 'running':
                    spec.update(stage='build',status='busy')
                elif case == 'waiting':
                    worker.update(status='wait')
                elif case == 'duplicate':
                    cards.append(dict(worker,uid='second',id='AGY:second'))
                elif case == 'wrong_recipient':
                    worker['_forge_delivery'] = (self.task,self.head,'someone-else')
                else:
                    cards.remove(owner)
                self.assertFalse(monitor.link_agy_deliveries(cards))
                git.assert_not_called()
