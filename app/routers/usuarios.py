"""Registro/login públicos; datos privados limitados al titular o administrador."""
from datetime import datetime, timezone

import bcrypt
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.database import get_db
from app.security import crear_access_token, get_current_user, get_admin, propietario, propietario_o_admin
from integracion_frontend import config
from integracion_frontend.services.common import publico
from starlette.concurrency import run_in_threadpool

from app.limiter import limiter
from app.personas import personas, StoreConflict

router = APIRouter(prefix="/usuarios", tags=["Usuarios"])


def serializar(valor):
    return jsonable_encoder(valor, custom_encoder={ObjectId: str})


def validar_id(valor):
    if not ObjectId.is_valid(valor):
        raise HTTPException(status_code=400, detail="Formato de ID inválido")
    return ObjectId(valor)


class LoginRequest(BaseModel):
    correo: str
    contrasena: str


class PreferenciasCreate(BaseModel):
    precioMin: float = 0
    precioMax: float = 999999
    generos: list[str] = Field(default_factory=list)


class UsuarioCreate(BaseModel):
    nombre: str
    correo: str
    contrasenaHash: str
    preferencias: PreferenciasCreate | None = None


@router.get("/")
async def listar_usuarios(
    skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100),
    db: AsyncIOMotorDatabase = Depends(get_db),
    usuario_actual: dict = Depends(get_admin),
):
    usuarios = await personas(db).users(skip, limit)
    return [publico(u) for u in usuarios]


# Importante: las rutas estáticas van antes de /{usuario_id}.

@router.post("/login")
@limiter.limit("5/minute")
async def login_usuario(
    request: Request,
    credenciales: LoginRequest,
    db: AsyncIOMotorDatabase = Depends(get_db)
):
    # 1. Buscar usuario
    usuario = await personas(db).user_email(credenciales.correo, active=True)

    if not usuario:
        raise HTTPException(
            status_code=401,
            detail="Correo o contraseña incorrectos"
        )

    # 2. Verificar contraseña
    try:
        valido = await run_in_threadpool(bcrypt.checkpw,
            credenciales.contrasena.encode("utf-8"),
            usuario.get("contrasenaHash", "").encode("utf-8")
        )
    except (ValueError, TypeError):
        valido = False

    if not valido:
        raise HTTPException(
            status_code=401,
            detail="Correo o contraseña incorrectos"
        )

    # 3. Generar token JWT
    token = await crear_access_token(str(usuario["_id"]), db)

    # 4. Devolver token y datos públicos
    return {
        "access_token": token,
        "token_type": "bearer",
        "usuario": {
            "id": str(usuario["_id"]),
            "nombre": usuario["nombre"],
            "correo": usuario["correo"]
        }
    }


@router.post("/logout")
async def cerrar_sesion(response: Response, db=Depends(get_db), usuario_actual=Depends(get_current_user)):
    await personas(db).revoke_session(usuario_actual["_sessionId"])
    response.delete_cookie(config.COOKIE_NAME, path="/", httponly=True,
                           secure=config.COOKIE_SECURE, samesite=config.COOKIE_SAMESITE)
    return {"mensaje": "Sesión cerrada"}


@router.post("/", status_code=201)
@limiter.limit("5/minute")
async def crear_usuario(request: Request, datos: UsuarioCreate, db: AsyncIOMotorDatabase = Depends(get_db)):
    """Conserva la entrada contrasenaHash que ya usa el proyecto."""
    if not datos.contrasenaHash.startswith(("$2a$", "$2b$", "$2y$")):
        raise HTTPException(status_code=400, detail="contrasenaHash debe ser un hash bcrypt")
    if await personas(db).user_email(datos.correo):
        raise HTTPException(status_code=409, detail="El correo ya está registrado")
    documento = {
        "nombre": datos.nombre, "correo": datos.correo,
        "contrasenaHash": datos.contrasenaHash,
        "fechaRegistro": datetime.now(timezone.utc),
        "preferencias": datos.preferencias.model_dump() if datos.preferencias else None,
        "listaDeseados": [], "rol": "usuario", "activo": True,
    }
    try:
        return publico(await personas(db).create_user(documento))
    except StoreConflict:
        raise HTTPException(409, "El correo ya está registrado")


