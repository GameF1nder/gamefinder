"""Persistencia de cuentas independiente del catálogo MongoDB."""
import os


class StoreUnavailable(Exception):
    pass


class StoreConflict(Exception):
    pass


class StoreValidation(Exception):
    pass


def backend():
    value = os.getenv('USERS_STORE', 'mongo')
    if value not in ('mongo', 'mysql'):
        raise StoreUnavailable('USERS_STORE debe ser mongo o mysql')
    return value


def personas(db):
    if backend() == 'mysql':
        from app.personas.sql import SQLPersonas
        return SQLPersonas()
    from app.personas.mongo import MongoPersonas
    return MongoPersonas(db)
