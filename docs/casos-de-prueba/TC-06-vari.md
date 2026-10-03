# TC-06 VARI y lecturas

Comprueba CU-06.

1. Calcular VARI sobre un RGB. Resultado: capa nueva, histograma y rango.
2. Generar las lecturas barbecho, pastizal y papa. Resultado: cada una con sus clases (suelo/maleza, suelo/rala/densa, suelo/emergencia/lomos) y hectáreas.
3. Prender NDVI y generar zonas. Resultado: suelo por debajo de 0,2 y el resto en tercios del lote. La tabla de referencia no coincide con esos cortes.
4. Detectar el lote. Resultado: el pedido vuelve enseguida y el polígono aparece al terminar, también si tarda más de un minuto.
4. Pedir un índice o las zonas y reiniciar el backend a mitad del cálculo. Resultado: la app avisa que se reinició el servidor y que hay que volver a pedirlo; no queda esperando.
