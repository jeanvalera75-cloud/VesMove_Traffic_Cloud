"""Local experimental API. No live traffic or navigation guarantees."""
import json, sqlite3, time
from server.traffic_map import install_traffic_map
from server.route_api import install_routes
from server.simulation_api import install_simulation
from server.vehicle_api import install_vehicle
from engines.traffic_profile_engine import ProfileEngine

from pathlib import Path
from contextlib import asynccontextmanager, closing
from fastapi import FastAPI, HTTPException, Query
from engines.signal_engine import SignalEngine
from engines.traffic_engine import TrafficEngine
from pydantic import BaseModel, Field

class DemoSample(BaseModel):
    edge_id: str
    velocidad_kmh: float = Field(ge=0, le=150, allow_inf_nan=False)
ROOT=Path(__file__).resolve().parents[1]

def read(name):
    return json.loads((ROOT/'data'/name).read_text(encoding='utf-8'))

def create_app(root=ROOT):
    @asynccontextmanager
    async def lifespan(app):
        def load(name): return json.loads((root/'data'/name).read_text(encoding='utf-8'))
        graph=load('processed/grafo_vial.json')
        registry=load('processed/semaforos_registrados.json')
        app.state.edges={e['id']:e for e in graph['edges']}
        app.state.nodes=len(graph['nodes'])
        app.state.engine=SignalEngine(registry,load('config/ciclos_demo.json'))
        app.state.start=time.monotonic()
        db=root/'data'/'storage'/'vesmove.sqlite3'
        db.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute('CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            conn.execute('INSERT OR REPLACE INTO metadata VALUES (?,?)',('schema_version','1'))
        app.state.db=db
        app.state.traffic=TrafficEngine(db,app.state.edges)
        app.state.profiles=ProfileEngine(root,app.state.traffic)
        yield
    app=FastAPI(title='VesMove Traffic API',version='0.2.0',lifespan=lifespan)
    @app.get('/health')
    def health():
        with closing(sqlite3.connect(app.state.db)) as conn:
            version=conn.execute("SELECT value FROM metadata WHERE key='schema_version'").fetchone()[0]
        return {'estado':'ok','sqlite':True,'schema_version':version,'modo':'experimental','trafico_real':False,'navegacion_propia':False}
    @app.get('/roads/summary')
    def summary():
        return {'nodos':app.state.nodes,'tramos':len(app.state.edges),'restricciones_aplicadas':False}
    @app.get('/roads')
    def roads(offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=500)):
        edges=app.state.edges
        return {'total':len(edges),'offset':offset,'items':list(edges.values())[offset:offset+limit]}
    @app.get('/roads/{edge_id}')
    def road(edge_id:str):
        if edge_id not in app.state.edges: raise HTTPException(404,'Tramo no encontrado')
        return app.state.edges[edge_id]
    @app.get('/signals')
    def signals():
        return {'total':len(app.state.engine.registry),'items':list(app.state.engine.registry.values()),'modo':'experimental'}
    @app.get('/signals/{sid}')
    def signal(sid:str):
        engine=app.state.engine
        if sid not in engine.registry: raise HTTPException(404,'Semaforo no encontrado')
        return engine.registry[sid]
    @app.get('/signals/{sid}/state')
    def state(sid:str,entrada:str,salida:str):
        engine=app.state.engine
        if sid not in engine.registry: raise HTTPException(404,'Semaforo no encontrado')
        try: result=engine.state(sid,entrada,salida,time.monotonic()-app.state.start)
        except ValueError as exc: raise HTTPException(422,str(exc)) from exc
        return {'id':sid,'entrada':entrada,'salida':salida,**result,'modo':'experimental','autorizacion_circular':False}
    @app.post('/traffic/demo')
    def demo(sample: DemoSample):
        if sample.edge_id not in app.state.edges: raise HTTPException(404,'Tramo no encontrado')
        app.state.traffic.record(sample.edge_id,sample.velocidad_kmh)
        return app.state.traffic.state(sample.edge_id)
    @app.get('/traffic/{edge_id}')
    def traffic(edge_id:str):
        if edge_id not in app.state.edges: raise HTTPException(404,'Tramo no encontrado')
        return app.state.traffic.state(edge_id)
    @app.get('/traffic/{edge_id}/history')
    def history(edge_id:str,limit:int=Query(100,ge=1,le=500)):
        if edge_id not in app.state.edges: raise HTTPException(404,'Tramo no encontrado')
        return {'items':app.state.traffic.history(edge_id,limit)}
    install_traffic_map(app, root)
    install_routes(app, root)
    install_simulation(app)
    install_vehicle(app,root)
    return app
app=create_app()

