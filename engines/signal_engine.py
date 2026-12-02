"""Experimental fixed-cycle model; never a live traffic signal feed."""
import math

class SignalCycle:
    def __init__(self, red, green, yellow, offset=0):
        if any(not isinstance(x,(int,float)) or not math.isfinite(x) or x<=0 for x in (red,green,yellow)):
            raise ValueError('Duraciones positivas y finitas requeridas')
        if not math.isfinite(offset): raise ValueError('Offset invalido')
        self.red,self.green,self.yellow,self.offset=red,green,yellow,offset
        self.period=red+green+yellow
    def state(self,t):
        if not math.isfinite(t): raise ValueError('Tiempo invalido')
        p=(t+self.offset)%self.period
        if p<self.red: phase,end,wait='rojo',self.red,self.red-p
        elif p<self.red+self.green: phase,end,wait='verde',self.red+self.green,0
        else: phase,end,wait='amarillo',self.period,self.period-p+self.red
        return dict(estado=phase,restante_s=end-p,espera_s=wait,fuente='simulado')

class SignalEngine:
    def __init__(self,registry,config):
        self.registry={s['id']:s for s in registry}
        self.cycles={}
        for item in config:
            sid=item['id']; s=self.registry[sid]
            movement=(item['entrada'],item['salida'])
            if movement[0] not in s['entradas'] or movement[1] not in s['salidas']:
                raise ValueError('Movimiento no vinculado')
            key=(sid,*movement)
            if key in self.cycles: raise ValueError('Movimiento duplicado')
            self.cycles[key]=SignalCycle(item['rojo'],item['verde'],item['amarillo'],item.get('offset',0))
    def state(self,sid,entrada,salida,t):
        s=self.registry[sid]
        if entrada not in s['entradas'] or salida not in s['salidas']: raise ValueError('Movimiento no vinculado')
        cycle=self.cycles.get((sid,entrada,salida))
        return cycle.state(t) if cycle else dict(estado='desconocido',restante_s=None,espera_s=None,fuente=None)
