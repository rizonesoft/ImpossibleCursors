"""Pictures of an SVG, drawn by librsvg itself.

rsvg-convert is a small program around the same library, and starting it takes some twenty times as long as the picture.
The pixels are the same; tests/test_xcursor.py compares the two."""
import ctypes
import functools
import io
import os
from ctypes import (
    CFUNCTYPE,
    POINTER,
    byref,
    c_char_p,
    c_double,
    c_int,
    c_size_t,
    c_ubyte,
    c_uint,
    c_void_p,
    string_at,
)

from PIL import Image

COUNT = 'CURSORS_RENDERS'     # tools/limits.py names a file here, which gets one byte for each picture
WRITE = CFUNCTYPE(c_int, c_void_p, POINTER(c_ubyte), c_uint)


class Place(ctypes.Structure):
    _fields_ = [(name, c_double) for name in ('x', 'y', 'width', 'height')]


class Failure(ctypes.Structure):
    _fields_ = [('domain', c_uint), ('code', c_int), ('message', c_char_p)]


@functools.cache
def library():
    """The functions of the three libraries, or an error that says what to install."""
    try:
        rsvg, cairo, gobject = (ctypes.CDLL(name) for name in ('librsvg-2.so.2', 'libcairo.so.2', 'libgobject-2.0.so.0'))
    except OSError as error:
        raise ValueError(f'Install librsvg2-bin for librsvg ({error})') from None
    for function, gives, takes in (
            (rsvg.rsvg_handle_new_from_data, c_void_p, [c_char_p, c_size_t, POINTER(POINTER(Failure))]),
            (rsvg.rsvg_handle_render_document, c_int, [c_void_p, c_void_p, POINTER(Place), POINTER(POINTER(Failure))]),
            (cairo.cairo_image_surface_create, c_void_p, [c_int, c_int, c_int]), (cairo.cairo_create, c_void_p, [c_void_p]),
            (cairo.cairo_status, c_int, [c_void_p]), (cairo.cairo_surface_write_to_png_stream, c_int, [c_void_p, WRITE, c_void_p]),
            (cairo.cairo_destroy, None, [c_void_p]), (cairo.cairo_surface_destroy, None, [c_void_p]), (gobject.g_object_unref, None, [c_void_p])):
        function.restype, function.argtypes = gives, takes
    return rsvg, cairo, gobject


def version():
    rsvg, _, _ = library()
    return '.'.join(str(c_uint.in_dll(rsvg, f'rsvg_{part}_version').value) for part in ('major', 'minor', 'micro'))


def draw(source, size):
    """The square picture of an SVG with SIZE pixels to a side, as RGBA."""
    rsvg, cairo, gobject = library()
    if os.environ.get(COUNT):
        with open(os.environ[COUNT], 'ab') as count:
            count.write(b'.')
    failure, written = POINTER(Failure)(), io.BytesIO()

    @WRITE
    def write(_, data, length):
        written.write(string_at(data, length))
        return 0

    handle = rsvg.rsvg_handle_new_from_data(source, len(source), byref(failure))
    if not handle:
        raise ValueError(f'librsvg cannot read the drawing: {failure.contents.message.decode()}')
    surface = cairo.cairo_image_surface_create(0, size, size)
    context = cairo.cairo_create(surface)
    try:
        if cairo.cairo_status(context):
            raise ValueError(f'cairo has no picture of {size} by {size} pixels')
        if not rsvg.rsvg_handle_render_document(handle, context, byref(Place(0, 0, size, size)), byref(failure)):
            raise ValueError(f'librsvg cannot draw it: {failure.contents.message.decode()}')
        if cairo.cairo_surface_write_to_png_stream(surface, write, None):
            raise ValueError('cairo cannot write the picture')
    finally:
        cairo.cairo_destroy(context)
        cairo.cairo_surface_destroy(surface)
        gobject.g_object_unref(handle)
    with Image.open(written) as image:
        return image.convert('RGBA')
