"""Render original course-fixture product illustrations from explicit catalogue recipes.

Requires Pillow with WebP support. Run directly to rebuild sample-images.
"""
import argparse
import hashlib
import math
import random
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
SIZE = 448
SCALE = SIZE / 320

SETS = [
    "tee shirt cardigan coat jeans shorts skirt fleece tank hoodie longtee scarf cargo pajamas active halfzip",
    "tote backpack pouch crossbody slipper shoe-pouch coin laptop drawstring glasses shoe-box satchel shopper check-tote travelpack cardcase",
    "food:oats food:crackers food:haw food:strawberry food:corn food:sesame food:rice-cakes food:noodles food:yam food:lotus food:corn-cake food:seeds food:porridge food:mushroom food:mango food:toast",
    "drink:oolong drink:yuzu drink:apple drink:soy drink:oat drink:green drink:black drink:coconut drink:plum drink:barley drink:soda drink:grape drink:orange drink:darkplum drink:chia drink:lemon",
    "clinic:tablet clinic:granules clinic:capsule clinic:ointment clinic:solution clinic:lozenge clinic:patch clinic:dropper clinic:oral clinic:nasal clinic:powder clinic:cream clinic:gel clinic:syrup clinic:lotion clinic:effervescent",
    "basket cablebox organizer laundry bathtray crate underbed doorpockets drawers fileholder toolbox coat-rack dish bedroll foldbasket shelf",
    "lunchbox spice carafe thermos measure coldpitcher tureen bowl weaning milkmeasure dutch steamer teacan spoonset filterpitcher icebox",
    "journal spiral tape marker ruler envelope pencilcase sticky binder tabs cards ringbinder pencup sketch refills stickers",
    "blocks chess puppet puzzle track animals sand memory marble beads cards-game picture-puzzle paint model-car letters fishing",
    "cable:usb cable:powerstrip cable:aux cable:ethernet cable:display cable:braid cable:magnetic cable:optical cable:strap cable:adapter cable:power cable:keyboard cable:speaker cable:printer cable:network cable:mouse",
    "headband towel cutlerybag sleeves armband mat drybag resistance rope grip hat wristband gripring bootbag gaiters carabiner",
    "bracelet butterfly brooch bow dangle enamel corsage keyring scrunchie comb necklace flower-ring scarf-ring wristrope locket clayclip",
]
PLUS = (
    "raincoat climbing-shoe dryingrack trough pump castor parchment plug bookstand softbox cutlerypot compress doorseal sachet litterstep mirror jar watch snowboard-hook squeegee wirecover solder-refill potgrip labelbox benchcover folio dehumidifier machinebase wirebasket stairbar "
    "food:oatcookie drink:fermented food:bun food:dumpling tea-box sieve train ship magnetic-route chain hoop gem-ring sketch ringbinder pen displaycard waterspout thermalcover brushbag suitcase armrest duster frame kettle-filter placemat tube cableclip raincover embroidery car-organizer headphone-hook steamer-rack grommet pedestal petbox blockcart mesh-rack fan toolbox paperroll dustsheet shims scratcher tea-box sponge labelset brassclip mounting-beads castor trolley - trolley brassadapter labelrail"
).split()
RECIPES = {
    "SIM-TOTE-1": "crate", "SIM-TOTE-4": "foldbasket", "SIM-ROLL-1": "castor", "SIM-RACK-1": "shelf",
    "SIM-LAMP-1": "lamp", "SIM-BAG-1": "travelpack", "SIM-CHAIR-1": "chair", "SIM-SHOE-1": "sneaker",
    "SIM-FILTER-1": "filter", "SIM-FILTER-2": "filterpitcher",
}
for index, recipes in enumerate(SETS, 1):
    RECIPES.update({f"SET-{index:02d}-{number:02d}": recipe for number, recipe in enumerate(recipes.split(), 1)})
RECIPES.update({f"SIM-PLUS-{number:03d}": recipe for number, recipe in enumerate(PLUS, 1) if recipe != "-"})

PALETTES = (
    ("#9b83a8", "#d3bed8", "#eee6ef"), ("#77919c", "#b6cbd1", "#e6eff0"),
    ("#869b7f", "#c7d2b5", "#ecf0e5"), ("#c88d78", "#e7c1a9", "#f7eee6"),
    ("#bc985c", "#e9ce9b", "#f6f0e0"), ("#64667e", "#b1aec2", "#ebe8ed"),
    ("#b27885", "#dcb0b5", "#f6e8e9"), ("#507d77", "#9fbdb1", "#e5f0ec"),
    ("#627a99", "#aabfd9", "#e7edf4"),
)
INK = ImageColor.getrgb("#2a3037")
WHITE = ImageColor.getrgb("#fcfaf4")
METAL = ImageColor.getrgb("#939ba3")


def mix(left, right, ratio):
    return tuple(round(a + (b - a) * ratio) for a, b in zip(left, right))


@lru_cache(maxsize=len(PALETTES))
def backdrop(color):
    rng = random.Random(18)
    scene = Image.new("RGB", (SIZE, SIZE))
    pixels = scene.load()
    for y in range(SIZE):
        for x in range(SIZE):
            light = max(0, .66 - math.hypot(x / SIZE - .33, y / SIZE - .24) * .7)
            hue = mix(color, WHITE, light)
            noise = rng.choice((-1, 0, 0, 0, 1))
            pixels[x, y] = tuple(min(255, max(0, v + noise)) for v in hue)
    return scene


class Studio:
    def __init__(self, identifier):
        self.rng = random.Random(int.from_bytes(hashlib.sha256(identifier.encode()).digest()[:8], "big"))
        palette = self.rng.choice(PALETTES)
        self.c, self.pale, self.bg = map(ImageColor.getrgb, palette)
        tone = self.rng.uniform(-.09,.12)
        self.c = mix(self.c, WHITE if tone >= 0 else INK, abs(tone))
        self.angle = self.rng.uniform(-2.5,2.5)
        self.dark = mix(self.c, INK, .42)
        self.light = mix(self.c, WHITE, .35)
        self.scene = backdrop(self.bg).copy()
        self.item = Image.new("RGBA", (SIZE, SIZE))
        self.draw = ImageDraw.Draw(self.item)

    @staticmethod
    def points(points):
        return [(round(x * SCALE), round(y * SCALE)) for x, y in points]

    @staticmethod
    def bounds(box):
        return tuple(round(v * SCALE) for v in box)

    def poly(self, points, color=None):
        self.draw.polygon(self.points(points), fill=color or self.c)

    def line(self, points, color=None, width=1):
        self.draw.line(self.points(points), fill=color or self.dark, width=max(1, round(width * SCALE)))

    def rect(self, box, color=None, radius=0):
        x, y, x2, y2 = box
        color = color or self.c
        if not radius:
            self.draw.rectangle(self.bounds(box), fill=color)
            return
        r = min(radius, (x2 - x) / 2, (y2 - y) / 2)
        self.rect((x + r, y, x2 - r, y2), color)
        self.rect((x, y + r, x2, y2 - r), color)
        for a in (x, x2 - 2 * r):
            for b in (y, y2 - 2 * r):
                self.oval((a, b, a + 2 * r, b + 2 * r), color)

    def oval(self, box, color=None):
        self.draw.ellipse(self.bounds(box), fill=color or self.c)

    def arc(self, box, start, end, color=None, width=1):
        x, y, x2, y2 = box
        points = []
        for step in range(85):
            angle = math.radians(start + (end - start) * step / 84)
            points.append(((x+x2)/2 + (x2-x)/2 * math.cos(angle), (y+y2)/2 + (y2-y)/2 * math.sin(angle)))
        self.line(points, color, width)

    def ring(self, box, color=None, width=4):
        self.arc(box, 0, 360, color, width)

    def curve(self, anchors, color=None, width=1):
        points = [anchors[0]]
        for start, a, b, end in zip(anchors[::3], anchors[1::3], anchors[2::3], anchors[3::3]):
            for step in range(1, 29):
                t = step / 28
                u = 1 - t
                points.append(tuple(u**3*p + 3*u*u*t*q + 3*u*t*t*r + t**3*s for p, q, r, s in zip(start, a, b, end)))
        self.line(points, color, width)

    def cube(self, x, y, w, h, depth=31, color=None, top=None):
        c = color or self.c
        dx, dy = depth, round(depth * .58)
        self.poly([(x,y), (x+w,y), (x+w+dx,y-dy), (x+dx,y-dy)], top or mix(c, WHITE, .47))
        self.poly([(x+w,y), (x+w+dx,y-dy), (x+w+dx,y+h-dy), (x+w,y+h)], mix(c, INK, .27))
        self.poly([(x,y), (x+w,y), (x+w,y+h), (x,y+h)], c)
        self.line([(x,y), (x+w,y), (x+w+dx,y-dy)], mix(c, WHITE, .62), 1.5)

    def drum(self, x, y, w, h, c=None, depth=26, lid=None):
        c = c or self.c
        self.oval((x,y+h-depth/2,x+w,y+h+depth/2), mix(c, INK, .19))
        self.rect((x,y,x+w,y+h), c)
        for step in range(round(w)):
            color = mix(c, WHITE, max(0, .27 - abs(step / w - .21) * .9))
            color = mix(color, INK, max(0, (step / w - .7) * .55))
            self.line([(x+step,y),(x+step,y+h)], color, 1.25)
        self.oval((x,y-depth/2,x+w,y+depth/2), lid or mix(c, WHITE, .44))
        self.arc((x,y-depth/2,x+w,y+depth/2), 15, 168, mix(c, WHITE, .67), 1.4)

    def final(self):
        self.item = self.item.rotate(self.angle, Image.BICUBIC)
        alpha = self.item.getchannel("A")
        left, upper, right, lower = alpha.getbbox()
        shadow = Image.new("L", self.scene.size)
        mask = ImageDraw.Draw(shadow)
        baseline = min(SIZE - 50, lower + 4)
        mask.ellipse((left+8,baseline-18,right+20,baseline+15), fill=76)
        shadow = shadow.filter(ImageFilter.GaussianBlur(13))
        self.scene.paste(mix(self.bg, INK, .47), (0, 0, SIZE, SIZE), shadow)
        self.scene.paste(self.item, (0, 0), alpha)
        return self.scene


