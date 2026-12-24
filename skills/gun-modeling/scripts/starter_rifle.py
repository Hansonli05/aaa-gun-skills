"""STARTER, an invented long gun with a detachable magazine. It already passes the gray gate.

new_weapon.py copies this recipe under a new name. Begin by changing a good gun: first the outlines in SHAPE, then the
levels, then the details in assemble(). +X is the muzzle, +Y the side the player sees, +Z up, centimetres.
Contact places: grip x -12 to -4 below z -7.4, left palm x 18 to 29 at z -5.9, magazine around x 7, stock pad x -34,
sight line z 5.5, trigger x -2.1, charging tab x 11.2 z -.46 on the left. The bolt may travel 14.6 cm back: the slot of the
tab reaches from x 11.7 to -4, and the channel behind the port is open, so an open bolt shows a guide rod and its spring.
Move these places to fit your own hand rig before you model anything else.
"""
import shape_kit as sk

CONFIG = dict(label='STARTER', tip=(51.2, 0., -1.9))        # display name, visible muzzle position
G, P, S, R, I, B, C = 'Gunmetal', 'Parkerized', 'SteelEdge', 'BlackRubber', 'SightPaint', 'Brass', 'Copper'

# Half the width of receiver, front and stock. new_weapon.py --kind sets them
KIND = 'carbine'
W, H, K = 2.47, 2.92, 2.42
L = W-.30                                         # lower receiver

mag = sk.bent(6.94, -4.6)                         # curved magazine: mag(from, to, back, front, radius)

