"""Errores HTTP seguros y comprobación de almacenamiento sin DDL al arrancar."""
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi.responses import JSONResponse
from app.personas import StoreConflict, StoreUnavailable, StoreValidation, backend, personas
from integracion_frontend import config


def migration_guard(request):
    if not config.MIGRATION_READ_ONLY or request.method in ('GET', 'HEAD', 'OPTIONS'):
        return None
    headers = {'Cache-Control':'no-store', 'Retry-After':'60', 'X-Content-Type-Options':'nosniff'}
    # El padre puede interceptar /interfaz antes de su CORSMiddleware.
    # Solo se refleja un origen expresamente autorizado, nunca un comodín.
    origin = request.headers.get('origin')
    if origin in config.CORS_ORIGINS:
        headers.update({'Access-Control-Allow-Origin':origin, 'Access-Control-Allow-Credentials':'true', 'Vary':'Origin'})
    return JSONResponse(status_code=503, content={
        'detail':'La plataforma está temporalmente en modo de solo lectura. Intenta nuevamente en unos minutos.',
        'solo_lectura':True}, headers=headers)


def register_handlers(app):
    @app.exception_handler(StoreUnavailable)
    async def unavailable(request, error):
        reference = uuid.uuid4().hex[:12]
        logging.getLogger('gamefinder').error('Almacenamiento de cuentas no disponible referencia=%s', reference)
        return JSONResponse(status_code=503, content={'detail':'No pudimos acceder a las cuentas. Intenta nuevamente.',
                                                     'referencia':reference}, headers={'Cache-Control':'no-store'})

    @app.exception_handler(StoreConflict)
    async def conflict(request, error):
        return JSONResponse(status_code=409, content={'detail':'El registro ya existe o cambió. Vuelve a cargarlo.'},
                            headers={'Cache-Control':'no-store'})

    @app.exception_handler(StoreValidation)
    async def invalid(request, error):
        return JSONResponse(status_code=422, content={'detail':str(error)}, headers={'Cache-Control':'no-store'})


@asynccontextmanager
async def storage_lifespan(app):
    if backend() == 'mysql':
        try:
            await personas(None).health()
        except StoreUnavailable:
            raise RuntimeError('MySQL de cuentas no está disponible o su esquema no está preparado') from None
    yield