def apparel(s, kind):
    c, dark, light = s.c, s.dark, s.light
    if kind in ("jeans", "shorts", "cargo"):
        hem = 195 if kind == "shorts" else 265
        waist = 74
        s.poly([(104,waist),(215,waist),(222,110),(237,hem),(173,hem),(160,139),(143,hem),(83,hem),(98,110)])
        s.poly([(160,139),(167,113),(215,waist),(222,110),(237,hem),(226,hem),(197,120),(174,137)])
        s.rect((104,waist,215,waist+13), dark, 2)
        s.oval((156,76,164,84), light)
        for x in (109,193):
            s.curve([(x,90),(x,108),(x+14,112),(x+24,112)], dark, 2)
        s.line([(160,89),(162,117),(156,125)], dark, 2)
        for x in (91,176):
            s.line([(x,hem-7),(x+50,hem-7)], light, 1.2)
            if kind == "cargo":
                s.rect((x+2,155,x+43,187), dark, 3)
                s.rect((x+2,150,x+43,162), light, 2)
        return
    if kind == "skirt":
        s.poly([(114,78),(205,78),(254,236),(68,236)])
        s.rect((111,73,209,89), dark, 4)
        for x in range(80,255,19):
            top = 160 + (x - 160) * .48
            s.poly([(top,89),(top+4,89),(x+10,237),(x,237)], mix(c,dark,.64))
            s.line([(top+5,92),(x+11,234)], light, 2)
        return
    if kind == "scarf":
        s.curve([(93,243),(93,178),(206,167),(206,104),(206,45),(109,52),(109,109),(109,155),(201,189),(223,250)], dark, 43)
        s.curve([(92,239),(92,178),(203,166),(203,104),(203,45),(106,52),(106,109),(106,155),(198,188),(220,246)], c, 39)
        for dx in range(-14,19,6):
            s.line([(93+dx,244),(91+dx,258)], light, 2)
            s.line([(223+dx,246),(227+dx,259)], light, 2)
        return
    long = kind not in ("tee", "active", "tank", "pajamas")
    hood = kind in ("hoodie", "raincoat", "fleece")
    open_front = kind in ("coat", "hoodie", "raincoat", "shirt", "cardigan", "pajamas")
    bottom = 240 if kind in ("coat", "raincoat") else 222
    if kind == "pajamas":
        s.poly([(165,103),(229,101),(241,251),(210,256),(197,169),(193,253),(163,249)], light)
    if hood:
        s.oval((119,52,199,125), dark)
        s.oval((124,51,194,114), c)
        s.curve([(130,88),(133,53),(185,56),(189,88)], light, 2)
    if kind == "tank":
        s.poly([(115,72),(137,72),(141,94),(155,107),(168,102),(180,72),(202,72),(207,110),(214,149),(213,bottom),(104,bottom),(106,144),(112,109)])
    else:
        top = [(132,79),(114,81),(89,96),(59,199),(87,210),(107,149),(105,bottom),(213,bottom),(211,150),(234,210),(260,198),(230,96),(205,81),(185,79)] if long else [(132,79),(106,81),(52,116),(76,151),(103,141),(105,bottom),(213,bottom),(214,141),(242,152),(267,116),(211,81),(185,79)]
        s.poly(top)
        left, right = top[3:6], top[-6:-3]
        s.line(left, dark, 1.5)
        s.line(right, dark, 1.5)
        s.curve([(132,80),(138,107),(177,107),(185,80)], dark, 4)
        s.curve([(135,81),(145,100),(174,100),(182,81)], light, 1.2)
    s.line([(110,bottom-6),(210,bottom-6)], light, 1.6)
    if open_front or kind == "halfzip":
        s.line([(160,103),(160,bottom if open_front else 138)], dark, 2)
        if kind in ("shirt", "cardigan", "coat", "pajamas"):
            s.poly([(131,79),(155,100),(143,115),(125,87)], light)
            s.poly([(184,79),(163,102),(174,115),(191,87)], light)
            for y in range(116,bottom-5,22):
                s.oval((163,y,168,y+5), light)
    if kind in ("coat", "raincoat", "hoodie", "fleece", "shirt"):
        s.line([(119,176),(141,167),(143,189),(120,190),(119,176)], dark, 1.6)
    if kind in ("tank", "cardigan", "fleece"):
        for x in range(114,212,7):
            s.line([(x,121),(x,216)], mix(c,dark,.22), 1)
    if kind in ("hoodie", "raincoat"):
        s.line([(148,100),(147,132)], light, 2)
        s.line([(170,100),(172,142)], light, 2)


def shoe(s, kind):
    c = s.c
    y = 10 if kind == "sneaker" else 0
    if kind == "slipper":
        s.oval((60,159,245,225), s.dark)
        s.oval((62,145,245,217), c)
        s.oval((71,155,152,206), s.light)
        s.oval((136,131,248,209), s.pale)
        s.arc((137,133,249,210), 93, 209, s.dark, 3)
        return
    s.poly([(48,194),(49,164),(64,127-y),(83,131),(101,154),(127,156),(145,136),(159,141),(185,173),(220,178),(251,183),(268,198),(269,213),(79,223),(53,217)])
    s.poly([(47,196),(83,207),(207,200),(264,201),(274,198),(270,217),(239,225),(78,233),(49,221)], s.dark)
    s.poly([(51,197),(80,209),(209,204),(268,201),(272,207),(232,216),(82,221),(49,212)], s.pale)
    s.poly([(64,129-y),(81,133),(100,156),(128,158),(100,171),(61,153)], s.dark)
    s.curve([(57,184),(87,173),(111,181),(127,185),(171,202),(183,175),(199,177),(233,182),(255,178),(268,197)], s.light, 3)
    for i in range(4):
        x = 128 + i*12
        s.line([(x,159+i*4),(x+21,151+i*5)], WHITE if kind == "sneaker" else s.dark, 3)
    if kind == "climbing-shoe":
        s.poly([(102,153),(112,145),(167,153),(175,165),(121,174)], s.dark)
        s.rect((134,156,155,165), s.pale, 2)


