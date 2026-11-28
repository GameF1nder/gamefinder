"""Validaciones del migrador con documentos sintéticos. Nunca usa Atlas."""
from datetime import datetime, timezone
import copy

import bcrypt
from bson import ObjectId
import pytest

from mysql.migracion import prepare_snapshot, MigrationError


@pytest.fixture
def source():
    user, game = ObjectId(), ObjectId()
    return {
        'usuarios': [{'_id': user, 'nombre': 'Persona sintética', 'correo': 'persona@example.com',
            'contrasenaHash': bcrypt.hashpw(b'ClaveSoloPruebas123!', bcrypt.gensalt(rounds=4)).decode(),
            'fechaRegistro': datetime(2026, 1, 2, tzinfo=timezone.utc), 'rol': 'admin', 'activo': True,
            'preferencias': {'precioMin': 1, 'precioMax': 1000, 'generos': ['RPG', 'Acción'], 'plataformas': ['PC']},
            'listaDeseados': [{'juegoId': game, 'fechaAgregado': datetime(2026, 1, 3, tzinfo=timezone.utc)}]}],
        'calificaciones': [{'_id': ObjectId(), 'usuarioId': user, 'juegoId': game,
            'puntaje': 4.5, 'comentario': 'Comentario sintético', 'visible': True}],
        'sesiones': [{'_id': 'sesion-sintetica', 'usuarioId': user, 'expira': datetime(2027, 1, 1, tzinfo=timezone.utc)}],
        'registros': [], 'juegos': [{'_id': game}],
    }


def test_conserva_identidades_hash_y_relaciones_sin_mutar_origen(source):
    before = copy.deepcopy(source)
    payload, summary = prepare_snapshot(source)
    assert source == before
    assert payload['usuarios'][0][0] == str(source['usuarios'][0]['_id'])
    assert payload['usuarios'][0][3] == source['usuarios'][0]['contrasenaHash']
    assert bcrypt.checkpw(b'ClaveSoloPruebas123!', payload['usuarios'][0][3].encode())
    assert payload['usuarios'][0][-2:] == ('admin', True)
    assert payload['calificaciones'][0][3] == 4.5
    assert payload['preferencias_generos'][0][-1] == 0
    assert summary['referencias_juegos_ausentes'] == 0


@pytest.mark.parametrize('kind', ['hash', 'correo', 'deseados', 'resena', 'sesion', 'presupuesto', 'campo', 'preferencias', 'genero'])
def test_detecta_incompatibilidades_antes_de_escribir(source, kind):
    user = source['usuarios'][0]
    if kind == 'hash': user['contrasenaHash'] = 'clave-en-texto-plano'
    if kind == 'correo':
        other = copy.deepcopy(user); other['_id'] = ObjectId(); other['correo'] = user['correo'].upper()
        source['usuarios'].append(other)
    if kind == 'deseados': user['listaDeseados'] *= 2
    if kind == 'resena': source['calificaciones'][0]['usuarioId'] = ObjectId()
    if kind == 'sesion': source['sesiones'][0]['expira'] = None
    if kind == 'presupuesto': user['preferencias']['precioMin'] = 2000
    if kind == 'campo': user['campoNoModelado'] = 'dato privado'
    if kind == 'preferencias': user['preferencias'] = []
    if kind == 'genero': user['preferencias']['generos'] = [['RPG']]
    with pytest.raises(MigrationError) as result:
        prepare_snapshot(source)
    assert 'dato privado' not in str(result.value)
    assert 'clave-en-texto-plano' not in str(result.value)


def test_preserva_referencias_a_juegos_ausentes_y_auditoria_de_usuario_eliminado(source):
    source['juegos'] = []
    actor = ObjectId()
    source['registros'] = [{'_id': ObjectId(), 'usuarioId': actor, 'accion': 'accion_sintetica', 'recurso': 'recurso_sintetico'}]
    payload, summary = prepare_snapshot(source)
    assert summary['referencias_juegos_ausentes'] == 1
    assert payload['lista_deseados']
    assert payload['registros'][0][1] is None
    assert payload['registros'][0][2] == str(actor)
