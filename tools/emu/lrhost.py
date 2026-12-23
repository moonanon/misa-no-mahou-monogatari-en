"""Minimal headless libretro host: run a core on a disc, press buttons on a schedule, save frames as PNG.

usage: lrhost.py CORE.so DISC.cue OUTDIR FRAMES SCRIPT
SCRIPT: comma list of  F:BTN  (press BTN for 6 frames starting at frame F) and  F:shot  (save frame F).
        BTN: cross circle start up down left right square triangle.  Also  F-G/N:BTN  repeats every N frames.
"""
import ctypes as C, os, sys, struct, zlib

core, disc, out, frames, script = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
os.makedirs(out, exist_ok=True)
SYSDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'reference', 'emu', 'system')
L = C.CDLL(core)
IDS = dict(cross=0, square=1, select=2, start=3, up=4, down=5, left=6, right=7, circle=8, triangle=9)

presses, shots = {}, set()
for item in filter(None, script.split(',')):
    at, what = item.split(':')
    if '/' in at:
        rng, step = at.split('/'); a, b = map(int, rng.split('-')); starts = range(a, b + 1, int(step))
    else:
        starts = [int(at)]
    for s in starts:
        if what == 'shot':
            shots.add(s)
        else:
            for f in range(s, s + 6):
                presses.setdefault(f, set()).add(IDS[what])

OPTS = {k: v.encode() for k, v in (kv.split('=') for kv in filter(None, os.environ.get('OPTS', '').split(';')))}
state = dict(fmt=0, frame=0, last=None)
sysdir_b = SYSDIR.encode()
savedir_b = out.encode()

ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VID = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUD = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
AUDB = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
INP = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)
_keep = []


def env(cmd, data):
    cmd &= 0xFFFF
    if cmd == 9 or cmd == 31:  # system / save directory
        C.cast(data, C.POINTER(C.c_char_p))[0] = sysdir_b if cmd == 9 else savedir_b
        return True
    if cmd == 10:  # pixel format
        state['fmt'] = C.cast(data, C.POINTER(C.c_int))[0]
        return True
    if cmd == 3:  # can dupe
        C.cast(data, C.POINTER(C.c_bool))[0] = True
        return True
    if cmd == 15:  # get variable: OPTS="key=value;..." or the core's default
        key = C.cast(data, C.POINTER(C.c_char_p))[0].decode()
        if key in OPTS:
            C.cast(data, C.POINTER(C.c_char_p))[1] = OPTS[key]
            return True
        return False
    return False


def vid(data, w, h, pitch):
    state['last'] = (bytes(C.string_at(data, pitch * h)) if data else (state['last'][0] if state['last'] else None), w, h, pitch) if data else state['last']


def png(path, buf, w, h, pitch, fmt):
    rows = []
    for y in range(h):
        row = buf[y * pitch:y * pitch + (w * (4 if fmt == 1 else 2))]
        if fmt == 1:
            px = bytearray(w * 3)
            px[0::3], px[1::3], px[2::3] = row[2::4], row[1::4], row[0::4]
        else:
            vals = struct.unpack('<%dH' % w, row)
            px = bytearray()
            for v in vals:
                if fmt == 2:
                    r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31; px += bytes((r << 3, g << 2, b << 3))
                else:
                    r, g, b = (v >> 10) & 31, (v >> 5) & 31, v & 31; px += bytes((r << 3, g << 3, b << 3))
        rows.append(b'\0' + bytes(px))
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(b''.join(rows))) + chunk(b'IEND', b''))


def inp(port, dev, idx, id_):
    return 1 if port == 0 and dev == 1 and id_ in presses.get(state['frame'], ()) else 0


cbs = [ENV(env), VID(vid), AUD(lambda l, r: None), AUDB(lambda d, n: n), POLL(lambda: None), INP(inp)]
_keep += cbs
L.retro_set_environment(cbs[0]); L.retro_init()
L.retro_set_video_refresh(cbs[1]); L.retro_set_audio_sample(cbs[2]); L.retro_set_audio_sample_batch(cbs[3])
L.retro_set_input_poll(cbs[4]); L.retro_set_input_state(cbs[5])


class GameInfo(C.Structure):
    _fields_ = [('path', C.c_char_p), ('data', C.c_void_p), ('size', C.c_size_t), ('meta', C.c_char_p)]


L.retro_load_game.argtypes = [C.POINTER(GameInfo)]
assert L.retro_load_game(C.byref(GameInfo(disc.encode(), None, 0, None))), 'load failed'
L.retro_set_controller_port_device(0, 1)
L.retro_get_memory_data.restype = C.c_void_p
# POKE="ADDR=VAL,...": 16-bit RAM writes before every frame (hex address, 80xxxxxx; decimal value)
POKES = [(int(a, 16) & 0x1FFFFF, struct.pack('<H', int(v)))
         for a, v in (kv.split('=') for kv in filter(None, os.environ.get('POKE', '').split(',')))]
for f in range(frames):
    state['frame'] = f
    if POKES:
        ptr = L.retro_get_memory_data(2)
        for at, val in POKES if ptr else ():
            C.memmove(ptr + at, val, len(val))
    L.retro_run()
    if f in shots and state['last'] and state['last'][0]:
        b, w, h, p = state['last']
        png(os.path.join(out, 'f%06d.png' % f), b, w, h, p, state['fmt'])
        if os.environ.get('RAMDUMP'):
            L.retro_get_memory_data.restype = C.c_void_p; L.retro_get_memory_size.restype = C.c_size_t
            ptr, n = L.retro_get_memory_data(2), L.retro_get_memory_size(2)
            for mid in (3,):
                vp, vn = L.retro_get_memory_data(mid), L.retro_get_memory_size(mid)
                print("mem", mid, vp, vn)
                if vp: open(os.path.join(out, "f%06d.vram" % f), "wb").write(C.string_at(vp, vn))
            if ptr: open(os.path.join(out, 'f%06d.ram' % f), 'wb').write(C.string_at(ptr, n))
print('done', frames)
