# host-sin-puerto-fijo

- Resultado: aceptada
- Rama: `fix/host-sin-puerto-fijo`
- Camino: `completo`
- SHA base: `4f4832ba514a02254c267c77c0b32dfec0cf6d7f`
- HEAD: `c86d8f69a6a1a3892ba53d7797303f28e37c1850`
- Rondas de revisión: 1
- Devoluciones: 0

## Qué se pidió
- Título: `HostOriginMiddleware: aceptar cualquier puerto en Host y exigir Origin igual al Host de la petición`
- Descripción: `Hoy src/radar_equipo/security.py acepta un Host solo si es exactamente <nombre>:<RADAR_PORT> (nombres 127.0.0.1, localhost y RADAR_ALLOWED_HOSTS) y compara Origin/Referer con esa misma lista. Cuando la app corre detrás de una publicación de puertos distinta (por ejemplo /fabrica:probar, que publica el puerto 8000 del contenedor en un puerto al azar de 127.0.0.1), el navegador manda Host 127.0.0.1:<otro puerto> y la app responde 400 Invalid Host header. Se pide: (1) is_allowed_host valida solo el nombre del Host (sin distinguir mayúsculas) contra 127.0.0.1, localhost y RADAR_ALLOWED_HOSTS y acepta cualquier puerto numérico válido o la ausencia de puerto; un nombre fuera de la lista, un Host ausente o mal formado siguen dando 400. (2) Para POST/PUT/PATCH/DELETE, el Origin (o, si falta, el scheme://authority del Referer) debe ser exactamente http://<Host de la misma petición> (comparación sin distinguir mayúsculas); Origin y Referer ausentes, un Origin de otro nombre o de otro puerto que …[recortado 838]`
- Criterio 1: `Un GET con Host 127.0.0.1:50949 (puerto distinto de RADAR_PORT) responde con el contenido normal y no 400; lo mismo con localhost:<cualquier puerto>, con un nombre de RADAR_ALLOWED_HOSTS en cualquier puerto y con Host sin puerto (127.0.0.1).`
- Criterio 2: `Un GET con Host malo.com:8000, malo.com, un Host vacío o ausente, o un puerto no numérico (127.0.0.1:abc) sigue respondiendo 400 con INVALID_HOST_MESSAGE.`
- Criterio 3: `Un POST con Host 127.0.0.1:50949 y Origin http://127.0.0.1:50949 pasa el middleware; con Origin http://127.0.0.1:8000, http://localhost:50949 o http://malo.com:50949 responde 403.`
- Criterio 4: `Un POST sin Origin usa el Referer: Referer http://127.0.0.1:50949/incidents con Host 127.0.0.1:50949 pasa; un Referer de otro host o puerto, o la ausencia de Origin y Referer, responde 403.`
- Criterio 5: `La comparación de nombre, Origin y Referer no distingue mayúsculas (Host LOCALHOST:9000 con Origin http://localhost:9000 pasa).`
- Criterio 6: `Las pruebas existentes de seguridad y web se ajustan al nuevo comportamiento y pasan; las rutas que escriben en Jira (priority, finish, dismiss, comments) y POST /theme siguen rechazando con 403 un Origin ajeno o ausente.`
- Criterio 7: `Si el parámetro port deja de usarse en HostOriginMiddleware, se elimina de su firma y de create_app sin romper main.run ni RADAR_PORT para uvicorn.`
- Criterio 8: `Pruebas en TDD (commit rojo y luego verde) con cobertura mayor o igual a 80 % del diff; ruff check, ruff format --check y mypy src pasan.`
- Criterio 9: `AGENTS.md (sección Seguridad y Configuración), README.md y el comentario de docker-compose.yml describen la nueva regla: nombre validado, cualquier puerto, Origin igual al Host en las escrituras.`

