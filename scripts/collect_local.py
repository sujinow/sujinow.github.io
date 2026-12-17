import json,re,time,urllib.request,urllib.parse,urllib.robotparser
from html.parser import HTMLParser
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
UA='SujiNowEventPilot/1.0'
ART='https://www.yicf.or.kr/main/show/list.do?menuNo=010000&show_type=all&subMenuNo=010100&viewType=bbs&page='
LIB='https://lib.yongin.go.kr/suji/siteMap.do'
class Page(HTMLParser):
 def __init__(self): super().__init__(); self.parts=[]; self.links=[]; self.skip=0; self.anchor=None
 def handle_starttag(self,t,a):
  a=dict(a)
  if t in ('script','style'): self.skip+=1
  if t=='a': self.anchor={'href':a.get('href',''),'onclick':a.get('onclick',''),'text':''}
 def handle_endtag(self,t):
  if t in ('script','style') and self.skip: self.skip-=1
  if t=='a' and self.anchor is not None: self.links.append(self.anchor); self.anchor=None
 def handle_data(self,d):
  if not self.skip and d.strip():
   self.parts.append(' '.join(d.split()))
   if self.anchor is not None: self.anchor['text']+=' '+d.strip()
robots={}
def fetch(url):
 host=urllib.parse.urlsplit(url).netloc
 def get(u):
  with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA}),timeout=25) as r:
   if urllib.parse.urlsplit(r.geturl()).netloc!=host: raise ValueError('unexpected redirect')
   return r.read(3000000).decode(r.headers.get_content_charset() or 'utf-8','replace')
 if host not in robots:
  p=urllib.robotparser.RobotFileParser(); p.parse(get('https://'+host+'/robots.txt').splitlines()); robots[host]=p
 if not robots[host].can_fetch(UA,url): raise ValueError('robots disallows URL')
 time.sleep(max(2,robots[host].crawl_delay(UA) or 0)); html=get(url)
 p=Page(); p.feed(html)
 if re.search('access denied|request blocked|접근이 차단', ' '.join(p.parts),re.I): raise ValueError('blocked')
 return p
D=r'\d{4}-\d{2}-\d{2}'
def art_items(p,url,today):
 out=[]
 for i,t in enumerate(p.parts):
  m=re.fullmatch(r'(?:날짜\s*)?('+D+r')\s*[~～]\s*('+D+r')',t)
  if not m or i<1: continue
  a,b=m.groups(); j=i-1
  if p.parts[j]=='날짜': j-=1
  if j<0: continue
  title=p.parts[j]
  if title in ('공연','전시','행사','상숲') and j>0: title=p.parts[j-1]
  loc=p.parts[i+1] if i+1<len(p.parts) else ''
  if loc=='장소': loc=p.parts[i+2] if i+2<len(p.parts) else ''
  elif loc.startswith('장소 '): loc=loc[3:]
  else: loc=''
  if not loc or b<today.isoformat() or a>b: continue
  out.append(dict(title=title,location=loc,startDate=a,endDate=b,sourceUrl=url,source='용인문화재단',status='needs_review'))
 return out

def main():
 today=datetime.now(timezone(timedelta(hours=9))).date(); report={'version':'local-pilot-1','items':[],'pages':[],'errors':[]}
 queue=[('art',ART+str(i)) for i in range(1,4)]+[('library',LIB)]; seen=set()
 while queue:
  kind,url=queue.pop(0)
  if url in seen: continue
  seen.add(url)
  try:
   p=fetch(url); items=art_items(p,url,today) if kind=='art' else []
   report['items'].extend(items)
   report['pages'].append(dict(url=url,kind=kind,parts=p.parts,links=p.links,candidateCount=len(items)))
   if url==LIB:
    for link in p.links:
     if '문화행사신청' in link['text'].replace(' ',''):
      u=urllib.parse.urljoin(url,link['href']); q=urllib.parse.urlsplit(u)
      if q.scheme=='https' and q.netloc=='lib.yongin.go.kr' and q.path.startswith('/suji/') and u!=url and not q.fragment: queue.append(('library',u)); break
  except Exception as e: report['errors'].append({'url':url,'error':str(e)})
 report['candidateCount']=len(report['items']); Path('local-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print('Candidates:',report['candidateCount'],'Errors:',report['errors'])
if __name__=='__main__': main()
