# TC-10 Cultivo

Comprueba CU-10.

1. En un vuelo con lote, poner 10 m de margen. Resultado: el histograma y la canopia cambian, y el margen no entra en las zonas nuevas.
2. Dibujar un polígono de exclusión dentro del lote y volver a medir la canopia. Resultado: la canopia cambia y las zonas nuevas dejan afuera la exclusión.
3. Poner un margen mayor que medio lote. Resultado: avisa que el margen se come el lote y no calcula.
4. Sin NDVI ni VARI, medir la canopia. Resultado: pide generar uno de los dos.
5. Con NDVI, medir la canopia. Resultado: muestra el porcentaje y dice que se midió con NDVI. Con solo VARI, dice VARI.
6. Asignar el mismo nombre de lote a dos vuelos con NDVI. Resultado: los dos aparecen en la lista de fechas del panel.
7. Comparar los dos vuelos con NDVI. Resultado: aparece la capa de diferencia, verde donde ganó vigor y rojo donde perdió.
8. Abrir un vuelo de otro lote. Resultado: no aparece entre las fechas para comparar.
9. Comparar con NDRE. Resultado: muestra la caída de NDRE y la zona "Sigue verde" con sus hectáreas.
10. Cargar dosis en las zonas de clase. Resultado: el total es la suma de dosis × hectáreas de cada zona.
11. Exportar el Shapefile de dosis. Resultado: baja un ZIP con `.shp`, `.shx`, `.dbf` y `.prj`, y la columna `DOSIS` coincide con la pantalla.
12. Con dos vuelos fechados del mismo lote y VARI generado en los dos, tocar "Actualizar curva". Resultado: aparecen los gráficos de canopia y VARI medio con un punto por fecha, y el vuelo abierto en blanco.
13. Cambiar el margen de uno de esos vuelos. Resultado: vuelve a aparecer "Actualizar curva", y al tocarlo cambia el punto de ese vuelo.
14. Entrar como visor. Resultado: ve la curva y no ve el botón.
15. Cargar producto "Urea", unidad kg y precio 850. Resultado: cada zona con dosis muestra su costo, y el total muestra kg, $ y $/ha. El costo es dosis × hectáreas × precio.
16. Borrar el precio. Resultado: el costo desaparece y la dosis queda.
17. Exportar el Shapefile con precio. Resultado: el `.dbf` trae la columna `COSTO`.
18. Comparar con NDRE dos vuelos de mosaicos grandes por https://papa-analytics.jugauna.com. Resultado: termina sin error 524 y muestra la desecación.
19. Medir la canopia y después cambiar el margen. Resultado: la canopia aparece como desactualizada y sale de la curva hasta "Actualizar curva" o volver a medir.
