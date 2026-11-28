"""Respuestas de validación sin valores del formulario ni contexto interno."""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


async def error_validacion(request: Request, error: RequestValidationError):
    detalles = [
        {
            'type': item['type'],
            'loc': item['loc'],
            'msg': 'Revisa este campo. El valor enviado no es válido.',
        }
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={'detail': detalles},
        headers={'Cache-Control': 'no-store'},
    )
