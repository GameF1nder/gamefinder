import io
import json
from datetime import datetime, timedelta, timezone
from urllib.error import URLError

import pytest

from integracion_frontend.services import monedas


@pytest.fixture(autouse=True)
def cache_limpia(monkeypatch):
    monkeypatch.setattr(monedas, '_cache', None)
    monkeypatch.setattr(monedas, '_expires', 0)
    monkeypatch.setattr(monedas, '_retry_after', 0)


def rows():
    today = datetime.now(timezone.utc).date().isoformat()
    return [{'date': today, 'base': 'USD', 'quote': 'CLP', 'rate': 1000},
            {'date': today, 'base': 'USD', 'quote': 'EUR', 'rate': 0.8}]


def reply(monkeypatch, data):
    calls = []
    def opened(request, timeout):
        calls.append(request.full_url)
        return io.BytesIO(json.dumps(data).encode())
    monkeypatch.setattr(monedas, 'urlopen', opened)
    return calls


@pytest.mark.asyncio
async def test_endpoint_tasas_cache_y_ausencia_de_escrituras(env, monkeypatch):
    client, db, *_ = env
    before = await db.juegos.find().to_list(100)
    calls = reply(monkeypatch, rows())
    for _ in range(2):
        response = await client.get('/monedas/tasas')
        assert response.status_code == 200
        data = response.json()
        assert data['base'] == 'USD' and data['tasas'] == {'USD': 1, 'CLP': 1000, 'EUR': 0.8}
        assert data['fuente'] == 'Frankfurter'
        assert set(data['fechas']) == {'CLP', 'EUR'}
    assert len(calls) == 1
    assert await db.juegos.find().to_list(100) == before


@pytest.mark.asyncio
@pytest.mark.parametrize('invalid', ['negative', 'nan', 'missing', 'old', 'future', 'malformed'])
async def test_rechaza_tasas_invalidas_y_reintentos_excesivos(env, monkeypatch, invalid):
    client, *_ = env
    data = rows()
    if invalid == 'negative': data[0]['rate'] = -1
    if invalid == 'nan': data[0]['rate'] = float('nan')
    if invalid == 'missing': data.pop()
    if invalid == 'old': data[0]['date'] = (datetime.now(timezone.utc).date() - timedelta(days=8)).isoformat()
    if invalid == 'future': data[0]['date'] = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    if invalid == 'malformed': data = {'error': 'detalle interno del proveedor'}
    calls = reply(monkeypatch, data)
    for _ in range(2):
        response = await client.get('/monedas/tasas')
        assert response.status_code == 503
        assert 'detalle interno del proveedor' not in response.text
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_fuente_inaccesible_comunica_error(env, monkeypatch):
    client, *_ = env
    def offline(*args, **kwargs):
        raise URLError('error interno')
    monkeypatch.setattr(monedas, 'urlopen', offline)
    response = await client.get('/monedas/tasas')
    assert response.status_code == 503
    assert 'error interno' not in response.text


@pytest.mark.asyncio
async def test_cache_vencida_no_oculta_un_fallo_de_actualizacion(env, monkeypatch):
    client, *_ = env
    reply(monkeypatch, rows())
    assert (await client.get('/monedas/tasas')).status_code == 200
    monkeypatch.setattr(monedas, '_expires', 0)
    def offline(*args, **kwargs):
        raise URLError('fuente caída')
    monkeypatch.setattr(monedas, 'urlopen', offline)
    assert (await client.get('/monedas/tasas')).status_code == 503
