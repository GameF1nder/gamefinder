"""Generación determinista de precios ilustrativos; nunca consulta tiendas.

La lista de plataformas del juego limita siempre las ofertas generadas.
Los valores base provienen del catálogo existente, no son cotizaciones.
"""
from hashlib import sha256
import math

VERSION = 'simulacion-v1'


def generar_ofertas(juego, tiendas, fecha):
    bases = [p['precio'] for p in juego.get('precios', [])
             if p.get('moneda') == 'CLP' and isinstance(p.get('precio'), (int, float))
             and not isinstance(p['precio'], bool) and math.isfinite(p['precio']) and p['precio'] >= 0]
    if not bases:
        raise ValueError('El juego necesita un precio base CLP revisado antes de simular')
    # En una segunda ejecución conservar la base evita reducir precios sucesivamente.
    base = juego.get('simulacionPrecios', {}).get('baseCLP', min(bases))
    if isinstance(base, bool) or not isinstance(base, (int, float)) or not math.isfinite(base) or base < 0:
        raise ValueError('Base CLP inválida')
    plataformas = sorted(set(juego.get('plataformas') or []))
    ofertas = []
    for tienda in sorted(tiendas, key=lambda t: str(t['_id'])):
        nombre = tienda['nombre'].casefold()
        admitidas = ['PC'] if nombre == 'steam' else plataformas if nombre == 'eneba' else tienda.get('plataformas') or []
        for plataforma in plataformas:
            if plataforma not in admitidas:
                continue
            identidad = f"{juego['_id']}:{tienda['_id']}:{plataforma}:CLP:{VERSION}"
            digest = sha256(identidad.encode()).hexdigest()
            factor = (0.80 if nombre == 'eneba' else 0.95) + int(digest[:4], 16) % 21 / 100
            factor *= 1 if plataforma == 'PC' else 1.15
            precio = 0 if base == 0 else max(990, int(base * factor / 100) * 100 + 90)
            ofertas.append({'ofertaId': digest[:24], 'tiendaId': tienda['_id'],
                            'plataforma': plataforma, 'precio': precio, 'moneda': 'CLP',
                            'simulado': True, 'fuente': VERSION,
                            'urlProducto': None, 'fechaActualizacion': fecha})
    return ofertas, {'version': VERSION, 'baseCLP': base, 'fechaGeneracion': fecha}
