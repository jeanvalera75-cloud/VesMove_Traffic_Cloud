"""Experimental traffic estimates; simulated samples only."""
import sqlite3,time,statistics
from contextlib import closing

BASE={'motorway':80,'trunk':60,'primary':50,'secondary':40,'tertiary':35,'residential':25,'living_street':10,'service':15,'unclassified':25}
class TrafficEngine:
    def __init__(self,db,edges):
        self.db,self.edges=db,edges
        with closing(sqlite3.connect(db)) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS traffic_samples (id INTEGER PRIMARY KEY, edge_id TEXT NOT NULL, speed REAL NOT NULL, ts REAL NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS pilot_samples (edge_id TEXT PRIMARY KEY, speed REAL NOT NULL, expires REAL NOT NULL)')
            c.execute('CREATE INDEX IF NOT EXISTS traffic_edge_ts ON traffic_samples(edge_id,ts)')
    def record(self,edge_id,speed):
        with closing(sqlite3.connect(self.db)) as c,c:
            now=time.time()
            c.execute('DELETE FROM traffic_samples WHERE ts < ?', (now-86400,))
            c.execute('INSERT INTO traffic_samples(edge_id,speed,ts) VALUES (?,?,?)',(edge_id,speed,now))
    def history(self,edge_id,limit=100):
        with closing(sqlite3.connect(self.db)) as c:
            return [{'velocidad_kmh':s,'timestamp':t,'fuente':'simulado'} for s,t in c.execute('SELECT speed,ts FROM traffic_samples WHERE edge_id=? ORDER BY ts DESC,id DESC LIMIT ?', (edge_id,limit))]
    def reference(self,edge_id):
        e=self.edges[edge_id]
        base=BASE.get(e['tipo'].removesuffix('_link'),25)
        if e['tipo'].endswith('_link'): base=min(base,35)
        raw=e.get('maxspeed_osm')
        if isinstance(raw,str) and raw.isdigit() and int(raw)>0: base=min(base,int(raw))
        return base
    def snapshot(self):
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('BEGIN')
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name='simulation_state'").fetchone(): return None
            active,day,hour=c.execute('SELECT activo,dia,hora FROM simulation_state WHERE id=1').fetchone()
            if not active: return None
            return dict(c.execute('SELECT edge_id,speed FROM traffic_profiles WHERE dia=? AND hora=?',(day,hour)))
    def state(self,edge_id,profiles=None):
        e=self.edges[edge_id]; now=time.time(); base=self.reference(edge_id)
        if profiles is None: profiles=self.snapshot()
        elif profiles is False: profiles=None
        profile=profiles.get(edge_id) if profiles is not None else None
        with closing(sqlite3.connect(self.db)) as c:
            pilot=c.execute('SELECT speed,expires FROM pilot_samples WHERE edge_id=? AND expires>?',(edge_id,now)).fetchone()
            rows=c.execute('SELECT speed,ts FROM traffic_samples WHERE edge_id=? AND ts BETWEEN ? AND ? ORDER BY ts DESC,id DESC LIMIT 100',(edge_id,now-300,now)).fetchall()
        if profiles is not None:
            pilot=None; rows=[]
        if profile is not None: rows=[(profile,now)]*3
        if pilot: rows=[(pilot[0],pilot[1]-1800)]*3
        n=len(rows); speed=statistics.median(s for s,t in rows) if n>=3 else None
        ratio=speed/base if speed is not None else None
        status='desconocido' if ratio is None else 'fluido' if ratio>=.75 else 'moderado' if ratio>=.45 else 'congestionado' if ratio>=.2 else 'severo'
        base_s=e['longitud_m']*3.6/base
        # Zero speed has no finite ETA; do not fabricate one.
        delay=max(0,e['longitud_m']*3.6/speed-base_s) if speed is not None and speed>0 else None
        return {'id':edge_id,'estado':status,'fuente':'simulado' if n else 'sin_datos','escenario':'perfil_horario' if profile is not None else 'pastor_sevilla' if pilot else None,'referencia_kmh':base,'referencia_fuente':'hipotesis_por_tipo_vial','velocidad_kmh':speed,'muestras':0 if pilot or profile is not None else n,'suficiencia_muestras':'escenario_artificial' if pilot or profile is not None else 'suficiente' if n>=3 else 'insuficiente','confianza_real':None,'antiguedad_s':round(now-rows[0][1],1) if n else None,'demora_s':round(delay,2) if delay is not None else None,'tiempo_base_s':round(base_s,2)}
