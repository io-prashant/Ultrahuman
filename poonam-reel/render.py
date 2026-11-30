#!/usr/bin/env python3
"""Poonam Mobile Care reel: beat-for-beat rebuild of the 14.4 s "Jaisi aapki marzi" reference.

usage: python render.py config.json out.mp4 [--still 0.5,3.2,...]
Missing PNGs / clips render as labelled placeholders, so the layout can be checked before assets arrive.
"""
import json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
SCALE = 1.0
GRADE = ''
HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(HERE, 'fonts')
ORANGE = (232, 110, 32)
WHITE = (245, 243, 236)
TEXT_END = 5.60                                   # first B-roll frame
SLOTS = [(5.60, 8.67), (8.67, 9.80), (9.80, 11.27), (11.27, 12.53), (12.53, 14.37)]
DUR = 14.37


def font(name, size, var=None):
    f = ImageFont.truetype(os.path.join(FD, name), size, layout_engine=ImageFont.Layout.RAQM)
    if var: f.set_variation_by_name(var)
    return f


F = {
    'hin_thin': lambda s: font('Baloo2.ttf', s, 'Medium'),
    'hin_bold': lambda s: font('Baloo2.ttf', s, 'ExtraBold'),
    'caps': lambda s: font('Montserrat.ttf', s, 'Bold'),
    'black': lambda s: font('Montserrat.ttf', s, 'Black'),
    'script': lambda s: font('KaushanScript.ttf', s),
}


def text_img(txt, fkey, size, color, shadow=True, italic=False, spacing=0):
    size = int(size * SCALE); spacing = spacing * SCALE
    f = F[fkey](size)
    if spacing:
        widths = [f.getbbox(c)[2] - f.getbbox(c)[0] if c != ' ' else size * .3 for c in txt]
        tw = int(sum(widths) + spacing * (len(txt) - 1)) + 40
    else:
        b = f.getbbox(txt); tw = b[2] - b[0] + 40
    th = int(size * 1.7)
    im = Image.new('RGBA', (tw + 40, th + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def draw(dd, fill, off=(0, 0)):
        x = 20 + off[0]
        if spacing:
            for c, w in zip(txt, widths):
                dd.text((x - (f.getbbox(c)[0] if c != ' ' else 0), 20 + off[1]), c, font=f, fill=fill)
                x += w + spacing
        else:
            dd.text((x - f.getbbox(txt)[0], 20 + off[1]), txt, font=f, fill=fill)

    if shadow:
        sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
        draw(ImageDraw.Draw(sh), (0, 0, 0, 200), (int(size * .04), int(size * .06)))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(size * .05)))
        d = ImageDraw.Draw(im)
    draw(d, color + (255,))
    if italic:
        sk = .2
        im = im.transform((int(im.width + im.height * sk), im.height), Image.AFFINE,
                          (1, sk, -im.height * sk, 0, 1, 0), Image.BICUBIC)
    return im.crop(im.getbbox())


def ease_out_back(t, s=1.7):
    t = min(max(t, 0), 1) - 1
    return t * t * ((s + 1) * t + s) + 1


def clamp(t): return min(max(t, 0.0), 1.0)


