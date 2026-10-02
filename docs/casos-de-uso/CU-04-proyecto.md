# CU-04 Proyecto y mapa

La persona crea un proyecto e importa un GeoTIFF RGB, o abre un mosaico de prueba. El archivo grande se convierte a COG. En el mapa se ven el RGB, el DSM si existe, la opacidad y un mapa base satelital.

Los proyectos quedan en disco (`data/`) y en SQLite. Bajar los contenedores no los borra. La base se copia una vez por día a `backups/` (en server1, `/mnt/vuelos/backups`) y quedan las últimas 14.
