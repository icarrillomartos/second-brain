# Publicar una versión

El producto se desarrolla en este único repositorio público. La memoria personal
pertenece a una instancia y a un repositorio privado independientes.

La web enlaza a `releases/latest/download/manifest.json`. Este archivo fija la
versión y las URL de todos sus recursos; el ZIP, sus huellas y el instalador se
sirven desde GitHub. Cambiar la web no forma parte de publicar versiones futuras.

1. Revisa y prueba los cambios del producto. Actualiza la versión de
   `pyproject.toml`, el catálogo `versions.json`, `release-notes.md` y el contrato
   de compatibilidad `manifest-template.json`; no infieras compatibilidad por el
   número de versión. Actualiza también las evidencias exigidas por el producto.
2. Sube el código y una etiqueta estable con esa misma versión, por ejemplo
   `5.3.1`. El flujo `Publish stable distribution` comprueba Mac y Windows,
   genera el paquete y el instalador y publica la release completa.
3. La web y las nuevas instalaciones utilizarán la última release estable.
   Los cambios sin etiqueta son desarrollo. Las instancias existentes conservan
   su versión hasta que la persona solicite actualizar.

El flujo rechaza versiones incoherentes, pruebas fallidas y releases existentes.
No sustituir los bytes de un paquete publicado: una corrección del producto
requiere otra versión. Los catálogos históricos conservan las fechas documentadas
y distinguen etiquetas, borradores y publicaciones estables.

La consolidación de diciembre de 2026 conserva 5.3.0 con su ZIP original.
El checkout actual identifica el código como candidata 5.4.0, pero conserva
5.3.0 como `default_version` y único paquete instalable del manifiesto. La
candidata no se añade a `packages` hasta que estén completos los gates, la
observación de 48 horas y la revisión de publicación.
El historial privado anterior y los instaladores gráficos retirados se guardan
fuera de GitHub en el respaldo privado del propietario; no se importan al
repositorio público porque contienen contexto privado.

La nota de 5.4.0 está en `release-notes-5.4-candidate.md`. No reemplaza las
notas de la estable ni se usa para preparar una release mientras falten gates.
