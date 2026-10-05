# CU-09 Cosido del vuelo

El editor pide coser las fotos de un vuelo, RGB o multiespectral. El cosido no corre en server1: lo hace **Surco**, el motor de Papa Field, en la Yoga (Papa Field → Configuración → Cosido para la web), con la misma API que NodeODM en el puerto 3001 de la LAN. NodeODM en Docker sigue sirviendo en ese puerto como alternativa.

Si la Yoga está apagada o no se ve en la LAN, la app dice que el motor está apagado, cómo prenderlo, y no empieza el trabajo. Con el motor en línea, la app dice cuál atiende.

La calidad depende del motor. Con Surco: Rápido (con DSM) y Calidad (más lento, más detalle); las fotos van enteras. Con NodeODM: Rápido (sin DSM, fotos a 2048), Notebook (con DSM, 5 cm) y Calidad (más lento). El multiespectral no elige calidad. La placa de video no acelera el cosido. El ortomosaico, y el DSM si lo hay, quedan en el proyecto para verlos en el mapa.
