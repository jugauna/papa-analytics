# CU-06 VARI, TGI y lecturas

La tabla de NDVI y la referencia de VARI están en Anotaciones, debajo de las zonas. No definen el corte. El PDF usa el índice de esas zonas: mapa, hectáreas y la misma referencia.

Las zonas de suelo, débil, media y vigorosa salen del índice prendido y, si hay lote, se recortan a ese polígono. En VARI el suelo queda bajo 0,02. En NDVI el suelo queda bajo 0,2 y el resto son tercios del lote. En TGI y NDRE el suelo es el cuarto más bajo de ese lote y el resto también son tercios. El NDRE no usa la tabla de NDVI.

Detectar el lote y las tres lecturas responden enseguida y siguen en el servidor. Si el archivo de un índice ya está en el disco compartido, la capa aparece al abrir el proyecto. Las zonas dibujadas quedan en la base que las generó.

Sobre el VARI hay tres lecturas, recortadas al lote si existe:

- Barbecho: suelo y maleza.
- Pastizal: suelo, cubierta rala y cubierta densa.
- Papa: suelo, emergencia y lomos.

El visor muestra paleta, histograma y rango. Los valores fuera de rango se pueden dejar transparentes.
