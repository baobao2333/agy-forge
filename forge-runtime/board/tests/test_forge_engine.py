"""Real subprocess handoffs with a deterministic, local Forge protocol peer."""
import json
import os
from pathlib import Path
import subprocess
import time
import unittest
from unittest.mock import patch

import factory
import forge_engine
import test_autopilot

ORDER=r"""#!/usr/bin/env python3
from pathlib import Path
import json,sys,subprocess,time
root=Path(__file__).resolve().parents[1]
mode=(root.parent/'mode').read_text()
cmd=sys.argv[1]
def git(p,*args):
    subprocess.run(['git','-C',str(p),*args],capture_output=True,check=True)
def save():
    file.write_text(json.dumps(row))
if cmd=='prepare':
    data=json.load(sys.stdin)
    uid='order-'+data['request'][:12]
    file=root/uid
    row=dict(data,id=uid,phase='prepared')
    save()
else:
    uid=sys.argv[2]
    file=root/uid
    row=json.loads(file.read_text())
    if cmd=='run':
        with (root/'writers').open('a') as f:
            print(uid,file=f)
        row.update(phase='running')
        save()
        if mode=='slow-forge':
            time.sleep(15)
        if mode=='boom':
            row.update(phase='failed',summary='L1 失败')
        else:
            work=root/'worktrees'/uid
            git(row['repo'],'worktree','add','-q','-b','task/'+uid,str(work),row['base'])
            (work/'limit.py').write_text('cap=7 # '+uid+'\n')
            git(work,'commit','-qam','repair')
            head=subprocess.check_output(['git','-C',str(work),'rev-parse','HEAD']).decode().strip()
            row.update(worktree=str(work),head=head,phase='ready',round=1,summary='READY')
        save()
    elif mode=='swapped':
        row.update(ticket='other')
print(json.dumps(row))
"""

PLANNER="""elif schema=='forge_plan':
    if mode!='blind': tool()
    piece=dict(project=5 if mode=='outside' else 0,title='修订上限',spec='检查达到上限的情况',scope=['limit.py'],profile='diff')
    result=dict(state='already' if mode=='already' else 'execute',summary='已核实范围',checks=['触顶拦截'],slices=[piece,dict(piece,project=1)] if mode=='multi' else [piece])
"""


