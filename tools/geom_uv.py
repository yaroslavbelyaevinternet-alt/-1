"""Per-geometry face routing *and UV orientation*.

verify_faces.face_routes() resolves which material slot paints each world face
and whether that face is drawn mirrored. That second half matters: a geometry can
flip a face's UVs, and then the picture is the same texture seen mirrored --
which is exactly how the pack builds the underside of scaffolding (the top plate
carries a `down` face with uv_size [16, -16]). An audit that only follows material
slots reports the mirror as a wrong texture.

The heavy lifting lives in verify_faces; this module is the thin, cache-aware
accessor used by the audits.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_faces as V


def table():
    return V.face_routes()


def route_of(geom, face):
    """(material slot, flipped_h, flipped_v) for one face, or None."""
    entry = table().get(geom) if isinstance(geom, str) else None
    return (entry or {}).get(face)
