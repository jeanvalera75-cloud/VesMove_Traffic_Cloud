"""Experimental reranking of OSRM alternatives using directed OSM node pairs."""
import json, math, time
from collections import defaultdict
from urllib.request import Request, urlopen

class RoutingEngine:
    def __init__(self, root, edges, traffic, signals, start):
        self.traffic, self.signals, self.start = traffic, signals, start
        ways={e['id']:e['nodes'] for e in json.loads((root/'data/raw/VillaElSalvador.topology.json').read_text(encoding='utf-8'))['elements'] if e['type']=='way'}
        pairs=defaultdict(set)
        for eid,e in edges.items():
            w,a,b,d=map(int,eid.split(':'))
            nodes=ways.get(w,[])[a:b+1]
            if d==-1: nodes=nodes[::-1]
            if not nodes or nodes[0]!=e['origen'] or nodes[-1]!=e['destino']: continue
            for u,v in zip(nodes,nodes[1:]): pairs[u,v].add(eid)
        self.pairs={p:next(iter(ids)) for p,ids in pairs.items() if len(ids)==1}
        self.signal_nodes={s['osm_id']:sid for sid,s in signals.registry.items()}

    def evaluate(self, route, elapsed, cache, profiles=None):
        base=float(route['duration']); distance=float(route['distance'])
        extra=wait=matched=observed=0.0; stopped=False; unknown_signals=0; configured=0
        for leg in route['legs']:
            ann=leg['annotation']; nodes=ann['nodes']; ds=ann['distance']; ts=ann['duration']
            if len(nodes)!=len(ds)+1 or len(ds)!=len(ts): continue
            ids=[self.pairs.get((u,v)) for u,v in zip(nodes,nodes[1:])]
            passed=0.0
            for i,(eid,dist,dur) in enumerate(zip(ids,ds,ts)):
                delay=0.0; state=None
                if eid:
                    matched+=dist
                    if eid not in cache: cache[eid]=self.traffic.state(eid,profiles)
                    state=cache[eid]; speed=state['velocidad_kmh']
                    if speed is not None:
                        observed+=dist
                        if speed==0 and dist>0: stopped=True
                        elif speed>0: delay=max(0,dist*3.6/speed-dur)
                extra+=delay; passed+=dur+delay
                sid=self.signal_nodes.get(nodes[i+1])
                if sid and i+1<len(ids):
                    key=(sid,eid,ids[i+1]); cycle=self.signals.cycles.get(key)
                    if cycle is None: unknown_signals+=1
                    elif state is None or state['velocidad_kmh'] is None:
                        # Expected wait for uniform arrivals, not a real countdown.
                        w=(cycle.red+cycle.yellow)**2/(2*cycle.period)
                        wait+=w; configured+=1
        return {'distancia_m':distance,'tiempo_base_s':base,'demora_trafico_s':round(extra,2),'demora_semaforos_s':round(wait,2),'tiempo_estimado_s':None if stopped else round(base+extra+wait,2),'cobertura_grafo_pct':round(min(100,100*matched/distance),1) if distance else 0,'cobertura_trafico_pct':round(min(100,100*observed/distance),1) if distance else 0,'semaforos_estimados':configured,'semaforos_sin_ciclo':unknown_signals,'geometria':route['geometry']}

    def optimize(self, origin, destination):
        coords=';'.join(f'{p[0]:.7f},{p[1]:.7f}' for p in (origin,destination))
        url=f'https://router.project-osrm.org/route/v1/driving/{coords}?alternatives=true&overview=full&geometries=geojson&annotations=nodes,distance,duration'
        with urlopen(Request(url,headers={'User-Agent':'VesMove/1.0 (experimental)','Accept':'application/json'}),timeout=15) as response:
            data=json.load(response)
        if data.get('code')!='Ok' or not data.get('routes'): raise ValueError('OSRM no devolvio rutas')
        profiles=self.traffic.snapshot(); cache={}; routes=[self.evaluate(r,time.monotonic()-self.start,cache,profiles if profiles is not None else False) for r in data['routes']]
        routes.sort(key=lambda r:(r['tiempo_estimado_s'] is None,r['tiempo_estimado_s'] or 0,r['distancia_m']))
        return {'modo':'experimental','fuente_trafico':'simulado','recomendada':0 if routes[0]['tiempo_estimado_s'] is not None else None,'rutas':routes,'aviso':'Estimaciones no validadas; cobertura parcial y ciclos ficticios. OSRM puede devolver una sola ruta.'}