def bags(s, kind):
    p, d, c = s.pale, s.dark, s.c
    if kind in ("backpack", "travelpack", "armband", "drybag", "drawstring", "laundry", "bootbag"):
        broad = kind != "armband"
        x, x2 = (97,228) if broad else (118,202)
        top, bottom = (86,236) if broad else (99,224)
        if kind in ("backpack", "travelpack"):
            s.curve([(140,92),(138,58),(181,57),(183,92)], d, 8)
            s.curve([(201,88),(254,96),(254,133),(237,215)], d, 12)
        s.rect((x+6,top+3,x2+7,bottom+6),d,26)
        s.rect((x,top,x2,bottom),c,27)
        s.curve([(x+13,top+29),(x+24,top+6),(x2-27,top+6),(x2-14,top+23)],s.light,3)
        if kind in ("drawstring", "laundry","drybag"):
            s.rect((x+2,top-2,x2-2,top+17),p,8)
            s.curve([(x+12,top+6),(x-15,top+11),(x-23,182),(x,216)],d,3)
            s.curve([(x2-8,top+6),(x2+24,top+23),(x2+19,185),(x2,217)],d,3)
        else:
            s.rect((x+14,top+69,x2-14,bottom-16),p,11)
            s.line([(x+19,top+80),(x2-19,top+80)],d,3)
            s.rect((x2-28,top+82,x2-23,top+94),d,2)
        if kind == "travelpack":
            s.rect((x+13,top+13,x2-13,top+42),p,5)
            for xx in (x+23,x2-30):
                s.rect((xx,top+40,xx+8,bottom-12),d,2)
        if kind == "armband":
            s.rect((50,137,130,187),d,11)
            s.rect((127,111,192,211),p,9)
            s.rect((135,121,184,197),mix(d,INK,.46),6)
        return
    if kind in ("tote", "check-tote", "shopper", "crossbody", "satchel", "suitcase"):
        x,y,x2,y2 = (86,121,226,230)
        if kind == "suitcase":
            x,y,x2,y2 = (97,88,220,239)
            s.rect((131,62,179,99),d,5)
            s.rect((139,68,171,92),s.bg,3)
            for xx in (104,201):
                s.oval((xx,228,xx+19,248),INK)
        elif kind in ("crossbody","satchel"):
            s.curve([(88,164),(43,4),(255,18),(230,152)], d, 8)
            y += 24
            if kind == "crossbody":
                x += 20
                x2 -= 20
        else:
            s.curve([(118,130),(108,41),(174,56),(172,133)],d,8)
            s.curve([(138,131),(126,43),(193,48),(193,125)],s.light,8)
        s.rect((x+7,y+2,x2+9,y2+4),d,12)
        s.rect((x,y,x2,y2),c,12)
        if kind in ("crossbody","satchel"):
            s.rect((x+1,y,x2-1,y+43),p,10)
            s.rect((152,y+33,165,y+56),d,4)
        else:
            s.line([(x+9,y+13),(x2-12,y+13)],s.light,2)
        if kind == "check-tote":
            for xx in range(x+12,x2-7,17):
                s.line([(xx,y+15),(xx,y2-10)],p,6)
            for yy in range(y+21,y2-6,17):
                s.line([(x+4,yy),(x2-4,yy)],s.light,6)
        if kind == "suitcase":
            for xx in range(108,216,16):
                s.line([(xx,y+18),(xx,y2-14)],s.light,2)
        return
    square = kind in ("laptop","cardcase","folio","shoe-box","shoe-pouch")
    x,y,x2,y2 = (77,107,240,225) if square else (79,130,236,212)
    if kind in ("coin","brushbag"):
        x,y,x2,y2 = (105,121,214,216)
    if kind in ("pencilcase","cutlerybag","glasses"):
        x,y,x2,y2 = (62,137,253,197)
    radius = 30 if kind == "glasses" else (10 if square else 17)
    s.rect((x+6,y+9,x2+7,y2+7),d,radius)
    s.rect((x,y,x2,y2),c,radius)
    s.line([(x+15,y+13),(x2-15,y+13)],p,3)
    s.rect((x2-25,y+13,x2-19,y+28),d,2)
    if kind in ("cardcase","folio"):
        s.rect((x+12,y-13,x2-14,y+27),WHITE,4)
        s.rect((x+5,y+23,x2-6,y2-5),c,5)
        s.line([(x+8,y+50),(x2-7,y+50)],p,2)
    if kind == "shoe-box":
        s.oval((131,y+53,184,y+66),d)
    if kind == "shopper":
        s.rect((x+50,y2-30,x+99,y2-10),d,6)
    if kind in ("pouch","shoe-pouch","laptop","brushbag"):
        s.line([(x+10,y2-12),(x2-11,y2-12)],s.light,1)


FOOD_TONES = dict(oats="#b28758", crackers="#d6ac6b", haw="#b55a59", strawberry="#c64f5e",
                  corn="#d5a449", sesame="#554650", yam="#9280a1", lotus="#d6be9d",
                  seeds="#718b67", mushroom="#af9679", mango="#d4a34d", toast="#bf8a61",
                  oatcookie="#ac784c", bun="#ca8850", dumpling="#a2aa6c")
DRINK_TONES = dict(oolong="#b48455", yuzu="#d0ae69", apple="#c48655", soy="#c7ab8e",
                   oat="#bda38d", green="#8a9a69", black="#98644c", coconut="#c9c0a6",
                   plum="#94a56d", barley="#ac875d", soda="#9cacc9", grape="#956489",
                   orange="#da965b", darkplum="#8f6278", chia="#af8d91", lemon="#caaa55",
                   fermented="#c2af8e")


def food(s, kind):
    c = ImageColor.getrgb(FOOD_TONES.get(kind, "#cb9e72"))
    p = mix(c, WHITE, .55)
    s.poly([(68,66),(174,66),(185,80),(181,222),(64,222),(59,81)], p)
    s.poly([(64,112),(181,112),(181,218),(65,218)], c)
    for y in (73,79,213):
        s.line([(67,y),(176,y)], mix(c, INK, .25), 1)
    s.oval((81,115,163,194), mix(c, WHITE, .7))
    for x,y in [(105,137),(130,148),(117,168),(137,175)]:
        s.line([(x-9,y+9),(x+8,y-8)], c, 2)
        s.oval((x-5,y-6,x+8,y+1), c)
    s.oval((122,175,275,246), mix(c, INK, .23))
    s.oval((121,168,275,237), WHITE)
    s.oval((134,177,261,225), mix(c, WHITE, .68))
    for i in range(9):
        ang = i * 2.4
        radius = math.sqrt(i) * 14
        x = 196 + math.cos(ang)*radius
        y = 201 + math.sin(ang)*radius*.42
        if kind in ("oats","seeds","sesame","porridge"):
            for j in range(6):
                u = x+s.rng.randrange(-12,13)
                v = y+s.rng.randrange(-6,7)
                s.oval((u-3,v-2,u+4,v+2),mix(c,WHITE,s.rng.random()*.28))
        elif kind in ("strawberry","mango","yam","mushroom","dumpling","corn"):
            s.poly([(x-9,y-10),(x+6,y-11),(x+12,y-3),(x+3,y+9),(x-6,y+4)],c)
            s.line([(x-9,y-6),(x+6,y-7)],p,1.5)
        elif kind in ("crackers","haw","toast","lotus"):
            s.rect((x-11,y-9,x+12,y+8),c,3)
            s.rect((x-12,y-11,x+10,y+5),mix(c,WHITE,.19),3)
            for dx in (-6,0,6):
                s.oval((x+dx,y-3,x+dx+1,y-2),s.dark)
        elif kind == "noodles":
            s.curve([(x-13,y),(x-4,y-24),(x+1,y+20),(x+12,y-5)],p,3)
        else:
            s.oval((x-11,y-9,x+12,y+9),mix(c,INK,.15))
            s.oval((x-11,y-12,x+12,y+6),mix(c,WHITE,.18))
            s.arc((x-9,y-10,x+10,y+5),189,308,p,1)


