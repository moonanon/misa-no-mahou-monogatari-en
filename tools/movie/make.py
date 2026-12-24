#!/usr/bin/python3
"""English in the movies, lettering and subtitles: redraws the frames plan.py names, from the player's own disc, and hands back the
changed sectors. Nothing is remuxed: same sectors, same frame sizes in sectors, same audio.

    make.sectors(iso)      # for the build: {sector number on the disc: its 2352 bytes}
    /usr/bin/python3 -I tools/movie/make.py [BIN ...]     # self-check on original discs: only the planned frames may differ

Finished frames are kept in build/movie/cache/, named after the movie's frames and the code that drew them.
"""
import hashlib
import os
import site
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CACHE = REPO / 'build' / 'movie' / 'cache'
sys.path[:0] = [str(HERE), str(REPO / 'tools' / 'disc')]
sys.path.append(site.getusersitepackages())     # numpy and OpenCV (-I leaves them out)

import mdec  # noqa: E402
import pixels  # noqa: E402
import plan  # noqa: E402
import subtitles  # noqa: E402

CODE = [*(p for p in sorted(HERE.glob('*.py')) if p.name != 'captions.py'),     # each movie's own lines are hashed with its frames
        REPO / 'tools/gfx/draw.py', REPO / 'tools/gfx/signs.py', *sorted((REPO / 'src/font').glob('*.ttf'))]


def fit(quant: int, blocks: list, old, new, room: int) -> bytes:
    """The new frame in its room: only the changed blocks anew, or where that is too much all of it, in the smallest step."""
    try:
        return pixels.encode(quant, blocks, old, new, room)
    except ValueError:
        pass
    for step in range(quant + 1, 64):
        try:
            return pixels.encode(step, blocks, new + 99, new, room)
        except ValueError:
            continue
    raise ValueError(f'does not fit in {room} bytes')


def shot(name: str, index: int, given: dict[int, tuple]) -> dict[int, bytes]:
    """New bit streams of one shot. `given`: frame number -> (data, room, width, height)."""
    import cv2
    cv2.setNumThreads(1)
    first, last, make = plan.MOVIES[name][index]
    coded, frames = {}, {}
    for n in range(first, last + 1):
        data, _, w, h = given[n]
        coded[n] = mdec.parse(data, w * h // 256 * 6)
        frames[n] = pixels.decode(*coded[n], w, h)
    new = make(frames)
    for n in subtitles.frames(name) & frames.keys():
        new[n] = subtitles.on(name, n, new.get(n, frames[n]))
    return {n: fit(*coded[n], frames[n], picture, given[n][1]) for n, picture in new.items()}


def cached(name: str, index: int, given: dict, code: bytes) -> dict[int, bytes]:
    key = hashlib.md5(code + f'{name}:{index}:{subtitles.captions.SPEECH.get(name)}'.encode() + b''.join(given[n][0] for n in sorted(given))).hexdigest()
    path = CACHE / f'{Path(name).stem}-{index}-{key}.bin'
    if path.exists():
        raw, out, at = path.read_bytes(), {}, 0
        while at < len(raw):
            n, size = struct.unpack_from('<II', raw, at)
            out[n], at = raw[at + 8:at + 8 + size], at + 8 + size
        return out
    out = shot(name, index, given)
    CACHE.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(f'.{os.getpid()}')
    part.write_bytes(b''.join(struct.pack('<II', n, len(d)) + d for n, d in sorted(out.items())))
    part.replace(path)
    return out


def movies(iso) -> dict[str, tuple[int, int]]:
    return {name: (lba, size) for lba, size, name in iso.walk() if name in plan.MOVIES}


def raw_file(iso, lba: int, size: int) -> bytes:
    iso.f.seek(lba * 2352)
    return iso.f.read(-(-size // 2048) * 2352)


def sectors(iso) -> dict[int, bytes]:
    from sector import fix_mode2_form1
    code = hashlib.md5(b''.join(p.read_bytes() for p in CODE)).digest()
    jobs, found, out = [], movies(iso), {}
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        for name, (lba, size) in found.items():
            movie = mdec.Movie(raw_file(iso, lba, size))
            for i, (first, last, _) in enumerate(plan.MOVIES[name]):
                given = {n: (movie.data(n), movie.room(n), *movie.head(n)[1:]) for n in range(first, last + 1)}
                jobs.append((movie, lba, pool.submit(cached, name, i, given, code)))
        for movie, lba, job in jobs:
            for n, data in job.result().items():
                for at in movie.put(n, data):
                    raw = bytearray(movie.raw[at:at + 2352])
                    fix_mode2_form1(raw)
                    out[lba + at // 2352] = bytes(raw)
    return out


def main() -> int:
    from iso import Disc
    from sector import fix_mode2_form1
    bad = 0
    for path in sys.argv[1:]:
        iso = Disc(Path(path))
        new = sectors(iso)
        for name, (lba, size) in movies(iso).items():
            raw = raw_file(iso, lba, size)
            after = bytearray(raw)
            for s, data in new.items():
                if lba <= s < lba + len(raw) // 2352:
                    after[(s - lba) * 2352:(s - lba + 1) * 2352] = data
            a, b = mdec.Movie(raw), mdec.Movie(bytes(after))
            planned = {n for first, last, _ in plan.MOVIES[name] for n in range(first, last + 1)}
            changed = {n for n in a.frames if a.data(n) != b.data(n)}
            video = {at for n in changed for at in a.frames[n]}
            other = [at for at in range(0, len(raw), 2352) if at not in video and raw[at:at + 2352] != after[at:at + 2352]]
            # in a changed sector: sync, address, subheader, chunk, count, frame number and picture size stay
            heads = [at for at in video if raw[at:at + 36] != after[at:at + 36] or raw[at + 40:at + 44] != after[at + 40:at + 44]]
            codes = 0                       # the disc's own video sectors must satisfy the same error codes
            for at in sorted(video)[::50]:
                again = bytearray(raw[at:at + 2352])
                fix_mode2_form1(again)
                codes += again != raw[at:at + 2352]
            broken = 0
            for n in changed:
                _, w, h = b.head(n)
                try:
                    broken += len(mdec.parse(b.data(n), w * h // 256 * 6)[1]) != w * h // 256 * 6
                except Exception:
                    broken += 1
            ok = a.frames == b.frames and changed <= planned and not other and not heads and not broken and not codes
            bad += not ok
            print(f'{Path(path).name} {name}: {len(changed)} of {len(a.frames)} frames redrawn, {len(changed - planned)} outside the plan, '
                  f'{len(other)} other sectors touched, {len(heads)} headers changed, {broken} frames unreadable, {codes} error codes unlike the disc: {"ok" if ok else "FAULT"}')
    return bad > 0


if __name__ == '__main__':
    sys.exit(main())
