from datetime import datetime, timezone
from bson import ObjectId
from fastapi import HTTPException
from integracion_frontend.services.common import serializar, validar_id
from app.personas import personas, StoreConflict


async def crear(db, juego_id, datos, actual):
    uid = ObjectId(actual['_id'])
    if datos.usuarioId is not None and str(uid) != datos.usuarioId:
        raise HTTPException(403, 'Solo puedes publicar tus propias calificaciones')
    gid = validar_id(juego_id)
    if not await db.juegos.find_one({'_id': gid, 'activo': {'$ne': False}}):
        raise HTTPException(404, 'Juego no encontrado')
    if await personas(db).own_review(uid, gid):
        raise HTTPException(409, 'Ya calificaste este juego; puedes actualizar tu reseña')
    doc = {'usuarioId': uid, 'juegoId': gid, 'puntaje': datos.puntaje, 'comentario': datos.comentario.strip(), 'fecha': datetime.now(timezone.utc), 'visible': True}
    try:
        doc = await personas(db).create_review(doc)
    except StoreConflict:
        raise HTTPException(409, 'Ya calificaste este juego')
    return serializar(doc)


async def listar(db, juego_id, skip=0, limit=50):
    gid = validar_id(juego_id)
    if not await db.juegos.find_one({'_id': gid, 'activo': {'$ne': False}}):
        raise HTTPException(404, 'Juego no encontrado')
    rows = await personas(db).game_reviews(gid, skip, limit)
    public = ('_id', 'usuarioId', 'juegoId', 'puntaje', 'comentario', 'fecha')
    rows = [{k:r[k] for k in public if k in r} for r in rows]
    for r in rows:
        r['nombreUsuario'] = 'Jugador'
    return serializar(rows)
