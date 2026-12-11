"""Replay the retail mirror mask over the native Quick Race HUD frame art.

Previous viewport at 4K (f21000): 1,974 px spill.
Previous notch viewport at 3456x2234 (f22000): 1.54% retail aspect error.
Fitted viewport at both sizes: 0 px spill, 0 px uncovered, 0.83% max aspect error.
The old full-width quad also misses the 4K retail canvas by 195 px.
"""
from pathlib import Path
import hashlib
import io
import json
import struct
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from private_render import body
sys.path.insert(0, str(HERE.parent / 'tools_snapshot'))
from carbon_car import walk
from x360_tex import dds, pixel_base

ORIGINAL = '''    float vpz0, vpz1;
    memcpy(&vpz0, &dev.viewport[4], 4); memcpy(&vpz1, &dev.viewport[5], 4);
    MTLViewport vp = {dev.viewport[0], dev.viewport[1], dev.viewport[2], dev.viewport[3], vpz0, vpz1};
'''

def mirror_art(path):
    bundle = path.read_bytes()
    for kind, offset, length in walk(bundle):
        if kind != 0xB3300000:
            continue
        pack = bundle[offset:offset + 8 + length]
        chunks = {tag: (start, size) for tag, start, size in walk(pack, 8)}
        header, _ = chunks[0x33310001]
        version, = struct.unpack_from('<I', pack, header + 8)
        if version != 8 or not pack.startswith(b'HUDTEXTURESGLOBAL\0', header + 12):
            continue
        info, info_size = chunks[0x33310004]
        formats, formats_size = chunks[0x33310005]
        pixels, pixel_size = chunks[0x33320002]
        base = pixel_base(pack, (pixels + 8, pixel_size), 0, 128)
        result = {}
        end = info + 8 + info_size
        record = info + 8
        platform = formats + 8
        while record < end:
            name_size = pack[record + 88]
            name = pack[record + 89:record + 89 + name_size].split(b'\0', 1)[0]
            if name in (b'RVM_MASK', b'MIRROR_FRAME'):
                start, size = struct.unpack_from('<I4xI', pack, record + 20)
                width, height = struct.unpack_from('<2H', pack, record + 40)
                assert pack[platform + 12:platform + 16] == b'DXT5'
                assert base + start + size <= pixels + 8 + pixel_size
                texture = dds('DXT5', width, height, pack[base + start:base + start + size])
                result[name] = np.asarray(Image.open(io.BytesIO(texture)).getchannel('A'))
            record += (89 + name_size + 3) & ~3
            platform += 24
        assert record == end and platform == formats + 8 + formats_size
        return result[b'RVM_MASK'], result[b'MIRROR_FRAME']
    raise AssertionError('missing native HUD texture pack')


def quad_alpha(texels, box, x, y, flip_x=False):
    left, top, right, bottom = box
    u, v = (x - left) / (right - left), (y - top) / (bottom - top)
    height, width = texels.shape
    tx = np.clip((1 - u if flip_x else u) * width - 0.5, 0, width - 1)
    ty = np.clip(v * height - 0.5, 0, height - 1)
    # For nonnegative bilinear weights the sum is positive whenever any
    # contributing texel has positive alpha.
    x0, y0 = tx.astype(int), ty.astype(int)
    x1, y1 = np.ceil(tx).astype(int), np.ceil(ty).astype(int)
    covered = (texels[y0, x0] | texels[y0, x1] | texels[y1, x0] | texels[y1, x1]) != 0
    return covered & (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)


# Centered retail HUD height and frame Y bounds from IDI_FE_FX in live
# native Quick Race captures. Both captures have the same frame X bounds.
CAPTURES = {
    (3840, 2160): (2160, 0.516875, 1.05021),
    (3456, 2234): (1944, 0.449778, 0.913879),
}