## Qué se hizo
- `test(host-sin-puerto-fijo-E1): 🔴 Host by name with any port and Origin equal to Host`
- `fix(host-sin-puerto-fijo-E1): 🟢 validate Host by name and require Origin equal to Host`
- `docs(host-sin-puerto-fijo-E1): Host validated by name, any published port`
- `chore(host-sin-puerto-fijo-E1): versión 0.1.1`

## Archivos
- cambiado: `.env.example`
- cambiado: `AGENTS.md`
- cambiado: `README.md`
- cambiado: `docker-compose.yml`
- cambiado: `pyproject.toml`
- cambiado: `src/radar_equipo/app.py`
- cambiado: `src/radar_equipo/main.py`
- cambiado: `src/radar_equipo/security.py`
- cambiado: `tests/unit/test_main.py`
- cambiado: `tests/unit/test_security.py`
- cambiado: `tests/web/conftest.py`
- cambiado: `tests/web/test_security_middleware.py`
- cambiado: `tests/web/test_theme_web.py`

## Cómo verificarlo
- `uv run python -m pytest --cov --cov-branch --cov-report=xml`
- `uv run diff-cover coverage.xml --compare-branch=main --fail-under=80`
- `uv run ruff check`
- `uv run ruff format --check`
- `uv run mypy src`
- `Mutación con mutmut sobre una copia de src/radar_equipo/security.py en el scratchpad, solo con tests/unit/test_security.py y tests/web/test_security_middleware.py. Debe matar al menos el 70 % de los mutantes (T-11, PY-07).`
- `grep -n 'port' src/radar_equipo/app.py src/radar_equipo/security.py: no queda port como parámetro de create_app ni del middleware.`

## Observaciones menores
- `reviewer`: ``Las pruebas que cambiaron: - `test_main.py`, `conftest.py` y `test_theme_web.py`: solo se adaptan a la firma nueva de `create_app`. - `test_security_middleware.py`: quitar `127.0.0.1:9999` de los Host rechazados es justo lo que pide la etapa. El Referer pasó de `localhost:8000` a `127.0.0.1:8000` para que coincida con el Host de la petición. Ambos cambios corresponden al pedido.``
- `reviewer`: `` `tests/unit/test_security.py` dejó de probar algunos Origin y Referer con trampa: `http://127.0.0.1:8000.evil.com`, `http://127.0.0.1:[REDACTADO]@evil.com`, `127.0.0.1:8000` sin esquema y `http://localhost:8000.evil.com/x`. También quitó el caso "Origin válido con Referer ajeno → True". Con la comparación por igualdad exacta esos casos quedan rechazados de todos modos, así que no es un debilitamiento real. Aun así convendría recuperarlos como caracterización. ``
- `reviewer`: ``En `security.py`, `dispatch` revisa `host is None` aunque `is_allowed_host` ya lo hace. Sirve para que mypy sepa que `host` es `str` antes de pasarlo a `is_allowed_origin`, así que está bien.``
- `test-reviewer`: ``Las pruebas existentes modificadas corresponden al comportamiento pedido (puerto libre, Origin igual al Host). Se quitaron algunos casos de rechazo, como los de Origin y Referer con `@evil.com`. El nuevo diseño los cubre porque compara con igualdad exacta contra `http://<Host>`, pero un caso de Referer con `@` sería un refuerzo barato — `tests/unit/test_security.py`.``
- `test-reviewer`: `` `[::1]:8000` está probado como rechazado. Es coherente con la lista cerrada de nombres, pero conviene dejarlo documentado si alguna vez se quiere soportar IPv6 — `tests/unit/test_security.py`. ``

## Pruebas existentes modificadas o borradas
- `tests/unit/test_main.py`
- `tests/unit/test_security.py`
- `tests/web/conftest.py`
- `tests/web/test_security_middleware.py`
- `tests/web/test_theme_web.py`

## Costo
- Gasto: 3.54 USD de 20.00 USD
- Tiempo: 541 s
- Agentes: 5