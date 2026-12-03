import argparse,os
from pathlib import Path
import yaml
from dotenv import load_dotenv
from .pipeline import run, resume_digests

def main():
    p=argparse.ArgumentParser(); p.add_argument('command',choices=['run','resume','dashboard']); p.add_argument('--root',default='.'); p.add_argument('--dry-run',action='store_true'); a=p.parse_args(); root=Path(a.root).resolve(); load_dotenv(root/'.env'); cfg=yaml.safe_load((root/'config/settings.yaml').read_text(encoding='utf-8'))
    if a.command=='dashboard':
        import subprocess,sys
        return subprocess.call([sys.executable,'-m','streamlit','run',str(Path(__file__).with_name('dashboard.py')),'--server.address=127.0.0.1','--',str(root)])
    if a.command=='resume':
        return 0 if resume_digests(root, cfg) == 'success' else 1
    return 0 if run(root,cfg,a.dry_run) in ('success','dry-run') else 1
if __name__=='__main__': raise SystemExit(main())
