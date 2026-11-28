"""Regresiones de privacidad con usuarios y datos sintéticos aislados."""
from datetime import datetime, timezone

import bcrypt
import httpx
import pytest
from bson import ObjectId

from integracion_frontend.database import get_db
from main_interfaz import app
from pruebas_interfaz.conftest import login, register


@pytest.mark.asyncio
@pytest.mark.parametrize('prefix', ['', '/interfaz'])
@pytest.mark.parametrize('route', ['/usuarios/', '/usuarios/login'])
async def test_validacion_no_repite_datos_del_formulario(env, prefix, route):
    _, db, *_ = env
    app.dependency_overrides[get_db] = lambda: db
    datos = {'nombre': 'Persona Privada', 'correo': ['correo-privado-invalido'],
             'contrasena': 'ClavePrivada123!', 'contrasenaHash': 'HashPrivado'}
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
            response = await client.post(prefix + route, json=datos)
        assert response.status_code == 422
        assert response.headers['cache-control'] == 'no-store'
        assert all(value not in response.text for value in (
            'Persona Privada', 'correo-privado-invalido', 'ClavePrivada123!', 'HashPrivado',
        ))
        assert all(set(error) == {'type', 'loc', 'msg'} for error in response.json()['detail'])
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
@pytest.mark.parametrize('prefix', ['', '/interfaz'])
async def test_resenas_publicas_ocultan_nombre_y_campos_privados(env, prefix):
    _, db, gid, *_ = env
    uid = ObjectId()
    await db.usuarios.insert_one({'_id': uid, 'nombre': 'Nombre Privado', 'correo': 'privado@example.com'})
    await db.calificaciones.insert_one({
        'usuarioId': uid, 'juegoId': ObjectId(gid), 'puntaje': 4,
        'comentario': 'Opinión pública', 'fecha': datetime.now(timezone.utc),
        'correo': 'privado@example.com', 'nombreUsuario': 'Nombre Privado',
        'datoInterno': 'Interno privado',
    })
    app.dependency_overrides[get_db] = lambda: db
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
            response = await client.get(f'{prefix}/calificaciones/juego/{gid}')
        assert response.status_code == 200
        review = response.json()[0]
        assert review['nombreUsuario'] == 'Jugador'
        assert review['usuarioId'] == str(uid)  # Conserva la marca «Tú» del frontend.
        assert review['puntaje'] == 4 and review['comentario'] == 'Opinión pública'
        assert all(value not in response.text for value in ('Nombre Privado', 'privado@example.com', 'Interno privado'))
        assert set(review) == {'_id', 'usuarioId', 'juegoId', 'puntaje', 'comentario', 'fecha', 'nombreUsuario'}
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_hash_solo_en_servidor_y_perfil_solo_para_su_titular(env):
    client, db, *_ = env
    user = await register(client)
    saved = await db.usuarios.find_one({'_id': ObjectId(user['_id'])})
    assert bcrypt.checkpw(b'PruebaSegura123!', saved['contrasenaHash'].encode())
    assert saved['contrasenaHash'] != 'PruebaSegura123!'
    await login(client)
    response = await client.get('/usuarios/me')
    assert response.status_code == 200 and response.json()['nombre'] == user['nombre']
    assert saved['contrasenaHash'] not in response.text
    assert 'PruebaSegura123!' not in response.text
    await client.post('/usuarios/logout')
    assert (await client.get('/usuarios/me')).status_code == 401
    assert (await client.get('/usuarios/' + user['_id'])).status_code == 401
