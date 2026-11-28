"""La ventana de copia permite leer y rechaza escrituras en ambas APIs."""
import httpx
import os
import subprocess
import sys
import pytest
from integracion_frontend import config
from pruebas_interfaz.conftest import register,login


@pytest.mark.asyncio
async def test_pausa_preserva_datos_y_permite_catalogo_en_ambas_apis(env,monkeypatch):
    from main_interfaz import app
    from app.database import get_db
    client,db,gid,_,_=env
    user=await register(client)
    auth={'Authorization':'Bearer '+(await login(client))['access_token']}
    before={name:await db[name].find().to_list(length=None) for name in ('usuarios','sesiones','calificaciones','registros','juegos')}
    app.dependency_overrides[get_db]=lambda:db
    monkeypatch.setattr(config,'MIGRATION_READ_ONLY',True)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',
                                    headers={'Origin':'http://localhost:5173',**auth}) as both:
            for prefix in ('','/interfaz'):
                for method,path,body in (
                    ('POST','/usuarios/login',{'correo':'ana@example.com','contrasena':'PruebaSegura123!'}),
                    ('POST','/usuarios/',{}),
                    ('POST','/usuarios/logout',None),
                    ('PUT',f"/usuarios/{user['_id']}/deseados/{gid}",None),
                    ('DELETE',f"/usuarios/{user['_id']}",None),
                    ('POST','/calificaciones/',{}),
                    ('DELETE','/juegos/'+gid,None),
                    ('PATCH','/ruta-inexistente',None),
                ):
                    result=await both.request(method,prefix+path,json=body)
                    assert result.status_code == 503,result.text
                    assert result.json()['solo_lectura'] is True
                    assert result.headers['retry-after'] == '60'
                    assert result.headers['cache-control'] == 'no-store'
                    assert result.headers['access-control-allow-origin'] == 'http://localhost:5173'
                assert (await both.get(prefix+'/juegos/')).status_code == 200
                assert (await both.get(prefix+f"/usuarios/{user['_id']}" )).status_code == 200
            after={name:await db[name].find().to_list(length=None) for name in before}
            assert after == before
            forbidden=await both.post('/interfaz/usuarios/',json={},headers={'Origin':'https://origen-no-autorizado.example'})
            assert forbidden.status_code == 503
            assert 'access-control-allow-origin' not in forbidden.headers
            preflight=await both.options('/interfaz/usuarios/',headers={'Access-Control-Request-Method':'POST'})
            assert preflight.status_code == 200
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_app_interfaz_independiente_tambien_pausa_y_reanuda(env,monkeypatch):
    client,db,_,_,_=env
    monkeypatch.setattr(config,'MIGRATION_READ_ONLY',True)
    result=await client.post('/usuarios/',json={})
    assert result.status_code == 503 and await db.usuarios.count_documents({}) == 0
    monkeypatch.setattr(config,'MIGRATION_READ_ONLY',False)
    await register(client)
    assert await db.usuarios.count_documents({}) == 1


@pytest.mark.asyncio
async def test_salud_identifica_pausa_sin_desconectar_el_catalogo(env,monkeypatch):
    from integracion_frontend import aplicacion
    client,_,_,_,_=env
    async def ping(): return {'ok':1}
    monkeypatch.setattr(aplicacion,'comprobar_mongo',ping)
    monkeypatch.setattr(config,'MIGRATION_READ_ONLY',True)
    result=await client.get('/health/db')
    assert result.status_code == 200
    assert result.json() == {'api':'ok','mongodb':'conectado','solo_lectura':True}


@pytest.mark.parametrize('flag,output,success', [('true','True',True),('false','False',True),('valor-invalido','MIGRATION_READ_ONLY debe ser true o false',False)])
def test_configuracion_de_pausa_no_acepta_valores_ambiguos(flag,output,success):
    result=subprocess.run([sys.executable,'-c','from integracion_frontend.config import MIGRATION_READ_ONLY; print(MIGRATION_READ_ONLY)'],
                          env={**os.environ,'MIGRATION_READ_ONLY':flag},capture_output=True,text=True)
    assert (result.returncode == 0) is success
    assert output in result.stdout+result.stderr
