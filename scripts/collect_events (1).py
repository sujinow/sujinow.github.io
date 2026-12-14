import json, re, time, urllib.request, urllib.parse, urllib.robotparser
from datetime import datetime, timedelta, timezone
from pathlib import Path
from html.parser import HTMLParser
BASE='https://www.ehyundai.com'
UA='SujiNowEventPilot/3.0'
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
def detail(html, day, sat):
 p=Page(); p.feed(html); parts=p.parts
 body=' '.join(parts)
 if re.search(r'web firewall|access denied|request blocked|보안 정책|접근이 차단',body,re.I): raise ValueError('access blocked; stopping')
 start=next((i for i,x in enumerate(parts) if x=='지점안내 본문'),-1)
 end=next((i for i,x in enumerate(parts) if i>start and '고객님께 추천하는 쇼핑뉴스' in x),len(parts))
 section=parts[start+1:end] if start>=0 else []
 if not section:
  starts=[i for i,x in enumerate(parts) if x=='행사 안내']; section=parts[starts[0]+1:end] if starts and starts[0]<end else []
 info=next((i for i,x in enumerate(section) if x=='행사 정보'),-1)
 title=' '.join(x for x in section[:info] if x not in ('행사 안내','행사 정보')) if info>=0 else ''
 text=' '.join(section[info:]) if info>=0 else ''
 result={'title':title[:250],'detailPreview':text[:1200],'status':'needs_review','startDate':None,'endDate':None,'weekendOverlap':None,'location':None,'category':'기타','imageUrl':None}
 if not title or not text: return result
 datepat=r'(?:(\d{4})[.년/ -]\s*)?(\d{1,2})[.월/ -]\s*(\d{1,2})(?:일)?\s*(?:\([^)]*\))?'
 m=re.search(r'기간\s*[:：|]?\s*'+datepat+r'\s*[~～–-]\s*'+datepat,text)
 if m:
  y1,mo1,d1,y2,mo2,d2=m.groups(); mo1,d1,mo2,d2=map(int,(mo1,d1,mo2,d2))
  # Infer missing year from nearest end date; retain uncertainty for review.
  from datetime import date
  try:
   ends=[date(y,mo2,d2) for y in ([int(y2)] if y2 else [day.year-1,day.year,day.year+1])]
   b=min(ends,key=lambda x:abs((x-day).days)); a=date(int(y1) if y1 else b.year-(mo1>mo2),mo1,d1)
   if a<=b:
    result.update(startDate=str(a),endDate=str(b),yearInferred=not(y1 and y2),weekendOverlap=a<=sat+timedelta(days=1) and b>=sat)
    result['status']='expired' if b<day else 'needs_review'
  except ValueError: pass
 loc=re.search(r'(?:장소|위치)\s*[:：|]?\s*([^|]{1,80}?)(?=행사 정보|기간|문의|$)',text)
 if loc: result['location']=loc.group(1).strip()
 for cat,pattern in [('SNS 경품 이벤트',r'SNS|인스타그램|댓글 이벤트'),('어린이 체험 행사',r'어린이|키즈|체험|산타 망토'),('캐릭터 팝업스토어',r'캐릭터'),('공연·전시',r'공연|전시|포토존|THEATER'),('식품·디저트 팝업',r'디저트|베이커리|케이크'),('플리마켓·지역 축제',r'플리마켓|축제'),('팝업스토어',r'팝업')]:
  if re.search(pattern,title,re.I): result['category']=cat; break
 return result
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
  if any(any(t in x['error'] for t in ('blocked','disallows','403','429')) for x in report['errors']): raise ValueError('search blocked; no detail requests')
  report['detailPagesFetched']=0
  for eid,words in sorted(found.items()):
   url=BASE+'/newPortal/SN/SN_0201000.do?'+urllib.parse.urlencode({'branchCd':'B00148000','category':'event','evntCrdCd':eid})
   item={'eventId':eid,'sourceUrl':url,'keywords':words,'region':'판교','status':'needs_review'}
   try:
    if not robots.can_fetch(UA,url): raise ValueError('robots.txt disallows detail')
    time.sleep(2)
    item.update(detail(fetch(url),day,sat)); report['detailPagesFetched']+=1
   except Exception as e:
    report['errors'].append({'eventId':eid,'error':str(e)}); item['status']='fetch_error'
   report['items'].append(item)
   if item['status']=='fetch_error' and any(x in str(report['errors'][-1]) for x in ('blocked','disallows','403','429')): break
  report['weekendCandidateCount']=sum(x.get('weekendOverlap') is True for x in report['items'])
  report['discoveredCount']=len(found)
 except Exception as e: report['errors'].append({'error':str(e)})
 report['candidateCount']=len(report['items']); Path('event-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({k:v for k,v in report.items() if k not in ('items','searches')},ensure_ascii=False))
if __name__=='__main__': main()
