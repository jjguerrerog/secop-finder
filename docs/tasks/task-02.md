# Tarea 2: pipeline en Python

La tarea 1 (prueba de conexión) quedó aprobada. Esta es la única tarea por hacer ahora. No sigas con la tarea 3.

## 0. Antes de empezar

1. Si existe `HANDOFF.md`, léelo primero: puede que esta tarea ya esté empezada. Continúa desde donde quedó.
2. Lee `SPEC.md` completo y confirma que dice "Versión 0.2".
3. Si aún no está hecho, haz commit solo de `SPEC.md` y de este archivo.

## 1. Construir

- Crea `environment.yml` y el entorno `secop` con micromamba, sin tocar los demás entornos. Usa solo las dependencias necesarias.
- Implementa `client.py`, `transform.py`, `matching.py` y `cli.py` según las secciones 3, 4, 5 y 8 del SPEC.
- En `export.py`, por ahora solo `processes.json` y `status.json`.
- Crea `config/searches.yml` con el ejemplo de la sección 4.

## 2. Probar

- Pruebas con pytest, sin acceso a la red, con filas reales guardadas en `tests/fixtures`.
- Incluye `CMA-007-2026` y `CAR-CM-012-2026` con todas sus fases.
- Cubre los criterios de la sección 10 que apliquen al pipeline.

## 3. Correr completo en GitHub Actions

Cuando pasen las pruebas, crea un workflow manual (`workflow_dispatch`) que corra las pruebas y el pipeline completo. Guarda la salida como artefacto de la ejecución. No publiques en Pages ni programes ejecuciones diarias.

Súbelo y ejecútalo.

## 4. Reporte final

Muestra:

- pruebas que pasaron y que fallaron
- filas esperadas, filas recibidas y procesos únicos
- cantidad `open`, `no_deadline` y `closed`
- cantidad por cada búsqueda guardada
- duración, memoria máxima y tamaño del JSON, normal y comprimido
- 10 procesos al azar de cada búsqueda: referencia, título y término que coincidió
- enlace de la ejecución
- diferencias entre el SPEC y los datos reales

Si algo del SPEC no coincide con los datos reales, no lo resuelvas por tu cuenta: explica la diferencia. No modifiques `SPEC.md`.

## 5. Entrega de sesión (handoff)

Mantén un solo archivo, `HANDOFF.md`, en la raíz del repositorio, para que una sesión nueva pueda continuar sin leer esta conversación. Se sobrescribe cada vez; el historial queda en git.

**Cuándo actualizarlo**
- Al terminar cada una de las secciones 1, 2 y 3, y después del reporte final.
- Cuando el usuario diga "handoff".
- Antes de detenerte por un bloqueo, o si la conversación se está alargando mucho.

**Contenido**, en español y en menos de una página:

```markdown
# Handoff

Actualizado: fecha y hora · Tarea: número y nombre · Estado: en curso | bloqueada | por revisar | aprobada

## Hecho
Qué quedó terminado, con los commits.

## En curso
Qué está a medias y en qué archivos.

## Siguiente paso
La próxima acción concreta, con el comando exacto si aplica.

## Decisiones
Qué se decidió y por qué, si no está ya en el SPEC.

## Problemas y hallazgos
Errores abiertos, intentos que no funcionaron y diferencias con el SPEC.

## Cómo verificar
Comandos para correr las pruebas y el pipeline, y enlace de la última ejecución.
```

**Reglas**
- Escribe solo lo comprobado. Si algo no se probó, dilo.
- Distingue lo que ya está en GitHub de lo que solo está en el computador.
- El repositorio es público: no incluyas claves, tokens ni datos personales.
- No repitas el SPEC; cita la sección.
- Haz commit y push de `HANDOFF.md` cada vez que lo actualices. "Aprobada" solo la marca el usuario.
