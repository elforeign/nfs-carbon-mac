#!/usr/bin/env python3
"""Real Clang cache checks. Shared header edit rebuilds 2 users, dependency-omitting control rebuilds 0."""
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / 'private_runtime'))
from unit_cache import RuntimeObjects, dependency_paths


UNITS = ('left.c', 'right.m', 'other.c')


def prepare(root):
    out = root / 'recomp/out/carbon'
    dst = out / 'runtime'
    (dst / 'gen').mkdir(parents=True)
    (out / 'image.json').write_text(json.dumps({'sha256': 'carbon-fixture'}))
    (dst / 'shared header.h').write_text('#define VALUE 4\n// original\n')
    (dst / 'gen/value.inc').write_text('#define GENERATED 8\n')
    (dst / 'left.c').write_text('#include "shared header.h"\nint left(void) { return VALUE; }\n')
    (dst / 'right.m').write_text('#include "shared header.h"\nint right(void) { return VALUE + 1; }\n')
    (dst / 'other.c').write_text('#include "gen/value.inc"\n'
                                 '#if __has_include("gen/optional.inc")\n#define EXTRA 1\n'
                                 '#else\n#define EXTRA 0\n#endif\n'
                                 'int other(void) { return GENERATED + EXTRA; }\n')
    return out


def build(root, out, reuse=None, image='carbon-fixture'):
    cache = RuntimeObjects(root, out, image, [], reuse)
    return [cache.build(name, ['-O1', '-g', '-w', '-I', str(cache.dst)]) for name in UNITS]


def counts(results):
    return tuple(kind for _, _, kind in results)


def edit_preserving_time(path, old, new):
    stat = path.stat()
    path.write_text(path.read_text().replace(old, new))
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))


def header_edit(root):
    out = prepare(root)
    assert counts(build(root, out)) == ('compiled',) * 3
    assert counts(build(root, out)) == ('local',) * 3
    # This edit preserves the expanded C and the timestamp. A source-only
    # fingerprint would miss it, even if it fingerprints each expanded TU.
    edit_preserving_time(out / 'runtime/shared header.h', 'original', 'modified')
    return counts(build(root, out))


with tempfile.TemporaryDirectory(prefix='private-runtime-cache-') as scratch:
    tmp = Path(scratch).resolve()
    assert header_edit(tmp / 'normal') == ('compiled', 'compiled', 'local')
    with patch('unit_cache.dependency_paths', side_effect=lambda p: [
            name for name in dependency_paths(p) if Path(name).name != 'shared header.h']):
        assert header_edit(tmp / 'broken') == ('local',) * 3

    branch, main = tmp / 'gate $ worktree', tmp / 'main checkout'
    gate_out, main_out = prepare(branch), prepare(main)
    gate = build(branch, gate_out)
    main_objects = build(main, main_out, gate_out)
    assert counts(main_objects) == ('gate',) * 3
    for (obj, audit, _), (original, _, _) in zip(main_objects, gate):
        assert obj.read_bytes() == original.read_bytes()
        assert all(Path(p).is_relative_to(main) for p in audit['origins'])
        assert all(Path(row['source']).is_relative_to(main) for row in audit['declarations'])

    object_before = main_objects[2][0].read_bytes()
    edit_preserving_time(main_out / 'runtime/gen/value.inc', '8', '9')
    changed = build(main, main_out, gate_out)
    assert counts(changed) == ('local', 'local', 'compiled')
    assert changed[2][0].read_bytes() != object_before
    (main_out / 'runtime/gen/optional.inc').touch()
    assert counts(build(main, main_out)) == ('local', 'local', 'compiled')

    # Even a matching, timestamp-preserved manifest cannot supply a corrupt
    # object. A different image likewise cannot supply any cached unit.
    original_object = main_objects[0][0].read_bytes()
    gate[0][0].write_bytes(b'incomplete object')
    main_objects[0][0].unlink()
    recovered = build(main, main_out, gate_out)
    assert counts(recovered) == ('compiled', 'local', 'local')
    assert recovered[0][0].read_bytes() == original_object
    assert counts(build(main, main_out, gate_out, image='different-image')) == ('compiled',) * 3

print('private_runtime_cache_test: PASS (header edit 2 rebuilds, broken control 0; gate 3/3; generated/corruption/image checks)')