def drink(s, kind):
    c = ImageColor.getrgb(DRINK_TONES[kind])
    p = mix(c, WHITE, .65)
    if kind in ("soy","oat","coconut","fermented"):
        s.cube(86,94,103,137,37,p)
        s.poly([(86,94),(102,66),(222,66),(189,94)],mix(p,WHITE,.4))
        s.rect((102,61,218,69),p,2)
        s.poly([(94,116),(181,116),(181,216),(94,216)],c)
        s.oval((111,132,167,188),p)
        for x,y in [(126,147),(146,159),(133,172)]:
            s.oval((x-5,y-6,x+8,y+3),c)
    elif kind in ("yuzu","soda","orange"):
        s.drum(86,84,103,136,c,22,METAL)
        s.ring((133,77,149,87),mix(METAL,INK,.25),2)
        s.rect((101,119,175,192),p,10)
        for i in range(12):
            x = s.rng.randint(110,167)
            y = s.rng.randint(122,181)
            r = s.rng.randint(2,5)
            s.ring((x,y,x+r,y+r),c,1.4)
    else:
        s.rect((113,58,167,96),s.dark,8)
        s.poly([(114,83),(168,83),(190,106),(191,221),(87,221),(87,107)],c)
        s.rect((89,217,191,229),mix(c,INK,.17),7)
        s.rect((94,122,183,195),p,8)
        s.line([(100,111),(100,212)],mix(c,WHITE,.38),4)
        s.oval((123,141,158,175),c)
        s.arc((126,145,156,172),220,341,p,2)
        s.line([(124,174),(155,146)],p,1.6)
    s.oval((172,218,255,246),mix(c,INK,.25))
    s.poly([(164,169),(259,169),(251,229),(173,229)],mix(c,WHITE,.27))
    s.oval((164,159,259,178),p)
    s.oval((168,163,255,176),c)
    s.arc((164,159,259,178),3,174,WHITE,2)
    s.line([(173,180),(181,225)],p,3)
    s.line([(251,179),(245,224)],p,2)
    if kind in ("lemon","yuzu","orange","apple","plum","darkplum","grape"):
        s.oval((217,220,263,259),c)
        s.oval((221,221,267,254),p)
        s.ring((224,223,264,251),c,2)
        for angle in range(0,360,60):
            s.line([(244,237),(244+16*math.cos(math.radians(angle)),237+11*math.sin(math.radians(angle)))],c,1.4)


def clinical(s, kind):
    pale = mix(s.pale, WHITE, .52)
    s.cube(71,91,102,130,31,pale)
    s.rect((78,172,167,197),s.pale,2)
    s.line([(82,110),(155,110)],s.light,2)
    s.line([(82,118),(138,118)],s.light,2)
    if kind in ("tablet","capsule","lozenge"):
        s.rect((139,129,244,233), METAL, 10)
        for y in (140,167,194):
            for x in (151,192):
                s.rect((x,y,x+39,y+25),pale,5)
                if kind == "capsule":
                    s.rect((x+5,y+7,x+33,y+17),s.dark,5)
                    s.rect((x+5,y+7,x+21,y+17),s.c,5)
                else:
                    s.oval((x+12,y+4,x+27,y+20),s.c)
                    if kind == "tablet":
                        s.line([(x+15,y+15),(x+24,y+9)],pale,1)
    elif kind in ("ointment","cream","gel"):
        s.poly([(153,122),(243,122),(225,215),(173,215)], pale)
        s.poly([(221,123),(243,122),(225,215),(210,215)],s.pale)
        s.rect((173,211,224,232),s.dark,4)
        s.poly([(164,159),(235,159),(231,176),(167,176)],s.c)
        s.line([(155,126),(242,126)],s.dark,2)
    elif kind in ("granules","patch","powder"):
        s.cube(163,128,74,101,15,pale)
        s.rect((167,135,234,145),s.pale,2)
        s.rect((177,160,222,188),s.c,4)
        if kind == "patch":
            s.rect((188,191,248,228),WHITE,5)
            s.rect((202,199,235,221),s.pale,4)
        else:
            for i in range(14):
                x=s.rng.randrange(182,222)
                y=s.rng.randrange(198,220)
                s.oval((x,y,x+3,y+2),s.c)
    elif kind == "effervescent":
        s.drum(175,108,61,113,pale,20,s.c)
        s.drum(173,98,65,13,s.c,18,s.pale)
    else:
        width = 52 if kind in ("oral","nasal","dropper") else 72
        x = 200-width/2
        s.drum(x,151,width,67,pale if kind in ("solution","lotion") else s.c,19,s.light)
        s.rect((x+4,172,x+width-4,202),pale,3)
        s.rect((185,131,216,151),s.dark,5)
        if kind in ("nasal","dropper"):
            s.rect((191,110,210,139),s.light,8)
        if kind == "oral":
            s.rect((192,115,230,129),s.light,4)
            s.rect((227,111,239,127),s.dark,3)


