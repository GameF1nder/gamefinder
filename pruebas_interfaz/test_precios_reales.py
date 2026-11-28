"""Contrato de la fuente externa con respuestas sintéticas, sin tocar Atlas."""
import io
import json
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import HTTPException

from integracion_frontend.services import precios_reales as source


@pytest.fixture
def provider(monkeypatch):
    calls = []
    deals = [
        {'storeID': '1', 'dealID': 'a%2Fb%3D', 'price': '12.99'},
        {'storeID': '7', 'dealID': 'gog', 'price': '8.50'},
        {'storeID': '7', 'dealID': 'gratis', 'price': '0'},
        {'storeID': '7', 'dealID': 'invalido', 'price': 'NaN'},
        {'storeID': '99', 'dealID': 'cerrada', 'price': '1'},
    ]
    def api(resource, **params):
        calls.append((resource, params))
        if resource == 'stores':
            return [{'storeID': '1', 'storeName': 'Steam', 'isActive': 1},
                    {'storeID': '7', 'storeName': 'GOG', 'isActive': 1},
                    {'storeID': '99', 'storeName': 'Tienda inactiva', 'isActive': 0}]
        if 'id' in params:
            return {'info': {'title': 'Juego de prueba Alfa'}, 'deals': deals}
        return [{'gameID': '123', 'external': 'Juego de prueba Alfa'}]
    monkeypatch.setattr(source, 'consultar_api', api)
    return calls


@pytest.mark.asyncio
async def test_consulta_publica_multitienda_con_moneda_y_plataforma_reales(env, provider):
    client, db, gid, *_ = env
    before = await db.juegos.find_one()
    response = await client.get(f'/juegos/{gid}/precios-reales')
    assert response.status_code == 200, response.text
    data = response.json()
    assert data['fuente'] == 'CheapShark'
    assert data['moneda'] == 'USD' and data['plataforma'] == 'PC'
    assert [p['price'] for p in data['ofertas']] == [0, 8.5, 12.99]
    assert {p['name'] for p in data['ofertas']} == {'Steam', 'GOG'}
    assert all(p['currency'] == 'USD' and p['platform'] == 'PC' for p in data['ofertas'])
    url = data['ofertas'][-1]['url']
    assert urlsplit(url).netloc == 'www.cheapshark.com'
    assert parse_qs(urlsplit(url).query)['dealID'] == ['a/b=']
    assert all('updatedAt' not in p for p in data['ofertas'])
    assert provider[0] == ('games', {'title': 'Juego de prueba Alfa', 'exact': 1, 'limit': 10})
    assert await db.juegos.find_one() == before


@pytest.mark.asyncio
async def test_rechaza_consolas_y_no_consulta_la_fuente(env, provider):
    client, _, _, console, *_ = env
    assert (await client.get(f'/juegos/{console}/precios-reales')).status_code == 422
    assert provider == []


def test_coincidencias_ambiguas_y_ausentes_no_fabrican_ofertas(monkeypatch):
    monkeypatch.setattr(source, 'consultar_api', lambda *a, **k: [])
    assert source.consultar_precios('Sin coincidencias')['ofertas'] == []
    monkeypatch.setattr(source, 'consultar_api', lambda *a, **k: [
        {'gameID': '1', 'external': 'Edición A'}, {'gameID': '2', 'external': 'Edición B'},
    ])
    result = source.consultar_precios('Ambiguo')
    assert len(result['candidatos']) == 2 and result['juego'] is None and not result['ofertas']
    with pytest.raises(HTTPException) as error:
        source.consultar_precios('Ambiguo', '999')
    assert error.value.status_code == 404


def test_coincidencia_parcial_unica_exige_confirmacion(monkeypatch):
    calls = []
    def api(resource, **params):
        calls.append((resource, params))
        return [] if params.get('exact') == 1 else [{'gameID': '42', 'external': 'Alfa Complete Edition'}]
    monkeypatch.setattr(source, 'consultar_api', api)
    result = source.consultar_precios('Alfa')
    assert result['candidatos'] == [{'id': '42', 'titulo': 'Alfa Complete Edition'}]
    assert result['juego'] is None and not result['ofertas']
    assert all('id' not in params for _, params in calls)


def test_cache_acotada_user_agent_y_errores_del_proveedor(monkeypatch):
    source._cache.clear()
    calls = []
    def opened(request, timeout):
        calls.append(request)
        assert request.get_header('User-agent').startswith('GameFinder/')
        return io.BytesIO(json.dumps([]).encode())
    monkeypatch.setattr(source, 'urlopen', opened)
    try:
        assert source.consultar_api('stores') == []
        assert source.consultar_api('stores') == []
        assert len(calls) == 1
        # Una entrada caducada vuelve a consultar la fuente.
        url, cached = next(iter(source._cache.items()))
        source._cache[url] = (0, cached[1])
        source.consultar_api('stores')
        assert len(calls) == 2
        def limited(*args, **kwargs):
            raise HTTPError('https://www.cheapshark.com', 429, 'Limited', {}, None)
        monkeypatch.setattr(source, 'urlopen', limited)
        with pytest.raises(HTTPException) as error:
            source.consultar_api('games', title='Nuevo')
        assert error.value.status_code == 503
        assert 'Limited' not in error.value.detail
    finally:
        source._cache.clear()
