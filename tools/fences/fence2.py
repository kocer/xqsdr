"""Shield fence footprints for clip-held cans (Innochips ICSRC6508SFR, LCSC C238199).
Board-local mm in; footprint origin = given origin (board-local)."""
import math
CLIP_L, CLIP_W = 6.7, 0.9           # recommended PCB land (ICSRC6508SFR drawing rev C)
PASTE = [(-2.65, 1.1), (0.0, 1.0), (2.65, 1.1)]  # stencil apertures (centre offset, length) x 0.8
def f(v): return f'{round(v,4):g}'
def clips_on(a, b, end_d=5.0, pitch_max=15.0, min_len=8.0):
    (x0,y0),(x1,y1)=a,b; L=math.hypot(x1-x0,y1-y0)
    if L < min_len: return []
    if L < 2*end_d + 3: ts=[0.5]
    else:
        span=L-2*end_d; n=max(1,math.ceil(span/pitch_max))
        ts=[(end_d+span*i/n)/L for i in range(n+1)]
    return [(x0+(x1-x0)*t, y0+(y1-y0)*t, 0 if y0==y1 else 90) for t in ts]
def zone(x0,y0,x1,y1):
    return ('\t(zone (layer "F.Cu") (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.25)\n'
            '\t\t(keepout (tracks not_allowed) (vias allowed) (pads allowed) (copperpour allowed) (footprints not_allowed))\n'
            '\t\t(placement (enabled no) (sheetname ""))\n'
            '\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5) (island_removal_mode 0))\n'
            f'\t\t(polygon (pts (xy {f(x0)} {f(y0)}) (xy {f(x1)} {f(y0)}) (xy {f(x1)} {f(y1)}) (xy {f(x0)} {f(y1)}))))')
