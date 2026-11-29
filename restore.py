"""Offline restore of a trusted Crypto Lab backup. Stop the server first."""
import argparse,os,sqlite3,tempfile,zipfile,shutil,json,time,uuid
from contextlib import closing
from pathlib import Path,PurePosixPath

def restore(archive,data):
 data=Path(data).resolve();data.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='cryptolab-restore-',dir=data.parent) as tmp:
  staging=Path(tmp)/'data';staging.mkdir()
  with zipfile.ZipFile(archive) as z:
   seen=set()
   for entry in z.infolist():
    p=PurePosixPath(entry.filename)
    if '\\' in entry.filename or p.is_absolute() or '..' in p.parts or len(p.parts)<2 or p.parts[0]!='data' or p.parts[1] not in ('lab.sqlite','models','finetuned'):raise ValueError('Unexpected archive path')
    if entry.is_dir():continue
    dest=staging.joinpath(*p.parts[1:])
    if dest in seen:raise ValueError('Duplicate archive member')
    seen.add(dest);dest.parent.mkdir(parents=True,exist_ok=True)
    with z.open(entry) as src,dest.open('wb') as dst:shutil.copyfileobj(src,dst)
  db=staging/'lab.sqlite'
  if not db.is_file():raise ValueError('Missing database')
  with closing(sqlite3.connect(db)) as c, c:
   if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Database integrity check failed')
   names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
   if not {'candles','models','forecasts','config'}<=names:raise ValueError('Not a Crypto Lab database')
   # Fine-tuned artifacts are restored; downloadable pretrained checkpoints are not archived.
   for mid,kind,meta in c.execute('SELECT id,kind,metrics FROM models').fetchall():
    d=json.loads(meta)
    if kind=='chronos2_ft':d['checkpoint']=str(data/'finetuned'/mid);c.execute('UPDATE models SET metrics=? WHERE id=?',(json.dumps(d),mid))
   c.execute("DELETE FROM config WHERE k LIKE 'checkpoint:%'")
   # Disable unattended inference until user verifies environment and weights.
   if 'promotion_policies' in names:c.execute("UPDATE promotion_policies SET enabled=0,status='Disabled after restore'")
   if 'retrain_policies' in names:c.execute("UPDATE retrain_policies SET enabled=0,status='Disabled after restore'")
   if 'history_jobs' in names:c.execute("UPDATE history_jobs SET status='paused',cancel_requested=0 WHERE status IN ('queued','running')")
   for k in ('monitor','auto_predict','intelligence_monitor','telegram_enabled'):c.execute('INSERT OR REPLACE INTO config VALUES(?,?)',(k,'false'))
  prior=data.with_name(data.name+'.before-restore-'+str(int(time.time()))+'-'+uuid.uuid4().hex[:8])
  if data.exists():data.rename(prior)
  try:staging.rename(data)
  except Exception:
   if prior.exists():prior.rename(data)
   raise
  return prior if prior.exists() else None
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive');p.add_argument('--data',default=os.getenv('CRYPTOLAB_DATA',str(Path(__file__).resolve().parent/'data')));p.add_argument('--confirm-trusted',action='store_true');a=p.parse_args()
 if not a.confirm_trusted:p.error('Stop the server and pass --confirm-trusted only for your own trusted archive. Models may contain executable serialized objects.')
 old=restore(a.archive,a.data);print('Restored. Prior data preserved at:',old or '(none)')
