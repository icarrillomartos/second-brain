# Método del checkpoint de aceptación 5.3

El checkpoint identifica los bytes del producto y de la evidencia conservada; no es una nueva ejecución de cada prueba histórica. La [revisión independiente](independent-release-review-5.3.md) decide qué acreditan las observaciones. El [estado anterior al cierre](acceptance-before-checkpoint-5.3.json) conserva las filas y sus afirmaciones tal como estaban antes de esta actualización.

## Decisiones de aceptación

Se acreditan AG-05 vigente y P53-01–P53-04 con la revisión de instalación/registro, los tres clientes nativos, retirada, continuidad, portabilidad, actualización y benchmark que enumera cada fila. Sus límites permanecen visibles. El resultado GUI original de AG-05 sigue implementado sin verificar. SB-02, SB-05, SB-25, SB-26, DOC-01 y DOC-02 se conservan sin modificar como aplazamientos con sus citas; ninguno se convierte en `verified`.

Las filas previamente acreditadas conservan sus observaciones, entornos, fuentes y linaje históricos. Cambiar su campo `revision` las vincula al snapshot actual y a la regresión acumulativa revisada, sin afirmar que un ensayo de 5.0/5.1/5.2 se repitió hoy. En el checkpoint previo a publicar, SB-27 describía el destino y permanecía pendiente. El [cierre posterior de publicación](publication-5.3.md) acredita sus comprobaciones efectivamente públicas. P53-05 no se acredita hasta revisar el staging y los recursos de distribución finales.

## Selección y cálculo reproducibles

[`refresh-release-checkpoint.py`](../../../scripts/refresh-release-checkpoint.py) selecciona los archivos Git registrados de `second_brain/`, `installer/`, `macos/`, `scripts/`, `tests/`, `.github/` y `docs/`, además de README, AGENTS, guía Antigravity, avisos de terceros, metadata del paquete, licencia cuando exista y las reglas raíz `.gitattributes`/`.gitignore` declaradas en su lista. Incluye expresamente la evidencia nueva JSON/Markdown de `docs/evidence/official-release/` y el propio refrescador durante la preparación, aunque todavía no estén registrados en un commit.

Excluye `docs/requirements/status.json`, `docs/evidence/source-manifest.json`, `docs/evidence/public-snapshot.json` y los JSON de salida cuyo nombre empieza por `release-gate`, para evitar autorreferencias y ciclos con el resultado del gate y el inventario del snapshot (que a su vez guarda hashes de estado/manifiesto). El sitio HTML histórico y los archivos temporales o ignorados no forman parte de esta selección. El staging web canónico se verifica por su propio inventario, fuera de esta huella de producto.

Para cada ruta seleccionada se calcula SHA-256 de los bytes actuales, sin normalizar texto ni finales de línea. El checkpoint es exactamente:

```python
sha256(json.dumps(files, sort_keys=True).encode("utf-8")).hexdigest()
```

El manifiesto mantiene el formato previo `{checkpoint, files}`. `--write` guarda ese manifiesto y actualiza únicamente las vinculaciones de revisión de las filas actuales; no cambia decisiones de aceptación. En AG-05 solo toca `current_acceptance.revision`. Verifica que los seis aplazamientos y el AG-05 histórico permanezcan iguales y que ningún estado cambie por refrescar hashes. No invoca los actualizadores históricos ni el runtime.

## Producto de trabajo y snapshot saneado

La copia para publicación sanea evidencia histórica y rutas privadas, por lo que sus bytes y checkpoint pueden diferir de los del checkout de trabajo. Se ejecuta el mismo refrescador **después del saneamiento** sobre el snapshot final y se comprueba allí el gate. No se copia el checkpoint del checkout privado afirmando que valida otros bytes.

Antes de la primera escritura del refrescador se conserva el estado anterior en el archivo enlazado arriba. Las revisiones posteriores se contrastan con sus fuentes y con Git; no se reescribe ese estado histórico. El paquete final se construye desde el commit final del snapshot saneado y su manifiesto interno `SOURCE.json` se comprueba por separado. Su hash no se incrusta circularmente en el mismo commit que lo genera. Las URLs, refs y descargas efectivamente públicas se verifican después de publicar bajo SB-27.