def storage(s, kind):
    c,p,d = s.c,s.pale,s.dark
    if kind in ("shelf","dryingrack","mesh-rack","fileholder","trolley","blockcart","steamer-rack","chair","coat-rack"):
        if kind == "coat-rack":
            s.rect((145,73,162,231),d,7)
            s.cube(101,230,89,14,23,c)
            for y,dx in [(90,44),(112,-40),(134,56),(155,-43)]:
                s.curve([(153,y+14),(153+dx*.7,y+13),(153+dx,y+9),(153+dx,y-9)],c,9)
            return
        if kind == "chair":
            s.rect((112,55,213,155),d,21)
            s.rect((120,62,205,151),c,15)
            for y in range(70,150,7):
                s.line([(127,y),(197,y)],s.light,1)
            s.rect((151,164,175,226),d,8)
            for x,y in [(97,240),(220,235),(166,251),(141,229)]:
                s.line([(163,222),(x,y)],d,8)
                s.oval((x-6,y-2,x+6,y+10),INK)
            s.cube(89,162,127,19,21,c)
            s.line([(92,146),(92,166)],d,7)
            s.line([(220,144),(220,166)],d,7)
            s.rect((81,139,110,147),d,3)
            s.rect((206,136,236,144),d,3)
            return
        x,y,w,depth=(67,91,156,40)
        if kind in ("trolley","blockcart"):
            y += 23
            s.curve([(200,148),(210,108),(237,96),(247,86)],d,8)
        if kind in ("fileholder","steamer-rack"):
            y += 25
        for xx, yy in [(x,y),(x+w,y),(x+depth,y-23),(x+w+depth,y-23)]:
            s.line([(xx,yy-9),(xx,246-(y-yy))],d,5)
            if kind in ("trolley","blockcart"):
                s.oval((xx-7,241-(y-yy),xx+7,255-(y-yy)),INK)
        if kind == "dryingrack":
            for xx in range(70,253,16):
                s.line([(xx,118),(xx+38,91)],c,4)
            s.line([(68,120),(253,120),(292,93),(107,93),(68,120)],d,5)
            s.line([(72,126),(212,241)],c,5)
            s.line([(243,121),(101,241)],c,5)
            return
        for yy in (y,y+45,y+91):
            if kind == "mesh-rack":
                for xx in range(x,x+w+1,9):
                    s.line([(xx,yy),(xx+depth,yy-23)],c,2)
                s.line([(x,yy),(x+w,yy),(x+w+depth,yy-23),(x+depth,yy-23),(x,yy)],d,3)
            else:
                s.cube(x,yy,w,13,depth,c)
        if kind == "blockcart":
            for bx,by in [(110,125),(144,114),(186,129)]:
                s.cube(bx,by,23,21,13,p)
        return
    if kind == "doorpockets":
        s.rect((100,62,216,245),c,9)
        s.rect((110,52,128,75),d,4)
        s.rect((189,52,207,75),d,4)
        for y in (88,137,186):
            s.rect((110,y,206,y+39),p,5)
            s.line([(115,y+9),(201,y+9)],d,2)
        return
    if kind in ("dish","bathtray","organizer","trough","car-organizer"):
        s.cube(57,146,157,47,46,c)
        s.poly([(66,147),(208,147),(250,122),(106,122)],d)
        for frac in ([.34,.67] if kind in ("organizer","car-organizer") else []):
            x = 60+155*frac
            s.line([(x,145),(x+44,121)],p,4)
        if kind=="bathtray":
            for i in range(4):
                s.line([(92+i*26,143),(121+i*26,127)],p,2)
        return
    if kind == "bedroll":
        s.cube(78,125,157,80,34,c)
        s.oval((56,116,126,205),d)
        s.oval((60,119,124,199),c)
        for inset in (8,15,22):
            s.ring((60+inset,119+inset,124-inset,199-inset),p,2)
        for x in (142,190):
            s.poly([(x,125),(x+15,125),(x+15,205),(x,205)],d)
            s.rect((x-2,151,x+17,167),p,3)
        return
    if kind in ("basket","foldbasket","wirebasket"):
        s.poly([(61,124),(239,124),(224,221),(81,228)],c)
        s.poly([(239,124),(267,106),(249,205),(224,221)],d)
        if kind == "wirebasket":
            for x in range(69,241,13):
                xx=95+(x-69)*.75
                s.line([(x,128),(xx,221)],p,3)
        else:
            for y in range(138,221,8):
                s.line([(82,y),(222,y-4)],p,2)
            if kind == "basket":
                for x in range(96,228,9):
                    s.line([(x,136),(x,219)],s.light,1)
        s.poly([(61,124),(239,124),(267,106),(96,106)],p)
        s.poly([(76,123),(233,123),(250,110),(103,110)],d)
        s.rect((126,143,178,156),d,6)
        return
    height = 56 if kind in ("underbed","cablebox","lunchbox","steamer","icebox") else 94
    if kind == "drawers":
        s.cube(73,102,157,127,28,c)
        for y in (111,150,188):
            s.rect((80,y,221,y+31),p,3)
            s.rect((133,y+11,172,y+16),d,2)
        return
    s.cube(65,128,159,height,39,c)
    if kind == "crate":
        s.poly([(74,128),(221,128),(253,110),(104,110)],d)
        for y in range(145,211,14):
            for x in range(76,218,21):
                s.rect((x,y,x+15,y+7),p,1)
        for x,y in [(64,123),(216,123)]:
            s.rect((x,y,x+8,128+height),d,3)
    else:
        s.cube(61,124,166,14,40,p)
        if kind in ("toolbox","petbox"):
            s.curve([(123,113),(126,78),(182,79),(186,111)],d,8)
            for x in (102,184):
                s.rect((x,132,x+17,157),d,3)
                s.rect((x+3,136,x+14,145),p,2)
        elif kind in ("icebox","weaning"):
            for row in range(2):
                for col in range(4):
                    x=83+col*32+row*15
                    y=122-row*10
                    color=p if kind=="weaning" else mix(p,WHITE,.55)
                    s.poly([(x,y),(x+20,y),(x+33,y-8),(x+13,y-8)],color)
            s.rect((112,142,176,150),d,3)
        elif kind in ("cablebox","labelbox"):
            s.poly([(110,119),(184,119),(198,111),(126,111)],d)
        else:
            s.rect((118,144,173,154),d,5)


def kitchen(s, kind):
    c,p,d = s.c,s.pale,s.dark
    if kind in ("spice","thermos","teacan","jar","filter","cutlerypot","pencup","kettle-filter"):
        x, y, w, h = (103,100,112,110)
        if kind in ("thermos","filter","kettle-filter"):
            x,y,w,h = (116,89,90,132)
        s.drum(x,y,w,h,c,30,p)
        if kind in ("filter","kettle-filter"):
            for yy in range(104,217,9):
                s.arc((x,yy-9,x+w,yy+9),6,174,d,1.3)
        if kind in ("teacan","jar","spice","thermos"):
            s.drum(x-3,y-14,w+6,18,d,24,p)
            if kind in ("teacan","spice"):
                s.rect((x+20,y+45,x+w-18,y+83),p,5)
            if kind == "jar":
                s.line([(x+12,y+26),(x+12,y+89)],WHITE,4)
        if kind in ("cutlerypot","pencup"):
            for i,xx in enumerate(range(x+15,x+w-9,23)):
                yy=54+i%2*10
                s.line([(xx,yy),(xx+17,y+1)],d,5)
                if kind == "cutlerypot":
                    s.oval((xx-6,yy-16,xx+7,yy+8),METAL)
                else:
                    s.line([(xx,yy),(xx+5,yy+15)],p,5)
        return
    if kind == "waterspout":
        s.curve([(93,216),(130,196),(168,143),(185,110)],d,30)
        s.curve([(93,212),(128,192),(165,139),(182,109)],c,24)
        s.oval((150,78,233,122),p)
        s.oval((155,87,233,126),c)
        for x,y in [(178,103),(191,99),(197,111),(214,106),(170,113)]:
            s.oval((x,y,x+5,y+3),d)
        s.oval((79,197,109,233),d)
        s.ring((82,200,106,229),p,4)
        return
    if kind == "spoonset":
        for i in range(4):
            x, y = 64+i*43, 133+(i%2)*23
            color = mix(c, WHITE, i*.13)
            s.line([(x+61,y-28),(x+10,y+28)],mix(color,INK,.25),9)
            s.oval((x-15,y+15,x+27,y+47),color)
            s.ring((x-9,y+20,x+22,y+42),mix(color,INK,.25),3)
        return
    if kind in ("bowl","tureen","dutch"):
        if kind != "bowl":
            s.ring((56,144,124,187),d,9)
            s.ring((193,143,262,187),d,9)
        s.oval((79,123,239,232),d)
        s.oval((79,116,239,223),c)
        s.oval((74,112,243,169),p)
        if kind == "bowl":
            s.oval((83,116,234,161),d)
            s.oval((100,126,220,155),c)
        else:
            s.oval((89,107,232,159),s.light)
            s.rect((146,97,175,114),d,6)
        s.arc((77,113,239,167),10,174,WHITE,2)
        return
    if kind in ("measure","milkmeasure","carafe","coldpitcher","filterpitcher"):
        p = mix(p,WHITE,.36)
        s.ring((194,123,260,208),d,9)
        x,y,w,h = (85,118,109,99) if kind in ("measure","milkmeasure") else (91,92,115,130)
        s.oval((x-5,y+h-11,x+w+7,y+h+17),d)
        s.poly([(x,y),(x+w,y),(x+w+7,y+h),(x-5,y+h),(x-22,y+4)],p)
        if kind != "measure":
            s.poly([(x+1,y+h*.53),(x+w-1,y+h*.53),(x+w+3,y+h-2),(x-3,y+h-2)],c)
        s.oval((x-1,y-13,x+w+1,y+12),c if kind in ("filterpitcher","coldpitcher") else d)
        s.arc((x-1,y-13,x+w+1,y+12),11,171,WHITE,2)
        for i,yy in enumerate(range(y+28,y+h-11,13)):
            s.line([(x+9,yy),(x+21+i%2*7,yy)],d,1.5)
        if kind == "filterpitcher":
            s.rect((146,y+7,183,y+71),WHITE,6)
            s.line([(103,y+8),(185,y+8)],s.light,4)
        if kind == "coldpitcher":
            s.rect((124,y-19,170,y-5),d,6)
        return
    storage(s,kind)


