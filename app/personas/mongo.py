"""Implementación MongoDB del contrato de cuentas, conservada por defecto."""
import re
from datetime import datetime, timezone
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from app.personas import StoreConflict


class MongoPersonas:
    def __init__(self, db):
        self.db = db

    async def user(self, uid, active=False):
        query = {'_id': ObjectId(uid)}
        if active:
            query['activo'] = {'$ne': False}
        return await self.db.usuarios.find_one(query)

    async def user_email(self, email, active=False):
        query = {'correo': {'$regex': '^' + re.escape(email) + '$', '$options': 'i'}}
        if active:
            query['activo'] = {'$ne': False}
        return await self.db.usuarios.find_one(query)

    async def users(self, skip, limit):
        return await self.db.usuarios.find().skip(skip).limit(limit).to_list(length=limit)

    async def create_user(self, doc):
        try:
            await self.db.usuarios.insert_one(doc)
        except DuplicateKeyError:
            raise StoreConflict() from None
        return doc

    async def profile(self, uid, fields):
        await self.db.usuarios.update_one({'_id': ObjectId(uid)}, {'$set': fields})
        return await self.user(uid)

    async def deactivate(self, uid):
        await self.db.usuarios.update_one({'_id': ObjectId(uid)}, {'$set': {'activo': False}})
        await self.revoke_sessions(uid)

    async def delete_user(self, uid):
        await self.db.calificaciones.delete_many({'usuarioId': ObjectId(uid)})
        await self.db.usuarios.delete_one({'_id': ObjectId(uid)})
        await self.revoke_sessions(uid)

    async def add_desired(self, uid, gid, date):
        result = await self.db.usuarios.update_one(
            {'_id': ObjectId(uid), 'listaDeseados.juegoId': {'$ne': ObjectId(gid)}},
            {'$push': {'listaDeseados': {'juegoId': ObjectId(gid), 'fechaAgregado': date}}})
        return bool(result.modified_count)

    async def remove_desired(self, uid, gid):
        result = await self.db.usuarios.update_one({'_id': ObjectId(uid)},
            {'$pull': {'listaDeseados': {'juegoId': ObjectId(gid)}}})
        return bool(result.matched_count), bool(result.modified_count)

    async def remove_game_links(self, gid):
        await self.db.calificaciones.delete_many({'juegoId': ObjectId(gid)})
        await self.db.usuarios.update_many({'listaDeseados.juegoId': ObjectId(gid)},
            {'$pull': {'listaDeseados': {'juegoId': ObjectId(gid)}}})

    async def create_session(self, doc):
        await self.db.sesiones.insert_one(doc)

    async def session(self, sid, uid):
        return await self.db.sesiones.find_one({'_id': sid, 'usuarioId': ObjectId(uid),
                                              'expira': {'$gt': datetime.now(timezone.utc)}})

    async def revoke_session(self, sid):
        await self.db.sesiones.delete_one({'_id': sid})

    async def revoke_sessions(self, uid):
        await self.db.sesiones.delete_many({'usuarioId': ObjectId(uid)})

    async def review(self, rid):
        return await self.db.calificaciones.find_one({'_id': ObjectId(rid)})

    async def own_review(self, uid, gid):
        return await self.db.calificaciones.find_one({'usuarioId': ObjectId(uid), 'juegoId': ObjectId(gid)})

    async def create_review(self, doc):
        try:
            await self.db.calificaciones.insert_one(doc)
        except DuplicateKeyError:
            raise StoreConflict() from None
        return doc

    async def update_review(self, rid, uid, fields):
        result = await self.db.calificaciones.update_one({'_id': ObjectId(rid), 'usuarioId': ObjectId(uid)}, {'$set': fields})
        return bool(result.matched_count)

    async def delete_review(self, rid, uid):
        result = await self.db.calificaciones.delete_one({'_id': ObjectId(rid), 'usuarioId': ObjectId(uid)})
        return bool(result.deleted_count)

    async def game_reviews(self, gid, skip, limit):
        return await self.db.calificaciones.find({'juegoId': ObjectId(gid), 'visible': {'$ne': False}}).sort(
            [('fecha', -1), ('_id', 1)]).skip(skip).limit(limit).to_list(length=limit)

    async def user_reviews(self, uid, skip, limit):
        return await self.db.calificaciones.find({'usuarioId': ObjectId(uid)}).sort(
            [('fecha', -1), ('_id', -1)]).skip(skip).limit(limit).to_list(length=limit)

    async def user_summary(self, uid):
        rows = await self.db.calificaciones.aggregate([
            {'$match': {'usuarioId': ObjectId(uid)}}, {'$facet': {
                'stats': [{'$group': {'_id': None, 'total': {'$sum': 1}, 'promedio': {'$avg': '$puntaje'}}}],
                'ultimas': [{'$sort': {'fecha': -1, '_id': -1}}, {'$limit': 3}]}}]).to_list(length=1)
        data = rows[0] if rows else {}
        stats = next(iter(data.get('stats', [])), {'total': 0, 'promedio': None})
        return {'total': stats['total'], 'promedio': stats['promedio'], 'ultimas': data.get('ultimas', [])}

    async def review_stats(self, ids=None, limit=None):
        query = {'visible': {'$ne': False}}
        if ids is not None:
            if not ids:
                return []
            query['juegoId'] = {'$in': [ObjectId(i) for i in ids]}
        pipeline = [{'$match': query}, {'$group': {'_id': '$juegoId', 'promedio': {'$avg': '$puntaje'}, 'total': {'$sum': 1}}},
                    {'$sort': {'promedio': -1, '_id': 1}}]
        if limit:
            pipeline.append({'$limit': limit})
        return await self.db.calificaciones.aggregate(pipeline).to_list(length=limit or None)

    async def audit(self, doc):
        await self.db.registros.insert_one(doc)

    async def audits(self, skip, limit):
        return await self.db.registros.find().sort('fecha', -1).skip(skip).limit(limit).to_list(length=limit)

    async def health(self):
        await self.db.command('ping')
