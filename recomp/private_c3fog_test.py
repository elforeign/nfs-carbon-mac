"""Carbon WORLD fog, fixed midnight at the 07:03:48 panorama pose.

At 1,326 m the fog-to-white-diffuse ratio is 2.45 Off (fails < 1),
0.039 On. The removed-hook control reproduces 2.45 with On requested.
Setup and startup round-trip all 44 profile and five optics floats.
Unset is On (0/off turn it off); the old opt-in default fails that run.
Native Carbon fog uploads are identical with either setting.
Under Neutral D65 C3b's horizon and WORLD share the same grey at the
original linear Y, with the complete transmittance vector preserved.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from recomp import EXE, PE
sys.path.insert(0, str(ROOT / "tools"))
from setup_kit import backend, combined_world


HARNESS = r"""
#include "host.h"
#include "daynight.h"
#include "lighting_colour.h"
#include "world_choice.h"
#include <assert.h>
#include <dlfcn.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <strings.h>

uint8_t *G;
static void (*carbon_dn_night_record)(DaynightRecord *) = daynight_night_record;
static struct { DaynightSample sample; DaynightRecord record; } carbon_dn_clock;
static float night = 1;
static float carbon_daynight_night(void) { return night; }
static float carbon_dn_float(uint32_t address) { return MF32(address); }
#define CARBON_INTERIOR_GAIN .061f
static float carbon_daylight_weight(void) { return 0; }
static int carbon_sign_draw(Cpu *c, void (*original)(Cpu *)) { return 0; }
static int carbon_window_draw(Cpu *c, void (*original)(Cpu *)) { return 0; }
static int carbon_tree_draw(Cpu *c, void (*original)(Cpu *)) { return 0; }
static int carbon_water_mesh_draw(Cpu *c, void (*original)(Cpu *)) { return 0; }
static int carbon_reflect_draw(Cpu *c, void (*original)(Cpu *)) { return 0; }
static float carbon_compat_day(void) { return 0; }
#include "carbon_c3fog.h"
#include "draw.inc"

enum { EFFECT = 0x3000, VIEW = 0xB4AF90, CAMERA = 0x3500,
       ROW = 0x4000, GET_VECTOR = 35, SET_VECTOR = 34, COMMIT = 65 };
static const CarbonC3Fog retail = {{128.f/255,128.f/255,128.f/255,1}, {5000,1.f/5000,1,1}};
static CarbonC3Fog pool, committed, submitted;
static unsigned queries, uploads, draws;

uint32_t call_guest(Cpu *c, uint32_t fn, int n, const uint32_t *a) {
    if (fn == 0x007A3290u) {
        assert(n == 1 && a[0] == CAMERA + 0x40 && c->ecx == 0xB69CD0);
        ++queries;
        return ROW;
    }
    if (fn == COMMIT) {
        assert(n == 1 && a[0] == EFFECT);
        committed = pool;
        return 0;
    }
    assert(n == 3 && a[0] == EFFECT && (a[1] == 1 || a[1] == 2));
    float *v = a[1] == 1 ? pool.colour : pool.value;
    if (fn == GET_VECTOR) memcpy(G + a[2], v, 16);
    else {
        assert(fn == SET_VECTOR);
        memcpy(v, G + a[2], 16);
        ++uploads;
    }
    return 0;
}

static void native_draw(Cpu *c) {
    committed = pool;
    submitted = committed;
    ++draws;
    c->eax = 42;
    c->esp += 20;
}

static void draw(unsigned effect_id) {
    Cpu c = {.esp = 0x9000, .ecx = 0x2000};
    M32(c.ecx + 4) = effect_id;
    CarbonC3Fog before_fog = pool;
    unsigned before = draws;
    carbon_facade_draw(&c, native_draw);
    assert(draws == before + 1 && c.eax == 42 && c.esp == 0x9014);
    assert(!memcmp(&pool, &before_fog, sizeof pool));
    assert(!memcmp(&committed, &before_fog, sizeof committed));
}

static void row(unsigned id, unsigned marker) {
    ++M32(0xAB0A78);
    M16(ROW + 0xc) = id;
    M16(ROW + 0x10) = 2;
    M16(ROW + 0x12) = 326;
    M16(ROW + 0x14) = marker;
}

