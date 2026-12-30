# Handoff

Actualizado: 2026-12-30, tarde (hora de Colombia) · Tarea: 6, versión 0.6, Mis búsquedas, Compartir y Buscar en todo el SECOP · Estado: en curso

## Hecho

- El usuario aprobó la tarea 5 el 2026-12-29, después de probar la página en su celular. No ha probado la página pública en un PC.
- Tarea 6, parte A: exclusión separada por comas (Python, JavaScript y casos comunes), README sin hora fija y acciones de GitHub con Node.js 24.

## En curso

Publicación de la parte A con `refresh.yml` y parte B (Mis búsquedas y Compartir).

## Siguiente paso

Comprobar la publicación y seguir con la parte B de `docs/tasks/task-06.md`:

```bat
gh run list --workflow refresh.yml --limit 3
```

## Decisiones

- Una parte sin comillas es una frase cuya última palabra vale como prefijo. Lo que va entre comillas es siempre su propia parte.

## Problemas y hallazgos

- La conexión del dueño puede ser lenta y con datos limitados: ver "Conexión del dueño" en la tarea 6.

## Cómo verificar

```bat
micromamba run -r D:\micromamba -n secop python -m pytest --basetemp <carpeta propia>
micromamba run -r D:\micromamba -n secop node --test "tests/js/*.test.mjs"
```
