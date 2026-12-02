from fastapi import HTTPException
from pydantic import BaseModel, Field
from engines.routing_engine import RoutingEngine
from threading import Lock
from urllib.error import URLError

class Point(BaseModel):
    lon: float = Field(ge=-180,le=180,allow_inf_nan=False)
    lat: float = Field(ge=-90,le=90,allow_inf_nan=False)
class RouteRequest(BaseModel):
    origen: Point
    destino: Point

def install_routes(app,root):
    lock=Lock()
    @app.post('/routes/optimize')
    def optimize(body:RouteRequest):
        with lock:
            if not hasattr(app.state,'routing'):
                app.state.routing=RoutingEngine(root,app.state.edges,app.state.traffic,app.state.engine,app.state.start)
        try:
            return app.state.routing.optimize((body.origen.lon,body.origen.lat),(body.destino.lon,body.destino.lat))
        except (URLError,TimeoutError,ValueError,KeyError) as exc:
            raise HTTPException(502,'No se pudo evaluar la respuesta de OSRM') from exc
