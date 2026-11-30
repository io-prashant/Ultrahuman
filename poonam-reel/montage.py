"""Beat-cut montage engine for the footage half of reel 2.

Each shot: clip, src start, src duration (speed = src/slot), slot [t0, t1), and effects:
  in:   flash | whip | glitch | punch | cut
  out:  whip | cut
  push: scale ramp across the shot (e.g. [1.0, 1.1])
  light: 'dark' | 'flicker' | 'on'  (lights-off/on device from the reference)
  text: list of overlay text items (rendered by the caller)
"""
import subprocess
import numpy as np
import cv2

FPS = 30


def decode(clip, start, src_dur, n, W, H, grade):
    speed = src_dur / (n / FPS)
    vf = f'setpts=PTS/{speed:.4f},fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}'
    if grade: vf += ',' + grade
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{start}', '-t', f'{src_dur + 0.2}', '-i', clip, '-vf', vf,
                          '-frames:v', str(n), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    return [fr[min(i, len(fr) - 1)] for i in range(n)]


def scale_center(f, s):
    if abs(s - 1) < 1e-3: return f
    H, W = f.shape[:2]
    if s > 1:
        z = cv2.resize(f, (int(W * s), int(H * s)), interpolation=cv2.INTER_LINEAR)
        y, x = (z.shape[0] - H) // 2, (z.shape[1] - W) // 2
        return z[y:y + H, x:x + W]
    return f


def hblur_shift(f, shift_frac, blur_frac):
    H, W = f.shape[:2]
    out = np.roll(f, int(shift_frac * W), axis=1)
    k = int(blur_frac * W)
    if k > 2: out = cv2.blur(out, (k, 1))
    return out


def flash(f, a):
    return (f.astype(np.float32) + (255 - f.astype(np.float32)) * a).astype(np.uint8)


def glitch(f, amt):
    H, W = f.shape[:2]; d = int(amt * W)
    out = f.copy(); out[..., 0] = np.roll(f[..., 0], d, axis=1); out[..., 2] = np.roll(f[..., 2], -d, axis=1)
    band = np.random.default_rng(int(amt * 1e4)).integers(0, H - H // 8)
    out[band:band + H // 10] = np.roll(out[band:band + H // 10], d * 3, axis=1)
    return out


def dim(f, lv):
    return (f.astype(np.float32) * lv).astype(np.uint8)


def ease(t): t = min(max(t, 0), 1); return 1 - (1 - t) ** 3


def render_shot(shot, W, H, grade, overlay):
    t0, t1 = shot['slot']; n = round(t1 * FPS) - round(t0 * FPS)
    frames = decode(shot['clip'], shot['start'], shot.get('src', t1 - t0), n, W, H, grade)
    push = shot.get('push', [1.0, 1.0]); light = shot.get('light', 'on')
    rng = np.random.default_rng(int(t0 * 100))
    for i, f in enumerate(frames):
        t = t0 + i / FPS; q = i / max(n - 1, 1)
        s = push[0] + (push[1] - push[0]) * q
        ein = shot.get('in', 'cut')
        if ein == 'punch' and i < 7: s *= 1 + .22 * (1 - ease(i / 7))
        f = scale_center(f, s)
        if light == 'dark': f = dim(f, .11)
        elif light == 'flicker':                       # dead tube light trying to start
            on = rng.random() < (0.15 + 0.6 * q); f = dim(f, .75 if on else .1)
        if ein == 'whip' and i < 4: f = hblur_shift(f, .35 * (1 - ease((i + 1) / 4)), .12 * (1 - i / 4))
        if ein == 'flash' and i < 5: f = flash(f, [.95, .7, .45, .25, .1][i])
        if ein == 'glitch' and i < 4: f = flash(glitch(f, [.03, .02, .012, .006][i]), [.6, .3, .1, 0][i])
        if shot.get('out') == 'whip' and i >= n - 3: f = hblur_shift(f, -.3 * ((i - (n - 3) + 1) / 3) ** 2, .1 * ((i - (n - 3) + 1) / 3))
        f = overlay(f, t)
        yield f