# ---- the levels of the side, see shape_plan.py. Check: shape_plan.py <this file>
SHAPE = dict(
    parts=[
        dict(name='receiver', surface=P, x=(-11.4, 14.0), section=[(.95, 2.0, .15), (W-.67, 1.9, .2), (W, .62, .25), (W, -3.95, .12)]),
        dict(name='lower', surface=P, y=L, edge=.12, line=[(-10.6, -3.4), (13.0, -3.4), (13.0, -7.9, .35), (2.6, -7.9, .35), (1.7, -7.15, .4), (-9.4, -7.15, .5), (-10.6, -5.6, .6)]),
        dict(name='handguard', surface=R, x=(14.1, 33.2), edge=.12, section=[(.95, 1.75, .2), (H-.8, 1.65, .2), (H, .30, .35), (H, -4.2, .5), (H-.75, -5.95, .6)]),
        dict(name='barrel', surface=G, axis=-1.9, bore=.4, rows=[(13.5, 1.25), (34.2, 1.25), (34.3, 1.15), (46.6, 1.10)]),
        dict(name='stock', surface=R, power=3.4, rows=[(-11.5, -4.9, 1.5, K-.45), (-14.5, -5.2, 1.4, K-.4), (-19, -7.6, 1.2, K-.12), (-27, -11.2, 1.1, K), (-32.6, -13.2, 1.1, K+.04)]),
        dict(name='grip', surface=R, along='Z', power=2.7, rows=[(-7.0, -9.9, -4.3, 1.45), (-9.2, -9.7, -4.6, 1.30), (-11.1, -10.0, -5.1, 1.28), (-13.2, -10.8, -6.0, 1.30), (-15.2, -11.5, -6.9, 1.34), (-16.9, -11.9, -7.5, 1.25)]),
        dict(name='magazine', surface=P, y=1.24, edge=.14, line=mag(0, 21.8, -3.84, 3.84, .2)),
        dict(name='rail', surface=G, y=1.05, line=[(-10.8, 1.8), (13.6, 1.8), (13.6, 2.95), (-10.8, 2.95)], build=False),
    ],
    levels=[
        # receiver: both ends stay proud, the field between them carries the charging slot and a deep pocket
        dict(on='receiver', what='middle field', mm=-1.5, line=[(-9.2, -3.05, .45), (3.2, -3.05, .6), (4.4, -2.35, .6), (11.9, -2.35, .45), (11.9, 2.6, .1), (-9.2, 2.6, .1)]),
        dict(on='receiver', what='charging slot', mm=-10*(W-1.36), side='L', line=sk.pill(3.85, -.46, 15.8, .96)),
        dict(on='receiver', what='ejection port', mm=-10*(W-1.17), side='R', line=sk.pill(6.6, -.55, 5.6, 2.0, .3)),
        dict(on='receiver', what='rear pocket', mm=-4.4, side='R', line=[(-8.3, -2.35, .35), (-1.2, -2.35, .35), (-.2, -1.35, .35), (-.2, .1, .35), (-8.3, .1, .35)]),
        dict(on='receiver', what='left pocket', mm=-4.4, side='L', line=[(-8.3, -2.76, .3), (-.9, -2.76, .3), (-.2, -2.1, .3), (-.2, -1.24, .3), (-8.3, -1.24, .3)]),
        dict(on='receiver', what="maker's plate", mm=-3.1, side='L', line=[(-7.9, -2.48, .12), (-1.15, -2.48, .12), (-.62, -1.98, .12), (-.62, -1.52, .12), (-7.9, -1.52, .12)]),
        dict(on='receiver', what='rear grip lines', mm=-.7, line=sk.pill(-10.95, -2.9, .2, 1.3, .08), repeat=(3, .42)),
        dict(on='receiver', what='front clamp', mm=+1.0, line=[(12.35, -3.6, .15), (13.6, -3.6, .15), (13.6, .3, .15), (12.35, .3, .15)]),
        # lower: trigger relief, ribbed magazine well with a raised mouth
        dict(on='lower', what='thumb relief', mm=-10*(L-1.76), line=[(-12, -8.2), (2.2, -8.2), (2.2, -4.1, .5), (-12, -4.1)]),
        dict(on='lower', what='trigger relief', mm=-10*(L-1.54), line=[(-8.6, -6.55, .4), (.4, -6.55, .4), (1.6, -5.6, .4), (1.6, -4.35, .4), (-8.6, -4.35, .4)]),
        dict(on='lower', what='well panel', mm=-3.2, line=[(3.5, -6.95, .4), (12.1, -6.95, .4), (12.1, -4.4, .4), (4.6, -4.4, .5), (3.5, -5.4, .5)]),
        dict(on='lower', what='well ribs', mm=-1.9, line=sk.pill(6.1, -5.7, .7, 1.75, .15), repeat=(5, 1.25)),
        dict(on='lower', what='well mouth', mm=+1.1, line=[(2.75, -7.78, .15), (12.85, -7.78, .15), (12.85, -7.3, .15), (2.75, -7.3, .15)]),
        # soft parts: vents and a panel, a slot in the stock, finger-wide lines on the grip
        dict(on='handguard', what='vents', mm=-5.0, line=sk.pill(16.4, -.75, 2.3, .8), repeat=(6, 2.9)),
        dict(on='handguard', what='side panel', mm=-1.6, line=[(15.4, -3.9, .4), (31.8, -3.9, .4), (31.8, -2.2, .4), (15.4, -2.2, .4)]),
        dict(on='handguard', what='panel lines', mm=-.9, line=sk.pill(16.3, -3.05, .3, 1.0, .1), repeat=(28, .52)),
        dict(on='grip', what='grip lines', mm=-1.15, lines=[sk.pill(-7.1-.05*k-.0075*k*k, -8.3-.5*k, 2.0, .24, .1) for k in range(1, 14)]),
        dict(on='stock', what='side slot', mm=-4.0, line=[(-27.5, -5.2, .7), (-18.5, -3.6, .7), (-18.5, -1.8, .7), (-27.5, -1.8, .7)]),
        dict(on='magazine', what='pressed ribs', mm=-1.3, lines=[mag(5.2, 20.6, u-.36, u+.36, .25) for u in (-2.5, -1.0, .5, 2.0)]),
    ],
    clear=[dict(what='left glove in the inspection', box=(0, 11.8, -6.5, 1.5), y=W+.03), dict(what='right thumb', box=(-9.2, -3.5, -7.1, -5.0), y=1.80)],
)

