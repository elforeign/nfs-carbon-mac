"""Project a bridge-view scenery list through the native shore masks.

With the supplemental cull removed the covered fixture leaves 5 submissions
and exits 1. The repaired list leaves 4. The foreground, open and partial
footprints, high sightline and reflection list stay reachable.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'recomp/private_runtime/carbon_coast_cull.c'
HOOKS = ROOT / 'recomp/private_runtime/hooks/coast_cull.json'
FEATURE = ROOT / 'recomp/private_runtime/features/coast_cull.json'

HARNESS = r'''
#include "host.h"
#include <stdio.h>
#include <stdlib.h>

uint8_t *G;
void carbon_coast_cull(Cpu *, void (*)(Cpu *));
enum {
    CONTEXT = 0x1000, MAIN_VIEW = 0x2000, CAPTURE_VIEW = 0x2200,
    LIST = 0x3000, CAPTURE = 0x3100, DECK_SLOT = 0x3200, DECK = 0x3220,
    SHORE_SLOT = 0x3300, SHORE = 0x3320, MASK = 0x3400, INSTANCES = 0x4000,
    FOREGROUND = INSTANCES, COVERED = FOREGROUND + 96, OPEN = COVERED + 96,
    EDGE = OPEN + 96, HIGH = EDGE + 96,
};

static void point(uint32_t addr, float x, float y, float z) {
    MF32(addr) = x;
    MF32(addr + 4) = y;
    MF32(addr + 8) = z;
}

static void box(uint32_t addr, float x, float y, float z, float width) {
    point(addr, x, y, z);
    point(addr + 16, x + 2, y + width, z + 2);
}

static void native(Cpu *cpu) {
    M32(CONTEXT + 12) = LIST + 5 * 12;
    M32(CONTEXT + 0x50 + 12) = CAPTURE + 12;
    cpu->eax = 31;
    cpu->esp += 4;
}

static int fixture(const char *mode) {
    G = calloc(1, 0xbc0000);
    if (!G) return 2;
    point(CONTEXT + 0x20, 3060.f, -1707.f, 14.f);
    M32(CONTEXT + 0x44) = 351;
    M32(CONTEXT + 0x3c0) = 2;
    M32(CONTEXT) = MAIN_VIEW;
    M32(CONTEXT + 8) = LIST;
    M32(CONTEXT + 0x50) = CAPTURE_VIEW;
    M32(CONTEXT + 0x50 + 8) = CAPTURE;
    M32(MAIN_VIEW + 8) = 1;
    M32(CAPTURE_VIEW + 8) = 4;
    M32(CAPTURE + 8) = COVERED;

    M32(0xb69d3c + 4 * 1900) = DECK_SLOT;
    M32(DECK_SLOT + 4) = DECK;
    M32(DECK + 12) = 1900;
    M32(0xb69d3c + 4 * 912) = SHORE_SLOT;
    M32(SHORE_SLOT + 4) = SHORE;
    M32(SHORE + 12) = 912;
    M32(SHORE + 0x20) = INSTANCES;
    M32(SHORE + 0x24) = 5;
    M32(SHORE + 0x34) = MASK;
    M32(SHORE + 0x38) = 1;

    /* X=3140 projects to bit column 2. The covered footprint sits in Y
     * [-1696,-1664), row 11 (cell 354). The edge also reaches row 10. */
    M8(MASK + 44) = 1 << 2;
    for (unsigned i = 0; i < 5; ++i) {
        M32(LIST + i * 12) = 80 + i;
        M32(LIST + i * 12 + 8) = INSTANCES + i * 96;
    }
    box(FOREGROUND, 3132, -1650, 12, 4);
    box(COVERED, 3260, -1650, 12, 4);
    box(OPEN, 3260, -1540, 12, 4);
    box(EDGE, 3260, -1690, 12, 24);
    box(HIGH, 3260, -1650, 27, 4);

    if (!strcmp(mode, "early")) point(CONTEXT + 0x20, 3008, -1727, 14);
    if (!strcmp(mode, "land")) point(CONTEXT + 0x20, 3138, -1680, 14);
    if (!strcmp(mode, "retail")) M32(0xb69d3c + 4 * 1900) = 0;
    if (!strcmp(mode, "site_disabled")) M32(CONTEXT + 0x44) = UINT32_MAX;
    if (!strcmp(mode, "scene_unloaded")) M32(SHORE_SLOT + 4) = 0;
    if (!strcmp(mode, "no_mask")) M8(MASK + 44) = 0;
    if (!strcmp(mode, "bad_selector")) M16(COVERED + 0x1c) = 1;
    if (!strcmp(mode, "shore_exception")) {
        /* -53 mod 128 = 75. X=3140 is absolute cell column 98. */
        const unsigned bit = 75 * 128 + 98;
        M8(0xb690c8 + bit / 8) = 1 << (bit % 8);
    }
    if (!strcmp(mode, "both_cells")) M8(MASK + 40) = 1 << 2;

    Cpu cpu = {.ecx = CONTEXT, .esp = 0x5000};
    carbon_coast_cull(&cpu, native);
    unsigned count = (M32(CONTEXT + 12) - LIST) / 12;
    unsigned expected = 5;
    if (!strcmp(mode, "covered")) expected = 4;
    if (!strcmp(mode, "both_cells")) expected = 3;
    printf("%s: %u submissions (wanted %u)\n", mode, count, expected);
    if (count != expected || cpu.eax != 31 || cpu.esp != 0x5004 ||
        M32(CONTEXT + 0x50 + 12) != CAPTURE + 12 || M32(CAPTURE + 8) != COVERED) return 1;
    if (expected == 4 && (M32(LIST) != 80 || M32(LIST + 12) != 82 ||
                          M32(LIST + 24) != 83 || M32(LIST + 36) != 84)) return 1;
    if (expected == 3 && (M32(LIST) != 80 || M32(LIST + 12) != 82 || M32(LIST + 24) != 84)) return 1;
    free(G);
    return 0;
}

int main(int argc, char **argv) { return argc == 2 ? fixture(argv[1]) : 2; }
'''


def build(path, code):
    source, fixture, binary = (path / name for name in ('hook.c', 'fixture.c', 'test'))
    source.write_text(code)
    fixture.write_text(HARNESS)
    subprocess.run(['clang', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-I', str(ROOT / 'runtime'), '-I', str(ROOT / 'recomp'),
                    str(source), str(fixture), '-o', str(binary)], check=True)
    return binary


def main():
    code = SOURCE.read_text()
    hook, = json.loads(HOOKS.read_text())['hooks']
    assert (hook['address'], hook['provider']) == ('007A4BA0', 'carbon_coast_cull')
    binding = json.loads(FEATURE.read_text())['bindings'][SOURCE.name]
    assert binding['sha256'] == hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix='coast-cull-') as work:
        path = Path(work)
        call = 'cull_at_shore(view);'
        assert code.count(call) == 1
        env = dict(os.environ, NFS_CARBON_TRACK_OVERLAY='test', NFS_CARBON_COAST_CULL='1')
        broken = build(path, code.replace(call, '(void)cull_at_shore;'))
        result = subprocess.run([str(broken), 'covered'], env=env, capture_output=True, text=True)
        print('removed hook:', result.stdout.strip(), 'exit', result.returncode, flush=True)
        assert result.returncode == 1 and result.stdout == 'covered: 5 submissions (wanted 4)\n'
        fixed = build(path, code)
        for mode in ('covered', 'both_cells', 'early', 'land', 'retail', 'scene_unloaded',
                     'site_disabled', 'no_mask', 'bad_selector', 'shore_exception'):
            subprocess.run([str(fixed), mode], env=env, check=True)
        subprocess.run([str(fixed), 'off'], env=dict(env, NFS_CARBON_COAST_CULL='off'), check=True)
        env.pop('NFS_CARBON_COAST_CULL')
        subprocess.run([str(fixed), 'covered'], env=env, check=True)
        subprocess.run([str(fixed), 'no_overlay'], env=dict(env, NFS_CARBON_TRACK_OVERLAY=''), check=True)


if __name__ == '__main__':
    main()
