# Publicar una versión

El producto se desarrolla en este único repositorio público. La memoria personal
pertenece a una instancia y a un repositorio privado independientes.

La web enlaza a `releases/latest/download/manifest.json`. Este archivo fija la
versión y las URL de todos sus recursos; el ZIP, sus huellas y el instalador se
sirven desde GitHub. Cambiar la web no forma parte de publicar versiones futuras.

1. Revisa los cambios, la compatibilidad declarada y el estado de cada evidencia.
   Actualiza `pyproject.toml`, `versions.json`, `release-notes.md` y
   `manifest-template.json`. No infieras compatibilidad por el número de versión.
2. Ejecuta las pruebas y el verificador de release. Si una publicación concreta
   tiene autorización limitada, el registro debe enlazar versión y huella exactas,
   enumerar las condiciones que siguen abiertas y dejar `technical_acceptance_passed`
   en `false`. No puede absorber errores de integridad, hashes, pruebas, permisos,
   empaquetado o bloqueadores nuevos.
3. Revisa el diff, la fuente del paquete, el manifiesto generado y sus SHA-256.
   Después sube el código y la etiqueta con la misma versión. El flujo
   `Publish stable distribution` vuelve a probar Mac y Windows y construye los
   activos desde el checkout limpio de esa etiqueta.
4. La web y las instalaciones nuevas utilizan la última release estable. Las
   instancias existentes mantienen su versión hasta que la persona solicite
   actualizar.

El flujo rechaza versiones incoherentes, pruebas fallidas y releases existentes.
No sustituir los bytes de un paquete publicado: una corrección del producto
requiere otra versión. Los catálogos históricos conservan las fechas documentadas
y distinguen etiquetas, borradores y publicaciones estables.

La publicación 5.4.0 conserva 5.3.0 en el catálogo, sus notas y su paquete
histórico. La autorización de 5.4.0 es limitada y no cambia el estado de
aceptación: R17 sigue fallida, la cohorte nativa observada en 8692 es parcial, la observación de 48 horas de
ese runtime se interrumpió antes de completarse y no transfiere tiempo al runtime
corregido. El runtime corregido tiene 420 pruebas locales, 8 omitidas, y espera
CI; las comprobaciones de servicio/plataforma siguen incompletas. Consulta el [estado de evidencia](../docs/evidence/next54/README.md)
y el [registro de autorización](../docs/evidence/next54/publication-authorization-5.4.json).
El historial privado anterior y los instaladores gráficos retirados se guardan
fuera de GitHub en el respaldo privado del propietario; no se importan al
repositorio público porque contienen contexto privado.

Las notas de 5.3.0 se conservan en `release-notes-5.3.md`.
