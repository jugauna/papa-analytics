# TC-09 Cosido

Comprueba CU-09.

1. Con la Yoga apagada, pedir coser un vuelo. Resultado: la app indica que el motor está apagado, que se prende en Papa Field → Configuración → Cosido para la web, y no crea un trabajo.
2. Con Surco en línea en la Yoga, abrir "Procesar vuelo". Resultado: dice "Surco en la Yoga, en línea" y la calidad ofrece Rápido (con DSM) y Calidad.
3. Coser un vuelo chico RGB con Rápido. Resultado: al terminar hay ortomosaico y DSM en el proyecto y se ven en el mapa.
4. Coser las fotos multiespectrales del mismo vuelo. Resultado: queda el ortomosaico de 4 bandas y se pueden calcular NDVI y NDRE.
5. Con NodeODM en la Yoga en vez de Surco, abrir "Procesar vuelo". Resultado: dice "Motor Yoga en línea" y la calidad ofrece Rápido, Notebook y Calidad.
6. Confirmar que server1 no tiene el contenedor NodeODM en marcha.

Los pasos 1, 2 y 5 (lo que contesta el backend) tienen test automático, con un motor falso.
