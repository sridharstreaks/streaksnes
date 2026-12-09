"""Original pixel patterns and stage plan for Moonwell Gardens."""

# Each cell is a 32-pixel metatile. This table defines its collision and palette.
SYMBOLS = ' .mcTtSsLlAGghb=^#PWRk'
COLLISION = {'=': 0x80, '#': 0x80, '^': 0x80}
PALETTE = {**dict.fromkeys(' .mcTtSslbPWRk', 1),
           **dict.fromkeys('LgGg^', 2), **dict.fromkeys('LAh=^#', 0)}

def pixel(c, x, y):
    if c == ' ':
        return 0
    if c in '.mc':
        if c == 'm':
            if (x - 16)**2 + (y - 15)**2 < 121:
                return 3 if (x - 21)**2 + (y - 11)**2 >= 96 else 1
        if c == 'c' and ((x-7)**2+(y-21)**2<30 or (x-14)**2+(y-18)**2<44
                         or (x-22)**2+(y-21)**2<42):
            return 2 if y < 22 else 1
        return 2 if (x, y) in {(3,4),(20,9)} else 0
    if c in 'Tt':
        if c == 'T':
            edge = 2 + max(0, 6 - y // 3)
            if edge <= x <= 31-edge and y >= 5:
                return 0 if (x+y//3)%6==0 or y in (6, 13, 21, 29) else 1 + ((x+y)//4)%2
        elif 3 <= x <= 28:
            if x in (3, 4, 27, 28) or y in (3, 4, 28, 29):
                return 3
            return 1 if (x-y//2)%8 else 2
        return 0
    if c in 'Ss':
        if y in (1, 15, 16, 30) or (x + (8 if y >= 16 else 0)) % 16 == 0:
            return 0
        return 3 if y in (2, 17) else 2 if c=='S' and (x*3+y)%11==0 else 1
    if c in 'Ll':
        radius = (y-4) if c=='L' else 29-y
        if y in (5, 23) and 7 <= x <= 24:
            return 3
        if c == 'l' and x in (15,16):
            return 2
        if 6 <= y <= 22 and abs(x-15) < min(9,max(4,radius)):
            return 3 if (x+y)%5==0 or x in (14,17) else 2 if x%5 else 0
        return 1 if x in (14,15,16) else 0
    if c in 'Gg':
        hill = 10 + (x*7+x//4)%9
        if c=='G' and y<hill:
            return 0
        return 3 if y==hill and x%3==0 else 2 if (x//2+3*y)%17<3 else 1
    if c in 'Ah':
        dx = abs(x-15.5)
        rim = 9<((dx/1.12)**2 + (max(0,17-y))**2)**0.5<14 if c=='A' else 10<dx<15
        if rim:
            return 3 if y%8==0 or x in (4,26) else 1 + ((y+x)%4==0)
        return 0
    if c == 'b':
        if x in (0,1,30,31) or 14<=x<=17:
            return 3
        if y in (2,3,13,14,27,28):
            return 2
        return 1 if (x+y)%7==0 else 0
    if c in '=^#':
        if c=='^' and y<16:
            return 0
        z=y-16 if c=='^' else y
        if z<4 and c!='#':
            return 3 if z==0 else 2
        return 0 if z%8==7 or (x+8*(z//8))%16==0 else 3 if z%8==0 else 2 if (x+z)%11==0 else 1
    if c == 'P':
        r=abs(x-15)+abs(y-16)
        if r in (10,11) or y in (3,28) or x in (2,29):
            return 2
        if r<=6:
            return 3 if abs(x-15)<2 or abs(y-16)<2 else 1
        return 0
    if c in 'WR':
        if c=='W':
            return 3 if (y+((x//6)%3))%8==0 else 1 if (x+y)%11<4 else 0
        if y in (5,6,7,21,22,23) or x in (2,3,28,29):
            return 2
        return 3 if (x+y)%17==0 else 0
    if c=='k':
        if x in (1,2,29,30) or y in (1,2,29,30):
            return 2
        if (x-15)**2+(y-15)**2 < 41 or (x+y) in (12,13,47,48):
            return 3
        return 1 if (x+y)%5==0 else 0
    return 0


def planar(tile):
    return bytes(sum((tile[y][x] >> bit & 1) << (7-x) for x in range(8))
                 for bit in (0,1) for y in range(8))


def compile_art():
    pixels, small, mega = {}, {}, bytearray()
    for symbol in SYMBOLS:
        for left, top in ((0,0),(0,16),(16,0),(16,16)):
            tiles = []
            for y in (top,top+8):
                for x in (left,left+8):
                    tile = planar([[pixel(symbol,x+i,y+j) for i in range(8)] for j in range(8)])
                    tiles.append(pixels.setdefault(tile,len(pixels)))
            fill = symbol != '^' or top == 16
            attr = PALETTE.get(symbol, 1) | (COLLISION.get(symbol,0) if fill else 0)
            cell = (bytes(tiles),attr)
            mega.append(small.setdefault(cell,len(small)))
    assert len(pixels)<=256 and len(small)<=128 and len(mega)<=256
    return (b''.join(pixels).ljust(4096,b'\0'), bytes(mega).ljust(256,b'\0'),
            b''.join(cell[0] for cell in small).ljust(512,b'\0'), bytes(cell[1] for cell in small))

def sprite_bank():
    """Make three new 16 by 32 character sprites as four 8 by 16 NES sprites each."""
    def character(kind, x, y):
        dx=abs(x-7.5)
        if kind==0:
            # Bronze helmet and a broad leaf shield.
            if 3<=y<=13 and dx<=5.5:
                if y in (3,4,12) or x in (2,13):
                    return 1
                return 3 if y in (7,8) and x in (5,6,9,10) else 2
            if 13<=y<=25 and dx<=7:
                if y in (14,21,25) or x in (0,15):
                    return 1
                return 3 if (x-5)**2+(y-19)**2<=12 else 2
            return 1+int(y%3==0) if 25<y<31 and (3<=x<=6 or 9<=x<=12) else 0
        if kind==1:
            # Lantern wisp with bright core and two flame fins.
            if 2<=y<=20 and dx<max(2,7-abs(y-8)//2):
                if (x-7)**2+(y-9)**2<14:
                    return 3
                return 1 if y%3==0 else 2
            return 1 if 11<=y<=15 and ((x+y)%6==0) else 0
        # The keeper's stone face, eyes and small articulated legs.
        if y<6 and x in (1,2,13,14):
            return 2
        if 5<=y<=20 and dx<=6:
            if y in (5,6,19,20) or x in (1,14):
                return 1
            if y in (10,11,12) and x in (4,5,10,11):
                return 3
            return 2 if (x+y)%5 else 1
        if 21<=y<=29 and (x+y//2)%5<2:
            return 2 if x in (0,1,14,15) else 1
        return 0

    output=bytearray()
    for kind in range(3):
        for sx,sy in ((0,0),(8,0),(0,16),(8,16)):
            for part in (0,8):
                output.extend(planar([[character(kind,sx+i,sy+part+j) for i in range(8)] for j in range(8)]))
    return bytes(output)
