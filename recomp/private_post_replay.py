#!/usr/bin/env python3
"""Report native Carbon post-pass RGB error from lossless diagnostic captures."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

RETAIL_SHA256 = 'baaaaec33873d4ba7e4dbae6a5212049ffdcf9679a35d865d7625b4189952fd3'
UNORM, FP16 = 80, 115  # Metal BGRA8Unorm and RGBA16Float


def image_rgb(directory, image):
    """Decode recorded output as (row, column, sample, RGB), retaining FP16 range."""
    file = directory / image['file']
    width, height, samples = (image[key] for key in ('width', 'height', 'samples'))
    fmt = image['format']
    if image['depth'] != 1 or fmt not in (UNORM, FP16):
        raise ValueError(f'{file}: unsupported output format {fmt}')
    dtype = np.dtype('<f2' if fmt == FP16 else 'u1')
    row = width * samples * 4 * dtype.itemsize
    if row != image['row_bytes'] or file.stat().st_size != row * height:
        raise ValueError(f'{file}: incomplete packed output')
    rgba = np.memmap(file, mode='r', dtype=dtype, shape=(height, width, samples, 4))
    rgb = rgba[..., 2::-1] if fmt == UNORM and samples == 1 else rgba[..., :3]
    return rgb.astype(np.float32) * np.float32(1 / 255 if fmt == UNORM else 1)


def validate_images(directory, images):
    for image in images:
        file = directory / image['file']
        # Metal's BC formats store a row for each four texel rows.
        height = image['height']
        if 130 <= image['format'] <= 135:
            height = (height + 3) // 4
        if file.stat().st_size != image['row_bytes'] * height * image['depth']:
            raise ValueError(f'{file}: incomplete image payload')


def high(rgb):
    mask = (rgb > 1) & np.isfinite(rgb)
    return int(np.count_nonzero(mask)), int(np.count_nonzero(np.any(mask, axis=-1)))


def compare(live, reference, live_format, reference_format):
    if live.shape != reference.shape:
        raise ValueError(f'dimension mismatch {live.shape} vs {reference.shape}')
    # UNORM-to-UNORM compares exact codes at the one-code threshold.
    if live_format == reference_format == UNORM:
        delta = np.abs(np.rint(live * 255) - np.rint(reference * 255))
    else:
        delta = np.abs(live - reference) * np.float32(255)
    flat = delta.reshape(-1, 3)
    finite_mask = np.isfinite(flat)
    finite = flat if finite_mask.all() else flat[finite_mask]
    return dict(max_code=float(flat.max()), mean_code=float(flat.mean(dtype=np.float64)),
                max_r=float(flat[:, 0].max()), max_g=float(flat[:, 1].max()), max_b=float(flat[:, 2].max()),
                mean_r=float(flat[:, 0].mean(dtype=np.float64)), mean_g=float(flat[:, 1].mean(dtype=np.float64)),
                mean_b=float(flat[:, 2].mean(dtype=np.float64)), over_one_code=int(np.count_nonzero(flat > 1)),
                finite_max_code=float(finite.max()) if finite.size else '',
                finite_mean_code=float(finite.mean(dtype=np.float64)) if finite.size else '')


def executable_offsets(directory, draw, executable):
    if draw['operation'] != 'draw' or draw['fixed_function'] or executable is None:
        return ['', '']
    offsets = []
    for stage in ('vs', 'ps'):
        tokens = (directory / f'{stage}.tokens.bin').read_bytes()
        offset = executable.find(tokens) if len(tokens) >= 8 and len(tokens) % 4 == 0 else -1
        if offset < 0:
            raise ValueError(f'{directory}: {stage} bytecode absent from retail executable')
        offsets.append(hex(offset))
    return offsets


def capture_rows(root, executable=None):
    directories = sorted(root.glob('sim[0-9][0-9]-*'))
    if not directories:
        raise ValueError(f'{root}: no capture directories')
    for directory in directories:
        draw = json.loads((directory / 'draw.json').read_text())
        if draw.get('incomplete'):
            raise ValueError(f'{directory}: {draw["pass"]}: {draw["incomplete"]}')
        validate_images(directory, draw['images'])
        images = {image['file']: image for image in draw['images']}
        live_spec = images['live.bin']
        live = image_rgb(directory, live_spec)
        vs_offset, ps_offset = executable_offsets(directory, draw, executable)
        live_high, live_high_samples = high(live)
        live_nonfinite = live.size - int(np.count_nonzero(np.isfinite(live)))
        for name, fmt in (('unorm', UNORM), ('fp16', FP16)):
            spec = images[f'{name}.bin']
            if spec['format'] != fmt:
                raise ValueError(f'{directory}: {name} has wrong storage format {spec["format"]}')
            reference = image_rgb(directory, spec)
            ref_high, ref_high_samples = high(reference)
            ref_nonfinite = reference.size - int(np.count_nonzero(np.isfinite(reference)))
            yield dict(capture=directory.name, checkpoint=draw['checkpoint'], sim=draw['sim'], frame=draw['frame'],
                       float_scene=draw['float_scene'], operation=draw['operation'], effect=draw['pass'],
                       vs_offset=vs_offset, ps_offset=ps_offset, width=live_spec['width'], height=live_spec['height'],
                       samples=live_spec['samples'], live_format=live_spec['format'], reference=name,
                       matching_format=(live_spec['format'] == fmt), live_high=live_high, reference_high=ref_high,
                       live_high_samples=live_high_samples, reference_high_samples=ref_high_samples,
                       live_nonfinite=live_nonfinite, reference_nonfinite=ref_nonfinite,
                       **compare(live, reference, live_spec['format'], fmt))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path, help='carbon_post directory in the diagnostic run')
    parser.add_argument('--retail-exe', type=Path, required=True, help='original executable for bytecode identity checks')
    args = parser.parse_args()
    executable = args.retail_exe.read_bytes()
    if hashlib.sha256(executable).hexdigest() != RETAIL_SHA256:
        parser.error('retail executable SHA-256 differs from the supported Carbon image')
    try:
        writer = None
        for row in capture_rows(args.capture, executable):
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=list(row), lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
