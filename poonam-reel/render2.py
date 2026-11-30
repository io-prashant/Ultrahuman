#!/usr/bin/env python3
"""Reel 2: 'Agar tum logo ke patake khatam ho gaye toh...' kinetic-type teaser, then a lights-off/on reveal.

usage: python render2.py config2.json out.mp4 [--still 0.3,1.6,...]
"""
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__)); FD = os.path.join(HERE, 'fonts')
FPS = 30
RED, WHITE, GOLD, DRED = (226, 28, 30), (246, 244, 238), (226, 184, 84), (90, 8, 10)
TEXT_END, DUR = 12.25, 20.98
# lights: (start, end, on?) for the footage half
LIGHTS = [(12.25, 12.95, 0), (12.95, 14.40, 1), (14.40, 16.20, 0), (16.20, 17.90, 1), (17.90, 19.20, 0), (19.20, DUR, 1)]


def fnt(name, size): return ImageFont.truetype(os.path.join(FD, name), size, layout_engine=ImageFont.Layout.RAQM)


def timg(txt, name, size, color, italic=0.0, shadow=False):
    f = fnt(name, int(size * S)); b = f.getbbox(txt)
    im = Image.new('RGBA', (b[2] - b[0] + 80, b[3] - b[1] + 80), (0, 0, 0, 0))
    if shadow:
        sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((40 - b[0] + 6, 40 - b[1] + 8), txt, font=f, fill=(0, 0, 0, 230))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    ImageDraw.Draw(im).text((40 - b[0], 40 - b[1]), txt, font=f, fill=color + (255,))
    if italic:
        im = im.transform((int(im.width + im.height * italic), im.height), Image.AFFINE,
                          (1, italic, -im.height * italic, 0, 1, 0), Image.BICUBIC)
    return im.crop(im.getbbox())


def clamp(t): return min(max(t, 0.0), 1.0)
def eo(t): t = clamp(t); return 1 - (1 - t) ** 3


class Item:
    """One text element. anim: wipe | blur_in | whip | grow | write | fade. exit: smear | fade | cut."""
    def __init__(self, img, t0, t1, anim='wipe', dur=.15, cx=.5, cy=.5, exit='cut', rot=0.0, drift=0.0, scale_to=1.0):
        self.__dict__.update(locals()); del self.__dict__['self']

    def draw(self, cv, t):
        if not (self.t0 <= t < self.t1): return
        p = (t - self.t0) / self.dur; q = (t - self.t0) / (self.t1 - self.t0)
        im = self.img; s = 1.0 + (self.scale_to - 1) * q; dx = 0.0; hblur = 0; reveal = 1.0; a = 1.0
        if self.anim == 'wipe' or self.anim == 'write': reveal = eo(p) if self.anim == 'wipe' else clamp(p)
        elif self.anim == 'blur_in': hblur = int(60 * S * (1 - eo(p))); s *= 1 + .15 * (1 - eo(p)); a = clamp(p * 2)
        elif self.anim == 'whip': e = eo(p); dx = .7 * (1 - e); hblur = int(90 * S * (1 - e))
        elif self.anim == 'grow': s *= .35 + .65 * eo(p)
        elif self.anim == 'fade': a = clamp(p)
        left = self.t1 - t
        if self.exit == 'smear' and left < .1: hblur = int(120 * S * (1 - left / .1)); dx -= .15 * (1 - left / .1)
        if self.exit == 'fade' and left < .15: a *= left / .15
        if reveal < 1:
            m = Image.new('L', im.size, 0); edge = int(im.width * reveal)
            ImageDraw.Draw(m).rectangle((0, 0, edge, im.height), fill=255)
            m = m.filter(ImageFilter.GaussianBlur(12 * S)); im = im.copy(); im.putalpha(Image.fromarray(
                (np.asarray(im.getchannel('A'), float) * np.asarray(m, float) / 255).astype(np.uint8)))
        if abs(s - 1) > .005: im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.BICUBIC)
        if self.rot or self.drift: im = im.rotate(self.rot + self.drift * q, Image.BICUBIC, expand=True)
        if hblur > 2:
            k = hblur; arr = np.asarray(im, float); pad = np.pad(arr, ((0, 0), (k, k), (0, 0)))
            c = np.cumsum(pad, axis=1); arr = (c[:, 2 * k:] - c[:, :-2 * k]) / (2 * k)
            im = Image.fromarray(arr[:, :im.width].clip(0, 255).astype(np.uint8))
        if a < 1: im = im.copy(); im.putalpha(im.getchannel('A').point(lambda v: int(v * a)))
        x = int((self.cx + dx) * W - im.width / 2); y = int(self.cy * H - im.height / 2)
        l, tp = max(0, -x), max(0, -y); r, b = min(im.width, W - x), min(im.height, H - y)
        if r > l and b > tp: cv.alpha_composite(im.crop((l, tp, r, b)), (x + l, y + tp))


