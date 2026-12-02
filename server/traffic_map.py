import json,time,sqlite3
from contextlib import closing
from fastapi import HTTPException

def install_traffic_map(app,root):
    @app.get('/traffic-map')
    def traffic_map():
        with closing(sqlite3.connect(app.state.db)) as c:
            ids={r[0] for r in c.execute('SELECT DISTINCT edge_id FROM traffic_samples WHERE ts BETWEEN ? AND ?', (time.time()-300,time.time()))}
            ids.update(r[0] for r in c.execute('SELECT edge_id FROM pilot_samples WHERE expires>?',(time.time(),)))
        profiles=app.state.traffic.snapshot()
        if profiles is not None: ids=set(profiles)
        try:
            features=json.loads((root/'data/processed/tramos_dirigidos.geojson').read_text(encoding='utf-8'))['features']
        except (OSError,ValueError,KeyError) as exc:
            raise HTTPException(503,'Geometria no disponible') from exc
        result=[]
        for f in features:
            eid=f['properties']['id']
            if eid not in ids or eid not in app.state.edges: continue
            state=app.state.traffic.state(eid,profiles if profiles is not None else False)
            if state['estado']=='desconocido': continue
            result.append({'type':'Feature','geometry':f['geometry'],'properties':state})
        for s in app.state.engine.registry.values():
            result.append({'type':'Feature','geometry':{'type':'Point','coordinates':s['coordenadas']},'properties':{'id':s['id'],'estado':'semaforo','fuente':'OSM','fase':'desconocida'}})
        return {'type':'FeatureCollection','features':result,'modo':'experimental'}
