"""Isolated experimental trip planner. Virtual signals apply in both directions."""
import json, math
from urllib.request import Request, urlopen
from fastapi import HTTPException
from pydantic import BaseModel, Field
from server.route_api import Point
from engines.routing_engine import RoutingEngine
from shapely.geometry import LineString, Point as GeoPoint
from shapely.ops import transform
from pyproj import Transformer

class Signal(Point):
    rojo: int = Field(45,ge=5,le=180)
    verde: int = Field(35,ge=5,le=180)
    amarillo: int = Field(3,ge=2,le=10)
class Trip(BaseModel):
    origen: Point
    destino: Point
    semaforos: list[Signal] = Field(default_factory=list,max_length=100)

def install_vehicle(app,root):
    @app.post('/simulation/trip')
    def trip(body:Trip):
        profiles=app.state.traffic.snapshot()
        if profiles is None: raise HTTPException(409,'Activa un horario primero')
        try:
            engine=RoutingEngine(root,app.state.edges,app.state.traffic,app.state.engine,app.state.start)
            coords=';'.join(f'{p.lon},{p.lat}' for p in (body.origen,body.destino))
            url=f'https://router.project-osrm.org/route/v1/driving/{coords}?alternatives=true&overview=full&geometries=geojson&annotations=nodes,distance,duration'
            with urlopen(Request(url,headers={'User-Agent':'VesMove/2.0 experimental'}),timeout=20) as response: data=json.load(response)
            routes=[]
            project=Transformer.from_crs(4326,32718,always_xy=True).transform
            for r in data['routes']:
                result=engine.evaluate(r,0,{},profiles)
                if result['tiempo_estimado_s'] is None: continue
                points=r['geometry']['coordinates']; line=transform(project,LineString(points))
                if line.length<=0: continue
                events=[]
                for i,s in enumerate(body.semaforos):
                    p=transform(project,GeoPoint(s.lon,s.lat))
                    if line.distance(p)<=12:
                        f=line.project(p)/line.length
                        if 0<f<1: events.append({'id':i+1,'fraccion':f,'rojo':s.rojo,'verde':s.verde,'amarillo':s.amarillo})
                events.sort(key=lambda e:e['fraccion'])
                moving=result['tiempo_base_s']+result['demora_trafico_s']; wait=0
                for e in events:
                    arrival=moving*e['fraccion']+wait
                    period=e['rojo']+e['verde']+e['amarillo']; phase=arrival%period
                    delay=e['rojo']-phase if phase<e['rojo'] else period-phase+e['rojo'] if phase>=e['rojo']+e['verde'] else 0
                    e.update(llegada_s=arrival,espera_s=delay); wait+=delay
                result.update(movimiento_s=moving, eventos=events, espera_virtual_s=wait, tiempo_estimado_s=moving+wait)
                routes.append(result)
            routes.sort(key=lambda r:(r['tiempo_estimado_s'],r['distancia_m']))
            if not routes: raise ValueError('Sin rutas transitables')
            return {'rutas':routes,'recomendada':0,'modo':'experimental'}
        except (OSError,ValueError,KeyError,IndexError) as exc: raise HTTPException(502,'No se pudo preparar recorrido OSRM') from exc
