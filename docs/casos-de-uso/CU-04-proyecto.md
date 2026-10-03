# CU-04 Proyecto y mapa

La persona crea un proyecto e importa un GeoTIFF RGB, o abre un mosaico de prueba. La fecha del vuelo se lee de las fotos; si no hay fotos, el editor la carga en Info, en hora argentina, y el clima se busca para ese día. El archivo grande se convierte a COG. En el mapa se ven el RGB, el DSM si existe, la opacidad y un mapa base satelital. En Capas, "Lote y zonas" prende y apaga el lote, las zonas, las exclusiones, "Sigue verde", las anotaciones y los puntos de muestreo, con la cantidad de cada uno. "Mapa base satelital" apaga el fondo. Estas elecciones quedan guardadas en ese navegador.

Los proyectos quedan en disco (`data/`) y en SQLite. Bajar los contenedores no los borra. La base se copia una vez por día a `backups/` (en server1, `/mnt/vuelos/backups`) y quedan las últimas 14.
