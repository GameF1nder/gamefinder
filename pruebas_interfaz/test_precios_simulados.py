from datetime import datetime, timezone
from copy import deepcopy
from bson import ObjectId
import pytest
from integracion_frontend.services.precios_simulados import generar_ofertas
from scripts.planificar_precios_simulados import planificar


def datos():
    return ({'_id': ObjectId(), 'titulo': 'Prueba', 'plataformas': ['PC', 'PS5', 'Xbox', 'Switch'],
             'precios': [{'precio': 20000, 'moneda': 'CLP'}]},
            [{'_id': ObjectId(), 'nombre': 'Steam', 'plataformas': ['PC']},
             {'_id': ObjectId(), 'nombre': 'Eneba', 'plataformas': ['PC']},
             {'_id': ObjectId(), 'nombre': 'PlayStation Store', 'plataformas': ['PS5']}])


def test_simulacion_separa_plataformas_sin_inventar_disponibilidad():
    juego, tiendas = datos()
    original = deepcopy(juego)
    fecha = datetime.now(timezone.utc)
    ofertas, meta = generar_ofertas(juego, tiendas, fecha)
    assert juego == original
    assert len(ofertas) == 6
    assert {p['plataforma'] for p in ofertas if p['tiendaId'] == tiendas[0]['_id']} == {'PC'}
    assert {p['plataforma'] for p in ofertas if p['tiendaId'] == tiendas[1]['_id']} == set(juego['plataformas'])
    assert all(p['simulado'] and p['moneda'] == 'CLP' and p['urlProducto'] is None for p in ofertas)
    assert all(15000 <= p['precio'] <= 28000 for p in ofertas)
    assert len({(p['tiendaId'], p['plataforma'], p['moneda']) for p in ofertas}) == len(ofertas)
    assert len({p['ofertaId'] for p in ofertas}) == len(ofertas)
    assert len({p['precio'] for p in ofertas}) > 1
    assert generar_ofertas({**juego, 'precios': ofertas, 'simulacionPrecios': meta}, tiendas, fecha) == (ofertas, meta)


def test_plan_no_escribe_y_conserva_condiciones_y_campos_ajenos():
    juego, tiendas = datos()
    plan = planificar([juego], tiendas, datetime.now(timezone.utc))
    cambio = plan['juegos'][0]
    assert cambio['filter']['precios'] == juego['precios']
    assert cambio['filter']['plataformas'] == juego['plataformas']
    assert set(cambio['update']['$set']) == {'precios', 'precio_mas_barato', 'simulacionPrecios'}
    assert plan['tiendas'][0]['update']['$set']['plataformas'] == ['PC']
    assert set(plan['tiendas'][1]['update']['$set']['plataformas']) == set(juego['plataformas'])
    assert cambio['update']['$set']['precio_mas_barato']['precio'] == min(p['precio'] for p in cambio['update']['$set']['precios'])


def test_sin_base_no_inventa_un_precio():
    juego, tiendas = datos()
    juego['precios'] = [{'precio': 10, 'moneda': 'USD'}]
    with pytest.raises(ValueError):
        generar_ofertas(juego, tiendas, datetime.now(timezone.utc))


@pytest.mark.asyncio
async def test_admin_guarda_marca_simulacion_en_backend(env):
    from pruebas_interfaz.test_ofertas import admin, add
    client, db, gid, tid = await admin(env)
    oferta = await add(client, gid, tid)
    assert oferta['simulado'] is True and oferta['fuente'] == 'simulacion-manual'
    respuesta = await client.put(f"/juegos/{gid}/ofertas/{oferta['ofertaId']}", json={'precio': 19000})
    assert respuesta.status_code == 200
    assert respuesta.json()['precios'][0]['simulado'] is True