def paper(s, kind):
    c,p,d=s.c,s.pale,s.dark
    if kind in ("marker","ruler","pen","refills","solder-refill"):
        if kind == "ruler":
            s.poly([(66,194),(233,95),(251,119),(84,218)],p)
            for i in range(16):
                x,y = 79+i*10,193-i*6
                s.line([(x,y),(x+3+(i%2)*3,y+5+(i%2)*5)],d,1.5)
        else:
            for i in range(3):
                x,y=75+i*38,217+i*9
                s.line([(x,y),(x+95,y-127)],c,14 if kind in ("marker","pen") else 7)
                s.line([(x+3,y-5),(x+96,y-126)],p,2)
                s.line([(x+76,y-102),(x+96,y-127)],d,14 if kind in ("marker","pen") else 7)
                s.line([(x-5,y+5),(x,y)],INK,3)
        return
    if kind == "paperroll":
        s.cube(76,188,142,29,36,d)
        s.rect((100,100,114,196),c,5)
        s.rect((208,105,223,190),c,5)
        s.rect((105,111,218,143),WHITE,10)
        s.oval((85,108,120,144),p)
        s.oval((91,116,114,137),d)
        s.poly([(124,134),(217,134),(226,185),(117,192)],p)
        s.line([(120,181),(225,175)],WHITE,3)
        return
    if kind == "tape":
        for i in range(3):
            x,y=65+i*62,103+(i%2)*43
            s.drum(x,y,72,39,c,31,p)
            s.oval((x+13,y-10,x+59,y+10),d)
            s.oval((x+18,y-6,x+55,y+7),s.bg)
            for j in range(7):
                xx=x+7+j*9
                s.line([(xx,y+12),(xx+8,y+31)],p,2)
        return
    if kind in ("sticky","tabs","cards","stickers","labelset","displaycard","parchment","dustsheet","duster","embroidery","placemat","thermalcover","benchcover","raincover"):
        for index in range(3):
            x=67+index*25
            y=118+index*18
            s.cube(x,y,137,9,35,mix(c,p,index*.46))
        for i in range(4):
            x=91+i*39
            y=116+i*18
            if kind in ("tabs","stickers","labelset"):
                s.rect((x,y,x+19,y+14),mix(p,WHITE,i*.21),4)
        if kind in ("duster","embroidery","placemat","thermalcover","benchcover","raincover"):
            for x in range(126,241,8):
                s.line([(x,152),(x-31,166)],p,1)
        if kind=="displaycard":
            s.poly([(150,99),(229,99),(245,153),(129,153)],p)
            for y in (113,123,134):
                s.line([(150,y),(224,y)],c,2)
        return
    if kind=="envelope":
        s.poly([(64,107),(247,107),(247,217),(64,217)],c)
        s.poly([(64,108),(157,170),(247,108)],p)
        s.rect((149,157,166,176),d,8)
        s.line([(66,216),(127,166)],s.light,2)
        s.line([(246,216),(188,164)],s.light,2)
        return
    s.cube(91,92,125,145,25,c)
    s.rect((93,97,106,231),d,3)
    if kind in ("binder","ringbinder","spiral"):
        for y in range(112,229,15):
            s.ring((79,y,110,y+8),METAL,2.5)
    if kind == "journal":
        for x in range(120,206,11):
            for y in range(111,221,11):
                s.oval((x,y,x+2,y+2),p)
    elif kind == "sketch":
        s.oval((128,121,194,182),p)
        s.poly([(124,177),(145,142),(159,164),(178,133),(199,178)],d)
    else:
        s.rect((124,126,194,151),p,3)
        s.line([(130,136),(184,136)],d,1)
        s.line([(130,141),(171,141)],d,1)


def toy(s, kind):
    c,p,d=s.c,s.pale,s.dark
    colors = (c,p,ImageColor.getrgb("#d9a783"),ImageColor.getrgb("#8ea594"),ImageColor.getrgb("#c4a775"))
    if kind in ("train","track","model-car","ship"):
        s.line([(60,235),(257,235)], p, 8)
        if kind == "ship":
            s.poly([(54,177),(265,177),(227,218),(90,218)],c)
            s.poly([(74,180),(248,180),(234,188),(83,188)],p)
            s.rect((121,143,221,176),d,8)
            s.rect((147,110,195,145),s.light,3)
            for x in range(131,221,23):
                s.rect((x,150,x+12,160),p,2)
            return
        if kind == "track":
            s.ring((59,82,258,227),d,19)
            s.ring((59,82,258,227),p,3)
        for idx in range(2 if kind == "train" else 1):
            x=69+idx*87
            s.cube(x,169-idx*9,119 if kind=="model-car" else 74,27,17,c)
            s.rect((x+19,143-idx*8,x+64,172),p,6)
            s.rect((x+26,148-idx*8,x+55,162),d,3)
            for wx in (x+11,x+53):
                s.oval((wx,186,wx+26,212),d)
                s.oval((wx+7,193,wx+19,205),p)
        return
    if kind in ("blocks","animals","beads","mounting-beads"):
        for i,(x,y) in enumerate([(74,184),(119,179),(167,188),(213,183),(103,138),(159,134),(134,94)]):
            color=colors[i%len(colors)]
            if kind in ("beads","mounting-beads"):
                s.line([(x-18,y+7),(x+46,y+4)],d,3)
                s.oval((x,y-11,x+32,y+21),color)
                s.oval((x+11,y-4,x+21,y+4),mix(color,INK,.35))
            elif i%3==1:
                s.poly([(x-3,y+36),(x+37,y+36),(x+17,y-3)],color)
            else:
                s.cube(x,y,31,36,18,color)
        return
    if kind == "scratcher":
        s.cube(65,151,163,44,40,c)
        for x in range(76,222,6):
            s.line([(x,149),(x+33,130)],d,1.5)
            if x%12==4:
                s.curve([(x,155),(x-3,157),(x+4,161),(x,164)],p,2)
        s.line([(76,182),(218,182)],p,3)
        return
    if kind in ("puppet","fishing","sieve","sponge"):
        if kind == "puppet":
            s.rect((100,129,220,230),c,41)
            s.oval((99,77,221,168),c)
            for x in (93,181):
                s.oval((x,61,x+46,117),p)
            for x in (136,175):
                s.oval((x,108,x+9,118),d)
            s.oval((154,124,166,135),d)
            s.curve([(141,137),(148,153),(169,153),(179,137)],d,2)
        elif kind=="sponge":
            s.cube(109,125,133,70,30,p)
            for i in range(33):
                x=s.rng.randrange(113,235)
                y=s.rng.randrange(128,190)
                s.oval((x,y,x+4,y+3),c)
        else:
            s.drum(70,151,169,54,c,53,p)
            for x in range(93,224,26):
                for y in (144,155,167):
                    s.oval((x,y,x+8,y+5),d)
            if kind=="fishing":
                for x,y in [(111,152),(153,165),(199,147)]:
                    s.oval((x,y-8,x+21,y+7),colors[x%5])
                    s.poly([(x+17,y),(x+29,y-9),(x+29,y+8)],colors[x%5])
                s.line([(233,76),(183,129),(183,158)],d,2)
        return
    s.cube(65,113,160,111,35,p)
    for row in range(4):
        for col in range(5):
            x,y=72+col*30,120+row*23
            color=colors[(row*2+col)%len(colors)]
            if kind=="chess":
                s.rect((x,y,x+29,y+22),c if (row+col)%2 else WHITE)
                if row in (0,3):
                    s.drum(x+8,y+7,14,9,d if row==0 else p,7)
            elif kind in ("marble","magnetic-route"):
                if col<4:
                    s.line([(x+10,y+5),(x+36,y+12)],d,4)
                s.oval((x+4,y+1,x+15,y+12),color)
            elif kind in ("puzzle","picture-puzzle","paint","sand"):
                s.rect((x,y,x+29,y+22),color,3)
                s.oval((x+25,y+7,x+33,y+14),color)
            else:
                s.rect((x+3,y+2,x+25,y+18),color,3)
                s.ring((x+10,y+5,x+18,y+14),WHITE,1.5)


