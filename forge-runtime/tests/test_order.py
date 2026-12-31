"""Contract tests for the board adapter, in temporary repos with no model calls."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

RUN=r"""#!/bin/bash
set -eu
id=$1
repo=$(cat tasks/$id/repo)
base=$(cat tasks/$id/base_ref)
wt="$PWD/worktrees/$id"
log=logs/$id
echo "$id" >> starts
sleep .3
git -C "$repo" worktree add -q -b "task/$id" "$wt" "$base"
echo 'cap=7' > "$wt/limit.py"
git -C "$wt" commit -qam fix
head=$(git -C "$wt" rev-parse HEAD)
(cd "$wt" && bash "../../tasks/$id/check.sh")
echo "$base" > "$log/base"
echo "$head" > "$log/approved_head"
printf 'head: %s\nok   check.sh passed\nreview: pass\n' "$head" > "$log/round-1.txt"
printf '{"verdict":"pass","head_sha":"%s"}\n' "$head" > "$log/review-1.json"
echo '{"rounds":1,"outcome":"READY"}' > "$log/metrics.json"
echo 'READY  (local branch)' > "$log/summary.txt"
"""


class Order(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()/'forge test'
        (self.root/'bin').mkdir(parents=True)
        self.order=self.root/'bin/order'
        shutil.copy(ROOT/'bin/order',self.order)
        self.run_script=self.root/'bin/run'
        self.run_script.write_text(RUN)
        self.run_script.chmod(0o700)
        self.repo=self.root.parent/'source repo'
        self.repo.mkdir()
        self.git('init','-q','-b','main')
        self.git('config','user.name','Forge test')
        self.git('config','user.email','test@example.invalid')
        (self.repo/'limit.py').write_text('cap=6\n')
        self.git('add','limit.py')
        self.git('commit','-qm','base')
        self.payload=dict(request='d'*32,ticket='T-test',repo=str(self.repo),base=self.git('rev-parse','HEAD'),
                          title='修复上限',scope=['limit.py'],spec='将上限改为 7',profile='python',checks=['验证正常入口'])

    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.repo),*args],text=True).strip()

    def call(self,*args,ok=True,**params):
        p=subprocess.run([self.order,*args],input=json.dumps(dict(self.payload,**params)),
                         text=True,capture_output=True,timeout=15)
        self.assertEqual(p.returncode==0,ok,p.stdout+p.stderr)
        return json.loads(p.stdout)

    def test_reject_invalid_scopes_and_untrusted_checks(self):
        for patch in (dict(scope=['*']),dict(scope=['../root']),dict(scope=['.git/config']),
                      dict(scope=['/tmp/file']),dict(profile='bash'),dict(shell='echo x'),dict(repo='~')):
            self.call('prepare',ok=False,**patch)
        self.call('status','../../bad',ok=False)
        self.assertFalse((self.root/'starts').exists())

    def test_duplicate_prepare_and_concurrent_run(self):
        row=self.call('prepare')
        self.assertEqual(row,self.call('prepare'))
        self.call('prepare',title='different',ok=False)
        uid=row['id']
        with ThreadPoolExecutor(max_workers=4) as pool:
            races=list(pool.map(lambda _: self.call('run',uid),range(4)))
        self.assertEqual({x['phase'] for x in races},{'running','ready'})
        self.assertEqual(self.call('run',uid)['phase'],'ready')
        self.assertEqual((self.root/'starts').read_text().splitlines(),[uid])
        self.assertEqual(self.git('rev-parse','HEAD'),self.payload['base'])
        self.assertEqual(self.git('status','--porcelain'),'')
        (self.root/'worktrees'/uid/'limit.py').write_text('drift')
        self.assertEqual(self.call('status',uid)['phase'],'stale')

    def test_changed_spec_or_local_wip_prevents_run(self):
        uid=self.call('prepare')['id']
        (self.repo/'limit.py').write_text('local change')
        self.call('run',uid,ok=False)
        self.assertFalse((self.root/'starts').exists())
        self.assertEqual(self.call('status',uid)['phase'],'interrupted')
        (self.root/'tasks'/uid/'check.sh').write_text('echo arbitrary')
        self.call('run',uid,ok=False)

    def test_raw_run_cannot_bypass_receipt(self):
        uid=self.call('prepare')['id']
        shutil.copy(ROOT/'bin/run',self.run_script)
        env=os.environ.copy()
        env.pop('FORGE_ORDER_REQUEST',None)
        p=subprocess.run([self.run_script,uid],capture_output=True,text=True,env=env)
        self.assertIn('use bin/order',p.stderr)

    def test_audit_and_mismatched_approvals(self):
        uid=self.call('prepare')['id']
        self.call('run',uid)
        log=self.root/'logs'/uid
        (log/'summary.txt').write_text('READY local\nAUDIT  required\n')
        self.assertEqual(self.call('status',uid)['phase'],'audit')
        (log/'review-1.json').write_text('{"verdict":"pass","head_sha":"old"}')
        self.assertEqual(self.call('status',uid)['phase'],'failed')

if __name__=='__main__':
    unittest.main()
