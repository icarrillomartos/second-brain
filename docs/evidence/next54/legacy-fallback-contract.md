# Contrato de aceptación legacy para Next 5.4

Este contrato permite que una revisión futura acepte R1, R5 y R17 manteniendo la ruta habitual `begin → orient/search → read`. No convierte el ensayo de no inferioridad en aprobado ni cambia la historia de R17. El estado actual no incluye un informe de fallback ligado a la huella y continúa bloqueado.

## Alcance

- La única condición que puede sustituirse es activar por defecto la optimización experimental pese a no haber demostrado no inferioridad.
- `brief/read_many` deben seguir siendo operaciones explícitas y experimentales; la ruta normal, el transporte MCP completo, los esquemas exactos y la compatibilidad de adaptadores deben verificarse en el código identificado por la huella actual.
- La actualización gestionada de instrucciones y la preservación de archivos humanos requieren evidencia. Un archivo conservado por falta de propiedad acreditada no cuenta como actualización aplicada.
- R17 conserva su fila histórica `status: failed`, su comparación fallida, el JSON original y su hash. La aceptación, si llegara a existir, se anota aparte como `acceptance.status: accepted_with_legacy_fallback` y enlaza al informe vigente.
- El fallback no exime de documentar método, resultados y pérdidas, ni de medir el coste de contexto en pasos posteriores del trabajo. Ese coste exige evidencia de proveedor para un paso inicial y otro posterior del mismo ensayo, con identificadores de llamada distintos.
- X5 y X6 solo pueden figurar como `excluded_as_approved` con evidencia explícita de alcance y `implemented: false`. Esa excepción no se extiende a otros requisitos.

## Evidencia obligatoria

El registro `legacy_fallback` y su informe deben enlazar por SHA-256 al runtime actual, limitar los requisitos a R1/R5/R17, declarar la condición sustituida y listar los compromisos de R17 que permanecen vigentes. Cada prueba obligatoria debe tener un identificador único, resultado positivo y ficheros de evidencia comprobables por hash:

1. Ruta habitual `begin → orient/search → read`.
2. `brief/read_many` explícitos y experimentales.
3. Descripción MCP completa por defecto y esquemas exactos.
4. Compatibilidad entre adaptadores.
5. Actualización gestionada y preservación de instrucciones humanas.
6. Conservación del ensayo de calidad fallido.
7. Método, resultados y pérdidas documentados, más coste de contexto observado en pasos posteriores.

El hash del informe R17 debe coincidir entre `quality_comparison`, `R17.evidence` y el registro de fallback. El informe original conserva `status: quality_noninferiority_not_met` y `release_approved: false`. Un R17 aceptado por fallback mantiene `status: failed` y guarda la aceptación en un campo separado.

Todas las demás filas, la observación de 48 horas, clientes nativos, actualización/restauración y plataformas siguen siendo puertas AND independientes. Una aceptación de fallback no las satisface. Los tests del validador usan expedientes ficticios solo para probar rechazos y estructura; no son observaciones de producto.
