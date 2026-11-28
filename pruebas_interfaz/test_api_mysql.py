"""HTTP real FastAPI + MySQL local aislado + catálogo MongoDB sintético.

La fixture sql rechaza servidores remotos y crea una base única por prueba.
Nunca configura Railway ni lee cuentas reales.
"""
from datetime import datetime, timezone
import json
import os

import bcrypt
from bson import ObjectId
from dotenv import dotenv_values
import httpx
import pytest
import pytest_asyncio

from app.database import get_db
from app.limiter import limiter as legacy_limiter
from app.personas import personas
from app.personas.http import storage_lifespan
from mysql.railway_existente import prepare
from pruebas_interfaz.test_mysql_railway_existente import railway
from pruebas_interfaz.test_mysql_real import sql, count
from pruebas_interfaz.test_preparacion_mysql import source


@pytest_asyncio.fixture
async def hybrid(env, railway, monkeypatch):
    _, mongo, gid, gid2, tid = env
    prepare(railway)
    # Las observaciones del fixture deben ver commits de otras conexiones HTTP.
    railway.commit()
    railway.autocommit(True)
    values = dict(dotenv_values(os.environ['MYSQL_TEST_ENV']))
    # La fixture sql ya verificó loopback y preparó un destino único desechable.
    name = railway.db.decode() if isinstance(railway.db,bytes) else railway.db
    for key,value in values.items():
        if value is not None:
            monkeypatch.setenv(key,value)
    for key in ('MYSQL_PUBLIC_URL','MYSQL_URL','MYSQL_SSL_CA','MYSQL_TLS_SERVER_NAME'):
        monkeypatch.setenv(key,'')
    monkeypatch.setenv('MYSQL_DATABASE',name)
    monkeypatch.setenv('USERS_STORE','mysql')
    from main_interfaz import app
    app.dependency_overrides[get_db] = lambda: mongo
    previous = legacy_limiter.enabled
    legacy_limiter.enabled = False
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',
                                    headers={'Origin':'http://localhost:5173'}) as client:
            yield client,mongo,railway,gid,gid2,tid
    finally:
        app.dependency_overrides.clear()
        legacy_limiter.enabled = previous


async def account(client,email='persona@example.com',prefix='/interfaz'):
    result = await client.post(prefix+'/usuarios/',json={
        'nombre':'Persona SQL sintética','correo':email,'contrasena':'PruebaSegura123!'})
    assert result.status_code == 201,result.text
    user = result.json()
    login = await client.post(prefix+'/usuarios/login',json={'correo':email,'contrasena':'PruebaSegura123!'})
    assert login.status_code == 200,login.text
    return user,{'Authorization':'Bearer '+login.json()['access_token']}


@pytest.mark.asyncio
async def test_registro_login_perfil_deseados_y_sesiones_compartidas(hybrid):
    client,mongo,sql,gid,_,_ = hybrid
    user,auth = await account(client)
    uid=user['_id']
    assert 'contrasenaHash' not in user
    with sql.cursor() as cursor:
        cursor.execute('SELECT contrasena_hash FROM usuarios WHERE id=%s',(uid,))
        assert bcrypt.checkpw(b'PruebaSegura123!',cursor.fetchone()['contrasena_hash'].encode())
    bad = await client.post('/interfaz/usuarios/login',json={'correo':'persona@example.com','contrasena':'incorrecta'})
    assert bad.status_code == 401
    repeated = await client.post('/interfaz/usuarios/',json={'nombre':'Otro sintético','correo':'PERSONA@example.com','contrasena':'PruebaSegura123!'})
    assert repeated.status_code == 409
    result=await client.put(f'/interfaz/usuarios/{uid}',headers=auth,json={'nombre':'Perfil guardado',
        'preferencias':{'precioMin':1.25,'precioMax':50000.50,'generos':['RPG'],'plataformas':['PC']}})
    assert result.status_code == 200,result.text
    assert result.json()['preferencias']['precioMin'] == 1.25
    result=await client.put(f'/interfaz/usuarios/{uid}/deseados/{gid}',headers=auth)
    assert result.status_code == 200,result.text
    assert (await client.get(f'/usuarios/{uid}/deseados',headers=auth)).json()['totalDeseados'] == 1
    # La misma sesión funciona en el contrato original y se revoca en ambos.
    assert (await client.get(f'/usuarios/{uid}',headers=auth)).status_code == 200
    assert (await client.post('/usuarios/logout',headers=auth)).status_code == 200
    assert (await client.get('/interfaz/usuarios/me',headers=auth)).status_code == 401
    login=await client.post('/interfaz/usuarios/login',json={'correo':'persona@example.com','contrasena':'PruebaSegura123!'})
    new_auth={'Authorization':'Bearer '+login.json()['access_token']}
    saved=(await client.get('/interfaz/usuarios/me',headers=new_auth)).json()
    assert saved['nombre'] == 'Perfil guardado' and len(saved['listaDeseados']) == 1
    assert saved['preferencias']['plataformas'] == ['PC']
    assert (await client.delete(f'/interfaz/usuarios/{uid}/deseados/{gid}',headers=new_auth)).status_code == 200
    assert (await client.get('/interfaz/usuarios/me',headers=new_auth)).json()['listaDeseados'] == []
    for name in ('usuarios','sesiones','calificaciones','registros'):
        assert await mongo[name].count_documents({}) == 0