class ForgeBoard(unittest.TestCase):
    def setUp(self):
        fixture=test_autopilot.Autopilot()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture=fixture
        self.base=fixture.base
        self.app=fixture.app
        self.project=fixture.project
        self.root=fixture.base/'forge'
        (self.root/'bin').mkdir(parents=True)
        (self.root/'worktrees').mkdir()
        self.enterContext(patch.dict(os.environ,FORGE_HOME=str(self.root)))
        cli=self.root/'bin/order'
        cli.write_text(ORDER)
        cli.chmod(0o700)
        fixture.bin.write_text(test_autopilot.WORKER.replace("elif schema=='proof':",PLANNER+"elif schema=='proof':"))
        self.git('init','-q','-b','main')
        self.git('config','user.name','Board fixture')
        self.git('config','user.email','test@example.invalid')
        (self.project/'limit.py').write_text('cap=9\n')
        self.git('add','limit.py')
        self.git('commit','-qm','base')
        self.base_sha=self.git('rev-parse','HEAD')

    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.project),*args]).decode().strip()

    def run_order(self,mode='pass'):
        self.fixture.begin(mode)
        return self.fixture.wait()

    def test_handoffs_and_owner_receipt(self):
        t=self.run_order()
        self.assertEqual(t['stage'],'confirm',t['brief'])
        self.assertEqual([x['agent'] for x in t['pipeline']],['Codex','Codex','Pi · Forge','Codex'])
        self.assertEqual(self.fixture.roles(),['INTAKE','FRAME','BUILD','PROVE'])
        self.assertEqual(self.git('rev-parse','HEAD'),self.base_sha)
        self.assertFalse(self.git('status','--porcelain'))
        self.assertNotIn('accepted',t)
        self.assertEqual(t['cwd'],'~/demo')
        branch=t['pipeline'][2]
        self.assertEqual(branch['head'],self.git('rev-parse',branch['branch']))
        args=json.loads((self.base/'calls').read_text().splitlines()[-1])
        self.assertIn(branch['worktree'],args[-1])
        prompt=json.loads((self.base/'calls').read_text().splitlines()[1])[-1]
        self.assertIn('后续由 Forge 在本地隔离分支提交属于已授权的执行步骤',prompt)
        self.assertNotIn('外发、提交',prompt)
        self.fixture.act('accept')
        self.assertEqual(self.fixture.card()['stage'],'complete')

    def test_dirty_tree_requires_choice(self):
        (self.project/'wip').write_text('mine')
        self.assertEqual(self.run_order()['stage'],'decide')
        self.assertEqual(self.fixture.roles(),['INTAKE'])
        self.assertFalse((self.root/'writers').exists())

    def test_explicit_no_commit_keeps_local_execution(self):
        self.fixture.key=self.app.change(dict(action='intake',ask='修复上限，不要提交',autopilot=True))['id']
        self.assertEqual(self.fixture.wait()['stage'],'confirm')
        self.assertEqual(self.fixture.roles(),['INTAKE','BUILD','PROVE'])
        self.assertFalse((self.root/'writers').exists())

    def test_manual_route_and_duplicate_start(self):
        self.fixture.begin('slow-forge',auto=False)
        self.fixture.wait()
        self.fixture.act('start',engine='Forge',role='BUILD',projectId='demo')
        self.fixture.wait('BUILD')
        with self.assertRaises(ValueError):
            self.fixture.act('start',engine='Forge',role='BUILD',projectId='demo')
        for _ in range(100):
            if (self.root/'writers').exists():
                break
            time.sleep(.02)
        self.fixture.act('stop')
        self.assertEqual(self.fixture.wait()['runs'][-1]['state'],'stopped')
        self.assertEqual(len((self.root/'writers').read_text().splitlines()),1)
        self.assertNotIn('PROVE',self.fixture.roles())

    def test_two_project_ticket_has_one_verifier(self):
        self.fixture.begin('multi',auto=False)
        self.fixture.wait()
        other=self.base/'demo-backend'
        subprocess.run(['git','clone','--quiet',str(self.project),str(other)],check=True)
        for k,v in (('user.name','test'),('user.email','test@example.invalid')):
            subprocess.run(['git','-C',str(other),'config',k,v],check=True)
        self.app.projects[0]['name']='demo-frontend'
        self.app.projects.append(dict(id='back',name='demo-backend',cwd=str(other)))
        self.fixture.act('start',engine='Forge',role='BUILD')
        t=self.fixture.wait()
        self.assertEqual(t['stage'],'confirm',t['brief'])
        self.assertEqual(self.fixture.roles(),['INTAKE','FRAME','BUILD','BUILD','PROVE'])
        self.assertEqual(len(t['forgeDelivery']['receipts']),2)
        self.assertEqual(self.git('rev-parse','HEAD'),self.base_sha)
        args=json.loads((self.base/'calls').read_text().splitlines()[-1])
        for item in t['forgeDelivery']['receipts']:
            self.assertIn(item['worktree'],args[-1])

    def test_invalid_scopes_and_failed_gate_never_prove(self):
        for mode in ('outside','blind','swapped','boom'):
            with self.subTest(mode=mode):
                t=self.run_order(mode)
                self.assertEqual(t['stage'],'decide')
                self.assertNotIn('PROVE',self.fixture.roles())
                self.assertNotIn('accepted',t)

    def test_unchanged_project_goes_to_independent_verification(self):
        t=self.run_order('already')
        self.assertEqual(self.fixture.roles(),['INTAKE','FRAME','PROVE'])
        self.assertEqual(t['stage'],'confirm')
        self.assertFalse((self.root/'writers').exists())

    def test_drift_refuses_signoff(self):
        t=self.run_order()
        self.assertEqual(t['stage'],'confirm',t['brief'])
        (Path(t['pipeline'][2]['worktree'])/'limit.py').write_text('drift')
        with self.assertRaises(ValueError):
            self.fixture.act('accept')
        self.assertNotIn('accepted',self.fixture.card())

    def test_repair_is_bounded_and_keeps_unmerged_work(self):
        t=self.run_order('repair')
        self.assertEqual(t['stage'],'confirm',t['brief'])
        receipts=t['forgeDelivery']['receipts']
        self.assertEqual(len(receipts),2)
        self.assertEqual(receipts[1]['base'],receipts[0]['head'])
        self.assertEqual(self.git('rev-parse','HEAD'),self.base_sha)
        self.assertEqual(self.fixture.roles().count('PROVE'),2)

    def test_failed_repair_stops_for_decision(self):
        t=self.run_order('fail')
        self.assertEqual(t['stage'],'decide')
        self.assertEqual(self.fixture.roles().count('BUILD'),2)
        self.assertEqual(self.fixture.roles().count('PROVE'),2)
        self.assertFalse(t.get('accepted'))

    def test_recheck_uses_previous_branch(self):
        t=self.run_order()
        previous=t['forgeDelivery']['receipts'][0]
        self.fixture.act('direct',text='复验')
        t=self.fixture.wait()
        self.assertEqual(t['stage'],'confirm',t['brief'])
        args=json.loads((self.base/'calls').read_text().splitlines()[-1])
        self.assertIn(previous['worktree'],args[-1])
        self.assertEqual(self.fixture.roles().count('BUILD'),1)

    def test_restart_reads_finished_receipt_without_relaunch(self):
        t=self.run_order()
        self.assertEqual(t['stage'],'confirm',t['brief'])
        rec=self.app.data['tickets'][t['id']]
        rec['runs'].pop()
        run=rec['runs'][-1]
        run['state']='running'
        run['flow']['forge']['receipts']=[]
        rec.pop('forgeDelivery')
        rec.pop('verification')
        rec.update(stage='build',forgePending=True)
        self.app.persist()
        app=factory.Factory(self.app.folder)
        app.projects=self.app.projects
        self.fixture.app=app
        with app.lock:
            self.assertTrue(forge_engine.reconcile(app))
        self.assertEqual(self.fixture.wait()['stage'],'confirm')
        self.assertEqual(len((self.root/'writers').read_text().splitlines()),1)
