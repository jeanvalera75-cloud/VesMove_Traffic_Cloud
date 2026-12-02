from typing import Literal
from pydantic import BaseModel, Field
class Selection(BaseModel):
    activo: bool = True
    dia: Literal['laboral','sabado','domingo']='laboral'
    hora: int=Field(ge=0,le=23)
def install_simulation(app):
    @app.get('/simulation/status')
    def status(): return app.state.profiles.status()
    @app.post('/simulation/select')
    def select(body:Selection): return app.state.profiles.select(body.activo,body.dia,body.hora)