def accessory(s, kind):
    c,p,d=s.c,s.pale,s.dark
    gold=ImageColor.getrgb("#b79664")
    if kind in ("bracelet","chain","necklace","wristrope","rope","headband","wristband","gripring","resistance","carabiner","scarf-ring","hoop","flower-ring","gem-ring","keyring","enamel","locket","watch","scrunchie"):
        w,h=(156,106)
        width=4
        if kind in ("headband","wristband","gripring","resistance","scrunchie"):
            width=20
        if kind in ("flower-ring","gem-ring","scarf-ring","hoop","carabiner","keyring","locket"):
            w,h=(90,91)
            width=7
        if kind in ("enamel","locket","keyring"):
            h=132
        x,y=(160-w/2,151-h/2)
        color=gold if kind in ("flower-ring","gem-ring","scarf-ring","hoop","chain","locket") else c
        s.ring((x,y,x+w,y+h),mix(color,INK,.29),width+3)
        s.ring((x-2,y-3,x+w-2,y+h-3),color,width)
        s.arc((x-3,y-5,x+w-3,y+h-5),198,325,mix(color,WHITE,.59),2)
        if kind in ("bracelet","necklace","chain","rope","scrunchie"):
            for num in range(21):
                r=8 if kind in ("bracelet","necklace") else 5
                angle = num*math.tau/21
                xx, yy = x+w/2+w/2*math.cos(angle), y+h/2+h/2*math.sin(angle)
                if kind == "chain":
                    s.ring((xx-r,yy-r*.72,xx+r,yy+r*.72),gold,2)
                else:
                    s.oval((xx-r,yy-r,xx+r,yy+r),p if num%3==0 else color)
                    s.oval((xx-r*.44,yy-r*.5,xx+r*.08,yy-r*.12),mix(p,WHITE,.55))
        if kind in ("gem-ring","flower-ring","enamel","keyring","locket","watch","carabiner"):
            xx,yy = (160,y) if kind in ("gem-ring","flower-ring") else (160,y+h)
            if kind == "carabiner":
                s.line([(x+w-5,y+h*.27),(x+w-5,y+h*.55)],p,10)
            elif kind=="watch":
                s.rect((137,177,183,235),d,10)
                s.rect((141,182,179,230),c,7)
                s.rect((146,189,174,217),INK,4)
                s.line([(150,206),(170,206)],p,1)
            elif kind=="flower-ring":
                for i in range(6):
                    a=i*math.tau/6
                    bx,by=xx+math.cos(a)*14,yy+math.sin(a)*14
                    s.oval((bx-9,by-9,bx+9,by+9),p)
                s.oval((xx-8,yy-8,xx+8,yy+8),gold)
            elif kind=="gem-ring":
                s.poly([(xx-23,yy-8),(xx-12,yy-24),(xx+12,yy-24),(xx+23,yy-8),(xx,yy+17)],d)
                s.poly([(xx-23,yy-8),(xx-12,yy-24),(xx+12,yy-24),(xx+23,yy-8)],p)
                s.poly([(xx-10,yy-8),(xx+9,yy-8),(xx,yy+16)],c)
            else:
                s.oval((xx-29,yy-13,xx+29,yy+36),d)
                s.oval((xx-26,yy-15,xx+27,yy+32),p)
                s.ring((xx-21,yy-10,xx+22,yy+27),gold,2)
        return
    if kind in ("bow","butterfly","corsage","dangle","brooch","comb","clayclip"):
        if kind in ("bow","butterfly","corsage"):
            for i in range(4 if kind!="corsage" else 6):
                a=i*math.tau/(4 if kind!="corsage" else 6)+.74
                x,y=160+math.cos(a)*38,157+math.sin(a)*38
                s.oval((x-37,y-33,x+37,y+33),p if i%2==0 else c)
                s.curve([(160,158),(x-25,y+16),(x+18,y-19),(x,y)],d,2)
            s.oval((142,143,178,174),d)
            s.oval((146,144,174,169),c)
        elif kind=="comb":
            s.curve([(80,166),(115,77),(197,82),(242,162)],c,20)
            for i in range(12):
                x=87+i*13
                y=112+abs(i-5.5)**1.5*3
                s.curve([(x,y+11),(x+3,y+19),(x+1,y+36),(x-7,y+55)],d,4)
        elif kind=="dangle":
            for index in range(2):
                x,y = 118+index*81,107+index*15
                s.arc((x-19,y-24,x+12,y+14),160,333,gold,4)
                s.poly([(x,y),(x+27,y+32),(x+20,y+83),(x-23,y+83),(x-28,y+32)],c)
                for yy in range(y+21,y+80,8):
                    s.line([(x-15,yy),(x+15,yy)],p,1.8)
        else:
            s.poly([(65,178),(203,120),(251,152),(113,212)],d)
            s.poly([(64,174),(203,114),(249,146),(110,205)],p)
            s.poly([(79,173),(143,145),(178,173),(110,199)],c)
            s.oval((170,133,211,164),s.light)
        return
    if kind == "hat":
        s.oval((74,153,260,210),d)
        s.oval((76,144,257,201),c)
        s.oval((96,91,211,185),p)
        s.curve([(97,154),(116,187),(195,183),(210,151)],c,10)
        s.curve([(120,146),(121,102),(164,100),(169,147)],s.light,2)
        return
    if kind in ("towel","mat","gaiters","sleeves","grip"):
        if kind in ("towel","mat"):
            storage(s,"bedroll")
        else:
            for i in range(2):
                x,y=91+i*66,92+i*18
                s.poly([(x+8,y),(x+74,y),(x+55,y+136),(x,y+136)],d)
                s.poly([(x+4,y),(x+70,y),(x+53,y+130),(x-4,y+130)],c)
                for yy in range(y+12,y+125,8):
                    s.line([(x+6,yy),(x+50,yy)],p,1)
        return


def cable(s, kind):
    c,p,d=s.c,s.pale,s.dark
    if kind in ("strap","magnetic"):
        for i in range(2):
            x=100+i*88
            s.ring((x-44,116+i*13,x+42,211+i*13),d,15)
            s.arc((x-44,113+i*13,x+42,208+i*13),0,326,c,11)
            s.rect((x+4,105+i*13,x+44,134+i*13),p,6)
            s.oval((x+27,114+i*13,x+35,122+i*13),d)
        return
    for i in range(3):
        s.arc((72+i*8,106+i*7,245-i*7,230-i*7),0,358,d,9)
        s.arc((72+i*8,105+i*7,245-i*7,229-i*7),0,358,c,6)
    ends = ([(81,169),(55,105),(104,65),(141,80)],[(234,181),(269,210),(257,229),(234,243)])
    for i, points in enumerate(ends):
        s.curve(points,c,7)
        x,y=points[-1]
        w=39 if kind in ("display","network","ethernet","printer","powerstrip","power") else 25
        if kind=="powerstrip":
            w=60
        s.rect((x-w/2,y-15,x+w/2,y+15),d,4)
        s.rect((x-w/2+3,y-12,x+w/2-3,y+2),p,2)
        if kind in ("aux","speaker","adapter","optical"):
            s.rect((x+w/2,y-4,x+w/2+15,y+4),METAL,1)
        else:
            s.rect((x+w/2-2,y-8,x+w/2+12,y+8),METAL,2)
            for j in range(3):
                s.line([(x+w/2+2,y-5+j*5),(x+w/2+8,y-5+j*5)],d,1)
        if kind in ("braid","keyboard"):
            for shift in range(4):
                s.arc((76+shift*10,108+shift*8,238-shift*8,223-shift*7),181,280,p,1)


