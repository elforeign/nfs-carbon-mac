"""Original mirror quad versus the independently decoded HUD canvas.

4K quad edge error: repaired 0 px; original full viewport 195 px (exit 1).
The original viewport fragment is pinned below; no history or game run needed.
Notch HUD canvas: old composite/frame Y error 133.52 px (exit 5).
Native Quick Race qr.3.1:0:7, f21000 at 3456x2234: main spills 1,446 px,
the fitted composite spills 0 px. The 16:9 and notch-off viewports match
main byte for byte.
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

OLD_NOTCH_CANVAS = '''{
    // RVMPIP rvm vs_2_0 / vs_1_1; neither reads WorldViewProj.
    if (shader != 0xE3D503E829EB7702ull && shader != 0x2406D3EEEE369C38ull) return vp;
    double width = vp.height * (4.0 / 3.0);
    if (width > 0 && width < vp.width) {
        vp.originX += (vp.width - width) * 0.5;
        vp.width = width;
    }
    return vp;
}'''
assert hashlib.sha256(OLD_NOTCH_CANVAS.encode()).hexdigest() == '1edbdc2c2f1d75f0bf596d8a72ac96da186e190dfd8b033fafbe4e9b254a8e6f'

MAIN_NOTCH_CANVAS = '''    if (ky < 1.0) {   // the notch-safe race HUD uses a smaller centered canvas
        double width = vp.width * carbon_fe_kx(), height = vp.height * ky;
        vp.originX += (vp.width - width) * 0.5;
        vp.originY += (vp.height - height) * 0.5;
        vp.width = width; vp.height = height;
        return vp;
    }
'''
assert hashlib.sha256(MAIN_NOTCH_CANVAS.encode()).hexdigest() == '3158d8af3788a65ca71b8692918138870828b4644552adefc1e097184271a0b2'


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


def f21000_spill(mask, frame, viewport):
    width, height = 3456, 2234
    x, y = np.meshgrid(np.arange(1000, 2456) + 0.5, np.arange(65, 645) + 0.5)

    def quad(x0, y0, w, h, bounds):
        left, bottom, right, top = bounds
        # D3D9's half-pixel fixup is in guest viewport units.
        return (x0 + (1 + left + 1 / width) * w / 2,
                y0 + (1 - top + 1 / height) * h / 2,
                x0 + (1 + right + 1 / width) * w / 2,
                y0 + (1 - bottom + 1 / height) * h / 2)

    # The two IDI_FE_FX frame draws from draws_21000.txt, in draw order.
    right = quad(0, 0, width, height, (0.00117189, 0.449778, 0.301172, 0.913879))
    left = quad(0, 0, width, height, (-0.298828, 0.449778, 0.00117189, 0.913879))
    border = quad_alpha(frame, right, x, y) | quad_alpha(frame, left, x, y, flip_x=True)
    outside = Image.frombytes('L', border.shape[::-1], border.astype(np.uint8).tobytes())
    ImageDraw.floodfill(outside, (0, 0), 2)
    mirror = quad(*viewport, (-0.40625, 0.629166722, 0.40625, 0.920833349))
    mask_on = quad_alpha(mask, mirror, x, y, flip_x=True)
    outline = np.asarray(outside)
    assert np.any(outline == 0) and np.all(mask_on[outline == 0]), 'mirror opening must stay covered'
    return np.count_nonzero(mask_on & (outline == 2))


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
    main_notch = OLD_NOTCH_CANVAS.replace('    double width =',
        '    double ky = carbon_fe_ky();\n' + MAIN_NOTCH_CANVAS + '    double width =', 1)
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
static MTLViewport old_notch(MTLViewport vp,uint64_t shader) ''' + OLD_NOTCH_CANVAS + r'''
static MTLViewport main_notch(MTLViewport vp,uint64_t shader) ''' + main_notch + r'''
int main(int argc,char **argv) {
    int broken=argc>1 && argv[1][0]=='b';
    // 00750C30/00750B30: x = +/-0.40625, y = .6291667.. .9208333.
    // HUD FE projection applies (4/3)/aspect to x independently of this quad.
    dev.viewport[2]=3840;dev.viewport[3]=2160;dev.viewport[5]=0x3f800000;
    MTLViewport in=original(),out=broken?in:corrected(in,0xE3D503E829EB7702ull);
    double left=out.originX+(1-.40625)*out.width/2;
    double hud_left=1920-585; // 260 FE units at 2160/480, centered on 1920.
    double error=fabs(left-hud_left);
    printf("mirror quad edge error=%.6g px\n",error);
    if(error>1e-6)return 1;
    for(unsigned model=0;model<2;model++) {
        uint64_t shader=model?0x2406D3EEEE369C38ull:0xE3D503E829EB7702ull;
        for(unsigned h=480;h<=2160;h+=240)for(unsigned w=640;w<=3840;w+=320) {
            in=(MTLViewport){17,23,w,h,.125,.875};out=corrected(in,shader);
            MTLViewport baseline=main_notch(in,shader);
            if(memcmp(&out,&baseline,sizeof out))return 6;
            double k=(4./3.)*h/w;if(k>1)k=1;
            // Independently project three native quad vertices with FE kx.
            for(int vertex=-1;vertex<=1;vertex++) {
                double x=vertex*.40625;
                double expected=17+w/2.+x*k*w/2.;
                double actual=out.originX+(x+1)*out.width/2.;
                if(fabs(actual-expected)>1e-6)return 2;
            }
            if(out.originY!=in.originY || out.height!=in.height ||
               out.znear!=in.znear || out.zfar!=in.zfar)return 3;
            // Original PIP shaders and ordinary world shaders are untouched.
            uint64_t other[]={0x7D2C672B8DA5A556ull,0x21DCBE59667AAA88ull,0};
            for(unsigned i=0;i<3;i++) {
                out=corrected(in,other[i]);
                if(memcmp(&in,&out,sizeof in))return 4;
            }
        }
    }
    ky=1944.0f/2234;
    in=(MTLViewport){0,0,3456,2234,0,1};
    if(argc==1 || argv[1][0]=='m') {
        out=argc==1?corrected(in,0xE3D503E829EB7702ull):main_notch(in,0xE3D503E829EB7702ull);
        MTLViewport shader11=argc==1?corrected(in,0x2406D3EEEE369C38ull):main_notch(in,0x2406D3EEEE369C38ull);
        if(memcmp(&out,&shader11,sizeof out))return 7;
        printf("f21000 viewport %.17g %.17g %.17g %.17g\n",out.originX,out.originY,out.width,out.height);
        return 0;
    }
    out=old_notch(in,0xE3D503E829EB7702ull);
    double error_x=fabs((out.originX+(1-.40625)*out.width/2)-(1728-.40625*2592/2));
    double error_y=fabs((out.originY+(1-.9208333)*out.height/2)-(1117-.9208333*1944/2));
    printf("notch mirror/frame error x=%.6f y=%.6f px\n",error_x,error_y);
    if(error_x>.001||error_y>.001)return 5;
    return 0;
}
'''
    with tempfile.TemporaryDirectory(prefix='private-mirror-') as td:
        path = Path(td) / 'fixture.c'
        binary = Path(td) / 'fixture'
        path.write_text(source)
        subprocess.run(['clang', '-O1', '-Wall', '-Wextra', str(path), '-o', str(binary)], check=True)
        for name, args, expected in [('original', ['broken'], 1), ('notch-old', ['notch'], 5),
                                     ('main', ['main'], 0), ('fixed', [], 0)]:
            r = subprocess.run([str(binary), *args], capture_output=True, text=True)
            assert r.returncode == expected, r.stderr
            if name in ('main', 'fixed'):
                viewport = tuple(map(float, r.stdout.splitlines()[-1].split()[2:]))
                spill = f21000_spill(mask, frame, viewport)
                print(f'{name} f21000 spill={spill:,} px')
                if name == 'main':
                    assert spill == 1446, 'main must reproduce the native f21000 spill'
                else:
                    assert spill <= 1, 'mirror extends beyond the frame'
            else:
                print(name + ': ' + r.stdout.strip() + ' exit=' + str(r.returncode))
        print('Off/16:9 viewport controls: byte-identical')


if __name__ == '__main__':
    sys.exit(main())
