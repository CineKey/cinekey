# Pruebas históricas

Estos scripts son la suite anterior a pytest: cada uno se ejecutaba a mano con
`py test_xxx.py` contra la base de datos y los equipos reales del cine.

Se conservan como referencia de lo que se probó en su momento, pero **no se
ejecutan en CI ni con `pytest`**: dependen de `data/`, de PySide6 con pantalla y,
en varios casos, de proyectores encendidos en la red de una sala concreta.

La suite mantenida y reproducible está en `tests/` y usa solo KDMs sintéticos:

```powershell
python -m pytest
```

Si necesitas recuperar una prueba concreta, cópiala otra vez a la raíz del
repositorio y ejecútala como antes.
