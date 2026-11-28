"""Entrada opcional: conserva la API del equipo y monta el contrato del frontend.

Terminal BACKEND (raíz): python -m uvicorn main_interfaz:app --reload --port 8000
La API original y el contrato /interfaz comparten permisos y almacenamiento de cuentas.
"""
from main import app
from integracion_frontend.aplicacion import app as api_interfaz

app.mount('/interfaz', api_interfaz, name='interfaz-gamefinder')
