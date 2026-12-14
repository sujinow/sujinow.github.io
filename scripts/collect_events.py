import json, re, time, urllib.request, urllib.parse, urllib.robotparser
from datetime import datetime, timedelta, timezone
from pathlib import Path
from html.parser import HTMLParser
BASE='https://www.ehyundai.com'
UA='SujiNowEventPilot/2.0'
WORDS=['향수','팝업','캐릭터','어린이','체험','공연','전시','디저트','크리스마스','이벤트','마켓']
class Page(HTMLParser):
 def __init__(self): super().__init__(); self.parts=[]; self.links=[]; self.skip=0
 def handle_starttag(self,t,a):
  if t in ('script','style'): self.skip+=1
  if t=='a': self.links.append(dict(a).get('href',''))
 def handle_endtag(self,t):
  if t in ('script','style'): self.skip=max(0,self.skip-1)
 def handle_data(self,d):
  if not self.skip and d.strip(): self.parts.append(d.strip())
def fetch(url):
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':UA}),timeout=20) as r:
  if urllib.parse.urlparse(r.geturl()).hostname!='www.ehyundai.com': raise ValueError('unexpected redirect')
  return r.read(2000000).decode(r.headers.get_content_charset() or 'utf-8',errors='replace')
def main():
 now=datetime.now(timezone(timedelta(hours=9))); day=now.date(); sat=day+timedelta(days=(5-day.weekday())%7 if day.weekday()!=6 else -1)
 report={'updatedAt':now.isoformat(),'weekend':[str(sat),str(sat+timedelta(days=1))],'items':[],'errors':[],'searches':[],'pagesFetched':0,'verifiedWeekendCount':0}
 found={}
 try:
  robots=urllib.robotparser.RobotFileParser(); robots.parse(fetch(BASE+'/robots.txt').splitlines())
  for word in WORDS:
   url=BASE+'/newPortal/search/search.do?'+urllib.parse.urlencode({'code':'B00148000','searchWord':word})
   try:
    if not robots.can_fetch(UA,url): raise ValueError('robots.txt disallows search')
    html=fetch(url); p=Page(); p.feed(html); body=' '.join(p.parts)
    if re.search(r'web firewall|access denied|request blocked|보안 정책|접근이 차단',body,re.I): raise ValueError('access blocked; stopping')
    report['pagesFetched']+=1
    ids=set(re.findall(r'\bE480\d{8,}\b',html))
    for eid in ids: found.setdefault(eid,[]).append(word)
    report['searches'].append({'keyword':word,'eventIds':sorted(ids),'hasEventSection':'행사정보' in body or '행사 정보' in body,'textPreview':body[:1500]})
   except Exception as e:
    report['errors'].append({'keyword':word,'error':str(e)})
    if 'blocked' in str(e) or 'disallows' in str(e) or any(x in str(e) for x in ['403','429']): break
   time.sleep(2)
  for eid,words in sorted(found.items()):
   url=BASE+'/newPortal/SN/SN_0201000.do?'+urllib.parse.urlencode({'branchCd':'B00148000','category':'event','evntCrdCd':eid})
   report['items'].append({'eventId':eid,'sourceUrl':url,'keywords':words,'region':'판교','status':'needs_review'})
 except Exception as e: report['errors'].append({'error':str(e)})
 report['candidateCount']=len(report['items']); Path('event-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({k:v for k,v in report.items() if k not in ('items','searches')},ensure_ascii=False))
if __name__=='__main__': main()
