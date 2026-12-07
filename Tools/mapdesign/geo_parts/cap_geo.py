import sys, os
from PIL import Image, ImageDraw, ImageFont
src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
F = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 34)
f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 26)
SH = [
    ('aerial', 'Aerial from the south-east', 'The caldera: plant in the middle, steaming crater lake east, lava plateau with the rig and two scoria cones west'),
    ('aerial2', 'Aerial from the north-west', 'Lava ridges and moss across the floor, pipelines from the well pads to the plant, the volcano smoking beyond the rim'),
    ('plant', 'Geothermal plant', 'Turbine hall, separators, condensate tank and the switchyard; steam vents from the roof and the silencers'),
    ('cooling', 'Cooling cells', 'Six fan cells with plumes rising off them, pipe racks and the control building (full cover)'),
    ('pipes', 'Pipelines on their stands', 'Aluminium-clad steam lines at hip height; at the gates they lift 16 m so robots walk under'),
    ('drill', 'West: drilling rig', 'The 45 m derrick on its pad on the 16 m lava plateau, mud tanks, pipe racks, rig camp and containers'),
    ('cones', 'West: scoria cones', 'Red-brown cinder cones with summit craters standing on the plateau (big cover, high ground)'),
    ('lake', 'East: crater lake', 'Warm milky-blue water, waist-deep for a robot, steam drifting off it, silica terraces round the shore'),
    ('bathhouse', 'East: bath house', 'Stone bath house on the sinter shore, a timber boardwalk out into the steaming water'),
    ('fissure', 'East: spatter fissure', 'Broken lava walls 6-10 m high along an old eruptive fissure, with gaps to shoot through'),
    ('lavafield', 'Open lava field', 'Pressure ridges with cracked crests, moss, dwarf birch and boulders: cover in the no man\'s land'),
    ('base', 'Your base', 'Spawn on the ash flat at the south end; base kit, containers and fuel tanks, in the shadow of the caldera wall late in the day'),
]
thumbs = []
for i, (k, t, d) in enumerate(SH, 1):
    im = Image.open(f'{src}/{k}.png').convert('RGB')
    w, h = im.size
    c = Image.new('RGB', (w, h + 110), (22, 26, 32))
    c.paste(im, (0, 0))
    dr = ImageDraw.Draw(c)
    dr.text((28, h + 14), f'{i}. {t}', font=F, fill=(240, 244, 250))
    dr.text((28, h + 62), d, font=f, fill=(170, 182, 196))
    c.save(f'{out}/2-detail-{i}-{k}.jpg', quality=90)
    thumbs.append(c.resize((c.width // 2, c.height // 2)))
tw, th = thumbs[0].size
sheet = Image.new('RGB', (tw * 2, th * 6), (22, 26, 32))
for i, t in enumerate(thumbs):
    sheet.paste(t, ((i % 2) * tw, (i // 2) * th))
sheet.save(f'{out}/2-detail-all.jpg', quality=88)
print('ok')
