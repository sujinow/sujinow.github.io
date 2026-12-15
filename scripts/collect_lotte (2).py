import json, re, time, urllib.request, urllib.parse, urllib.robotparser
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from html.parser import HTMLParser
from html import unescape
class Page(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self,t,a):
        if t in ('script','style'): self.skip+=1
    def handle_endtag(self,t):
        if t in ('script','style') and self.skip: self.skip-=1
    def handle_data(self,d):
        if not self.skip and d.strip(): self.parts.append(d.strip())
BASE='https://www.lotteshopping.com'
UA='SujiNowEventPilot/2.0'
URLS=[BASE+'/store/main?cstrCd=0405',BASE+'/contents/shpgInfo?cstrCd=0405']
def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':UA}),timeout=25) as r:
        if urllib.parse.urlparse(r.geturl()).hostname!='www.lotteshopping.com': raise ValueError('unexpected redirect')
        return r.read(3000000).decode(r.headers.get_content_charset() or 'utf-8',errors='replace')
def parse(html, url, day):
    p=Page(); p.feed(html); parts=p.parts; body=' '.join(parts)
    if re.search(r'access denied|request blocked|접근이 차단|web firewall',body,re.I): raise ValueError('access blocked')
    items=[]
    if '/store/main' in url:
        start=next((i for i,x in enumerate(parts) if ' '.join(x.split())=='Shopping News'),-1)
        if start<0: return items
        end=len(parts)
        section=parts[start+1:end]
        for i,x in enumerate(section):
            if ' '.join(x.split())!='쇼핑몰 수지점' or i==0 or i+2>=len(section): continue
            title=" ".join(section[i-1].split()); period=section[i+2] if i+2<len(section) else ""
            if not re.search(r'\d+\.\d+.*[~～].*\d+\.\d+',period,re.S): continue
            items.append(dict(title=title,location=x+" "+section[i+1],periodRaw=period,sourceStatusRaw=section[i-2] if i>=2 and section[i-2]=='행사 종료' else None,sourceUrl=url,status='needs_review',region='수지',source='롯데몰 수지점'))
    else:
        for i,x in enumerate(parts):
            if x=='쇼핑뉴스' and i+3<len(parts) and parts[i+3]=='Read more':
                items.append(dict(title=parts[i+1]+' '+parts[i+2],location=None,periodRaw=None,sourceUrl=url,status='needs_review',region='수지',source='롯데몰 수지점'))
    sat=day+timedelta(days=(5-day.weekday())%7 if day.weekday()!=6 else -1)
    for item in items:
        item.update(startDate=None,endDate=None,weekendOverlap=None)
        m=re.search(r'(?:(\d{2,4})\.)?(\d{1,2})\.(\d{1,2})(?:\([^)]*\))?\s*[~～]\s*(?:(\d{2,4})\.)?(\d{1,2})\.(\d{1,2})',item['periodRaw'] or '')
        if m:
            y1,a,b,y2,c,d=m.groups(); a,b,c,d=map(int,(a,b,c,d))
            def year(y): return int(y)+(2000 if len(y)==2 else 0)
            try:
                end=min([date(y,c,d) for y in ([year(y2)] if y2 else [day.year-1,day.year,day.year+1])],key=lambda x:abs((x-day).days))
                start=date(year(y1) if y1 else end.year-(a>c),a,b)
                if start<=end: item.update(startDate=str(start),endDate=str(end),yearInferred=not(y1 and y2),weekendOverlap=start<=sat+timedelta(days=1) and end>=sat,status='expired' if end<day else 'needs_review')
            except ValueError: pass
    for m in re.finditer(r'''<a\b[^>]*href="javascript:lddi\.DetailUrl\.goUrl\('([^']+)',\s*'([^']+)'\);"[^>]*>.*?</a>''',html,re.S):
        fragment=m.group(0)
        tm=re.search(r'<h[234]\b[^>]*>(.*?)</h[234]>',fragment,re.S)
        if not tm: continue
        key=re.sub(r'\s+','',unescape(re.sub(r'<[^>]+>',' ',tm.group(1)))).casefold()
        for item in items:
            if re.sub(r'\s+','',item['title']).casefold()==key:
                item['eventId']=m.group(2)
                im=re.search(r'<img[^>]*src="([^"]+)"',fragment)
                if im: item['imageUrl']=im.group(1)
    return items

