"""Offline handover from a single validated NutaDoc snapshot."""
from io import BytesIO, StringIO
from zipfile import ZipFile, ZIP_DEFLATED
from html import escape
import csv
from reportlab.pdfgen.canvas import Canvas
from app.renderers import render_word, render_excel, render_html, render_markdown, render_pdf
from app.renderers.pdf import _fonts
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
    if not vmware:
        from app.renderers.physical_topology import physical_topology_svg
        svg=physical_topology_svg(s,language=o.language)
        if svg:
            files['Topology.svg']=svg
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
    buf=BytesIO()
    pdf=Canvas(buf,pagesize=(595,842))
    regular,bold=_fonts(o.language)
    pdf.setFillColorRGB(.05,.13,.22)
    pdf.rect(0,670,595,172,fill=1,stroke=0)
    pdf.setFillColorRGB(.48,.92,.82)
    pdf.setFont(bold,12)
    pdf.drawString(40,785,'NUTASTACK    /    MANAGEMENT SUMMARY')
    pdf.setFillColorRGB(1,1,1)
    pdf.setFont(bold,21)
    pdf.drawString(40,733,s.metadata.customer_name[:37])
    pdf.setFont(regular,11)
    pdf.drawString(40,702,str(s.metadata.created_at))
    pdf.setFillColorRGB(.08,.2,.29)
    for i,(title,value) in enumerate([('Cluster',len(s.clusters)),('VMs',len(s.vms)),('Firewall',len(rules) or '—')]):
        pdf.setFont(bold,26)
        pdf.drawString(40+i*175,600,str(value))
        pdf.setFont(regular,12)
        pdf.drawString(40+i*175,578,title)
    pdf.setFont(bold,15)
    pdf.drawString(40,515,label('Prüfhinweise aus dem Snapshot','Snapshot review'))
    pdf.setFont(regular,10)
    for i,row in enumerate(checks[:10]):
        pdf.drawString(40,480-i*30,' · '.join(map(str,row))[:85])
    pdf.drawString(40,130,label('Details und Datenlücken siehe As-Built. Keine Live-Prüfung.','See As-Built for details and missing data. No live checks.'))
    pdf.drawString(40,100,label('Vergleich','Baseline')+' · '+(str(b.metadata.created_at) if b else '—'))
    pdf.save()
    files['Summary.pdf']=buf.getvalue()
    files['index.html']='<!doctype html><meta charset=utf-8><title>NutaStack</title><style>body{font:18px system-ui;max-width:760px;margin:6vh auto;background:#102339;color:white}a{display:block;color:#78eddb;padding:14px;border-bottom:1px solid #456}</style><small>NUTASTACK / HANDOVER</small><h1>'+escape(s.metadata.customer_name)+'</h1>'+''.join(f'<a href="{n}">{n}</a>' for n in sorted(files))
    out=BytesIO()
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        for name,data in files.items():
            z.writestr(name,data)
    return out.getvalue()