def build(cfg):
    T = cfg.get('text', {}); g = lambda k, d: T.get(k, d)
    big = lambda s, c=RED: timg(s, 'Anton.ttf', 250, c)
    I = []
    I.append(Item(big(g('agar', 'AGAR')), 0.00, 0.40, 'blur_in', .12))
    I.append(Item(big(g('tumlogo', 'TUM LOGO')), 0.50, 1.00, 'wipe', .13))
    I.append(Item(big(g('ke', 'KE')), 1.00, 1.20, 'blur_in', .1))
    I.append(Item(big(g('patake', 'PATAKE')), 1.20, 1.80, 'wipe', .2))
    I.append(Item(timg(g('khatam_s', 'khatam'), 'Allura.ttf', 210, WHITE, shadow=True), 1.40, 1.80, 'write', .3, cy=.505, rot=6))
    I.append(Item(timg(g('khatamho', 'KHATAM HO'), 'Anton.ttf', 205, RED), 1.80, 2.10, 'wipe', .18, exit='smear'))
    I.append(Item(big(g('gayetoh', 'GAYE TOH')), 2.10, 3.10, 'whip', .3, scale_to=.85))
    mein = big(g('mein', 'MEIN'))
    I.append(Item(mein, 3.70, 4.40, 'grow', .22))
    I.append(Item(timg(g('dhamaka_s', 'dhamaka'), 'Allura.ttf', 230, WHITE, shadow=True), 4.00, 4.40, 'write', .3, cy=.505, rot=6))
    shuru = big(g('shuru', 'SHURU'))
    echo = shuru.resize((int(shuru.width * 2.6), int(shuru.height * 2.6))); e = np.asarray(echo).copy()
    e[..., :3] = DRED; e[..., 3] = (e[..., 3] * .75).astype(np.uint8)
    I.append(Item(Image.fromarray(e), 4.40, 4.80, 'grow', .1, cx=.45))
    I.append(Item(shuru, 4.40, 4.80, 'grow', .08))
    I.append(Item(timg(g('karu', 'karu?'), 'Allura.ttf', 200, GOLD), 4.80, 5.40, 'write', .25))
    I.append(Item(timg(g('ladies', 'Ladies & Gentlemen'), 'KaushanScript.ttf', 120, WHITE), 6.90, 9.30, 'write', 1.0, rot=10, drift=-6, scale_to=1.12))
    I.append(Item(timg(g('youre', "YOU'RE STILL"), 'Anton.ttf', 175, WHITE, italic=.18), 9.40, 10.60, 'whip', .3))
    I.append(Item(timg(g('not', 'not'), 'Allura.ttf', 150, RED), 10.70, 11.35, 'grow', .5))
    I.append(Item(timg(g('ready', 'ready for this'), 'CaveatBrush.ttf', 120, GOLD), 11.40, 12.25, 'fade', .08, exit='fade', scale_to=1.05))
    return I


