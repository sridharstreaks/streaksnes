"""Two original 32x32 sprite poses for the Moonwell Gate Warden."""

from PIL import Image, ImageDraw

def pose(raised):
    frame=Image.new('P',(32,32))
    draw=ImageDraw.Draw(frame)
    # Lacquer helmet, crest and downturned face mask.
    draw.polygon([(7,12),(5,7),(9,9),(11,5),(14,5),(16,1),(18,5),(21,5),(23,9),
                  (27,7),(25,13),(25,20),(20,24),(11,24),(7,20)],fill=1)
    draw.polygon([(7,10),(10,11),(12,7),(15,7),(16,4),(17,7),(20,7),(22,11),(25,10),
                  (23,14),(8,14)],fill=2)
    draw.line([(8,12),(13,10),(18,11),(23,12)],fill=3,width=1)
    draw.polygon([(10,15),(21,15),(23,19),(20,23),(11,23),(8,19)],fill=2)
    draw.line([(10,16),(13,17),(15,16)],fill=3)
    draw.line([(17,16),(19,17),(21,16)],fill=3)
    draw.polygon([(15,17),(18,19),(16,21),(13,19)],fill=1)
    draw.line([(11,21),(14,22),(17,22),(20,21)],fill=3)
    # Hinged shoulder guards build a wide read at NES resolution.
    y=12 if raised else 17
    for flip in (False,True):
        def p(points):
            return [(31-x if flip else x, yy) for x,yy in points]
        draw.polygon(p([(2,y),(6,y-3),(10,y+1),(8,y+10),(3,y+9),(1,y+5)]),fill=1)
        draw.polygon(p([(3,y),(6,y-1),(8,y+1),(6,y+7),(3,y+6)]),fill=2)
        draw.line(p([(3,y+1),(6,y),(7,y+1)]),fill=3)
    draw.polygon([(10,24),(21,24),(25,29),(22,31),(17,31),(15,29),(13,31),(8,31),(6,29)],fill=1)
    draw.polygon([(10,25),(20,25),(23,28),(17,29),(16,27),(14,29),(8,28)],fill=2)
    draw.line([(10,26),(14,26),(16,25),(19,26),(21,26)],fill=3)
    return frame

def encode(frame,x,y):
    return bytes(sum((frame.getpixel((x+dx,y+dy))>>plane&1)<<(7-dx) for dx in range(8))
                 for plane in (0,1) for dy in range(8))

if __name__=='__main__':
    from pathlib import Path
    root=Path(__file__).resolve().parent
    poses=[pose(False),pose(True)]
    tiles=bytearray()
    for frame in poses:
        for top in (0,16):
            for left in (0,8,16,24):
                for part in (0,8):
                    tiles.extend(encode(frame,left,top+part))
    root.joinpath('warden.chr').write_bytes(tiles)
    assert len(tiles)==0x200