# ---------- background: dark olive woven fabric (generated, not copied) ----------
def make_bg():
    rng = np.random.default_rng(7)
    y, x = np.mgrid[0:H, 0:W]
    weave = (np.sin(x * 2 * math.pi / 5.0) * np.sin(y * 2 * math.pi / 5.0)) * 5
    grain = rng.normal(0, 7, (H, W))
    blot = np.array(Image.fromarray((rng.random((24, 14)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)) / 255.0
    r = np.hypot((x - W / 2) / (W * .75), (y - H / 2) / (H * .75))
    lum = 1.0 - 0.45 * np.clip(r, 0, 1) ** 1.6 + (blot - .5) * .18
    base = np.array([50, 52, 43], float)
    img = base[None, None, :] * lum[..., None] + (weave + grain)[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)


# ---------- layers ----------
class Layer:
    def __init__(self, img, cx, cy, t0, t1, anim='pop', dur=.22, anchor='c'):
        self.img, self.cx, self.cy, self.t0, self.t1, self.anim, self.dur, self.anchor = img, cx, cy, t0, t1, anim, dur, anchor
        self.move = None                       # (t_start, t_end, cx2, cy2, scale2)

    def state(self, t):
        if t < self.t0 or t >= self.t1: return None
        p = (t - self.t0) / self.dur
        cx, cy, s, a = self.cx, self.cy, 1.0, 1.0
        if self.anim == 'pop':
            s = .25 + .75 * ease_out_back(p, 2.2); a = clamp(p * 4)
        elif self.anim == 'grow':
            s = .12 + .88 * (1 - (1 - clamp(p)) ** 3); a = clamp(p * 3)
        elif self.anim == 'fade':
            a = clamp(p)
        elif self.anim == 'slide_up':
            e = 1 - (1 - clamp(p)) ** 3; cy += .05 * (1 - e); a = clamp(p * 2)
        elif self.anim == 'slide_left':
            e = 1 - (1 - clamp(p)) ** 3; cx -= .55 * (1 - e)
        elif self.anim == 'rise':             # character PNGs come up from below the frame
            cy += .62 * (1 - ease_out_back(p, 1.3))
        if self.move:
            m0, m1, cx2, cy2, s2 = self.move
            q = clamp((t - m0) / (m1 - m0)); q = q * q * (3 - 2 * q)
            cx, cy, s = cx + (cx2 - cx) * q, cy + (cy2 - cy) * q, s * (1 + (s2 - 1) * q)
        return cx, cy, s, a

    def draw(self, canvas, t):
        st = self.state(t)
        if not st: return
        cx, cy, s, a = st
        im = self.img
        if abs(s - 1) > .01:
            im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.BICUBIC)
        if a < 1:
            im = im.copy(); im.putalpha(im.getchannel('A').point(lambda v: int(v * a)))
        if self.anchor == 'top':                # PNGs: cx = centre x, cy = top of the image
            x, y = int(cx * W - im.width / 2), int(cy * H)
        else:
            x, y = int(cx * W - im.width / 2), int(cy * H - im.height / 2)
        canvas.alpha_composite(im, (x, y)) if 0 <= x and 0 <= y and x + im.width <= W and y + im.height <= H \
            else _paste_clip(canvas, im, x, y)


def _paste_clip(canvas, im, x, y):
    l, t = max(0, -x), max(0, -y)
    r, b = min(im.width, W - x), min(im.height, H - y)
    if r > l and b > t: canvas.alpha_composite(im.crop((l, t, r, b)), (x + l, y + t))


def load_png(path, label, width_frac=.86, top=None, crop_bottom=1.0, max_w=1.0):
    if path and os.path.exists(path):
        im = Image.open(path).convert('RGBA'); im = im.crop(im.getbbox())
        if crop_bottom < 1: im = im.crop((0, 0, im.width, int(im.height * crop_bottom)))
        if top is not None:                         # fill from `top` to just past the bottom edge
            th = int((1 - top) * H) + 30; tw = int(im.width * th / im.height)
            if tw > W * max_w: tw = int(W * max_w); th = int(im.height * tw / im.width)
            im = im.resize((tw, th), Image.LANCZOS)
            return im.filter(ImageFilter.UnsharpMask(2, 60, 2)) if im.width > 2.5 * Image.open(path).width else im
    else:                                           # placeholder silhouette
        im = Image.new('RGBA', (700, 1100), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.ellipse((210, 20, 490, 340), fill=(120, 120, 110, 235))
        d.rounded_rectangle((60, 330, 640, 1100), 90, fill=(120, 120, 110, 235))
        f = F['caps'](46)
        for i, ln in enumerate(label.split('\n')):
            w = d.textlength(ln, font=f); d.text(((700 - w) / 2, 600 + i * 62), ln, font=f, fill=(30, 30, 30, 255))
    tw = int(W * width_frac)
    return im.resize((tw, int(im.height * tw / im.width)), Image.LANCZOS)


def build_layers(cfg):
    T = cfg.get('text', {})
    g = lambda k, d: T.get(k, d)
    P = cfg.get('pngs', [None] * 4)
    L = []
    # 1  0.00-0.90  jaisi AAPKI marzi + PNG1 (on the phone)
    L.append(Layer(load_png(P[0], 'JETHALAL PNG 1\n(on phone)', .88, top=.40, max_w=1.6), .5, .40, 0.0, .90, 'rise', .40, 'top'))
    L.append(Layer(text_img(g('l1a', 'जैसी'), 'hin_thin', 64, WHITE), .33, .135, 0.0, .90, 'fade', .15))
    L.append(Layer(text_img(g('l1b', 'AAPKI'), 'hin_bold', 150, ORANGE), .52, .215, .17, .90, 'pop', .18))
    L.append(Layer(text_img(g('l1c', 'मर्ज़ी'), 'hin_thin', 64, WHITE), .66, .292, .28, .90, 'fade', .12))
    # 2  0.90-1.55  BAKI......
    L.append(Layer(text_img(g('l2', 'BAKI......'), 'script', 120, WHITE), .47, .52, .90, 1.55, 'fade', .25))
    # 3  1.55-2.40  PURE market MEIN
    L.append(Layer(text_img(g('l3a', 'PURE'), 'caps', 50, WHITE, spacing=6), .31, .405, 1.55, 2.40, 'slide_up', .2))
    L.append(Layer(text_img(g('l3b', 'मार्केट'), 'hin_bold', 190, ORANGE), .51, .495, 1.85, 2.40, 'pop', .2))
    L.append(Layer(text_img(g('l3c', 'MEIN'), 'caps', 50, WHITE, spacing=6), .66, .59, 1.95, 2.40, 'fade', .12))
    # 4  2.40-3.47  MERE JAISA bhaav + PNG2 (thumbs up)
    L.append(Layer(load_png(P[1], 'JETHALAL PNG 2\n(thumbs up)', .92, top=.335, crop_bottom=.62), .5, .335, 2.48, 3.47, 'rise', .30, 'top'))
    mj = Layer(text_img(g('l4a', 'MERE JAISA'), 'caps', 78, WHITE, spacing=8), .5, .28, 2.40, 3.47, 'grow', .12)
    mj.move = (2.88, 3.05, .5, .168, 1.0); L.append(mj)
    L.append(Layer(text_img(g('l4b', 'भाव'), 'hin_bold', 230, ORANGE), .5, .265, 3.05, 3.47, 'pop', .18))
    # 5  3.47-4.70  AUR MERE JAISI service + PNG3 (hands in pocket)
    L.append(Layer(load_png(P[2], 'JETHALAL PNG 3\n(hands in pocket)', .62, top=.33, crop_bottom=.6, max_w=1.2), .5, .33, 3.55, 4.70, 'rise', .25, 'top'))
    L.append(Layer(text_img(g('l5a', 'AUR MERE JAISI'), 'black', 68, WHITE, italic=True, spacing=4), .5, .18, 3.47, 4.70, 'grow', .12))
    L.append(Layer(text_img(g('l5b', 'SERVICE'), 'black', 92, ORANGE, spacing=4), .5, .245, 4.38, 4.70, 'pop', .15))
    # 6  4.70-5.60  AAPKO KOI Nahi + PNG4 (shrug)
    L.append(Layer(load_png(P[3], 'JETHALAL PNG 4\n(shrug)', .74, top=.35, max_w=1.6), .5, .35, 4.85, TEXT_END, 'rise', .27, 'top'))
    L.append(Layer(text_img(g('l6a', 'AAPKO KOI'), 'black', 66, WHITE, italic=True, spacing=4), .36, .18, 4.70, TEXT_END, 'slide_left', .2))
    L.append(Layer(text_img(g('l6b', 'Nahi'), 'hin_bold', 150, ORANGE), .55, .255, 5.18, TEXT_END, 'pop', .15))
    return L


# ---------- B-roll ----------
def clip_frames(path, n, label, start=0.0):
    if path and os.path.exists(path):
        vf = f'scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},fps={FPS}' + (',' + GRADE if GRADE else '')
        p = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(start), '-i', path, '-frames:v', str(n), '-vf', vf,
                            '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
        fr = np.frombuffer(p, np.uint8).reshape(-1, H, W, 3).copy()
        if len(fr) == 0: raise SystemExit(f'could not read {path}')
        while len(fr) < n: fr = np.concatenate([fr, fr[-1:]])     # too short: hold the last frame
        return fr[:n]
    im = Image.new('RGB', (W, H), (25, 60, 90)); d = ImageDraw.Draw(im); f = F['caps'](60)
    for i, ln in enumerate(label.split('\n')):
        w = d.textlength(ln, font=f); d.text(((W - w) / 2, H / 2 - 80 + i * 90), ln, font=f, fill=WHITE)
    return np.repeat(np.array(im)[None], n, 0)


def zoom_blur(arr, amount):
    """Radial zoom blur used on the 'Nahi' frame going into the B-roll."""
    im = Image.fromarray(arr); acc = np.zeros_like(arr, float); k = 6
    for i in range(k):
        s = 1 + amount * i / k
        z = im.resize((int(W * s), int(H * s)), Image.BILINEAR)
        l, t = (z.width - W) // 2, (z.height - H) // 2
        acc += np.asarray(z.crop((l, t, l + W, t + H)), float)
    return (acc / k).astype(np.uint8)


def render(cfg, out, stills=None):
    bg = Image.fromarray(make_bg()).convert('RGBA')
    layers = build_layers(cfg)
    clips = cfg.get('clips', [None] * 5)
    labels = ['CLIP 1: hero shot\n(repair / phone close-up)', 'CLIP 2: shelf / counter\n(phones & accessories)',
              'CLIP 3: customers\ninside the shop', 'CLIP 4: shop board\n(close)', 'CLIP 5: shop board\n(wide)']
    starts = cfg.get('clip_starts', [0] * 5)

    def text_frame(t):
        c = bg.copy()
        for l in layers: l.draw(c, t)
        a = np.asarray(c.convert('RGB'))
        if t >= 5.43: a = zoom_blur(a, .6 * (t - 5.43) / .17)
        return a

    if stills:
        os.makedirs(out, exist_ok=True)
        for t in stills:
            if t < TEXT_END: a = text_frame(t)
            else:
                i = next(i for i, (a0, a1) in enumerate(SLOTS) if a0 <= t < a1)
                a = clip_frames(clips[i], 1, labels[i], starts[i] + t - SLOTS[i][0])[0]
            Image.fromarray(a).save(os.path.join(out, f'still_{t:05.2f}.png'))
        print('stills in', out); return

    audio = cfg.get('audio')
    cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-']
    if audio and os.path.exists(audio): cmd += ['-i', audio, '-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '192k', '-shortest']
    cmd += ['-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-color_range', 'tv',
            '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', out]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n_text = round(TEXT_END * FPS)
    for i in range(n_text): enc.stdin.write(text_frame(i / FPS).tobytes())
    for k, (a0, a1) in enumerate(SLOTS):
        n = round(a1 * FPS) - round(a0 * FPS)
        fr = clip_frames(clips[k], n, labels[k], starts[k])
        if k == 0:                                   # land the zoom from the blur transition
            for j in range(min(5, n)):
                s = 1 + .25 * (1 - j / 5); im = Image.fromarray(fr[j]).resize((int(W * s), int(H * s)), Image.BILINEAR)
                l, t = (im.width - W) // 2, (im.height - H) // 2; fr[j] = np.asarray(im.crop((l, t, l + W, t + H)))
        enc.stdin.write(fr.tobytes())
    enc.stdin.close(); enc.wait()
    print('wrote', out)


if __name__ == '__main__':
    cfg = json.load(open(sys.argv[1])); out = sys.argv[2]
    W = cfg.get('width', 1080); H = W * 16 // 9; SCALE = W / 1080; GRADE = cfg.get('grade', '')
    st = None
    if '--still' in sys.argv: st = [float(x) for x in sys.argv[sys.argv.index('--still') + 1].split(',')]
    render(cfg, out, st)