@pytest.mark.asyncio
async def test_resenas_mysql_promedios_catalogo_mongo_y_permisos(hybrid):
    client,mongo,sql,gid,gid2,_=hybrid
    user,auth=await account(client)
    other,other_auth=await account(client,'otra@example.com')
    # Un documento antiguo en MongoDB no debe alterar las reseñas SQL activas.
    await mongo.calificaciones.insert_one({'usuarioId':ObjectId(),'juegoId':ObjectId(gid),'puntaje':1,'visible':True,'campoPrivado':'no-publicar'})
    r=await client.post('/interfaz/calificaciones/',headers=auth,json={'juegoId':gid,'puntaje':4.5,'comentario':'Reseña SQL'})
    assert r.status_code == 201,r.text
    rid=r.json()['_id']
    assert (await client.post('/interfaz/calificaciones/',headers=auth,json={'juegoId':gid,'puntaje':3.5})).status_code == 409
    assert (await client.post('/interfaz/calificaciones/',headers=auth,json={'juegoId':gid,'usuarioId':other['_id'],'puntaje':5.0})).status_code == 403
    assert (await client.put('/interfaz/calificaciones/'+rid,headers=other_auth,json={'puntaje':2.5})).status_code == 403
    assert (await client.delete('/calificaciones/'+rid,headers=other_auth)).status_code == 403
    assert (await client.get('/interfaz/usuarios/'+user['_id'],headers=other_auth)).status_code == 403
    for path in ('/interfaz/juegos/'+gid,):
        game=(await client.get(path)).json()
        assert game['promedioCalificaciones'] == 4.5 and game['totalCalificaciones'] == 1
    for path in ('/juegos/','/interfaz/juegos/'):
        games=(await client.get(path)).json()
        assert next(g for g in games if g['_id'] == gid)['promedioCalificaciones'] == 4.5
    for path in ('/juegos/'+gid+'/calificaciones','/interfaz/calificaciones/juego/'+gid):
        reviews=(await client.get(path)).json()
        assert len(reviews) == 1 and reviews[0]['nombreUsuario'] == 'Jugador'
        assert 'campoPrivado' not in json.dumps(reviews)
    summary=(await client.get('/interfaz/usuarios/me/resumen-calificaciones',headers=auth)).json()
    assert summary['total'] == 1 and summary['promedio'] == 4.5
    assert summary['ultimas'][0]['juego']['titulo'] == 'Juego de prueba Alfa'
    assert (await client.put('/interfaz/calificaciones/'+rid,headers=auth,json={'puntaje':3.5})).status_code == 200
    assert (await client.get('/interfaz/juegos/'+gid)).json()['promedioCalificaciones'] == 3.5
    assert (await client.delete('/interfaz/calificaciones/'+rid,headers=auth)).status_code == 200
    assert (await client.get('/interfaz/juegos/'+gid)).json()['totalCalificaciones'] == 0
    assert count(sql,'calificaciones') == 0
    assert await mongo.calificaciones.count_documents({}) == 1


@pytest.mark.asyncio
async def test_administracion_guarda_auditoria_sql_y_rechaza_rol_falso(hybrid):
    client,mongo,sql,gid,_,_=hybrid
    user,auth=await account(client)
    assert (await client.get('/interfaz/admin/registros',headers=auth)).status_code == 403
    # Solo el fixture local concede el rol; ninguna API acepta elevarlo.
    with sql.cursor() as cursor:
        cursor.execute('UPDATE usuarios SET rol=%s WHERE id=%s',('admin',user['_id']))
    sql.commit()
    r=await client.put('/interfaz/juegos/'+gid,headers=auth,json={'titulo':'Título editado real'})
    assert r.status_code == 200,r.text
    records=(await client.get('/interfaz/admin/registros',headers=auth)).json()
    assert records[-1]['accion'] == 'editar_juego'
    assert count(sql,'registros') == 1 and await mongo.registros.count_documents({}) == 0
    assert (await client.get('/usuarios/',headers=auth)).status_code == 200
    assert (await client.put('/interfaz/usuarios/'+user['_id'],headers=auth,json={'nombre':'Intento','preferencias':{},'rol':'admin'})).status_code == 422


