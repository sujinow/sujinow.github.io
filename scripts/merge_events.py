import json, hashlib
from pathlib import Path
out=Path('data/event-candidates.json')
old=json.loads(out.read_text()) if out.exists() else {'items':[]}
items={x['id']:x for x in old['items']}
for file,source,region in [('event-report.json','현대백화점 판교점','판교'),('lotte-report.json','롯데몰 수지점','수지')]:
 d=json.loads(Path(file).read_text())
 for x in d['items']:
  if not x.get('title') or x.get('status')=='fetch_error': continue
  key=source+':'+str(x.get('eventId') or hashlib.sha256(x['title'].encode()).hexdigest()[:20])
  items[key]={k:x.get(k) for k in ('title','location','startDate','endDate','sourceUrl','sourceStatusRaw','category')}
  items[key].update(id=key,source=source,region=region)
out.write_text(json.dumps({'items':list(items.values())},ensure_ascii=False,indent=2)+'\n')
