# TC-02 Roles

Comprueba CU-02.

1. Como administrador, crear un visor y un editor.
2. Entrar como visor. Resultado: ve proyectos. No aparece el alta de usuarios ni puede borrar un vuelo del depósito.
3. Entrar como editor. Resultado: puede delimitar un lote y subir una foto. No ve la lista de accesos.
4. El administrador no puede quitarse el rol de administrador a sí mismo.
5. Con sesión de visor, abrir https://papa-analytics.jugauna.com/files/papa.db. Resultado: 404. Las teselas del mapa siguen cargando.
6. Como visor, exportar el PDF con una nota. Resultado: baja el informe con esa nota; al recargar, las notas del proyecto siguen siendo las del editor.
