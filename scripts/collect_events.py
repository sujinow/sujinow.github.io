import json,re,urllib.request,urllib.parse,urllib.robotparser
from datetime import datetime,timedelta,timezone
from pathlib import Path
from html.parser import HTMLParser
BASE='https://www.ehyundai.com'
SEED=BASE+'/newPortal/SN/SN_0201000.do?branchCd=B00148000&category=event&evntCrdCd=E4802611515085'
UA='SujiNowEventPilot/1.0'
RULES={'SNS 경품 이벤트':r'SNS|인스타그램|댓글|경품|팔로우','캐릭터 팝업스토어':r'캐릭터|팝업|POP.?UP','어린이 체험 행사':r'어린이|키즈|체험|무료 대여','플리마켓·지역 축제':r'플리마켓|축제|아트마켓','공연·전시':r'공연|전시|뮤지컬|콘서트','식품·디저트 팝업':r'디저트|베이커리|치아바타|푸드|식품'}
class Page(HTMLParser):
 def __init__(self): super().__init__(); self.parts=[]; self.links=[]; self.skip=0
 def handle_starttag(self,t,a):
  if t in ('script','style'): self.skip+=1
  if t=='a': self.links.append(dict(a).get('href',''))
 def handle_endtag(self,t):
  if t in ('script','style'): self.skip=max(0,self.skip-1)
 def handle_data(self,d):
  if not self.skip and d.strip(): self.parts.append(d.strip())
def classify(s): return [k for k,v in RULES.items() if re.search(v,s,re.I)]
def weekend(day):
 s=day+timedelta(days=(5-day.weekday())%7 if day.weekday()!=6 else -1); return s,s+timedelta(days=1)
def fetch(url):
 req=urllib.request.Request(url,headers={'User-Agent':UA});
 with urllib.request.urlopen(req,timeout=20) as r:
  if urllib.parse.urlparse(r.geturl()).hostname!='www.ehyundai.com': raise ValueError('unexpected redirect')
  return r.read(2000000).decode(r.headers.get_content_charset() or 'utf-8',errors='replace')
def main():
 now=datetime.now(timezone(timedelta(hours=9))); sat,sun=weekend(now.date()); report={'updatedAt':now.isoformat(),'weekend':[str(sat),str(sun)],'items':[],'errors':[],'pagesFetched':0,'verifiedWeekendCount':0}
 try:
  robots=urllib.robotparser.RobotFileParser(); robots.parse(fetch(BASE+'/robots.txt').splitlines())
  if not robots.can_fetch(UA,SEED): raise ValueError('robots.txt disallows seed')
  p=Page(); p.feed(fetch(SEED)); report['pagesFetched']=1
  # Only candidate evidence, never infer dates from unrelated page sections.
  for i,line in enumerate(p.parts):
   tags=classify(line)
   if tags and len(line)<=180:
    report['items'].append({'titleCandidate':line,'types':tags,'sourceUrl':SEED,'region':'판교','status':'needs_review','context':p.parts[max(0,i-2):i+3]})
  report['items']=list({x['titleCandidate']:x for x in report['items']}.values())
 except Exception as e: report['errors'].append(str(e))
 report['candidateCount']=len(report['items']); Path('event-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({k:v for k,v in report.items() if k!='items'},ensure_ascii=False))
if __name__=='__main__': main()