def captured_frame_counts(mask, frame, size, viewport):
    width, height = size
    hud_height, frame_bottom, frame_top = CAPTURES[size]
    frame_right = (0.00117189, frame_bottom, 0.301172, frame_top)
    frame_left = (-0.298828, frame_bottom, 0.00117189, frame_top)
    hud_top = (height - hud_height) / 2
    hud_left = (width - hud_height * 4 / 3) / 2
    x, y = np.meshgrid(np.arange(width // 4, width * 3 // 4) + 0.5,
                       np.arange(-height // 10, height // 3) + 0.5)

    def quad(x0, y0, w, h, bounds):
        left, bottom, right, top = bounds
        # D3D9's half-pixel fixup is in guest viewport units.
        return (x0 + (1 + left + 1 / width) * w / 2,
                y0 + (1 - top + 1 / height) * h / 2,
                x0 + (1 + right + 1 / width) * w / 2,
                y0 + (1 - bottom + 1 / height) * h / 2)

    border = (quad_alpha(frame, quad(0, 0, width, height, frame_right), x, y) |
              quad_alpha(frame, quad(0, 0, width, height, frame_left), x, y, flip_x=True))
    outside = Image.frombytes('L', border.shape[::-1], border.astype(np.uint8).tobytes())
    ImageDraw.floodfill(outside, (0, 0), 2)
    mirror = quad(*viewport, (-0.40625, 0.629166722, 0.40625, 0.920833349))
    x0, y0, x1, y1 = mirror
    assert x.min() < x0 < x1 < x.max() and y.min() < y0 < y1 < y.max()
    mask_on = quad_alpha(mask, mirror, x, y, flip_x=True)
    outline = np.asarray(outside)
    assert np.any(outline == 0), 'missing mirror opening from retail frame art'
    spill = np.count_nonzero(mask_on & (outline == 2))
    gaps = np.count_nonzero(~mask_on & (outline == 0))
    off_canvas = np.count_nonzero(mask_on & ((x < hud_left) | (x >= width - hud_left) |
                                            (y < hud_top) | (y >= height - hud_top)))
    aspect = (x1 - x0) / (y1 - y0)
    # 260:70 is the retail quad, and 256:70 fits the frame at the original quad height.
    aspect_error = max(abs(aspect / reference - 1) for reference in (260 / 70, 256 / 70))
    return spill, gaps, off_canvas, aspect_error


def main():
    assert hashlib.sha256(ORIGINAL.encode()).hexdigest() == 'e67565fe41c6a6782beea9f9ac5a6e33d3b9fdc2f6ae70e8958bc6daee765cca'
    render = (HERE.parent / 'runtime/render.m').read_text()
    production = body(render, 'mirror_composite_viewport')
    assert 'vp = mirror_composite_viewport(vp, vs->tokens_hash);' in body(render, 'draw_impl')
    image = HERE / 'out/carbon-base/image.json'
    game = Path(json.loads(image.read_text())['exe']).parent if image.is_file() else None
    art = game / 'GLOBAL/InGameA.bun' if game else None
    if not art or not art.is_file():
        print('SKIP: native Carbon mirror art absent')
        return 3
    mask, frame = mirror_art(art)
    source = r'''
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef struct { double originX,originY,width,height,znear,zfar; } MTLViewport;
static struct { uint32_t viewport[6]; } dev;
static float kx=.75f,ky=1;
float carbon_fe_kx(void) {return kx;}
float carbon_fe_ky(void) {return ky;}
static MTLViewport original(void) {
''' + ORIGINAL + r'''    return vp;
}
static MTLViewport corrected(MTLViewport vp,uint64_t shader) ''' + production + r'''
int main(void) {
    const uint64_t rvm20=0xE3D503E829EB7702ull, rvm11=0x2406D3EEEE369C38ull;
    dev.viewport[2]=3840;dev.viewport[3]=2160;dev.viewport[5]=0x3f800000;
    MTLViewport in=original();
    double left=in.originX+(1-.40625)*in.width/2;
    if(fabs(1920-585-left)!=195)return 1;
    for(unsigned h=480;h<=2160;h+=240)for(unsigned w=640;w<=3840;w+=320) {
        in=(MTLViewport){17,23,w,h,.125,.875};
        MTLViewport out=corrected(in,rvm20), shader11=corrected(in,rvm11);
        if(memcmp(&out,&shader11,sizeof out))return 2;
        if(3*w<=4*h && memcmp(&in,&out,sizeof in))return 3;
        if(out.znear!=in.znear || out.zfar!=in.zfar)return 4;
        // Original PIP shaders and ordinary world shaders.
        uint64_t other[]={0x7D2C672B8DA5A556ull,0x21DCBE59667AAA88ull,0};
        for(unsigned i=0;i<3;i++) {
            out=corrected(in,other[i]);
            if(memcmp(&in,&out,sizeof in))return 5;
        }
    }
    for(unsigned mode=0;mode<2;mode++) {
        ky=mode?1944.0f/2234:1;
        in=(MTLViewport){0,0,mode?3456:3840,mode?2234:2160,0,1};
        MTLViewport out=corrected(in,rvm20), shader11=corrected(in,rvm11);
        if(memcmp(&out,&shader11,sizeof out))return 6;
        printf("%.17g %.17g %.17g %.17g\n",out.originX,out.originY,out.width,out.height);
    }
    return 0;
}
'''
    with tempfile.TemporaryDirectory(prefix='private-mirror-') as td:
        path = Path(td) / 'fixture.c'
        binary = Path(td) / 'fixture'
        path.write_text(source)
        subprocess.run(['clang', '-O1', '-Wall', '-Wextra', str(path), '-o', str(binary)], check=True)
        result = subprocess.run([str(binary)], capture_output=True, text=True, check=True)
    viewports = [tuple(map(float, line.split())) for line in result.stdout.splitlines()]
    # Captured Metal viewports before the wide mirror fit.
    previous = ((480, 0, 2880, 2160), (454.469712, 149.050006, 2552.12308, 1943.99999))
    for size, baseline in zip(CAPTURES, previous):
        spill, gaps, outside, aspect = captured_frame_counts(mask, frame, size, baseline)
        print(f'{size} previous: spill={spill} gap={gaps} canvas={outside} aspect={aspect:.2%}')
        assert (spill == 1974 if size == (3840, 2160) else spill == 0) and aspect > .01
    assert len(viewports) == len(CAPTURES)
    failures = []
    for size, viewport in zip(CAPTURES, viewports):
        spill, gaps, outside, aspect = captured_frame_counts(mask, frame, size, viewport)
        print(f'{size} current: spill={spill} gap={gaps} canvas={outside} aspect={aspect:.2%}')
        if spill or gaps or outside or aspect > .01:
            failures.append(size)
    assert not failures, f'mirror framing failed at {failures}'


if __name__ == '__main__':
    sys.exit(main())
