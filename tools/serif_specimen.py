#!/usr/bin/env python3
"""A large specimen sheet from a compiled OTF, at a size a serif can be seen at.

The shipped ``phene-type build --specimens`` sheets are research instruments at
research scale -- the glyphset sheet fits 79 letters across one strip, which is
where a serif is one pixel.  This writes the same ink at a size a serif can be
LOOKED at, which is what a claim like "it reads as a serif face" has to be
checkable against.

It reads a compiled font, not a ``BuildResult``, so it says nothing the
delivered file does not: what is drawn here is what a text engine gets.

    python tools/serif_specimen.py FONT.otf OUT.png [px] ["row|row|row"]
"""

import sys, math
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0,'.')
from phene_type.evaluate.raster import rasterize_contours

def glyph_contours(font, name):
    gs = font.getGlyphSet()
    pen = DecomposingRecordingPen(gs)
    gs[name].draw(pen)
    contours=[]; cur=[]; start=None; pt=None
    for op, args in pen.value:
        if op=='moveTo': start=args[0]; pt=args[0]; cur=[]
        elif op=='lineTo':
            cur.append((pt,pt,args[0],args[0])); pt=args[0]
        elif op=='curveTo':
            cur.append((pt,args[0],args[1],args[2])); pt=args[2]
        elif op=='qCurveTo':
            for a in args[:-1]: pass
        elif op=='closePath':
            if pt!=start: cur.append((pt,pt,start,start))
            if cur: contours.append(tuple(cur))
            cur=[]
    return tuple(contours)

def render_row(font, text, px, pad=14):
    upm = font['head'].unitsPerEm
    cmap = font.getBestCmap()
    hmtx = font['hmtx']
    scale = px/upm
    adv=0; items=[]
    for ch in text:
        gn = cmap.get(ord(ch))
        if gn is None:
            adv += 0.28*upm; continue
        items.append((gn, adv)); adv += hmtx[gn][0]
    W = int(adv*scale)+2*pad
    H = int(1.35*px)+2*pad
    base = int(H-pad-0.28*px)
    img = Image.new('L',(max(W,1),H),255)
    for gn, off in items:
        cs = glyph_contours(font, gn)
        if not cs: continue
        cov = rasterize_contours(cs, width=W, height=H, sx=scale, sy=scale,
                                 tx=pad+off*scale, ty=H-base)
        arr = (255-(cov*255)).astype(np.uint8)
        img = Image.fromarray(np.minimum(np.asarray(img), arr))
    return img

def sheet(path, out, rows, px):
    font = TTFont(path)
    imgs=[render_row(font, t, px) for t in rows]
    W=max(i.width for i in imgs); H=sum(i.height for i in imgs)
    s=Image.new('L',(W,H),255); y=0
    for i in imgs: s.paste(i,(0,y)); y+=i.height
    s.save(out); print('wrote',out, s.size)

if __name__=='__main__':
    path,out=sys.argv[1],sys.argv[2]
    px=int(sys.argv[3]) if len(sys.argv)>3 else 130
    rows=sys.argv[4].split("|") if len(sys.argv)>4 else ["ABCDEFGHIJKLM","NOPQRSTUVWXYZ","abcdefghijklm","nopqrstuvwxyz","0123456789 .,:;!?()-"]
    sheet(path,out,rows,px)
