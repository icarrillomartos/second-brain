"""Bounded float64 scoring of the canonical float32 vector bytes.

Intervals cover both matrix and Python's original left-to-right dot product.
Only overlapping intervals need the original scalar calculation for ordering.
"""
import math
import struct
import sys

from .store import require

BLOCK_BYTES = 4 * 1024 * 1024
BLOCK_ROWS = 256


def numpy_module():
    try:
        import numpy
        return numpy
    except ImportError:
        return None


def checked_blob(blob, dimensions):
    require(isinstance(blob, (bytes, bytearray, memoryview)) and
            len(blob) == dimensions * 4, 'Índice vectorial dañado; reconstruye el índice.')
    values = struct.unpack('<%sf' % dimensions, blob)
    require(all(math.isfinite(v) for v in values), 'Índice vectorial inválido.')
    return values


def checked_queries(vectors, dimensions):
    require(vectors and all(len(v) == dimensions for v in vectors), 'Dimensiones incompatibles.')
    queries = [[float(v) for v in vector] for vector in vectors]
    require(all(math.isfinite(v) for vector in queries for v in vector), 'Embedding inválido.')
    return queries


def scalar_score(queries, blob, dimensions):
    vector = checked_blob(blob, dimensions)
    score = max(sum(a * b for a, b in zip(query, vector)) for query in queries)
    require(math.isfinite(score), 'Puntuación vectorial inválida.')
    return score


def scored_blocks(rows, queries, dimensions, matrix=True):
    """Yield (row, score, absolute error) without materializing the corpus."""
    np = numpy_module() if matrix else None
    if np is None:
        for row in rows:
            yield row, scalar_score(queries, row[-1], dimensions), 0.0
        return
    # Bound vector storage, including temporary conversion, plus score workspace.
    size = max(1, min(BLOCK_ROWS, BLOCK_BYTES // max(1, dimensions * 24)))
    block = []
    query_size = max(1, min(len(queries), BLOCK_BYTES // max(8, dimensions * 16 + size * 24)))

    def score_block(block):
        # frombuffer is explicitly little-endian on every supported platform.
        for row in block:
            require(isinstance(row[-1], (bytes, bytearray, memoryview)) and
                    len(row[-1]) == dimensions * 4,
                    'Índice vectorial dañado; reconstruye el índice.')
        vectors = np.stack([np.frombuffer(row[-1], dtype='<f4') for row in block]).astype(np.float64)
        require(bool(np.isfinite(vectors).all()), 'Índice vectorial inválido.')
        best = np.full(len(block), -np.inf)
        error = np.zeros(len(block))
        # A generous forward-error bound for multiplication/reduction in either
        # implementation. Unit normalized embeddings keep it well below 1e-10.
        factor = (4 * dimensions + 32) * sys.float_info.epsilon
        for offset in range(0, len(queries), query_size):
            q = np.asarray(queries[offset:offset + query_size], dtype=np.float64)
            with np.errstate(over='ignore', invalid='ignore'):
                products = vectors @ q.T
                magnitude = np.abs(vectors) @ np.abs(q).T
            require(bool(np.isfinite(products).all()) and bool(np.isfinite(magnitude).all()),
                    'Puntuación vectorial inválida.')
            best = np.maximum(best, products.max(axis=1))
            error = np.maximum(error, factor * np.maximum(1.0, magnitude.max(axis=1)))
        for row, score, bound in zip(block, best, error):
            yield row, float(score), float(bound)

    for row in rows:
        block.append(row)
        if len(block) == size:
            yield from score_block(block)
            block = []
    if block:
        yield from score_block(block)