@router.get("/{usuario_id}")
async def obtener_usuario_por_id(usuario_id: str, db: AsyncIOMotorDatabase = Depends(get_db),
                                 usuario_actual=Depends(get_current_user)):
    propietario_o_admin(usuario_id, usuario_actual)
    usuario = await personas(db).user(validar_id(usuario_id))
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return publico(usuario)


@router.put("/{usuario_id}/deseados/{juego_id}")
async def agregar_a_deseados(
    usuario_id: str, juego_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    usuario_actual: dict = Depends(get_current_user),
):
    propietario(usuario_id, usuario_actual)
    usuario_oid, juego_oid = validar_id(usuario_id), validar_id(juego_id)
    if not await personas(db).user(usuario_oid):
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if not await db.juegos.find_one({"_id": juego_oid, "activo": {"$ne": False}}):
        raise HTTPException(status_code=404, detail="Juego no encontrado")
    added = await personas(db).add_desired(usuario_oid, juego_oid, datetime.now(timezone.utc))
    if not added:
        raise HTTPException(status_code=409, detail="El juego ya está en deseados")
    return {"mensaje": "Juego agregado a deseados exitosamente"}


@router.delete("/{usuario_id}/deseados/{juego_id}")
async def eliminar_de_deseados(
    usuario_id: str, juego_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    usuario_actual: dict = Depends(get_current_user),
):
    propietario(usuario_id, usuario_actual)
    usuario_oid, juego_oid = validar_id(usuario_id), validar_id(juego_id)
    exists, removed = await personas(db).remove_desired(usuario_oid, juego_oid)
    if not exists:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if not removed:
        raise HTTPException(status_code=404, detail="El juego no está en deseados")
    return {"mensaje": "Juego eliminado de deseados exitosamente"}


@router.get("/{usuario_id}/deseados")
async def obtener_lista_deseados(usuario_id: str, db: AsyncIOMotorDatabase = Depends(get_db),
                                usuario_actual=Depends(get_current_user)):
    propietario(usuario_id, usuario_actual)
    oid = validar_id(usuario_id)
    usuario = await personas(db).user(oid)
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    desired = usuario.get("listaDeseados", [])
    games = await db.juegos.find({'_id': {'$in': [d['juegoId'] for d in desired]}}, {'titulo': 1}).to_list(length=len(desired)) if desired else []
    titles = {g['_id']: g['titulo'] for g in games}
    deseados = sorted([dict(d, titulo=titles[d['juegoId']]) for d in desired if d['juegoId'] in titles],
                      key=lambda d: str(d.get('fechaAgregado') or ''), reverse=True)[:100]
    return serializar({
        "usuarioId": usuario_id, "nombre": usuario["nombre"],
        "totalDeseados": len(deseados), "listaDeseados": deseados,
    })


@router.get("/{usuario_id}/recomendaciones")
async def obtener_recomendaciones(usuario_id: str, db: AsyncIOMotorDatabase = Depends(get_db),
                                 usuario_actual=Depends(get_current_user)):
    propietario(usuario_id, usuario_actual)
    usuario = await personas(db).user(validar_id(usuario_id))
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    preferencias = usuario.get("preferencias")
    if not preferencias:
        raise HTTPException(status_code=400, detail="Sin preferencias configuradas")
    query = {
        "activo": {"$ne": False},
        "generos": {"$in": preferencias.get("generos", [])},
        "precio_mas_barato.precio": {
            "$gte": preferencias.get("precioMin", 0),
            "$lte": preferencias.get("precioMax", 999999),
        },
    }
    juegos = await db.juegos.find(
        query, {"_id": 0, "titulo": 1, "generos": 1, "precio_mas_barato": 1},
    ).sort("precio_mas_barato.precio", 1).limit(5).to_list(length=5)
    return serializar({
        "usuario": usuario["nombre"], "criterios_busqueda": preferencias,
        "recomendaciones": juegos,
    })


@router.delete("/{usuario_id}")
async def eliminar_usuario(
    usuario_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    usuario_actual: dict = Depends(get_current_user),
):
    propietario(usuario_id, usuario_actual)
    oid = validar_id(usuario_id)
    if not await personas(db).user(oid):
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    await personas(db).delete_user(oid)
    return {"mensaje": "Usuario eliminado exitosamente", "usuarioId": usuario_id}