def hardware(s, kind):
    c,p,d=s.c,s.pale,s.dark
    if kind in ("fan","lamp","softbox","mirror","squeegee","pump","bookstand","frame","pedestal","machinebase"):
        if kind=="fan":
            s.cube(104,224,101,13,25,d)
            s.rect((146,160,168,224),d,5)
            s.oval((75,61,241,213),d)
            s.oval((83,64,236,206),p)
            for i in range(5):
                a=i*math.tau/5
                x,y=158+math.cos(a)*35,135+math.sin(a)*35
                s.oval((x-23,y-23,x+23,y+23),c)
            for i in range(4):
                r=17+i*17
                s.ring((157-r,136-r,157+r,136+r),s.light,2)
            s.oval((143,122,173,150),d)
        elif kind in ("lamp","softbox","mirror"):
            s.cube(76,222,125,11,27,d)
            s.curve([(140,220),(122,199),(130,117),(169,111)],d,8)
            if kind=="lamp":
                s.poly([(159,87),(205,76),(251,127),(157,140)],c)
                s.oval((157,120,251,148),p)
                s.oval((179,127,230,142),WHITE)
                s.rect((89,229,123,246),d,4)
            elif kind=="mirror":
                s.oval((141,68,238,170),d)
                s.oval((148,74,230,161),ImageColor.getrgb("#c2d4df"))
                s.line([(162,117),(206,83)],WHITE,7)
                s.line([(171,133),(221,93)],WHITE,4)
            else:
                s.poly([(126,79),(249,66),(264,165),(142,185)],d)
                s.poly([(136,84),(242,73),(254,158),(146,175)],p)
                s.poly([(145,91),(235,82),(246,152),(151,166)],WHITE)
        elif kind in ("squeegee","pump"):
            if kind=="pump":
                s.drum(110,116,89,99,c,33,p)
                s.drum(119,94,72,19,d,21,p)
                s.curve([(181,107),(226,55),(267,110),(251,182)],d,8)
                s.rect((238,179,258,212),p,7)
                s.rect((137,67,155,112),d,3)
                s.rect((113,66,177,82),p,6)
            else:
                s.line([(82,241),(191,128)],d,13)
                s.line([(82,237),(191,126)],c,9)
                s.line([(136,86),(254,147)],d,15)
                s.line([(134,80),(255,140)],p,9)
        elif kind=="pedestal":
            s.cube(71,165,155,58,38,c)
            s.cube(102,121,103,37,31,p)
        elif kind=="machinebase":
            s.cube(59,142,158,55,46,c)
            for x in (98,139,181):
                s.poly([(x,134),(x+20,134),(x+48,118),(x+28,118)],d)
        else:
            s.poly([(78,218),(114,88),(231,92),(261,214)],d)
            s.poly([(90,206),(122,92),(227,93),(239,199)],c)
            s.poly([(107,185),(130,102),(218,102),(224,186)],p)
            if kind=="frame":
                s.poly([(124,168),(146,126),(167,158),(200,121),(215,168)],s.light)
                s.oval((185,112,200,126),WHITE)
            else:
                s.poly([(130,129),(161,115),(175,119),(189,114),(214,133),(210,167),(181,151),(173,155),(137,166)],WHITE)
                s.line([(174,122),(176,151)],p,2)
                s.rect((112,188,232,198),d,3)
        return
    if kind == "castor":
        s.cube(93,95,112,17,30,METAL)
        for x in (107,179):
            s.oval((x,86,x+9,91),INK)
        s.cube(132,117,45,37,20,p)
        s.oval((128,152,229,240),d)
        s.oval((122,152,215,238),c)
        s.ring((132,162,207,231),p,6)
        s.oval((151,177,190,215),METAL)
        s.oval((164,189,177,202),d)
        return
    if kind in ("sachet","dehumidifier","tea-box","compress"):
        if kind == "compress":
            bags(s,"drybag")
            return
        s.cube(68,92,122,130,25,p)
        for x,y in ((112,112),(156,128),(184,148)):
            s.rect((x+3,y+4,x+69,y+83),d,4)
            s.rect((x,y,x+69,y+78),c,4)
            s.line([(x+5,y+6),(x+63,y+6)],p,2)
            s.ring((x+24,y+21,x+47,y+45),p,2)
        return
    if kind in ("litterstep","grommet"):
        s.cube(63,147,159,48,41,c)
        for i in range(17):
            x=74+(i%9)*16+(i//9)*12
            y=141-(i//9)*13
            s.oval((x,y,x+10,y+4),d)
        if kind=="grommet":
            s.oval((114,133,199,171),d)
            s.oval((123,132,194,162),p)
            s.rect((150,124,167,159),d,5)
        return
    if kind == "plug":
        s.cube(90,112,129,99,24,c)
        for x,y in [(131,146),(163,146),(146,180)]:
            s.rect((x,y,x+13,y+17),d,3)
        for x in (111,177):
            s.cube(x,98,11,15,7,METAL)
        return
    if kind == "brassadapter":
        brass=ImageColor.getrgb("#ba9563")
        s.cube(87,117,133,73,37,brass)
        for x in (109,172):
            s.rect((x,133,x+28,177),d,5)
            s.rect((x+4,138,x+24,166),METAL,3)
            s.oval((x+9,144,x+20,154),d)
        return
    if kind == "cableclip":
        for i in range(3):
            x,y=66+i*60,145+i*13
            s.cube(x,y,45,17,21,c)
            s.arc((x+10,y-27,x+39,y+12),175,375,d,7)
            s.arc((x+10,y-29,x+39,y+10),195,355,p,3)
        return
    if kind in ("headphone-hook","snowboard-hook","brassclip","potgrip","armrest"):
        color=ImageColor.getrgb("#ad8852") if kind.startswith("brass") else c
        for i in range(2):
            x,y=79+i*77,92+i*36
            if kind=="armrest":
                s.rect((x,y,x+120,y+38),d,16)
                s.rect((x,y-4,x+119,y+28),color,15)
                continue
            s.curve([(x,y),(x+11,y),(x+45,y),(x+45,y+18),(x+45,y+47),(x+30,y+73),(x+72,y+82)],d,19)
            s.curve([(x,y-3),(x+11,y-3),(x+45,y-3),(x+45,y+16),(x+45,y+44),(x+31,y+71),(x+72,y+79)],color,13)
            s.oval((x+5,y-7,x+16,y+1),p)
        return
    if kind=="tube":
        cable(s,"optical")
        return
    for i in range(3):
        x,y=63+i*17,110+i*34
        s.cube(x,y,161,15 if kind!="shims" else 7,40,c if i%2==0 else p)
        s.line([(x+11,y+7),(x+149,y+7)],d,2)
        if kind in ("labelrail","wirecover"):
            for j in range(4):
                s.rect((x+16+j*35,y+1,x+37+j*35,y+11),WHITE,2)
        if kind in ("stairbar","doorseal"):
            s.line([(x+1,y+10),(x+157,y+10)],p,3)


GROUPS = (
    (apparel, SETS[0] + " raincoat"),
    (shoe, "climbing-shoe sneaker slipper"),
    (bags, SETS[1] + " folio brushbag suitcase laundry pencilcase cutlerybag armband bootbag drybag"),
    (storage, SETS[5] + " dryingrack trough wirebasket crate labelbox petbox trolley blockcart mesh-rack steamer-rack chair car-organizer"),
    (kitchen, SETS[6] + " cutlerypot jar filter kettle-filter waterspout pencup"),
    (paper, SETS[7] + " parchment pen displaycard labelset paperroll dustsheet duster embroidery placemat thermalcover benchcover raincover solder-refill"),
    (toy, SETS[8] + " sieve train ship magnetic-route mounting-beads scratcher sponge"),
    (accessory, SETS[10] + " " + SETS[11] + " watch chain hoop gem-ring"),
    (hardware, "squeegee castor pump softbox mirror bookstand doorseal snowboard-hook wirecover potgrip frame armrest cableclip headphone-hook grommet pedestal fan shims lamp tube labelrail brassadapter brassclip tea-box sachet dehumidifier compress machinebase plug litterstep stairbar"),
)
RENDERERS = {recipe: render for render, recipes in GROUPS for recipe in recipes.split()}
RENDERERS.update({recipe: bags for recipe in "folio brushbag suitcase laundry pencilcase cutlerybag armband bootbag drybag".split()})
RENDERERS.update(slipper=shoe, pencup=kitchen)
VARIANTS = {"food": food, "drink": drink, "clinic": clinical, "cable": cable}


def make_images(output):
    output.mkdir(parents=True, exist_ok=True)
    for identifier, recipe in RECIPES.items():
        studio = Studio(identifier)
        category, separator, detail = recipe.partition(":")
        if separator:
            VARIANTS[category](studio, detail)
        else:
            RENDERERS[recipe](studio, recipe)
        studio.final().resize((384, 384), Image.LANCZOS).save(output/f"{identifier}.webp", quality=86, method=4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE/"sample-images")
    args = parser.parse_args()
    make_images(args.output)


if __name__ == "__main__":
    main()
