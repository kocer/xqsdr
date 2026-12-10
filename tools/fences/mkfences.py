import sys,json,math
import os
HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,HERE)
from fence2 import fence, CLIP_FP
from regions import REG
OUT=os.path.join(HERE,'..','..','hardware','lib','xqsdr.pretty')
H={'03':6.0,'06':4.5,'04':6.0,'08':3.5,'02a':3.5,'05a':6.0,'07b':4.0}
TALL={'03':'G6K-2F-Y relays 5.2 mm','06':'4310LC 3.30 mm (3.56 max)','04':'G6K-2F-Y relay K401 5.2 mm','08':'QFN, 0402/0603 parts','02a':'SiT9365 7050, TG2520','05a':'G6K-2F-Y 5.2 mm, ADT4-6T+ 5.23 mm','07b':'1008 inductors 1.83 mm, SOT-89, TCM1-83X+'}
COMMON=('Pad ring 1.0 mm on F.Cu, solder mask open, no paste (the can wall sits on bare ENIG). GND via fence 0.5/0.3 mm on the wall centre line, pitch {p} mm '
        '(lambda/20 at 2.5 GHz in FR4 Er 4.4 = 2.86 mm{extra}); JLC POFV fills the vias. Clip lands 6.7 x 0.9 mm with the 3-part stencil (1.1/1.0/1.1 x 0.8 mm) for Innochips ICSRC6508SFR (LCSC C238199, wall 0.20 +0.02/-0 mm): place footprint ShieldClip_Innochips_ICSRC6508SFR on each land. '
        'F.Cu keepout around the wall: no tracks, no footprints (cross the wall on L3/L4). Assign net GND to all pads. Board-only.')
info_all={}
lines=[]
for rid,r in REG.items():
    walls=r['walls']
    xs=[c for w in walls for p in w for c in (p[0],)]; ys=[p[1] for w in walls for p in w]
    origin=(round(min(xs)-0.5,3), round(min(ys)-0.5,3))
    p=1.5 if rid=='08' else 2.0
    name=f'ShieldFence_Region{rid}_{r["title"].replace(" ","_")}'
    W=max(xs)-min(xs); Hh=max(ys)-min(ys)
    descr=(f'Shield can fence of main-board region {rid} ({r["title"]}), floorplan.json of 2026-12-10. Wall centre lines {W:.2f} x {Hh:.2f} mm. '
           f'Place at board-local ({origin[0]:g}, {origin[1]:g}), rotation 0 (origin = top-left of the pad ring). '
           + (r.get('note','')+'. ' if r.get('note') else '') +
           f'Can: 0.20 mm tinplate, height {H[rid]} mm (tallest part: {TALL[rid]}); notch 7 x 0.2 mm in the can wall at each clip; mousehole 2.0 x 1.0 mm at each SMA entry gap. '
           + COMMON.format(p=p, extra=', 1.5 mm here for the 3-6 GHz MAX2871 VCOs' if rid=='08' else ''))
    t,info=fence(name,descr,walls,origin=origin,via_pitch=p)
    open(f'{OUT}/{name}.kicad_mod','w').write(t)
    info_all[name]=dict(origin=origin,**info,height=H[rid],pitch=p)
    print(name, origin, 'vias',info['vias'],'clips',len(info['clips']))
for L,use in ((24.18,'region 03 (BPF relay bank | attenuator + preamp + AAF), vertical, between the y 1.0 and y 25.18 walls'),
              (28.55,'region 06 (LNAs | filter bank | mixer + IF), vertical, between the y 27.18 and y 55.73 walls (2 pcs)'),
              (25.68,'region 08 (LO1 | LO2), horizontal, between the x 39.32 and x 65.0 walls, at y 70.3 for the start positions')):
    name=f'ShieldFence_Wall_L{L:.2f}mm'
    p=1.5 if '08' in use else 2.0
    descr=(f'Inner shield wall (partition) of length {L} mm between wall centre lines, for {use}. Origin at the centre, wall along x (rotate 90 for a vertical wall); its ends overlap the outer ring of the region fence. '
           'Partition: separate 0.20 mm tinplate strip, height = can height - 0.2 mm, held by the clips; the can lid presses on its top edge. '
           + COMMON.format(p=p, extra=', 1.5 mm here for the 3-6 GHz MAX2871 VCOs' if p==1.5 else ''))
    t,info=fence(name,descr,[((-L/2,0),(L/2,0))],origin=(0,0),via_pitch=p)
    open(f'{OUT}/{name}.kicad_mod','w').write(t)
    info_all[name]=dict(**info,pitch=p)
    print(name,'vias',info['vias'],'clips',len(info['clips']))
open(f'{OUT}/ShieldClip_Innochips_ICSRC6508SFR.kicad_mod','w').write(CLIP_FP)
json.dump(info_all,open(os.path.join(HERE,'fences.json'),'w'),indent=1)
