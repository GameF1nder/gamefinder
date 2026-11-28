"""Plan offline desde exportaciones Extended JSON de juegos y tiendas.

No abre conexiones ni escribe en MongoDB. La aplicación del plan debe comprobar
que cada documento conserve los precios originales (control de concurrencia).
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
from bson import json_util
from integracion_frontend.services.common import minimo_clp
from integracion_frontend.services.precios_simulados import generar_ofertas


def planificar(juegos, tiendas, fecha):
    plataformas = sorted({p for juego in juegos for p in juego.get('plataformas', [])})
    cambios_tiendas = []
    for tienda in tiendas:
        nombre = tienda['nombre'].casefold()
        if nombre in ('steam', 'eneba'):
            nuevas = ['PC'] if nombre == 'steam' else plataformas
            cambios_tiendas.append({'filter': {'_id': tienda['_id'], 'plataformas': tienda.get('plataformas')},
                                    'update': {'$set': {'plataformas': nuevas, **({'url_base': 'https://www.eneba.com'} if nombre == 'eneba' else {})}}})
    cambios_juegos = []
    for juego in juegos:
        ofertas, metadata = generar_ofertas(juego, tiendas, fecha)
        if not ofertas:
            raise ValueError('No se generaron ofertas compatibles; revisar configuración')
        cambios_juegos.append({'filter': {'_id': juego['_id'], 'precios': juego.get('precios'), 'plataformas': juego.get('plataformas')},
                               'update': {'$set': {'precios': ofertas, 'precio_mas_barato': minimo_clp(ofertas), 'simulacionPrecios': metadata}}})
    return {'tiendas': cambios_tiendas, 'juegos': cambios_juegos}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--juegos', required=True, type=Path)
    parser.add_argument('--tiendas', required=True, type=Path)
    parser.add_argument('--salida', required=True, type=Path)
    args = parser.parse_args()
    plan = planificar(json_util.loads(args.juegos.read_text()), json_util.loads(args.tiendas.read_text()), datetime.now(timezone.utc))
    # No sobrescribir un plan anterior, que puede ser necesario para recuperación.
    with args.salida.open('x') as archivo:
        archivo.write(json_util.dumps(plan, indent=2))
    print({'juegos': len(plan['juegos']), 'tiendas': len(plan['tiendas']), 'ofertas': sum(len(c['update']['$set']['precios']) for c in plan['juegos'])})


if __name__ == '__main__':
    main()