# ---- small pressed marks. Five or more on the player's side, letters at least .15 cm high. Invented text only, no real brands
MARKS = [
    {'text': 'STUDIO STARTER', 'part': 'receiver', 'side': 'left', 'center': (-5.45, -2.0), 'width': 2.9, 'style': 'engrave'},
    {'text': ['CAL 7.62', 'SEMI AUTO'], 'part': 'receiver', 'side': 'left', 'center': (-2.7, -2.0), 'width': 1.5, 'style': 'engrave'},
    {'text': 'ST 20417', 'part': 'receiver', 'side': 'left', 'center': (-5.5, -3.5), 'width': 2.4, 'style': 'engrave'},
    {'text': 'LOT 3', 'part': 'receiver', 'side': 'left', 'center': (8.9, -3.2), 'width': 1.2, 'style': 'engrave'},
    {'text': 'S', 'part': 'lower', 'side': 'left', 'center': (-5.3, -4.75), 'width': .24, 'style': 'engrave'},
    {'text': 'F', 'part': 'lower', 'side': 'left', 'center': (-2.6, -4.75), 'width': .22, 'style': 'engrave'},
]


# ---- the surface, read by finish.py. parts gives a part another look, such as Sand, Wood or one of your own
FINISH = dict(wear=.12, grime=.35, parts=dict(handguard='Sand', grip='Sand', stock='Sand'))


