"""Optional foundation model adapters. Heavy runtimes run in a child process."""
import json, os, subprocess, sys
from pathlib import Path
REPOS={'chronos2':'amazon/chronos-2','timestral5':'mistralai/Timestral-5M','timestral28':'mistralai/Timestral-28M','timestral123':'mistralai/Timestral-123M','timestral209':'mistralai/Timestral-209M','timesfm3':'google/timesfm-3.0-pytorch'}
FOUNDATION=set(REPOS)|{'chronos2_ft'}

def worker(action, payload, timeout=900):
 env=os.environ.copy()
 if action!='download':env['HF_HUB_OFFLINE']='1';env['TRANSFORMERS_OFFLINE']='1'
 threads=str(payload.get('threads',2));env.update(OMP_NUM_THREADS=threads,MKL_NUM_THREADS=threads,OPENBLAS_NUM_THREADS=threads,NUMEXPR_NUM_THREADS=threads)
 p=subprocess.run([sys.executable,str(Path(__file__).with_name('model_worker.py')),action],input=json.dumps(payload),text=True,encoding='utf-8',capture_output=True,timeout=timeout,env=env)
 if p.returncode:raise RuntimeError('Optional model runtime failed: '+(p.stderr or p.stdout)[-1200:])
 for line in reversed(p.stdout.splitlines()):
  if line.startswith('CRYPTOLAB_RESULT='):return json.loads(line.split('=',1)[1])
 raise RuntimeError('Model worker returned no result')

def chronos_price(rows,horizon,threads):
 # Legacy registrations can use the existing Hugging Face cache.
 return tuple(worker('predict',{'kind':'chronos2','rows':rows,'horizon':horizon,'threads':threads,'checkpoint':REPOS['chronos2']}))

def foundation_price(kind,rows,horizon,threads,checkpoint,device="cpu"):
 return tuple(worker('predict',{'kind':kind,'rows':rows,'horizon':horizon,'threads':threads,'checkpoint':checkpoint,'device':device}))
