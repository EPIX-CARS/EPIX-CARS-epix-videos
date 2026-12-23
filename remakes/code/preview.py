"""approval pages from templates/approval-preview.html"""
import json,re,subprocess,html,os,shutil,glob
T=subprocess.run(['git','-C','/tmp/ev','show','HEAD:templates/approval-preview.html'],capture_output=True,text=True).stdout
old={c['slug']:c for c in json.load(open('/tmp/old.json'))} if isinstance(json.load(open('/tmp/old.json')),list) else {c['slug']:c for c in json.load(open('/tmp/old.json'))['cars']}
import sys
for a in sys.argv[1:]:
    d,day,nxt,title,year,built,hist,col=a.split('|'); C=json.load(open(f'/tmp/w/{d}/car.json')); n=len(C['order']); cap=re.sub(r'Swipe through all \d+ photos',f'Swipe through all {n} photos',old[C['slug']]['caption']); cap=re.sub(r'(?:📲 )?WhatsApp:? (?:058 165 6000|https://wa\.me/\d+)(?!\n✉️)','📲 WhatsApp 058 165 6000\n✉️ sales@epixcars.com',cap)
    rc=re.sub(r'Swipe through all \d+ photos ➡️','Watch the full walkaround 🎬',cap); O=f'/tmp/w/{d}/preview'; shutil.rmtree(O,ignore_errors=True); os.makedirs(O+'/p')
    for i in range(1,n+1): shutil.copy(f'/tmp/w/{d}/album/p{i:02d}.jpg',O+'/p')
    t=T[:T.index('<!-- EPIX')]+T[T.index('-->')+3:]
    t=re.sub(r'\{\{REPEAT.*?\}\}(<figure>.*?</figure>)',lambda m:''.join(m[1].replace('{{ii}}',f'{i:02d}').replace('{{i}}',str(i)) for i in range(1,n+1)),t,flags=re.S)
    p=f"{C['price']:,}"; R={'STATUS':"waiting for Abdulla's approval · nothing is online",'CAR_NAME':title,'YEAR':year,'PRICE':p,'N':str(n),'BUILT':built,'KM':f"{C['km']:,}",'ACCIDENT_HISTORY':hist,'COLOURS':col,'PRICE_STATUS':'same price as before','DAY':day,'NEXT_DAY':nxt,'ALBUM_CAPTION':html.escape(cap),'REEL_CAPTION':html.escape(rc)}
    t=re.sub(r'\{\{([A-Z_]+)[^}]*\}\}',lambda m:R[m[1]],t).replace('Schedule (drafts in Metricool)','Proposed schedule (only after you approve)')
    t=t.replace('</title>',f'</title><meta name="claude:search" content="Approval preview of a car album and reel: {title} {year}, {p} AED. Shows the cover, the reel video, the proposed posting times, the captions and all {n} pages on a dark page.">',1)
    assert '{{' not in t; open(O+'/index.html','w').write(t); print(O,n); print(cap)
