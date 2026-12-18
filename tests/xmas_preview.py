from app.api.export import handover, ExportRequest
from app.models.snapshot import Snapshot
import io,zipfile
def sample(day,used):
    stamp=f'2026-12-{day:02d}T12:00:00Z'
    src=dict(namespace='test',api_version='v4',collected_at=stamp)
    rule=dict(product='Demo',product_id='demo',source='10.1.1.1',source_type='VM',src_vlan='10',destination='10.1.1.2',destination_type='VM',dst_vlan='10',protocol='TCP',port='9440',service='HTTPS',notes='')
    return Snapshot(metadata=dict(customer_name='ExampleCompany',created_by='ML',created_at=stamp,pc_version='demo'),clusters=[dict(uuid='c1',name='DemoCluster',source=src,storage_pools=[dict(uuid='p1',name='DemoPool',source=src,capacity_bytes=100*2**30,used_bytes=used*2**30)])],nutaflow=dict(source=src,project_id='d',project_name='test',firewall_matrix=[rule]))
for mask in [False,True]:
    body=ExportRequest(snapshot=sample(11,60),baseline=sample(1,50),options={'masked':mask})
    data=handover(body).body
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        print(z.namelist())
        assert not z.testzip()
        assert ('Check-TCP.ps1' in z.namelist())!=mask
        if not mask:
            assert b'1.0;40' in z.read('Capacity.csv')
            open('Demo-Handover.zip','wb').write(data)
        else:
            assert b'ExampleCompany' not in z.read('index.html')
