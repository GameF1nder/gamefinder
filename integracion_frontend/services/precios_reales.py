"""Consultas bajo demanda a CheapShark. PC/USD, sin escrituras en MongoDB."""
import json
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, unquote
from urllib.request import Request, urlopen

from fastapi import HTTPException

BASE = 'https://www.cheapshark.com/api/1.0/'
_cache = OrderedDict()
_lock = threading.Lock()


def consultar_api(recurso, **parametros):
    url = BASE + recurso + '?' + urlencode(parametros)
    with _lock:
        cached = _cache.get(url)
        if cached and cached[0] > time.monotonic():
            _cache.move_to_end(url)
            return cached[1]
    request = Request(url, headers={
        'User-Agent': 'GameFinder/1.0 (+https://github.com/GameF1nder/gamefinder)',
        'Accept': 'application/json',
    })
    try:
        with urlopen(request, timeout=8) as response:
            data = json.loads(response.read(2_000_000))
    except HTTPError as error:
        if error.code == 429:
            raise HTTPException(503, 'La fuente de precios alcanzó su límite. Intenta más tarde.') from None
        raise HTTPException(502, 'La fuente de precios no está disponible. Intenta nuevamente.') from None
    except (URLError, TimeoutError, ValueError, OSError):
        raise HTTPException(502, 'No pudimos consultar la fuente de precios. Intenta nuevamente.') from None
    with _lock:
        _cache[url] = (time.monotonic() + 300, data)
        _cache.move_to_end(url)
        while len(_cache) > 128:
            _cache.popitem(last=False)
    return data


def precio_valido(valor):
    try:
        precio = Decimal(str(valor))
        return float(precio) if precio.is_finite() and 0 <= precio <= 1_000_000_000 else None
    except InvalidOperation:
        return None


def candidatos_de_api(encontrados):
    if not isinstance(encontrados, list):
        raise HTTPException(502, 'La fuente devolvió una respuesta inesperada.')
    return [{'id': row['gameID'], 'titulo': row['external']} for row in encontrados
            if isinstance(row, dict) and isinstance(row.get('gameID'), str)
            and row['gameID'].isdigit() and isinstance(row.get('external'), str)]


def consultar_precios(titulo, proveedor_id=None):
    candidatos = candidatos_de_api(consultar_api('games', title=titulo, exact=1, limit=10))
    exactos = bool(candidatos)
    if not candidatos:
        candidatos = candidatos_de_api(consultar_api('games', title=titulo, exact=0, limit=10))
    seleccionado = proveedor_id or (candidatos[0]['id'] if exactos and len(candidatos) == 1 else None)
    resultado = {'fuente': 'CheapShark', 'plataforma': 'PC', 'moneda': 'USD',
                 'candidatos': candidatos, 'juego': None, 'ofertas': []}
    if seleccionado is None:
        return resultado
    if seleccionado not in [row['id'] for row in candidatos]:
        raise HTTPException(404, 'La edición seleccionada no coincide con la búsqueda de este juego.')
    juego = consultar_api('games', id=seleccionado)
    tiendas = consultar_api('stores')
    if (not isinstance(juego, dict) or not isinstance(juego.get('info'), dict)
            or not isinstance(juego['info'].get('title'), str)
            or not isinstance(juego.get('deals'), list) or not isinstance(tiendas, list)):
        raise HTTPException(502, 'La fuente devolvió una respuesta inesperada.')
    nombres = {row['storeID']: row['storeName'] for row in tiendas if isinstance(row, dict)
               and row.get('isActive') == 1 and isinstance(row.get('storeID'), str)
               and isinstance(row.get('storeName'), str)}
    ofertas = []
    for oferta in juego['deals']:
        if not isinstance(oferta, dict):
            continue
        precio = precio_valido(oferta.get('price'))
        tienda = nombres.get(oferta.get('storeID'))
        deal_id = oferta.get('dealID')
        if precio is None or not tienda or not isinstance(deal_id, str) or not deal_id:
            continue
        ofertas.append({'id': deal_id, 'storeId': 'cheapshark:' + oferta['storeID'],
                        'name': tienda, 'price': precio, 'currency': 'USD', 'platform': 'PC',
                        'url': 'https://www.cheapshark.com/redirect?' + urlencode({'dealID': unquote(deal_id)})})
    resultado.update(juego={'id': seleccionado, 'titulo': juego['info'].get('title')},
                     ofertas=sorted(ofertas, key=lambda row: (row['price'], row['name'])),
                     consultadoEn=datetime.now(timezone.utc).isoformat())
    return resultado
