"""Carbon's FE bumper and career opening draws through the translated renderer.

Good: max edge error <0.001 px at 1080p, 1440p, 4K, 1440x1080 and 2560x1080
(exit 0). Retail 930x523 control at 1080p: max edge error 86.25 px (exit 1).
Career opening at 1920x1080: 86.25 px on main, <0.001 px fitted.
Career opening at 1440x1080: 0 px both ways. Non-target draws preserve all UP bytes.
Uses picture_03.json, carbon_movie_fit.c, game_widescreen.h and the production
FE matrix seam. Exit 3 without the Carbon image and baseline translation.

Pass --capture BOUNDS.json to check the copeningframe matched captures instead.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PRIVATE = HERE / 'private_runtime'
BASELINE = HERE / 'out/carbon-base'
RUNTIME = HERE.parent / 'runtime'
sys.path.insert(0, str(HERE))
from private_hooks import load_registry, wrap
from recomp import PE


def check_capture(path):
    modes = json.loads(path.read_text())['modes']
    passed = True
    for mode, reference, limit in (('1440x1080', (0, 135, 1440, 945), 0.0),
                                   ('1920x1080', (0, 0, 1920, 1080), 1.0)):
        measured = modes[mode]
        rect = measured['draw_active_rect']
        if len(rect) != len(reference):
            raise ValueError(f'{mode}: expected four picture edges')
        deltas = [abs(actual - expected) for actual, expected in zip(rect, reference)]
        aspect = measured['landmark_aspect_error_percent']
        ok = all(delta <= limit for delta in deltas) and abs(aspect) <= 1.0
        print(f'{mode}: {max(deltas):.2f} px edge, {aspect:+.3f}% aspect '
              f'{"PASS" if ok else "FAIL"}')
        passed &= ok
    return int(not passed)


def translated(unit, address, digest):
    source = (BASELINE / unit).read_text()
    start = re.search(rf'^void (?:f_|carbon_orig_){address}\(Cpu [^)]*\)\s*\{{', source, re.M)
    assert start, address
    body = source[start.start():source.index('\n}', start.end()) + 2]
    body = body.replace(f'void carbon_orig_{address}', f'void f_{address}', 1)
    assert hashlib.sha256(body.encode()).hexdigest() == digest, address
    return body


def main():
    image_path = BASELINE / 'image.json'
    if not image_path.is_file():
        print('SKIP: Carbon outputs absent')
        return 3
    image = json.loads(image_path.read_text())
    if not Path(image['exe']).is_file():
        print('SKIP: Carbon image absent')
        return 3
    pe = PE(image['exe'], expected_sha256=image['sha256'])
    adapter = translated('NFSC_37.c', '0070EFB0',
                         '01d666bdb04230bf539ab0133255f3e4254970a93fed963599883c5e46cb49d9')
    quad = translated('NFSC_38.c', '0071C770',
                      '47cf27133b55cc16ce97e706d20aa47227a473c69ea7fdd8923a260e74ce32a9')
    with tempfile.TemporaryDirectory(prefix='private-movie-fit-') as temp:
        temp = Path(temp)
        registry = temp / 'hooks'
        registry.mkdir()
        records = json.loads((PRIVATE / 'hooks/picture_03.json').read_text())
        records['hooks'] = [row for row in records['hooks'] if row['address'] == '0071C770']
        (registry / 'picture_03.json').write_text(json.dumps(records))
        hooks = load_registry(pe, [(0x71C770, 0x71CE0B, '')], registry)
        (temp / 'native.inc').write_text(wrap(0x71C770, quad, hooks[0x71C770]) + '\n' + adapter)
        (temp / 'constants.inc').write_text(''.join(
            f'M32(0x{addr:08X}u) = 0x{int.from_bytes(pe.read(addr, 4), "little"):08X}u;\n'
            for addr in (0x009E8F88, 0x009E8F8C, 0x009C2478, 0x009C2888)))
        exe = temp / 'movie_fit'
        subprocess.run(['clang', '-O1', '-fsanitize=address,undefined',
                        '-I', str(temp), '-I', str(PRIVATE), '-I', str(RUNTIME), '-I', str(HERE),
                        '-x', 'c', str(PRIVATE / 'carbon_movie_fit_fixture.h'), '-o', str(exe)],
                       check=True)
        for args, expected in (([], 0), (['retail'], 1), (['opening-retail'], 1)):
            result = subprocess.run([str(exe), *args], capture_output=True, text=True)
            print(args[0] if args else 'fitted', f'exit={result.returncode}', result.stdout.strip())
            assert result.returncode == expected, result.stderr
            if args:
                assert 'max edge error 86.250' in result.stdout, result.stdout
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, metavar='BOUNDS.json')
    args = parser.parse_args()
    raise SystemExit(check_capture(args.capture) if args.capture else main())
