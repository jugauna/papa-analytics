# TC-07 Informe

Comprueba CU-07.

1. Con un proyecto que tenga zonas de un índice, exportar el PDF.
2. Resultado: el archivo abre. La página de ese índice muestra el mapa, el histograma y las hectáreas. Al final está la referencia, y no coincide con los cortes de las zonas.
3. Con dosis y precio cargados en Cultivo, exportar el PDF. Resultado: la página Cultivo muestra cada zona con su dosis, total y costo, el total y el costo por hectárea, iguales al panel.
4. Con dos vuelos del mismo lote con la curva actualizada. Resultado: la página Cultivo trae la curva; la canopia va de 0 a 100 % y los números usan coma decimal.
5. Elegir "3 por zona" en Puntos de muestreo. Resultado: una página con los puntos y sus coordenadas, los mismos que en el panel Cultivo.
6. Dos personas exportan el PDF del mismo proyecto a la vez. Resultado: cada una baja su informe completo.
7. Exportar el PDF de un proyecto con mosaico grande por https://papa-analytics.jugauna.com. Resultado: aparece "Generando PDF…" y baja el informe sin error 524, aunque tarde más de un minuto.
