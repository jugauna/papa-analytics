# CU-10 Cultivo

El margen hacia adentro del lote y los polígonos de exclusión quedan fuera del histograma, de la canopia y de las zonas.

La canopia es el porcentaje de píxeles de vegetación del lote. Se mide con NDVI si existe, y si no con VARI.

Varios vuelos comparten un nombre de lote. Entre dos fechas se puede armar la diferencia de NDVI o NDRE: verde ganó vigor, rojo perdió. La cortina es la transparencia de esa capa.

La desecación compara NDRE. La caída es el promedio anterior menos el nuevo. Sigue verde es el follaje que todavía está en 0,2 o más.

Cada zona de clase acepta una dosis por hectárea. El total es la suma. Se exporta un Shapefile con esa columna.