def fence(name, descr, walls, origin=(0,0), ring_w=1.0, via_pitch=2.0, via_d=0.5, via_drill=0.3,
          keep=0.3, clip_walls=None, tags='shield can fence clip ICSRC6508'):
    ox,oy=origin
    W=[((a[0]-ox,a[1]-oy),(b[0]-ox,b[1]-oy)) for a,b in walls]
    pads=[];vias=[];clips=[];zones=[]
    for (x0,y0),(x1,y1) in W:
        cx,cy=(x0+x1)/2,(y0+y1)/2
        hor = (y0==y1)
        w,h=(abs(x1-x0)+ring_w, ring_w) if hor else (ring_w, abs(y1-y0)+ring_w)
        pads.append((cx,cy,w,h))
        zones.append((cx-w/2-keep, cy-h/2-keep, cx+w/2+keep, cy+h/2+keep))
        L=abs(x1-x0)+abs(y1-y0); n=max(1,math.ceil(L/via_pitch))
        vias += [(x0+(x1-x0)*i/n, y0+(y1-y0)*i/n) for i in range(n+1)]
        clips += clips_on((x0,y0),(x1,y1))
    dd=[]
    for v in vias:
        if all(math.hypot(v[0]-u[0],v[1]-u[1])>0.6*via_pitch for u in dd): dd.append(v)
    bx0=min(p[0]-p[2]/2 for p in pads); bx1=max(p[0]+p[2]/2 for p in pads)
    by0=min(p[1]-p[3]/2 for p in pads); by1=max(p[1]+p[3]/2 for p in pads)
    o=[]; a=o.append
    a(f'(footprint "{name}"'); a('\t(version 20240108)'); a('\t(generator "xqsdr")'); a('\t(layer "F.Cu")')
    a(f'\t(descr "{descr}")'); a(f'\t(tags "{tags}")')
    a('\t(attr smd board_only exclude_from_pos_files exclude_from_bom allow_missing_courtyard)')
    a(f'\t(property "Reference" "REF**" (at {f(bx0+2)} {f(by0-1.0)} 0) (layer "F.SilkS") (hide yes) (effects (font (size 1 1) (thickness 0.15)) (justify left)))')
    a(f'\t(property "Value" "{name}" (at {f(bx0+2)} {f(by1+1.2)} 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15)) (justify left)))')
    for (x0,y0),(x1,y1) in W:
        a(f'\t(fp_line (start {f(x0)} {f(y0)}) (end {f(x1)} {f(y1)}) (stroke (width 0.2) (type default)) (layer "F.Fab"))')
        a(f'\t(fp_line (start {f(x0)} {f(y0)}) (end {f(x1)} {f(y1)}) (stroke (width 0.2) (type default)) (layer "Cmts.User"))')
    for (cx,cy,w,h) in pads:
        a(f'\t(pad "1" smd rect (at {f(cx)} {f(cy)}) (size {f(w)} {f(h)}) (layers "F.Cu" "F.Mask") (zone_connect 2))')
    for (x,y,r) in clips:
        cw,ch=(CLIP_L,CLIP_W) if r==0 else (CLIP_W,CLIP_L)
        a(f'\t(pad "1" smd rect (at {f(x)} {f(y)}) (size {f(cw)} {f(ch)}) (layers "F.Cu" "F.Mask") (zone_connect 2))')
        for off,l in PASTE:
            px,py=(x+off,y) if r==0 else (x,y+off)
            pw,ph=(l,0.8) if r==0 else (0.8,l)
            a(f'\t(pad "" smd rect (at {f(px)} {f(py)}) (size {f(pw)} {f(ph)}) (layers "F.Paste"))')
        a(f'\t(fp_rect (start {f(x-cw/2)} {f(y-ch/2)}) (end {f(x+cw/2)} {f(y+ch/2)}) (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab"))')
    for (x,y) in dd:
        a(f'\t(pad "1" thru_hole circle (at {f(x)} {f(y)}) (size {f(via_d)} {f(via_d)}) (drill {f(via_drill)}) (layers "*.Cu") (remove_unused_layers no) (zone_connect 2))')
    for z in zones: a(zone(*z))
    a(')')
    return '\n'.join(o)+'\n', dict(vias=len(dd), clips=[(x+ox,y+oy,r) for x,y,r in clips], bbox=(bx0+ox,by0+oy,bx1+ox,by1+oy))
CLIP_FP='''(footprint "ShieldClip_Innochips_ICSRC6508SFR"
	(version 20240108)
	(generator "xqsdr")
	(layer "F.Cu")
	(descr "Placement-only footprint (no pads) of the Innochips ICSRC6508SFR SMD shield clip (LCSC C238199): 6.5 x 0.8 x 1.21 mm, holds a 0.20 +0.02/-0 mm shield wall. The land (6.7 x 0.9 mm) and the 3-part stencil (1.1 / 1.0 / 1.1 x 0.8 mm over 6.4 mm) are in the ShieldFence_* footprints; place this footprint on each clip land of a fence, same centre, rotation 0 for a wall along x, 90 along y. Source: Innochips drawing ICSRC6508SFR rev C (LCSC C238199 data sheet).")
	(tags "shield clip can ICSRC6508")
	(property "Reference" "REF**" (at 0 -1.5 0) (layer "F.SilkS") (hide yes) (effects (font (size 0.8 0.8) (thickness 0.12))))
	(property "Value" "ICSRC6508SFR" (at 0 1.5 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))
	(property "LCSC" "C238199" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1 1) (thickness 0.15))))
	(property "MPN" "ICSRC6508SFR" (at 0 0 0) (layer "F.Fab") (hide yes) (effects (font (size 1 1) (thickness 0.15))))
	(attr smd board_only allow_missing_courtyard)
	(fp_rect (start -3.25 -0.4) (end 3.25 0.4) (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab"))
	(fp_line (start -3.25 0) (end 3.25 0) (stroke (width 0.05) (type default)) (layer "F.Fab"))
)
'''
