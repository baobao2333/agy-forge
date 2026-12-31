#!/usr/bin/env python3
"""Keep the two self-contained Forge installations in sync with reviewed source only."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile

BOARD_FILES="""
autopilot.py factory.py followup.py forge_engine.py monitor.py projects.py server.py signals.py topics.py workflow.py
delivery.json forge_plan.json intake.json matches.json proof.json report.json topics.json
factoryctl focus-terminal.applescript 打开软件工厂.command
static/app.js static/index.html static/logo.svg static/style.css
tests/autopilot.cjs tests/browser.cjs tests/forge_board.cjs tests/intake.cjs tests/screen.cjs tests/transitions.cjs
tests/test_autopilot.py tests/test_cross_topics.py tests/test_factory.py tests/test_followup.py tests/test_forge_engine.py
tests/test_native_forge.py tests/test_topics.py tests/test_workflow.py
""".split()
RUNTIME_FILES=['bin/board','bin/order','bin/run','tests/test_order.py']


def pairs(args):
    for name in BOARD_FILES:
        for root in (args.runtime,args.dest):
            yield args.board/name,root/'board'/name
    for name in RUNTIME_FILES:
        yield args.runtime/name,args.dest/name


def sync(args):
    items=list(pairs(args))
    for src,dst in items:
        if (not src.is_file() or src.is_symlink() or dst.is_symlink() or
            dst.resolve()!=dst.absolute() or src.resolve()!=src.absolute()):
            raise ValueError('同步源不存在或路径不是普通文件 '+str(src)+' → '+str(dst))
    changed=0
    for src,dst in items:
        if dst.is_file() and src.read_bytes()==dst.read_bytes() and (src.stat().st_mode^dst.stat().st_mode)&0o111==0:
            continue
        changed+=1
        if args.check:
            print('不同步',dst)
        else:
            dst.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as tmp:
                temp=Path(tmp.name)
            try:
                shutil.copy(src,temp)
                os.replace(temp,dst)
            finally:
                temp.unlink(missing_ok=True)
    print('检查',len(items),'项，差异' if args.check else '项，已同步',changed,'项')
    return int(args.check and changed!=0)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--board',type=Path,default=Path.home()/'Projects/agent-factory')
    p.add_argument('--runtime',type=Path,default=Path.home()/'forge')
    p.add_argument('--dest',type=Path,default=Path(__file__).resolve().parents[1]/'forge-runtime')
    p.add_argument('--check',action='store_true')
    try:
        sys.exit(sync(p.parse_args()))
    except (OSError,ValueError) as exc:
        sys.exit(str(exc))
