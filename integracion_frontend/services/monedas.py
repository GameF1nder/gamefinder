"""Tasas de referencia para visualización. Mantiene los importes originales."""
import json
import math
import threading
import time
from datetime import date, datetime, timedelta, timezone
from urllib.request import Request, urlopen
from urllib.error import URLError

from fastapi import HTTPException

URL = 'https://api.frankfurter.dev/v2/rates?base=USD&quotes=CLP,EUR'
_cache = None
_expires = 0
_retry_after = 0
_lock = threading.Lock()


def obtener_tasas():
    global _cache, _expires, _retry_after
    with _lock:
        now = time.monotonic()
        if _cache is not None and now < _expires:
            return _cache
        if now < _retry_after:
            raise HTTPException(503, 'El tipo de cambio no está disponible. Intenta más tarde.')
        try:
            request = Request(URL, headers={'User-Agent': 'GameFinder/1.0 (+https://github.com/GameF1nder/gamefinder)'})
            with urlopen(request, timeout=8) as response:
                rows = json.loads(response.read(100_000))
            if not isinstance(rows, list):
                raise ValueError('Formato inesperado')
            rates = {'USD': 1.0}
            dates = {}
            today = datetime.now(timezone.utc).date()
            for row in rows:
                if not isinstance(row, dict) or row.get('base') != 'USD' or row.get('quote') not in ('CLP', 'EUR'):
                    continue
                value = row.get('rate')
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                    raise ValueError('Tasa inválida')
                observed = date.fromisoformat(row['date'])
                if not today - timedelta(days=7) <= observed <= today:
                    raise ValueError('Fecha inválida o vencida')
                rates[row['quote']] = value
                dates[row['quote']] = observed.isoformat()
            if set(rates) != {'USD', 'CLP', 'EUR'}:
                raise ValueError('Faltan tasas')
        except (URLError, TimeoutError, OSError, ValueError, TypeError, KeyError):
            _retry_after = time.monotonic() + 60
            raise HTTPException(503, 'No pudimos obtener un tipo de cambio válido. Se conservan los precios originales.') from None
        _cache = {'base': 'USD', 'tasas': rates, 'fechas': dates,
                  'fuente': 'Frankfurter', 'urlFuente': 'https://frankfurter.dev/'}
        _expires = time.monotonic() + 3600
        _retry_after = 0
        return _cache
