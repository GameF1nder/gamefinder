from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from integracion_frontend.limiter import limiter
from integracion_frontend.services.monedas import obtener_tasas

router = APIRouter(prefix='/monedas', tags=['Monedas'])


@router.get('/tasas')
@limiter.limit('60/minute')
async def tasas_de_referencia(request: Request):
    return await run_in_threadpool(obtener_tasas)
