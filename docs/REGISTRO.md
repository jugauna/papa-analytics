# Registro de cambios

Cada cambio de comportamiento se anota en este repo antes de darlo por cerrado.

| Pieza | Carpeta | Cuándo se toca |
| --- | --- | --- |
| Caso de uso | `docs/casos-de-uso/` | Hay un flujo nuevo o cambia lo que la persona puede hacer. |
| Caso de prueba | `docs/casos-de-prueba/` | Cambia cómo se comprueba ese flujo, los datos o el resultado esperado. |
| Test automático | `tests/` | El chequeo se puede ejecutar solo. Un cambio solo visual actualiza el caso de prueba y no fuerza un test. |

Un arreglo de un flujo que ya existe corrige su caso de prueba. No abre un caso nuevo.

Identificadores: `CU-01`, `TC-01`, el mismo número en los dos. El test nombra el caso en el docstring.

Cada cambio que llega a server1 sube la versión en `backend/app/version.py`: `1.0.x` arreglos, `1.x.0` funciones nuevas.