@pytest.mark.asyncio
async def test_sesion_expirada_y_desactivacion_revocan_acceso(hybrid):
    client,mongo,sql,_,_,_=hybrid
    user,auth=await account(client)
    with sql.cursor() as cursor:
        cursor.execute('UPDATE sesiones SET expira=UTC_TIMESTAMP(6)-INTERVAL 1 SECOND')
    sql.commit()
    assert (await client.get('/interfaz/usuarios/me',headers=auth)).status_code == 401
    login=await client.post('/interfaz/usuarios/login',json={'correo':'persona@example.com','contrasena':'PruebaSegura123!'})
    auth={'Authorization':'Bearer '+login.json()['access_token']}
    assert (await client.delete('/interfaz/usuarios/'+user['_id'],headers=auth)).status_code == 200
    assert count(sql,'sesiones') == 0
    assert (await client.get('/usuarios/'+user['_id'],headers=auth)).status_code == 401
    assert (await client.post('/interfaz/usuarios/login',json={'correo':'persona@example.com','contrasena':'PruebaSegura123!'})).status_code == 401
    assert count(sql,'usuarios') == 1  # Desactivar en /interfaz conserva la cuenta.


@pytest.mark.asyncio
async def test_perfil_invalido_revierte_toda_la_transaccion(hybrid):
    client,_,sql,_,_,_=hybrid
    user,auth=await account(client)
    result=await client.put('/interfaz/usuarios/'+user['_id'],headers=auth,json={'nombre':'No debe guardarse',
        'preferencias':{'precioMin':1.001,'precioMax':500,'generos':['RPG'],'plataformas':['PC']}})
    assert result.status_code == 422,result.text
    assert (await client.get('/interfaz/usuarios/me',headers=auth)).json()['nombre'] == user['nombre']
    assert count(sql,'preferencias') == 0
    assert count(sql,'generos') == 0


@pytest.mark.asyncio
async def test_fallo_mysql_no_recurre_a_mongo_ni_filtra_secretos(hybrid,monkeypatch,caplog):
    client,mongo,_,_,_,_=hybrid
    import mysql.conexion
    def fail(config):
        raise ValueError('secreto-sintetico-que-no-debe-salir')
    monkeypatch.setattr(mysql.conexion,'conectar',fail)
    result=await client.post('/interfaz/usuarios/',json={'nombre':'Persona','correo':'fallo@example.com','contrasena':'PruebaSegura123!'})
    assert result.status_code == 503,result.text
    assert 'secreto-sintetico' not in result.text and 'secreto-sintetico' not in caplog.text
    assert await mongo.usuarios.count_documents({}) == 0
    assert (await client.get('/interfaz/health/usuarios')).status_code == 503
    assert (await client.get('/interfaz/health/mysql-preparacion')).status_code == 503
    with pytest.raises(RuntimeError,match='MySQL de cuentas'):
        async with storage_lifespan(None):
            pass


@pytest.mark.asyncio
async def test_salud_y_recomendaciones_combinan_los_motores(hybrid):
    client,mongo,sql,gid,_,_=hybrid
    user,auth=await account(client)
    assert (await client.get('/interfaz/health/usuarios')).json() == {'usuarios_store':'mysql','estado':'conectado'}
    async with storage_lifespan(None):
        pass
    r=await client.put('/interfaz/usuarios/'+user['_id'],headers=auth,json={'nombre':user['nombre'],
        'preferencias':{'precioMin':1000,'precioMax':20000,'generos':['RPG'],'plataformas':['PC']}})
    assert r.status_code == 200,r.text
    results=(await client.get('/interfaz/usuarios/'+user['_id']+'/recomendaciones',headers=auth)).json()['recomendaciones']
    assert [g['_id'] for g in results] == [gid]


@pytest.mark.asyncio
async def test_registro_original_comparte_cuenta_y_no_expone_hash(hybrid):
    client,mongo,sql,_,_,_=hybrid
    hashed=bcrypt.hashpw(b'PruebaSegura123!',bcrypt.gensalt(rounds=4)).decode()
    r=await client.post('/usuarios/',json={'nombre':'Contrato original','correo':'original@example.com','contrasenaHash':hashed})
    assert r.status_code == 201,r.text
    assert hashed not in r.text
    login=await client.post('/interfaz/usuarios/login',json={'correo':'original@example.com','contrasena':'PruebaSegura123!'})
    assert login.status_code == 200,login.text
    auth={'Authorization':'Bearer '+login.json()['access_token']}
    assert (await client.get('/interfaz/usuarios/me',headers=auth)).json()['_id'] == r.json()['_id']
    assert count(sql,'usuarios') == 1 and await mongo.usuarios.count_documents({}) == 0


