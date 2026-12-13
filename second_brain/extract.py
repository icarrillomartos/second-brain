"""Portable local extraction. Downloads are confined to explicit preparation.

Capture never downloads a model and never sends the document to a provider.
The protocol matches the existing Apple extractor: file + MIME -> JSON.
"""
import json
from contextlib import closing
import os
import sys
from pathlib import Path


def audio_directory():
    return Path(os.environ.get('SECOND_BRAIN_AUDIO_MODEL', str(Path(sys.prefix) / 'media-models' / 'whisper-small')))


def prepare_audio():
    from faster_whisper.utils import download_model
    target = audio_directory()
    target.mkdir(parents=True, exist_ok=True)
    download_model('small', output_dir=str(target))
    from faster_whisper import WhisperModel
    WhisperModel(str(target), device='cpu', compute_type='int8', local_files_only=True)
    return {'prepared': True, 'model': 'whisper-small', 'path': str(target), 'inference': 'local-cpu'}


def ocr(image):
    from rapidocr_onnxruntime import RapidOCR
    import numpy as np
    # The pinned wheel includes its OCR weights. No network fetch at capture.
    result, _ = RapidOCR()(np.asarray(image.convert('RGB'))[:, :, ::-1])
    if not result:
        raise ValueError('No se obtuvo texto por OCR; el original sigue pendiente.')
    return '\n'.join(row[1] for row in result)


def extract(path, mime):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > 256_000_000:
        raise ValueError('Archivo ausente o demasiado grande para el extractor local.')
    if mime == 'application/pdf':
        import pypdfium2 as pdfium
        parts = []
        with closing(pdfium.PdfDocument(str(path))) as pdf:
            if len(pdf) > 500:
                raise ValueError('Divide el PDF en bloques de hasta 500 páginas.')
            for index in range(len(pdf)):
                with closing(pdf[index]) as page:
                    with closing(page.get_textpage()) as textpage:
                        text = textpage.get_text_range()
                    if not text.strip():
                        with closing(page.render(scale=min(2, 2400 / max(page.get_size())))) as bitmap:
                            text = ocr(bitmap.to_pil())
                parts.append('[Página %d]\n%s' % (index + 1, text))
        text, method = '\n\n'.join(parts), 'PDFium + RapidOCR local'
    elif mime.startswith('image/'):
        from PIL import Image, ImageOps
        with Image.open(path) as image:
            text = ocr(ImageOps.exif_transpose(image))
        method = 'RapidOCR local; solo texto, no interpretación visual'
    elif mime.startswith('audio/'):
        from faster_whisper import WhisperModel
        directory = audio_directory()
        if not (directory / 'model.bin').is_file():
            raise ValueError('Falta preparar el modelo de voz local. Ejecuta second-brain-extract prepare-audio durante la instalación autorizada; el audio sigue pendiente.')
        model = WhisperModel(str(directory), device='cpu', compute_type='int8', local_files_only=True)
        segments, _ = model.transcribe(str(path), beam_size=5)
        text = '\n'.join(segment.text.strip() for segment in segments)
        method = 'Whisper small local CPU; transcripción automática revisable'
    else:
        raise ValueError('Formato no admitido por el extractor portable.')
    if not text.strip():
        raise ValueError('No se obtuvo texto; original conservado sin lectura.')
    return {'text': text, 'method': method, 'complete': True}


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    try:
        if sys.argv[1:] == ['prepare-audio']:
            value = prepare_audio()
        elif len(sys.argv) == 3:
            value = extract(*sys.argv[1:])
        else:
            raise ValueError('Uso interno: second-brain-extract archivo tipo-MIME | prepare-audio')
        print(json.dumps(value, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({'complete': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)


if __name__ == '__main__':
    main()
