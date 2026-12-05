"""Exercise the Carbon post capture at three checkpoints (legacy 0/3, capture 3/3).

The strict-boundary control misses exact checkpoints. The readback fixture
distinguishes one code of error from two and rejects a truncated payload.
"""
import ast
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'recomp/private_runtime/carbon_post_replay.h'
TEST = r'''
#include <assert.h>
#include <stdint.h>
SELECTION
int main(void) {
    CarbonPostFrames state = {0};
    assert(!carbon_post_select(&state, 0, 6, 15, 1));
    assert(!carbon_post_select(&state, 1, 5, 16, 2));
    assert(!carbon_post_select(&state, 1, 6, 14.99f, 3));
    assert(carbon_post_select(&state, 1, 6, 15, 4) == 15);
    assert(carbon_post_select(&state, 1, 6, 15, 4) == 15);
    assert(!carbon_post_select(&state, 1, 6, 21.99f, 5));
    assert(carbon_post_select(&state, 1, 6, 22, 6) == 22);
    assert(!carbon_post_select(&state, 1, 6, 29.99f, 7));
    assert(carbon_post_select(&state, 1, 6, 30, 8) == 30);
    assert(!carbon_post_select(&state, 1, 6, 31, 9));
}
'''


def check(source, should_pass):
    with tempfile.TemporaryDirectory() as temp:
        harness = Path(temp) / 'selector.c'
        binary = harness.with_suffix('')
        harness.write_text(TEST.replace('SELECTION', source))
        subprocess.run(['clang', '-std=c11', '-Wall', '-Wextra', '-Werror',
                        str(harness), '-o', str(binary)], check=True)
        result = subprocess.run([str(binary)], capture_output=True, cwd=temp)
        assert (result.returncode == 0) == should_pass, result.stderr.decode()


def check_images():
    report = runpy.run_path(str(ROOT / 'recomp/private_post_replay.py'))
    assert report['high'](np.array([[1, 1.25, np.inf]], dtype=np.float32)) == (1, 1)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        capture = root / 'sim15-001'
        capture.mkdir()
        images = []
        for name, fmt, values, dtype in (
            ('live', 80, [2, 8, 12, 255], 'u1'),
            ('unorm', 80, [2, 7, 12, 255], 'u1'),
            ('fp16', 115, [1.25, 0.5, 0.25, 1], '<f2'),
        ):
            file = name + '.bin'
            buf = np.asarray(values, dtype=dtype).tobytes()
            (capture / file).write_bytes(buf)
            images.append(dict(file=file, format=fmt, width=1, height=1, depth=1, samples=1, row_bytes=len(buf)))
        manifest = dict(pass_='fixture', operation='copy', sim=15, frame=42, checkpoint=15, float_scene=False, images=images)
        manifest['pass'] = manifest.pop('pass_')
        (capture / 'draw.json').write_text(json.dumps(manifest))
        unorm, half = report['capture_rows'](root)
        assert unorm['max_code'] == 1 and unorm['mean_code'] == 1 / 3
        assert unorm['max_g'] == 1 and unorm['max_r'] == unorm['max_b'] == 0
        assert unorm['over_one_code'] == 0 and half['reference_high'] == 1
        (capture / 'unorm.bin').write_bytes(bytes([2, 6, 12, 255]))
        unorm, _ = report['capture_rows'](root)
        assert unorm['max_code'] == 2 and unorm['over_one_code'] == 1
        (capture / 'fp16.bin').write_bytes(b'\0' * 7)
        try:
            list(report['capture_rows'](root))
        except ValueError as error:
            assert 'incomplete image' in str(error)
        else:
            raise AssertionError('truncated capture accepted')


METAL_TEST = r'''
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc != 2) return 1;
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        if (!device) return 3;
        NSError *error = nil;
        NSString *source = [NSString stringWithContentsOfFile:@(argv[1]) encoding:NSUTF8StringEncoding error:&error];
        id<MTLLibrary> library = source ? [device newLibraryWithSource:source options:nil error:&error] : nil;
        if (!library) { fprintf(stderr, "%s\n", error.localizedDescription.UTF8String); return 1; }
        for (NSString *name in @[@"post_samples_unorm", @"post_samples_half", @"post_depth_1", @"post_depth_ms"]) {
            id<MTLFunction> function = [library newFunctionWithName:name];
            if (!function || ![device newComputePipelineStateWithFunction:function error:&error]) {
                fprintf(stderr, "%s: %s\n", name.UTF8String, error.localizedDescription.UTF8String);
                return 1;
            }
        }
        return 0;
    }
}
'''


def check_metal(header):
    start = header.index('static const char carbon_post_copy_msl[] =')
    end = header.index('static id<MTLLibrary>', start)
    literals = re.findall(r'"(?:[^"\\]|\\.)*"', header[start:end])
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        msl = root / 'capture.metal'
        msl.write_text(''.join(ast.literal_eval(literal) for literal in literals))
        harness = root / 'capture.m'
        harness.write_text(METAL_TEST)
        binary = harness.with_suffix('')
        subprocess.run(['clang', '-fobjc-arc', '-framework', 'Foundation', '-framework', 'Metal',
                        str(harness), '-o', str(binary)], check=True)
        return subprocess.run([str(binary), str(msl)]).returncode


def main():
    assert SOURCE.is_file(), 'post capture selector missing (0 of 3 requested frames)'
    header = SOURCE.read_text()
    source = header.split('/* Metal capture */', 1)[0]
    check(source, True)
    check(source.replace('sim >= thresholds[state->next]', 'sim > thresholds[state->next]'), False)
    check_images()
    print('3 checkpoints, repeated draws retained; 1-code/2-code and truncated readback controls passed')
    raise SystemExit(check_metal(header))


if __name__ == '__main__':
    main()
