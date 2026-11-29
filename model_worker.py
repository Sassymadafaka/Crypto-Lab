"""Isolated runtime. Never install dependencies automatically; never download during inference."""
import sys,json,os
from pathlib import Path

def main(action,p):
 if action=='download':
  from huggingface_hub import snapshot_download
  from extensions import REPOS
  path=snapshot_download(REPOS[p['kind']],revision=p.get('revision') or 'main',cache_dir=p['cache'],allow_patterns=['*.json','*.safetensors','*.txt','*.model','*.md'])
  return {'path':path,'revision':Path(path).name}
 import numpy as np,torch
 torch.set_num_threads(int(p['threads']));kind=p['kind'];h=p['horizon'];checkpoint=p['checkpoint']
 if action=='finetune':
  from chronos import Chronos2Pipeline
  device=p.get('device','cpu')
  if device=='cuda' and not torch.cuda.is_available():raise RuntimeError('CUDA unavailable')
  pipe=Chronos2Pipeline.from_pretrained(checkpoint,device_map=device,local_files_only=True)
  data=np.asarray(p['values'],dtype=np.float32)
  result=pipe.fit([data],prediction_length=h,context_length=128,num_steps=p['steps'],batch_size=4,min_past=25,finetune_mode='lora',learning_rate=1e-5,output_dir=p['workdir'],report_to='none',optim='adamw_torch')
  result.save_pretrained(p['output']);return {'saved':True}
 device=p.get('device','cpu')
 if device=='cuda' and not torch.cuda.is_available():raise RuntimeError('CUDA unavailable; select CPU in Resource Management')
 rows=p['rows'];values=np.asarray([r['c'] for r in rows],dtype=np.float32)
 with torch.inference_mode():
  if kind in ('chronos2','chronos2_ft'):
   import pandas as pd
   from chronos import Chronos2Pipeline
   pipe=Chronos2Pipeline.from_pretrained(checkpoint,device_map=device,local_files_only=True)
   frame=pd.DataFrame({'id':'asset','timestamp':pd.to_datetime([r['t']+r['step'] for r in rows],unit='s'),'target':values})
   result=pipe.predict_df(frame,prediction_length=h,quantile_levels=[.1,.5,.9],id_column='id',timestamp_column='timestamp',target='target')
   row=result.iloc[-1];return [float(row[str(q)]) for q in (.1,.5,.9)]
  if kind.startswith('timestral'):
   from timestral import TimestralForecaster
   pipe=TimestralForecaster.from_pretrained(checkpoint,device=device,local_files_only=True)
   result=pipe.forecast(values.reshape(1,1,-1),prediction_length=h)
   return [float(result.quantile(q)[0,0,-1]) for q in (.1,.5,.9)]
  if kind=='timesfm3':
   from timesfm3 import TimesFM3Evaluator, ModelConfig
   pipe=TimesFM3Evaluator(ModelConfig(checkpoint_path=checkpoint,per_core_batch_size=1,device=device))
   out=list(pipe.predict_batch([values],horizon=h,return_quantiles=True,use_symmetric_averaging=False))[0]
   return [float(out.quantiles[-1,i]) for i in (0,4,8)]
 raise ValueError('Unknown model kind')
if __name__=='__main__':
 print('CRYPTOLAB_RESULT='+json.dumps(main(sys.argv[1],json.load(sys.stdin)),allow_nan=False))
