# CU-06 VARI, TGI y lecturas

A partir del RGB se calculan VARI y TGI. A partir del multiespectral se calculan NDVI y NDRE. La tabla de NDVI del visor es una referencia, no el corte de las zonas.

Las zonas de suelo, débil, media y vigorosa salen del índice prendido y, si hay lote, se recortan a ese polígono. En VARI el suelo queda bajo 0,02. En NDVI el suelo queda bajo 0,2 y el resto son tercios del lote. En TGI y NDRE el suelo es el cuarto más bajo de ese lote y el resto también son tercios. El NDRE no usa la tabla de NDVI.

Sobre el VARI hay tres lecturas, recortadas al lote si existe:

- Barbecho: suelo y maleza.
- Pastizal: suelo, cubierta rala y cubierta densa.
- Papa: suelo, emergencia y lomos.

El visor muestra paleta, histograma y rango. Los valores fuera de rango se pueden dejar transparentes.