@pytest.mark.asyncio
async def test_eliminacion_original_aplica_cascadas_y_conserva_actor_historico(hybrid):
    client,mongo,sql,gid,_,_=hybrid
    first,first_auth=await account(client)
    second,second_auth=await account(client,'segunda@example.com')
    for user,auth in ((first,first_auth),(second,second_auth)):
        assert (await client.put(f"/interfaz/usuarios/{user['_id']}/deseados/{gid}",headers=auth)).status_code == 200
        assert (await client.post('/interfaz/calificaciones/',headers=auth,json={'juegoId':gid,'puntaje':4.5})).status_code == 201
    await personas(None).audit({'usuarioId':ObjectId(first['_id']),'accion':'prueba_sintetica',
                               'recurso':gid,'fecha':datetime.now(timezone.utc)})
    assert (await client.delete('/usuarios/'+first['_id'],headers=second_auth)).status_code == 403
    assert (await client.delete('/usuarios/'+first['_id'],headers=first_auth)).status_code == 200
    assert count(sql,'usuarios') == 1 and count(sql,'calificaciones') == 1
    assert count(sql,'lista_deseados') == 1 and count(sql,'sesiones') == 1
    with sql.cursor() as cursor:
        cursor.execute('SELECT usuario_id,actor_original_id FROM registros')
        assert cursor.fetchone() == {'usuario_id':None,'actor_original_id':first['_id']}
    assert (await client.get('/interfaz/usuarios/me',headers=first_auth)).status_code == 401
    assert (await client.get('/interfaz/usuarios/me',headers=second_auth)).status_code == 200


@pytest.mark.asyncio
async def test_cuenta_migrada_conserva_id_hash_y_relaciones(hybrid,source):
    from mysql.migracion import prepare_snapshot, import_payload
    client,_,sql,gid,_,_=hybrid
    source['juegos'] = [{'_id':ObjectId(gid)}]
    source['usuarios'][0]['listaDeseados'][0]['juegoId'] = ObjectId(gid)
    source['calificaciones'][0]['juegoId'] = ObjectId(gid)
    payload,summary=prepare_snapshot(source)
    import_payload(sql,payload,summary)
    result=await client.post('/interfaz/usuarios/login',json={'correo':'persona@example.com','contrasena':'ClaveSoloPruebas123!'})
    assert result.status_code == 200,result.text
    auth={'Authorization':'Bearer '+result.json()['access_token']}
    profile=(await client.get('/interfaz/usuarios/me',headers=auth)).json()
    assert profile['_id'] == str(source['usuarios'][0]['_id'])
    assert profile['rol'] == 'admin' and profile['listaDeseados'][0]['juegoId'] == gid
    assert profile['preferencias']['generos'] == ['RPG','Acción']
    assert (await client.get('/interfaz/juegos/'+gid)).json()['promedioCalificaciones'] == 4.5


@pytest.mark.asyncio
async def test_preparacion_sql_comprueba_destino_sin_activar_cuentas_mysql(hybrid,monkeypatch):
    client,mongo,sql,_,_,_=hybrid
    monkeypatch.setenv('USERS_STORE','mongo')
    result=await client.get('/interfaz/health/mysql-preparacion')
    assert result.status_code == 200,result.text
    assert result.json() == {'mysql':'conectado','usuarios_store':'mongo','solo_lectura':False}
    assert count(sql,'usuarios') == 0 and await mongo.usuarios.count_documents({}) == 0


@pytest.mark.asyncio
async def test_pausa_impide_escrituras_con_cuentas_sql_pero_permite_lecturas(hybrid,monkeypatch):
    from integracion_frontend import config
    client,_,sql,gid,_,_=hybrid
    user,auth=await account(client)
    before={name:count(sql,name) for name in ('usuarios','sesiones','lista_deseados','calificaciones')}
    monkeypatch.setattr(config,'MIGRATION_READ_ONLY',True)
    for prefix in ('','/interfaz'):
        assert (await client.post(prefix+'/usuarios/logout',headers=auth)).status_code == 503
        assert (await client.put(prefix+f"/usuarios/{user['_id']}/deseados/{gid}",headers=auth)).status_code == 503
    assert {name:count(sql,name) for name in before} == before
    assert (await client.get('/interfaz/usuarios/me',headers=auth)).status_code == 200
    assert (await client.get('/interfaz/health/usuarios')).json()['solo_lectura'] is True
