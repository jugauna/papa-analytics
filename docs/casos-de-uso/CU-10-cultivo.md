# CU-10 Cultivo

El margen hacia adentro del lote y los polígonos de exclusión quedan fuera del histograma, de la canopia y de las zonas.

La canopia es el porcentaje de píxeles de vegetación del lote. Se mide con NDVI si existe, y si no con VARI.

Varios vuelos comparten un nombre de lote. Entre dos fechas se puede armar la diferencia de NDVI o NDRE: verde ganó vigor, rojo perdió. La cortina es la transparencia de esa capa.

La desecación compara NDRE. La caída es el promedio anterior menos el nuevo. Sigue verde es el follaje que todavía está en 0,2 o más.

Cada zona de clase acepta una dosis por hectárea. El total es la suma. La prescripción lleva un producto, su unidad (kg o L) y un precio por unidad; con precio, el panel muestra el costo de cada zona, el total y el costo por hectárea. Se exporta un Shapefile con las columnas de dosis, total y costo.

La diferencia entre vuelos y la desecación corren en segundo plano: un mosaico grande no corta la conexión.

La curva del lote muestra, por fecha de vuelo, la canopia y el promedio de NDVI y VARI dentro del lote efectivo de cada vuelo, suelo incluido. Un vuelo sin polígono de lote promedia toda la imagen y lo dice. Si cambia el índice, el lote, el margen o una exclusión, el panel ofrece "Actualizar curva"; el editor la recalcula en segundo plano y de paso mide la canopia que falte.
