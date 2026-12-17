import json,re,time,urllib.request,urllib.parse,urllib.robotparser
from html.parser import HTMLParser
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
UA='SujiNowEventPilot/1.0'
ART='https://www.yicf.or.kr/main/show/list.do?menuNo=010000&show_type=all&subMenuNo=010100&viewType=bbs&page='
LIB='https://lib.yongin.go.kr/suji/siteMap.do'
class Page(HTMLParser):
 def __init__(self): super().__init__(); self.parts=[]; self.links=[]; self.skip=0; self.anchor=None; self.images=[]; self.scripts=[]; self.forms=[]
 def handle_starttag(self,t,a):
  a=dict(a)
  if t=='img': self.images.append(a)
  if t in ('form','input'): self.forms.append({'tag':t,**a})
  if t in ('script','style'): self.skip+=1
  if t=='a': self.anchor={'href':a.get('href',''),'onclick':a.get('onclick',''),'text':''}
 def handle_endtag(self,t):
  if t in ('script','style') and self.skip: self.skip-=1
  if t=='a' and self.anchor is not None: self.links.append(self.anchor); self.anchor=None
 def handle_data(self,d):
  if self.skip and re.search(r"goAction|fnDetail|view.do|lectureDetail",d): self.scripts.append(d[:30000])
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

def norm(s): return ' '.join(s.split())
def library_items(p,url,today):
 out=[]
 for link in p.links:
  m=re.search(r"fnDetail\('([0-9]+)'\)",link['onclick'])
  if not m: continue
  branch,sep,title=norm(link['text']).partition(' ')
  if branch not in ('수지','성복','동천','죽전','상현','풍덕천') or not title: continue
  for i,t in enumerate(p.parts):
   if norm(t)!=title or i==0 or p.parts[i-1]!=branch: continue
   fields=p.parts[i+1:i+8]
   if len(fields)!=7 or not fields[2].startswith('수강기간'): continue
   dates=re.findall(r'\d{4}\.\d{2}\.\d{2}',fields[2]); dates=[d.replace('.','-') for d in dates]
   if not dates or dates[-1]<today.isoformat(): continue
   out.append(dict(id='library-'+m.group(1),title=title,location=branch+'도서관 / '+fields[1].partition(':')[2].strip(),startDate=dates[0],endDate=dates[-1],audience=fields[0].partition(':')[2].strip(),schedule=fields[2],registrationPeriod=fields[3],capacity=fields[4],waiting=fields[5],registrationStatus=fields[6],sourceUrl=url,source='용인시 도서관',status='needs_review'))
   break
 return out

def enrich_art(item, report):
 idx=item.get('id','').removeprefix('art-')
 if not idx.isdigit(): return
 url='https://www.yicf.or.kr/main/show/view.do?show_type=all&viewType=bbs&SHOW_IDX='+idx
 try:
  p=fetch(url)
  if not any(norm(item['title']) in norm(t) for t in p.parts):
   raise ValueError('detail title not confirmed')
  item['sourceUrl']=url
  item['detailVerified']=True
  images=[dict(url=urllib.parse.urljoin(url,x['src']),alt=x.get('alt','')) for x in p.images if x.get('src','').startswith('/upload/image/')]
  item['posterCandidates']=images
  if len(images)==1: item['imageUrl']=images[0]['url']
  labels={'관람연령':'audience','관람등급':'audience','관람료':'price','입장료':'price','티켓가격':'price','공연시간':'time','문의':'contact','문의전화':'contact'}
  for i,t in enumerate(p.parts):
   for label,key in labels.items():
    if t.strip().rstrip(':')==label and i+1<len(p.parts):
     value=p.parts[i+1]
     if value not in labels and len(value)<300: item.setdefault(key,value)
    elif t.startswith(label+':') or t.startswith(label+' :'):
     item.setdefault(key,t.split(':',1)[1].strip())
  report['details'].append(dict(id=item['id'],url=url,parts=p.parts,images=p.images,links=p.links))
 except Exception as e:
  report['detailErrors'].append(dict(id=item['id'],url=url,error=str(e)))

def main():
 today=datetime.now(timezone(timedelta(hours=9))).date(); report={'version':'local-pilot-3','items':[],'pages':[],'errors':[]}
 queue=[('art',ART+str(i)) for i in range(1,6)]+[('library',LIB)]; seen=set()
 while queue:
  kind,url=queue.pop(0)
  if url in seen: continue
  seen.add(url)
  try:
   p=fetch(url); items=art_items(p,url,today) if kind=='art' else library_items(p,url,today)
   if kind=='art':
    for item in items:
     matches=[l for l in p.links if norm(l['text']) in (norm(item['title']),norm(item['title']+' 공연'),norm(item['title']+' 전시'),norm(item['title']+' 행사'),norm(item['title']+' 상숲')) and re.search(r"goAction\('([0-9]+)'\)",l['onclick'])]
     if len(matches)==1: item['id']='art-'+re.search(r"goAction\('([0-9]+)'\)",matches[0]['onclick']).group(1)
   report['items'].extend(items)
   report['pages'].append(dict(url=url,kind=kind,parts=p.parts,links=p.links,candidateCount=len(items),images=p.images,scripts=p.scripts,forms=p.forms))
   if url==LIB:
    for link in p.links:
     if '문화행사신청' in link['text'].replace(' ',''):
      u=urllib.parse.urljoin(url,link['href']); q=urllib.parse.urlsplit(u)
      if q.scheme=='https' and q.netloc=='lib.yongin.go.kr' and q.path.startswith('/suji/') and u!=url and not q.fragment: queue.append(('library',u)); break
  except Exception as e: report['errors'].append({'url':url,'error':str(e)})
 report['details']=[]; report['detailErrors']=[]
 for item in report['items']:
  if item['source']=='용인문화재단': enrich_art(item,report)
  else:
   s=item.get('registrationStatus','')
   item['registrationState']='upcoming' if '예정' in s else 'closed' if '마감' in s or '종료' in s else 'open' if '접수중' in s.replace(' ','') or '신청가능' in s.replace(' ','') else 'unknown'
 report['candidateCount']=len(report['items']); Path('local-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print('Candidates:',report['candidateCount'],'Errors:',report['errors'])
if __name__=='__main__': main()
