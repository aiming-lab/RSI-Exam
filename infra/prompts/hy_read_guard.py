#!/usr/bin/env python3
"""Offline PreToolUse Read guard candidate; stdlib only, no conversions/network.

A neutral {} keeps native permission checks. Only deny decisions are emitted.
The file inspected here must be in the same filesystem/cwd as Claude's Read.
"""
import json
import os
from pathlib import Path
import re
import stat
import sys
from xml.parsers import expat

MAX_INPUT = 1024 * 1024
HEADER_BYTES = 64 * 1024
IMAGE_SUFFIXES = frozenset({
    '.png', '.apng', '.jpg', '.jpeg', '.jpe', '.jfif', '.gif', '.webp',
    '.svg', '.svgz', '.bmp', '.dib', '.tif', '.tiff', '.ico', '.cur',
    '.avif', '.avifs', '.heic', '.heics', '.heif', '.heifs', '.hif',
    '.jxl', '.jp2', '.j2k', '.jpf', '.jpx', '.jpm', '.mj2',
    '.psd', '.psb', '.pnm', '.pbm', '.pgm', '.ppm', '.pam', '.qoi',
    '.tga', '.dds', '.exr', '.hdr', '.pic', '.xbm', '.xpm',
    '.pdf',  # hy4-preview also drops PDF document blocks silently (tested 2026-10-27)
})
IMAGE_REASON = ('Read blocked: image/PDF input is unsupported by this text-only provider. '
                'No image was read into model history. No OCR or image-to-text conversion was performed. '
                'Use an existing text/CSV source if available; do not infer unseen image contents.')
PATH_REASON = ('Read blocked: missing, invalid, or uninspectable file path. '
               'Provide an existing readable regular file so the image guard can check it.')


def deny(reason):
    return {'hookSpecificOutput': {'hookEventName': 'PreToolUse',
                                  'permissionDecision': 'deny',
                                  'permissionDecisionReason': reason}}


class RootFound(Exception):
    pass


class UnsafeXML(Exception):
    pass


def svg_or_uninspectable_xml(data):
    """Inspect just the XML root; never load DTDs, entities, URLs or pixels."""
    roots = []
    parser = expat.ParserCreate(namespace_separator='|')

    def root(name, attrs):
        roots.append(name.rsplit('|', 1)[-1])
        raise RootFound()

    def entity(*args):
        raise UnsafeXML()

    parser.EntityDeclHandler = entity
    parser.StartElementHandler = root
    parser.ExternalEntityRefHandler = lambda *args: 0
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    try:
        parser.Parse(data, False)
    except UnsafeXML:
        return True
    except RootFound:
        return roots[0].lower() == 'svg'
    except expat.ExpatError:
        pass
    # Include BOM-marked UTF-16/32 prefixes, without treating CSV as XML.
    encoding = ('utf-32' if data.startswith((b'\xff\xfe\x00\x00', b'\x00\x00\xfe\xff'))
                else 'utf-16' if data.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig')
    text = data.decode(encoding, errors='replace').lstrip()
    if re.match(r'<(?:[\w.-]+:)?svg(?:\s|/|>|$)', text, re.I):
        return True
    # No root within inspection budget: do not let an XML preamble hide SVG.
    return text.startswith(('<?xml', '<!--', '<!DOCTYPE')) or (len(data) == HEADER_BYTES and not text)


def image_magic(data):
    signatures = (
        b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff', b'GIF87a', b'GIF89a',
        b'II*\x00', b'MM\x00*', b'II+\x00', b'MM\x00+',
        b'\x00\x00\x01\x00', b'\x00\x00\x02\x00', b'8BPS',
        b'\xff\x0a', b'\x00\x00\x00\x0cJXL \r\n\x87\n',
        b'\x00\x00\x00\x0cjP  \r\n\x87\n', b'\xff\x4f\xff\x51',
        b'qoif', b'DDS ', b'\x76\x2f\x31\x01', b'#?RADIANCE', b'#?RGBE',
    )
    if data.startswith(signatures) or data.lstrip()[:5] == b'%PDF-':
        return True
    if data[:2] == b'BM' and len(data) >= 18 and data[6:10] == b'\x00' * 4 and int.from_bytes(data[14:18], 'little') in (12, 40, 52, 56, 64, 108, 124):
        return True
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return True
    if data[4:8] == b'ftyp':
        brands = {b'avif', b'avis', b'heic', b'heix', b'hevc', b'hevx', b'mif1', b'msf1', b'heif'}
        size = int.from_bytes(data[:4], 'big')
        if data[8:12] in brands or any(data[i:i+4] in brands for i in range(16, min(size, len(data)), 4)):
            return True
    if re.match(rb'P[1-7]\s', data) or data.lstrip().startswith(b'/* XPM */'):
        return True
    if re.match(rb'\s*#define\s+\w+_width\s+\d+', data):
        return True
    return svg_or_uninspectable_xml(data)


def evaluate(event):
    if not isinstance(event, dict) or event.get('hook_event_name') != 'PreToolUse':
        return deny('Read image guard received an invalid hook event; tool execution blocked.')
    if not isinstance(event.get('tool_name'), str) or not event['tool_name']:
        return deny('Read image guard received no tool name; tool execution blocked.')
    if event.get('tool_name') != 'Read':
        return {}
    tool_input = event.get('tool_input')
    path = tool_input.get('file_path') if isinstance(tool_input, dict) else None
    if not isinstance(path, str) or not path.strip() or '\x00' in path:
        return deny(PATH_REASON)
    try:
        target = Path(path).expanduser()
        if target.suffix.lower() in IMAGE_SUFFIXES:
            return deny(IMAGE_REASON)
        if not target.is_absolute():
            cwd = event.get('cwd')
            if not isinstance(cwd, str) or not Path(cwd).is_absolute():
                return deny(PATH_REASON)
            target = Path(cwd) / target
        target = target.resolve(strict=True)
        if target.suffix.lower() in IMAGE_SUFFIXES:
            return deny(IMAGE_REASON)
        # Nonblocking prevents FIFO hangs. O_NOFOLLOW closes the final symlink race.
        fd = os.open(target, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                return deny(PATH_REASON)
            header = handle.read(HEADER_BYTES)
        return deny(IMAGE_REASON) if image_magic(header) else {}
    except (OSError, ValueError, RuntimeError):
        return deny(PATH_REASON)


def main():
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT + 1)
        if len(raw) > MAX_INPUT:
            result = deny('Read image guard input exceeded its inspection limit; tool execution blocked.')
        else:
            result = evaluate(json.loads(raw))
    except Exception:
        # Do not echo paths, tool inputs, file content or exceptions into history/logs.
        result = deny('Read image guard could not validate the request; tool execution blocked.')
    print(json.dumps(result, ensure_ascii=True))
    return 0  # Native PreToolUse JSON deny is effective with exit status 0.


if __name__ == '__main__':
    raise SystemExit(main())