def assemble(arm, api):
    # Cuts that the side view does not show: the channel behind the port, in which the bolt runs, and the magazine opening
    chamber = sk.plate([(-1.35, -1.85, .1), (1.15, -1.85, .1), (1.15, .65, .1), (-1.35, .65, .1)], -11.1, 11.3, 0., 'X')
    hole = [(2.98, -1.30, .15), (10.95, -1.30, .15), (10.95, 1.30, .15), (2.98, 1.30, .15)]     # the magazine is 1.2 wide on each side
    box = sk.plate([(3.5, -.95, .15), (10.4, -.95, .15), (10.4, .95, .15), (3.5, .95, .15)], -6.2, -3.5, .05, 'Z')
    gun = sk.Kit(arm, api, 'Starter')
    made = sk.forms(SHAPE, receiver=[chamber], lower=[sk.through(hole, -9.5, -4.4, 'Z')], magazine=[box])

    def planned(name, *extra, part=None, **how):
        surface, forms = made[name]
        gun.put(part or name.capitalize(), surface, *forms, *extra, **how)

    # ---- receiver group. Screws and pins sit on the levels of the plan
    both = lambda make: [make(1), make(-1)]
    planned('receiver')
    planned('lower', sk.well(hole, -8.12, -7.6, .3, .06))
    gun.put('Pins', S, *both(lambda s: [sk.screw(-10.3, -.9, W, .32, s), sk.screw(12.98, -.6, W+.1, .27, s, .07), sk.screw(12.98, -2.9, W+.1, .27, s, .07, 'slot'),
                                        sk.pin(-7.3, -5.95, 1.54, .27, s), sk.pin(.6, -5.0, 1.54, .22, s), sk.pin(2.75, -4.6, L, .26, s)]),
            sk.screw(-7.5, -2.0, W-.31, .15, 1, .05), sk.screw(-1.1, -1.95, W-.31, .15, 1, .05))
    gun.put('Rail', G, sk.rail(-10.8, 2.95, 24, 1.02, 1.8), sk.rail(15.0, 2.95, 17, 1.02, 1.6))
    # ---- moving parts: bolt and charging tab, selector, magazine catch, trigger
    gun.put('Bolt', S, sk.mill(sk.plate([(-1.2, -1.6, .2), (1.05, -1.6, .2), (1.05, .45, .3), (-1.2, .45, .3)], 3.5, 11.0, .05, 'X'), sk.step([(6.8, -.9, .12), (10.4, -.9, .12), (10.4, -.3, .12), (6.8, -.3, .12)], 1.2, 1.02, -1),
                             sk.step(sk.pill(5.2, -.6, 2.2, .7), 1.2, 1.08, -1), name='bolt'), bone='bolt')
    gun.put('Spring', S, sk.turned([(-4.4, .15), (11.25, .15)], at=(0., -.6, -1.2), n=16), sk.repeat(sk.turned([(-4.3, .36), (-4.12, .36)], at=(0., -.6, -1.2), bore=.24, n=20, edge=.05), 33, .47))
    gun.put('Handle', S, sk.turned([(1.0, .40), (2.35, .40), (2.6, .46), (3.0, .62), (3.8, .74, .12), (4.2, .62, .15)], axis='Y', at=(11.16, 0., -.46), n=32), bone='bolt')
    gun.put('Selector', G, *both(lambda s: [sk.turned([(s*1.5, .55), (s*1.98, .55), (s*2.05, .40)], axis='Y', at=(-4.16, 0., -5.35), n=30),
                                            sk.raised(sk.pill(-3.5, -5.35, 2.0, .5, .2), 1.8, 2.10, s)]), bone='fire_select')
    gun.put('Catch', G, *both(lambda s: [sk.raised(sk.pill(2.35, -6.35, 1.0, 1.1, .2), 1.6, L+.2, s), sk.ribs(2.05, -6.35, .12, .7, 3, .28, L+.2, L+.25, s)]), bone='mag_release')
    gun.put('Trigger', G, sk.sweep(sk.curve([(-1.75, -6.9), (-1.9, -8.0), (-2.05, -9.0), (-1.75, -9.9), (-1.2, -10.5)]), .34, [.62]*7+[.5]*18, .12), bone='trigger')
    gun.put('Guard', P, sk.sweep(sk.curve([(1.75, -7.0), (1.75, -9.6), (1.45, -11.0), (.3, -11.75), (-2.0, -11.85), (-4.0, -11.75), (-5.2, -11.3)]), .62, .32, .08))
    # ---- magazine: the body of the plan, floor plate, feed lips and the first rounds, all with a spare
    pair = dict(bone='mag', spare='mag_spare')
    planned('magazine', sk.plate(mag(21.4, 22.5, -4.05, 4.05, .25), -1.40, 1.40, .1), **pair)
    brass, tips = sk.rounds(6.9, -4.45, r=.44)
    gun.put('Rounds', B, *brass, **pair); gun.put('Rounds', C, *tips, **pair)
    # ---- barrel, muzzle device, gas block
    planned('barrel')
    gun.put('Barrel', P, sk.plate([(33.9, -2.95, .2), (36.4, -2.95, .2), (36.4, -.6, .5), (33.9, -.2, .5)], -1.45, 1.45, .12))
    gun.put('Muzzle', G, sk.mill(sk.turned([(46.4, 1.25), (47.0, 1.5), (51.2, 1.5, .08)], -1.9, bore=.55), sk.repeat(sk.through(sk.pill(48.0, -1.9, .8, .7, .2)), 3, 1.15), name='muzzle'))
    # ---- soft parts
    planned('handguard'); planned('grip'); planned('stock')
    gun.put('Pad', R, sk.limb([(-32.5, -13.3, 1.2, K+.09), (-34.0, -13.4, 1.2, K+.09)], 3.4, cap=.3), sk.repeat(sk.limb([(-32.9, -13.42, 1.32, K+.18), (-33.15, -13.42, 1.32, K+.18)], 3.4, cap=.05), 2, -.55))
    # ---- sights: ring behind, dot on a post between two ears in front. Both on z 5.5
    gun.put('Rear', G, sk.plate([(-7.2, 2.6, .1), (-3.8, 2.6, .1), (-3.8, 3.4, .25), (-7.2, 3.4, .25)], -1.12, 1.12, .08),
            sk.plate([(-.42, 3.2, .1), (.42, 3.2, .1), (.32, 4.85, .1), (-.32, 4.85, .1)], -6.4, -5.6, .06, 'X'), sk.turned([(-6.3, .80), (-5.7, .80)], 5.5, bore=.60, n=44, edge=.05))
    gun.put('Front', G, sk.plate([(29.6, 2.6, .1), (32.0, 2.6, .1), (31.6, 3.5, .2), (30.0, 3.5, .2)], -1.05, 1.05, .08), sk.turned([(3.3, .17), (5.66, .17, .05)], axis='Z', at=(30.8, 0., 0.), n=20),
            *both(lambda s: sk.plate([(s*.62, 3.2, .05), (s*.92, 3.2, .05), (s*1.02, 5.2, .3), (s*.80, 6.1, .1), (s*.66, 6.0, .1), (s*.76, 5.1, .3)], 30.2, 31.4, .05, 'X')))
    gun.put('Front', I, sk.turned([(30.61, .105, .02), (30.75, .105, 0.)], 5.5, n=24))