static float ratio(void) {
    const float depth = 1326.22f;
    const float diffuse = 1.25f * (62.f/255) * (62.f/255);
    const float *v = submitted.value;
    float transmittance = 1 - powf(1 - fminf(1, fmaxf(0, (v[0] - depth) * v[1])), v[3]) * v[2];
    const float *rgb = submitted.colour;
    float fog = .2126f * rgb[0] + .7152f * rgb[1] + .0722f * rgb[2];
    return (1 - transmittance) * fog / (transmittance * diffuse);
}

static void check_neutral(void) {
    CarbonC3Fog original = carbon_c3fog_project(world_choice_c3_fog(), 0, 1, 0, .05f);
    float y = .2126f*original.colour[0]+.7152f*original.colour[1]+.0722f*original.colour[2];
    assert(fabsf(original.colour[0]-original.colour[2]) > .003f);
    row(1222,2100);
    night = 0;
    carbon_dn_clock.sample.sun[2] = 1;
    draw(0);
    Cpu c = {.esp = 0x9000, .ecx = 0x2000};
    float horizon[3];
    assert(carbon_c3fog_neutral_horizon(&c,horizon));
    assert(!memcmp(horizon,submitted.colour,sizeof horizon));
    assert(!memcmp(original.value,submitted.value,sizeof original.value));
    for (int k=0;k<3;++k) assert(fabsf(horizon[k]-y)<1e-6f);
    float chroma = fabsf(original.colour[0]-original.colour[2]);
    printf("Rockport D65 C3b horizon and WORLD Y=%.6f, authored R-B gap=%.6f\n", y, chroma);
}

