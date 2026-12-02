"""Perfiles artificiales por hora, aislados de las muestras históricas."""
import sqlite3, json, time, hashlib
from contextlib import closing
from shapely.geometry import shape
from shapely.ops import transform, unary_union
from pyproj import Transformer

class ProfileEngine:
    def __init__(self, root, traffic):
        self.db=traffic.db
        self.traffic=traffic
        self.config=json.loads((root/'data/config/traffic_profiles.json').read_text(encoding='utf-8'))
        features=json.loads((root/'data/processed/tramos_dirigidos.geojson').read_text(encoding='utf-8'))['features']
        project=Transformer.from_crs(4326,32718,always_xy=True).transform
        def main(f): return 'pastor sevilla' in (f['properties'].get('nombre') or '').lower()
        corridor=unary_union([transform(project,shape(f['geometry'])) for f in features if main(f)]).buffer(300)
        self.edges={f['properties']['id']: ('pastor' if main(f) else 'avenidas' if f['properties']['tipo'] in ('primary','secondary','tertiary') else 'calles') for f in features if f['properties']['id'] in traffic.edges and corridor.covers(transform(project,shape(f['geometry'])))}
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS traffic_profiles (edge_id TEXT, dia TEXT, hora INTEGER, speed REAL NOT NULL, PRIMARY KEY(edge_id,dia,hora))')
            c.execute('CREATE TABLE IF NOT EXISTS simulation_state (id INTEGER PRIMARY KEY CHECK(id=1), activo INTEGER, dia TEXT, hora INTEGER)')
            c.execute("INSERT OR IGNORE INTO simulation_state VALUES (1,0,'laboral',7)")
            c.execute('DELETE FROM traffic_profiles')
            rows=[]
            for eid,group in self.edges.items():
                base=traffic.reference(eid)
                variation=(int(hashlib.sha256(eid.rsplit(':',1)[0].encode()).hexdigest()[:8],16)%11-5)/100
                for day,factor in self.config['dias'].items():
                    for hour,ratio in enumerate(self.config[group]):
                        speed=base*min(1,max(.08,1-(1-ratio)*factor+variation))
                        rows.append((eid,day,hour,round(speed,2)))
            c.executemany('INSERT INTO traffic_profiles VALUES (?,?,?,?)',rows)
    def status(self):
        with closing(sqlite3.connect(self.db)) as c:
            active,day,hour=c.execute('SELECT activo,dia,hora FROM simulation_state WHERE id=1').fetchone()
        return {'activo':bool(active),'dia':day,'hora':hour,'tramos':len(self.edges),'fuente':'perfil_simulado'}
    def select(self,active,day,hour):
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute('UPDATE simulation_state SET activo=?,dia=?,hora=? WHERE id=1',(int(active),day,hour))
        return self.status()
