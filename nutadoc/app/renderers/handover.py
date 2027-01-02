"""Offline handover from a single validated NutaDoc snapshot."""
from io import BytesIO, StringIO
from zipfile import ZipFile, ZIP_DEFLATED
from html import escape
import csv
from app.renderers import render_word, render_excel, render_html, render_markdown, render_pdf, render_summary
from app.renderers.art import plans
from app.renderers.insights import findings


def forecast(snapshot, baseline):
    if not baseline:
        return []
    def pools(s):
        return {(c.uuid,p.uuid):p for c in s.clusters for p in getattr(c,'storage_pools',[]) if c.uuid and p.uuid}
    days=(snapshot.metadata.created_at-baseline.metadata.created_at).total_seconds()/86400
    old=pools(baseline)
    result=[]
    for key,p in pools(snapshot).items():
        q=old.get(key)
        if not q or days<=0 or None in (p.used_bytes,q.used_bytes,p.capacity_bytes) or p.capacity_bytes!=q.capacity_bytes:
            continue
        rate=(p.used_bytes-q.used_bytes)/days
        if rate>0:
            result.append((p.name,round(rate/2**30,2),round(max(0,p.capacity_bytes-p.used_bytes)/rate)))
    return result


def package(s,b,o):
    de=o.language in ('de','hes')
    def label(a,b): return a if de else b
    kwargs=dict(options=o,baseline=b)
    vmware=getattr(s,'platform',None)=='vmware'
    checks=[] if vmware else findings(s)
    trend=[] if vmware else forecast(s,b)
    files={'As-Built.docx':render_word(s,**kwargs),'As-Built.pdf':render_pdf(s,**kwargs),
           'As-Built.html':render_html(s,**kwargs),'As-Built.md':render_markdown(s,**kwargs),
           'Inventory.xlsx':render_excel(s,b,language=o.language)}
    def table(name,rows):
        buf=StringIO()
        csv.writer(buf,delimiter=';').writerows([[("'"+str(v)) if str(v).lstrip().startswith(('=','-','+','@')) else str(v) for v in row] for row in rows])
        files[name]=buf.getvalue().encode('utf-8-sig')
    pictures=plans.collect(s,**kwargs)
    drawing=plans.drawio(pictures)
    if drawing:
        files['Plans.drawio']=drawing
    if checks:
        table('Review.csv',checks)
    if trend:
        table('Capacity.csv',[['Pool','GiB / day',label('Tage bis voll (linear)','Days to full (linear)')],*trend])
    rules=getattr(getattr(s,'nutaflow',None),'firewall_matrix',[])
    if rules:
        table('Firewall.csv',[['Product','Source','Destination','Protocol','Port','Service'],*[[r.product,r.source,r.destination,r.protocol,r.port,r.service] for r in rules]])
        if not o.masked:
            import ipaddress
            endpoints=set()
            for rule in rules:
                if rule.protocol.upper()!='TCP' or not rule.port.isdecimal() or not 1<=int(rule.port)<=65535:
                    continue
                try:
                    address=ipaddress.ip_address(rule.destination)
                except ValueError:
                    continue
                if address.is_private and not (address.is_multicast or address.is_unspecified or address.is_loopback):
                    endpoints.add((address.compressed,int(rule.port)))
            if endpoints:
                files['Check-TCP.ps1'] = ("param([Parameter(Mandatory)][int]$Rule)\n"
                    "# Select one rule from the numbered list below. Run from the intended source.\n"
                    "switch ($Rule) {\n" + ''.join(
                    f"  {i} {{ Test-NetConnection -ComputerName '{host}' -Port {port} }}\n"
                    for i,(host,port) in enumerate(sorted(endpoints),1))+
                    "  default { throw 'Unknown rule' }\n}\n")
    if b:
        changes=[['Type','ID','Change','Fields']]
        for kind in ('clusters','vms','hosts'):
            def index(obj):
                rows=list(getattr(obj,kind,[]))
                if kind=='hosts' and not rows:
                    rows=[h for c in obj.clusters for h in getattr(c,'hosts',[])]
                return {str(k):x.model_dump() for x in rows if (k:=getattr(x,'uuid',None) or getattr(x,'id',None))}
            old,new=index(b),index(s)
            for k in sorted(old.keys()|new.keys()):
                if old.get(k)!=new.get(k):
                    fields=', '.join(f for f,v in new.get(k,{}).items() if old.get(k,{}).get(f)!=v)
                    changes.append([kind,k,'+' if k not in old else '-' if k not in new else 'Δ',fields])
        table('TimeMachine.csv',changes)
    files['Summary.pdf']=render_summary(s,**kwargs)
    files['index.html']='<!doctype html><meta charset=utf-8><title>NutaStack</title><style>body{font:18px system-ui;max-width:760px;margin:6vh auto;background:#141618;color:#eef1f1}a{display:block;color:#5b9bf0;padding:14px;border-bottom:1px solid #363d41}</style><small>NUTASTACK / HANDOVER</small><h1>'+escape(s.metadata.customer_name)+'</h1>'+''.join(f'<a href="{n}">{n}</a>' for n in sorted(files))
    for name,(_,art) in zip(plans.file_names(pictures),pictures,strict=True):
        files[f'Plans/{name}.svg']=art.svg()
    out=BytesIO()
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        for name,data in files.items():
            z.writestr(name,data)
    return out.getvalue()
