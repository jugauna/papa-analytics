# TC-04 Proyecto y mapa

Comprueba CU-04.

1. Crear un proyecto e importar un GeoTIFF RGB. Resultado: el mapa encuadra el lote y se ve la imagen.
2. Bajar los contenedores y volver a subirlos. Resultado: el proyecto sigue en la galería.
3. Abrir el mismo proyecto en https://papa-analytics.jugauna.com. Resultado: el mapa carga sin pedir el puerto 8000.
4. Mientras se importa un GeoTIFF grande, abrir la galería en otra pestaña. Resultado: la galería carga sin esperar a que termine la importación.
5. Reiniciar el backend sin copias en `backups/`. Resultado: aparece un `papa-AAAAMMDD-HHMMSS.db` que abre con SQLite y tiene los proyectos de la galería.
6. Importar un GeoTIFF en un proyecto nuevo, sin fotos propias. Resultado: el proyecto queda sin fecha de vuelo; no toma la de otra carpeta del Depósito.
7. Abrir y cerrar varias veces un proyecto importado sin fotos. Resultado: abre rápido cada vez; no vuelve a buscar la fecha del vuelo en cada apertura.