class Probe(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]; self.scripts=[]; self.images=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag in ('a','button'):
            keep={k:v for k,v in a.items() if k in ('href','onclick','id','class','aria-label','title') or k.startswith('data-')}
            if keep: self.links.append(keep)
        if tag=='script' and a.get('src'): self.scripts.append(a['src'])
        if tag=='img': self.images.append({k:v for k,v in a.items() if k in ('src','data-src','alt')})

def diagnostics(html, items):
    p=Probe(); p.feed(html)
    snippets=[]
    for item in items:
        title=item['title']; term=title.split(']')[-1].strip()
        for m in list(re.finditer(re.escape(term),html,re.I))[:3]:
            snippets.append({'title':title,'html':html[max(0,m.start()-1800):m.end()+1800]})
    page=Page(); page.feed(html)
    contexts=[]
    for i,t in enumerate(page.parts):
        if t in ('Shopping News','쇼핑뉴스','Read more'):
            contexts.append(page.parts[max(0,i-5):i+10])
    return {'titleSnippets':snippets,'textContexts':contexts[:100], 'linkCandidates':[a for a in p.links if re.search(r'shpg|news|event|detail|popup|read more',str(a),re.I)][:150], 'scriptSources':p.scripts[:80], 'imageCandidates':[a for a in p.images if re.search(r'event|news|shpg|popup',str(a),re.I)][:80]}

def main():
    now=datetime.now(timezone(timedelta(hours=9))); report=dict(updatedAt=now.isoformat(),items=[],errors=[],pages=[])
    try:
        robots=urllib.robotparser.RobotFileParser(); robots.parse(fetch(BASE+'/robots.txt').splitlines())
        for url in URLS:
            if not robots.can_fetch(UA,url): raise ValueError('robots.txt disallows '+url)
            time.sleep(2); html=fetch(url); items=parse(html,url,now.date()); report['items'].extend(items)
            report['pages'].append(dict(url=url,bytes=len(html.encode()),candidateCount=len(items),diagnostics=diagnostics(html,items)))
    except Exception as e: report['errors'].append(str(e))
    # Merge list and branch records by normalized title, keeping branch dates.
    merged={}
    for item in report['items']:
        key=re.sub(r'\s+','',item['title']).casefold()
        if key not in merged or (item.get('endDate') and not merged[key].get('endDate')): merged[key]=item
    for page in report['pages']:
        for snippet in page['diagnostics']['titleSnippets']:
            key=re.sub(r'\s+','',snippet['title']).casefold()
            if key not in merged: continue
            for m in re.finditer(r'''<a\b[^>]*href="javascript:lddi\.DetailUrl\.goUrl\('([^']+)',\s*'([^']+)'\);"[^>]*>.*?</a>''',snippet['html'],re.S):
                fragment=m.group(0); title_match=re.search(r'<h4\b[^>]*>(.*?)</h4>',fragment,re.S)
                if not title_match: continue
                title=unescape(re.sub(r'<[^>]+>',' ',title_match.group(1)))
                if re.sub(r'\s+','',title).casefold()!=key: continue
                merged[key]['eventId']=m.group(2)
                img=re.search(r'<img[^>]*src="([^"]+)"',fragment)
                if img: merged[key]['imageUrl']=img.group(1)
    for item in report['items']:
        key=re.sub(r'\s+','',item['title']).casefold()
        for field in ('eventId','imageUrl'):
            if item.get(field): merged[key].setdefault(field,item[field])
    report['items']=list(merged.values())
    report['candidateCount']=len(report['items']); report['datedCount']=sum(bool(x['endDate']) for x in report['items']); report['weekendCandidateCount']=sum(x['weekendOverlap'] is True for x in report['items'])
    Path('lotte-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({k:v for k,v in report.items() if k!='items'},ensure_ascii=False))
if __name__=='__main__': main()