int main(int argc, char **argv) {
    assert(argc == 3);
    int on = !strcmp(argv[1], "on");
    assert(world_choice_init() == 0);
    const CarbonC3FogInputs *loaded = world_choice_c3_fog();
    CarbonC3FogInputs expected;
    _Static_assert(sizeof expected == 49 * sizeof(float), "contiguous fog inputs");
    FILE *file = fopen(argv[2], "rb");
    assert(file && fread(&expected, sizeof expected, 1, file) == 1);
    fclose(file);
    assert(loaded && !memcmp(loaded, &expected, sizeof expected));

    G = calloc(1, 0xC00000);
    assert(G);
    pool = retail;
    M32(0xA99BBC) = 6;
    M32(0xB77E84) = 12349;
    M32(0xAB08F4) = 0x1000;
    M32(0x1004) = 1;
    M32(VIEW + 0x40) = CAMERA;
    M32(VIEW + 0x6c) = 0x6000;
    M32(0x2044) = EFFECT;
    M32(0x2000 + 0x70 + 0x47 * 0x28) = 1;
    M32(0x2000 + 0x70 + 0x49 * 0x28) = 2;
    M32(EFFECT) = 0x5000;
    M32(0x5088) = SET_VECTOR;
    M32(0x508c) = GET_VECTOR;
    M32(0x5104) = COMMIT;
    if (lighting_mode_d65()) { check_neutral(); free(G); return 0; }

    row(1222, 2100);
    draw(0);
    float r = ratio();
    printf("Rockport midnight %s ratio=%.6f\n", argv[1], r);
    if (on && r >= 1) { free(G); return 1; }
    assert(fabsf(r - (on ? .038996f : 2.452219f)) < .00001f);
    assert(uploads == (on ? 4u : 0u) && queries == (on ? 1u : 0u));
    draw(0);
    assert(queries == (on ? 1u : 0u));
    draw(1);
    assert(!memcmp(&submitted, &retail, sizeof retail));

    row(913, 2400);
    draw(0);
    assert(fabsf(ratio() - r) < .00001f);
    const CarbonC3Fog palmont = {{60.f/255,60.f/255,70.f/255,1}, {50,1.f/50,.35f,2}};
    pool = palmont;
    M32(0xB77E84) = 5790;
    row(913, 2400);
    draw(0);
    assert(!memcmp(&submitted, &palmont, sizeof palmont));
    puts("Stock Carbon: native colour and fog vectors identical");
    M32(0xB77E84) = 12349;
    row(326, 2400);
    draw(0);
    assert(!memcmp(&submitted, &palmont, sizeof palmont));

    row(1222, 2100);
    night = 0;
    carbon_dn_clock.sample.sun[2] = 1;
    draw(0);
    if (on) assert(submitted.value[0] == 625 && fabsf(submitted.colour[0] - .435287f) < .00001f);
    MF32(0x6290) = 1;
    row(1222, 2100);
    draw(0);
    if (on) assert(submitted.value[0] == 250 && fabsf(submitted.colour[0] - .173728f) < .00001f);
    free(G);
    return 0;
}
"""


def profile(data, layout, scatter, falloff):
    return (data[layout+0x30:layout+0x3c] + data[layout+0x70:layout+0x7c]
            + data[layout+0x50:layout+0x5c] + data[scatter:scatter+4] + data[falloff:falloff+4])


def run(args, expected=0, env=None):
    result = subprocess.run(list(map(str, args)), capture_output=True, text=True, timeout=30, env=env)
    assert result.returncode == expected, (result.returncode, result.stdout[-1000:], result.stderr[-2000:])
    return result.stdout.rstrip()


def main():
    private = HERE / 'private_runtime'
    if not (private / 'file_overlay.h').is_file():
        print('SKIP: Carbon runtime sources absent')
        return 3
    assert (private / 'carbon_c3fog.h').is_file(), "Combined Carbon export is missing the coast fog provider"
    manifest = ROOT / 'recomp/private_runtime/features/c3fog.json'
    binding = json.loads(manifest.read_text())['bindings']['carbon_c3fog.h']
    assert hashlib.sha256((private / binding['source']).read_bytes()).hexdigest() == binding['sha256']
    mw = Path(EXE).parent
    try:
        attributes = backend.case_child(backend.case_child(mw, 'GLOBAL'), 'ATTRIBUTES.BIN')
    except (OSError, backend.SetupError):
        attributes = None
    if not Path(EXE).is_file() or not attributes or not attributes.is_file():
        print('SKIP: MW PC lighting source bytes absent')
        return 3
    pe = PE(EXE)
    data = attributes.read_bytes()
    inputs = (
        (0x16560, 0x5DF74, 0x5DF5C),
        (0x16760, 0x5E0B4, 0x5E09C),
        (0x16460, 0x5DED4, 0x5DEBC),
        (0x165E0, 0x5DFC4, 0x5DFAC),
    )
    expected = b''.join(profile(data, *args) for args in inputs)
    expected += pe.read(0x901938, 8) + pe.read(0x8AFB58, 8) + pe.read(0x9CC9BC, 4)
    fog = combined_world._fog_inputs(mw, ROOT)
    source = (private / 'carbon_daynight.h').read_text()
    draw = re.search(r'void carbon_facade_draw\(.*?\n}', source, re.S)[0]
    call = '    if (carbon_c3fog_draw(c,original)) return;\n'
    assert call in draw
    with tempfile.TemporaryDirectory(prefix='c3fog-') as scratch:
        out = Path(scratch)
        optics = out / 'expected.bin'
        optics.write_bytes(expected)
        (out / combined_world.MARKER).write_text(json.dumps({'c3_fog': fog}))
        (out / 'fixture.c').write_text(HARNESS)
        env = {**os.environ, 'NFS_CARBON_TRACK_OVERLAY': scratch, 'NFS_CARBON_C3_FOG': 'on'}
        env.pop('NFS_WORLD_LIGHTING', None)
        runtime = ROOT / 'runtime'
        for name, body in [('production', draw), ('removed-hook', draw.replace(call, ''))]:
            (out / 'draw.inc').write_text(body)
            binary = out / name
            run(['clang', '-O1', '-DNFS_GAME=2', '-fobjc-arc', '-fsanitize=address,undefined',
                 '-I', runtime, '-I', HERE, '-I', private, out / 'fixture.c', runtime / 'daynight.c',
                 runtime / 'world_choice.m', '-framework', 'Foundation', '-o', binary])
            if name == 'production':
                default = {key: value for key, value in env.items() if key != 'NFS_CARBON_C3_FOG'}
                print(run([binary, 'off', optics], env={**env, 'NFS_CARBON_C3_FOG': '0'}))
                print(run([binary, 'off', optics], env={**env, 'NFS_CARBON_C3_FOG': 'OFF'}))
                print(run([binary, 'on', optics], env=default))
                print(run([binary, 'on', optics], env=env))
                print(run([binary, 'on', optics], env={**env, 'NFS_WORLD_LIGHTING': 'neutral-d65'}))
            else:
                broken = run([binary, 'on', optics], expected=1, env=env)
                assert 'ratio=2.452' in broken
                print('Removed-hook control:', broken)
    return 0


if __name__ == '__main__':
    sys.exit(main())