def build_overlays(cfg):
    O = []
    a = Item(timg('SAB BRANDS', 'Anton.ttf', 170, RED, shadow=True), 13.80, 14.40, 'wipe', .15, cy=.70); O.append(a)
    b = Item(timg('EK HI JAGAH', 'Anton.ttf', 120, WHITE, shadow=True), 13.95, 14.40, 'wipe', .15, cy=.78); O.append(b)
    O.append(Item(timg('asli', 'Allura.ttf', 200, WHITE, shadow=True), 18.05, 19.20, 'write', .35, cy=.44, rot=6))
    O.append(Item(timg('DHAMAKA', 'Anton.ttf', 215, RED, shadow=True), 18.30, 19.20, 'wipe', .25, cy=.52, scale_to=1.06))
    p = Item(timg(cfg.get('place', 'PADRAUNA'), 'Anton.ttf', 120, GOLD, shadow=True), 19.45, DUR, 'wipe', .2, cy=.83); p.band = True; O.append(p)
    ph = Item(timg(cfg.get('phone', '72669 59011'), 'Anton.ttf', 150, WHITE, shadow=True), 19.65, DUR, 'whip', .25, cy=.90); ph.band = True; O.append(ph)
    return O


def footage(cfg):
    """Build the 12.25-20.98 s footage track as one frame array plan: list of (clip, start, n_frames)."""
    plan = cfg['footage']; grade = cfg.get('grade', '')
    frames = []
    for seg in plan:
        n = round(seg['dur'] * FPS)
        vf = f'scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},fps={FPS}' + (',' + grade if grade else '')
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(seg['start']), '-i', seg['clip'], '-frames:v', str(n), '-vf', vf,
                              '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
        fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
        idx = [min(i, len(fr) - 1) for i in range(n)]
        frames.append((fr, idx))
    return frames


def light_level(t):
    for a, b, on in LIGHTS:
        if a <= t < b:
            base = 1.0 if on else .13
            if on and t - a < .06: base = 1.35 - 5 * (t - a)      # flash as the lights snap on
            return base
    return 1.0


def render(cfg, out, stills=None):
    items = build(cfg)
    def text_frame(t):
        cv = Image.new('RGBA', (W, H), (0, 0, 0, 255))
        for it in items: it.draw(cv, t)
        return np.asarray(cv.convert('RGB'))
    if stills:
        os.makedirs(out, exist_ok=True)
        for t in [x for x in stills if x < TEXT_END]: Image.fromarray(text_frame(t)).save(f'{out}/s_{t:05.2f}.png')
        return print('stills in', out)
    cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-']
    au = cfg.get('audio')
    if au and os.path.exists(au): cmd += ['-i', au, '-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '192k', '-shortest']
    cmd += ['-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709',
            '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', out]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(round(TEXT_END * FPS)): enc.stdin.write(text_frame(i / FPS).tobytes())
    if 'montage' in cfg:
        import montage
        ov = build_overlays(cfg)
        def overlay(f, t):
            act = [o for o in ov if o.t0 <= t < o.t1]
            if not act: return f
            cv = Image.fromarray(f).convert('RGBA')
            if any(getattr(o, 'band', False) for o in act):
                g = np.zeros((H, W, 4), np.uint8); ramp = np.clip((np.arange(H) - H * .6) / (H * .4), 0, 1) * 200
                g[..., 3] = ramp[:, None].astype(np.uint8); cv.alpha_composite(Image.fromarray(g))
            for o in act: o.draw(cv, t)
            return np.asarray(cv.convert('RGB'))
        for shot in cfg['montage']:
            for f in montage.render_shot(shot, W, H, cfg.get('grade', ''), overlay): enc.stdin.write(f.tobytes())
        enc.stdin.close(); enc.wait(); return print('wrote', out)
    t = TEXT_END
    for fr, idx in footage(cfg):
        for j in idx:
            lv = light_level(t); f = fr[j]
            if abs(lv - 1) > .01:
                f = np.clip(f.astype(np.float32) * lv if lv < 1 else 255 - (255 - f.astype(np.float32)) / lv, 0, 255).astype(np.uint8)
            enc.stdin.write(f.tobytes()); t += 1 / FPS
    enc.stdin.close(); enc.wait(); print('wrote', out)


if __name__ == '__main__':
    cfg = json.load(open(sys.argv[1]))
    W = cfg.get('width', 1080); H = W * 16 // 9; S = W / 1080
    st = [float(x) for x in sys.argv[sys.argv.index('--still') + 1].split(',')] if '--still' in sys.argv else None
    render(cfg, sys.argv[2], st)
