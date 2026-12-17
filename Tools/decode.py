"""Build the native lesson/puzzle data from the Chess Mates disc's SCRIPTS.PRX.
External dependency: python -m pip install chess==1.11.2
Usage: python decode.py /path/to/RES/SCRIPTS.PRX
"""
from pathlib import Path
import struct
import re
import sys
import json
import itertools

sys.path.insert(0,str(Path(__file__).parent/'.chess11'))
import chess

def records(b):
    pos = b.index(b'PRS Format Resource File')+48
    while pos < len(b):
        kind,number,n = struct.unpack_from('>4sH18xI',b,pos)
        assert n>=28 and pos+n<=len(b)
        yield kind,number,b[pos+28:pos+n]
        pos+=n

def read_scripts(src):
    return {i:data.decode('cp1252', errors='replace').strip(chr(0)+' \r\n')
            for kind,i,data in records(Path(src).read_bytes()) if kind == b'Txt '}

def clean(s):
    return '\n'.join(x.split('//')[0].strip().lower() for x in s.splitlines() if x.split('//')[0].strip())

def ops(s):
    pattern=r'([:\w]+)\s*\(([^)]*)\)|#(\w+)'
    return [(n or '#', [x.strip() for x in a.split(',')] if n else [label]) 
            for n,a,label in re.findall(pattern,clean(s))]

def lib(o):
    return next(a[0].upper() for n,a in o if n=='loadlibrary')

def voice(o):
    return [int(a[0]) for n,a in o if n=='wizact' and a[0].isdigit()]

def letter(name):
    col,piece=name.split()
    pc=dict(pawn='p',bishop='b',rook='r',knight='n',king='k',queen='q')[piece.rstrip('12345678')]
    return pc.upper() if col=='white' else pc

def position(pieces):
    board=chess.Board(None)
    for name,sq in pieces.items():
        board.set_piece_at(chess.parse_square(sq),chess.Piece.from_symbol(letter(name)))
    return board

def setups(op):
    pieces={}
    for n,a in op:
        if n=='clearboard':pieces.clear()
        if n in ('poppiece','placepiece'):pieces[a[0]]=a[1]
        if n in ('unpoppiece','removepiece'):pieces.pop(a[0],None)
    return pieces

def parse_moves(o):
    # Return initial script, each PlayerMove body, and the script until the next turn.
    starts = [i for i,(n,_) in enumerate(o) if n=='playermove']
    ends = [i for i,(n,_) in enumerate(o) if n=='endplayermove']
    assert len(ends)==len(starts)
    return o[:starts[0] if starts else len(o)], [(o[start+1:end], o[end+1:nxt]) for start,end,nxt in zip(starts,ends,starts[1:]+[len(o)])]

def cases(op):
    entries=[i for i,(n,_) in enumerate(op) if n.startswith(':')]
    return [(op[i][0],op[i][1],op[i+1:j]) for i,j in zip(entries,entries[1:]+[len(op)])]

def trace(seq,full,depth=0):
    # Static, finite branch expansion: follow label jumps and return from subroutines.
    out=[]
    for n,a in seq:
        if n in ('return','exitplayermove','endplayermove','endscript') or n.startswith(':'):break
        if n in ('goto','gosub') and depth<5:
            idx=next((i for i,(k,b) in enumerate(full) if k=='#' and b[0]==a[0]),None)
            if idx is not None:
                out.extend(trace(full[idx+1:],full,depth+1))
            if n=='goto':break
        else:out.append((n,a))
    return out

def choices(b,at,arg):
    src=at.get(arg[0])
    if not src:return []
    moves=[m.uci() for m in b.legal_moves if chess.square_name(m.from_square)==src]
    return [m for m in moves if len(arg)==1 or m[2:4]==arg[1]]

def build_puzzle(id,o):
    init,turns=parse_moves(o)
    at=setups(init)
    original=position(at).fen()
    if id==106:
        # Original places both h-pawns on h7. The commented reset assigns h3 to White.
        assert at['white pawn2']==at['black pawn2']=='h7'
        at['white pawn2']='h3'
    if id==702:
        # The CD script calls Ng5 mate, but e7 was unguarded. Use a white king to cover e7.
        assert 'white king' not in at
        at['white king']='e8'
    assert len(set(at.values()))==len(at)
    b=position(at)
    topic,number=divmod(id,100)
    item=dict(id=id,lib=lib(o),topic=topic,example=number<=[2,3,2,1,2,1,5][topic-1],
              fen=b.fen(),turns=len(turns),intro=voice(trace(init,o)),steps=[])
    if id in (106,702):
        item['originalFen']=original # for #106 this is the last-writer-wins projection
        item['originalSetup'] = setups(init)
        assert not b.status() & ~chess.STATUS_NO_WHITE_KING
    if b.status() & ~(chess.STATUS_NO_WHITE_KING|chess.STATUS_NO_BLACK_KING):
        print('WARNING',id,b.status(),b.fen())
    lines=[(b,at,[])]
    for i,(body,tail) in enumerate(turns):
        extra=tail[:next((j for j,(n,_) in enumerate(tail) if n in ('clickonscroll','strikescroll','clearboard')),len(tail))]
        step={'help':[], 'ok':[], 'illegal':[], 'wrong':[], 'okByMove':{}, 'feedback':{}}
        branches=cases(body)
        for what,args,branch in branches:
            if what==':correctmove':continue
            voices=voice(trace(branch,o))
            if what==':help':
                step['help'].extend(voices)
            elif what==':timeout':
                step['timeout']=voices
            elif what in (':incorrectmove',':illegalmove'):
                if args[0]:
                    for _,positions,_ in lines:
                        key=positions.get(args[0],'')+(args[1] if len(args)>1 else '')
                        if key and voices:step['feedback'].setdefault(key,voices)
                elif voices:
                    step['wrong' if what==':incorrectmove' else 'illegal']=voices
        step['help']=list(dict.fromkeys(step['help']))
        next_lines=[]
        for what,args,branch in branches:
            if what!=':correctmove':continue
            # 601 demonstrates an illegal interposition, then rewinds to the legal response.
            # 105 illustrates a rejected alternative after the correct solution.
            walks=[a for n,a in branch+(extra if id!=105 else []) if n=='walkpiece']
            if id==601:walks=walks[-1:]
            if id==705:walks=[] # repeated animation of the accepted move
            ok=voice(trace(branch,o))+voice(extra if id!=105 else [])
            if id==102:ok+=voice(tail[len(extra):])
            for before,locations,prefix in lines:
                for uci in choices(before,locations,args):
                    b=before.copy()
                    at=locations.copy()
                    line=prefix.copy()
                    for name,move in [(args[0],uci)]+[(a[0],a[-1]) for a in walks]:
                        if len(move)==2:move=at[name]+move
                        if chess.Move.from_uci(move) not in b.legal_moves:
                            print('BAD WALK',id,b.fen(),line,name,move);break
                        b.push_uci(move)
                        at={k:v for k,v in at.items() if v!=move[2:4]}
                        at[name]=move[2:4]
                        line.append(move)
                    if not step['ok']:step['ok']=ok
                    step['okByMove'][uci]=ok
                    next_lines.append((b,at,line))
        assert next_lines, (id,i,lines,branches[-1][:2])
        for _,_,line in next_lines:
            if i+1<len(turns):assert len(line)==2*(i+1)
        if not step['help']:print('NO HELP',id,i)
        if not step['ok']:assert id in (701,702,704) # trumpet in place of speech
        if not step['wrong']:step['wrong']=[4320]
        if not step['illegal']:step['illegal']=[3170]
        if len(set(map(tuple,step['okByMove'].values())))==1:step.pop('okByMove')
        item['steps'].append(step)
        lines=next_lines
    if id==202:
        # Either piece is accepted in this demonstration. Hint with the better choice.
        lines.sort(key=lambda t: t[2][0][:2]!='g2')
        item['steps'][0]['ok']=item['steps'][0]['okByMove'][lines[0][2][0]]
    item['lines']=[x[2] for x in lines]
    if any(n=='showprogressboard' for n,a in tail):
        item['complete']=voice(tail[len(extra):])[:1]
    for b,at,line in lines:
        if topic==7:assert b.is_checkmate(), (id,line,b)
    return item

# Guided storyboards for the native board. One or more WizAct IDs per row.
# "*" clears the stage; "home" sets grey pieces; +Pc3 adds a piece; >e2e4
# demonstrates a move. !e4 lights one square, !*e4 the piece's legal targets.
# @e2e4 is a touch exercise. Repetitions and standard multi-move exercises
# are adapted to finite cards. Board setup uses free placement as on the CD.
SCENES="""
#10
30380,100 full
110 *
120 +Ke1ke8
130 +Qd1qd8
140 +Bc1Bf1bc8bf8
150 +Nb1Ng1nb8ng8
160 +Ra1Rh1ra8rh8
170 +Pa2Pb2Pc2Pd2Pe2Pf2Pg2Ph2pa7pb7pc7pd7pe7pf7pg7ph7
180,190 !e1e8
30390 * +Pd4 @anyd4 ?30390
30400,30410 >d4d5
#11
570,580,590,593 +Kd3
600 !*d3
610,620,630,640
650 >d3e3
660 >e3e2
670 >e2f3
680,30450
690 !g3 @f3g3 ?700
710 >f3g3
720 !f4 @g3f4 ?700
740 >g3f4 @allf4 ?820
30460 !*f4
#12
750,760 +Kd3 !*d3
770,780 +pe3 !e3
790 >d3e3
800 +pe2
810 @e3e2 ?830
840 >e3e2
30450
#13
880 home !a1h1
900,910,920 * +Ra1 !*a1
930 >a1a4
940 >a4e4
950 !*e4
960,970,980
990 +Kc4 !c4d4
1000 -c4 @alle4 ?1010
30460,1020
1030 !d7 @e4d4 ?1050
1050 >e4d4 !d7 @d4d7 ?1030
1060 >d4d7
1070 * +Rd2Pf2Ng2Ph3
1080 !h2 @d2d1 ?1090
1100 >d2d1 !h2 @d1h1 ?1090
1030 >d1h1 !h2 @h1h2 ?1090
1120 >h1h2
#14
1130,1140 +Re2pe7 !e7
1150 >e2e7
30450,1160 +pg7
1170 @e7g7 ?1200
1210 >e7g7
1220
#15
1260 home !c1f1
1280 * +Bc1 !*c1
1290 >c1f4
1300 !*f4
1310 +pc6pd7 >f4b8
1320,1330 +Pf4 !c7d6e5
1340 * +Bc1Bf1
1350 @allc1f1 ?1356
30460,1370
#16
1380 +Bf1na6rc8 >f1a6
1390 @a6c8 ?1410,1420
1430 >a6c8
1440
#17
1460 home !e1
1470 !d1
1480,1490,1500 * +Qd1 !*d1
1510 >d1d5
1520 >d5g2
1530 >g2d2
1540 >d2h6
1550,1560
1570 +Pe3Ph2 !g5f4h5h4h3
1580 -e3h2 !c2 @h6h2 ?1590
1590 >h6h2 !c2 @h2c2 ?1600
1610 >h2c2
1620
#18
1630 +Qf3
1640 +rh8nf6 >f3f6
1650 @f6h8 ?1660
1690 >f6h8
1700
#19
1710 home !b1g1
1720 * +Ng1 >g1f3
1730 !*f3
1750,1760 !f4f5
1770 >f3e5 !f4f5e5
1780 !*e5
1790,1800 !d5c5
1770 >e5c4 !d5c5c4
1820,1830
1840 +Pd4
1850 >c4e3 !d4e4
1860
1870 -d4 !g4 @e3g4 ?1890
1900 >e3g4 !*g4 @allg4 ?1920
1930
#20
1940 +Nd5ra8pc7 !c7
1950 >d5c7
1960 @c7a8 ?1980
2000 >c7a8
2010 +bf6rf4pc7 !c7f6f4 @a8c7 ?2030
2040 >a8c7 !f6f4 @c7e8 ?2030
2030 >c7e8 !f6f4 @e8f6 ?2040
2040 >e8f6 !f4 @f6h5 ?2030
2030 >f6h5 !f4 @h5f4 ?2040
2060 >h5f4
2070
#21
2080,2090,2100,2110,2120 home !a2b2c2d2e2f2g2h2
2130,2140 * +Pe2
2150 >e2e3
2160 @e3e4 ?2180
2190 >e3e4
2200 * +Pe2Pf2Pg2Ph2 >e2e4 >f2f4 >g2g3 >h2h4 !e4f4g3h4
2210 >e4e5 >f4f5 >g3g4 >h4h5 !e5f5g4h5
2230 * +Pe2Pf2Pg2Ph2
2243 @alle2f2g2h2 ?2240
2270
#22
2280 +Pd4pe5
2290 >d4e5
2300 * +Pc3rb4nd4 !b4d4
2310 >c3b4 +pb5 !b5
2320 * +pc7pd6pe7nd5bd4qe4Pd3
2330 @d3e4 ?2340
2350 >d3e4 @e4d5 ?2353
2390 >e4d5
30340,30360,2400,2403
#23
2410,2420 full
2430 * +Ke1ke8
2440 +Qd1qd8
2450 +Bc1Bf1bc8bf8
2460 +Nb1Ng1nb8ng8
2470 +Ra1Rh1ra8rh8
2480,2490,2500 full
2510 * +Ke4 @e4e1 ?2520,2530
2570 >e4e1 +ke8
2580 +Qb4 @b4d1 ?2590,2610
2640 >b4d1 +qd8
2650 +Bd4 @d4c1 ?2660,2680
2690 >d4c1 +bc8Be4 @e4f1 ?2660,2680
2700 >e4f1 +bf8
2710 +Nd4 @d4b1 ?2720,2740
2750 >d4b1 +nb8Ne4 @e4g1 ?2720,2740
2760 >e4g1 +ng8
2770 +Rd4 @d4a1 ?2780,2790
2800 >d4a1 +ra8Re4 @e4h1 ?2780,2790
2810 >e4h1 +rh8
2820,2830,2860 full
#24
2870,2880,2890 +ke8rh8pg7pd7nb8Be2
2900 !h5 @e2h5 ?2910
2940 >e2h5 !g6f7e8
2950 >h8h5
2960 * +ke8rh8pg7pd7nb8Bh5 >g7g6
2970 * +ke8rh8pg7pd7nb8Bh5 >e8e7
2980 * +ke8rh8pg7pd7nb8Bh5 !g6f7e8
2990 >b8c6 !g6f7e8
3000,3013 * +ke8rh8pg7pd7nb8Bh5
#25
3020,3023,3030 +ke8bd8rh8pd7pe7ph7Qf4Be2
3040 !h5 @e2h5 ?3050
3080 >e2h5 !g6f7e8
3090 !f5f6f7f8
3100 !f7
3110 !e8
3120 * +ra8ke8pe7na7Bb4Qe4Ke1
3130 @e4e7 ?3140,3150,3160
3250 >e4e7 !b4c5d6e7e8
3270
#26
3280 +ka8pa7Pa6Be5 !b8b7
3290 !a7a6
3293
3300,3310,3320,3330 * +Kd3kg6
#27
3340,3350,3360 +Ke1Rh1
3370 >h1f1 >e1g1
3380
3390 * +Ke1Ra1 >a1d1 >e1c1
3400,3410
3430 * +Ke1Rh1 @e1g1 ?3440
3500 >h1f1 >e1g1
3510,3520
#28
3530 +Pe2 >e2e5 !e3e4e5
3540 >e5e8 !e6e7e8
3550
3560 * +Ne8
3570 * +Be8
3580 * +Re8
3590,3600 * +Qe8
3610 +Pb7
3620 >b7b8 +Qb8
3630 * +Pe7 @e7e8 ?3640
3650 >e7e8
3660 +Qe8
#29
3670 +Pe5pf7
3680 >f7f5
3690 >e5f6 -f5
3700,3710
3720 * +Pc2pd5rb5 >d5d4
3730 >c2c4
3740 >d4c3 -c4
3750 * +ke8rh8pe7Pf5Qd4Ke1 >e7e5
3760 !e6 @f5e6 ?3770
3800 >f5e6 -e5
3813,3830
#50
3840,3850 +Qd1ke8pc7Ke1ra7rh8
3860 >d1d4 !a7h8
3870 >h8g8
3880 >d4a7
#100
3890,3900,3910,3920,3930,3940 +Bg2rb3kg8
3950 >g2d5
3960,3970 !c4b3e6f7g8
3980 >g8g7
3990 >d5b3
4000
#200
5280,5293,5310,5320 +Qg3rb4kf8
5330 >g3a3
5340 !b4c5d6e7f8
5350 >f8g8 !b4c5d6e7f8
5360 >a3b4
5370
#300
7100,7110,7120,7130,7140 +Bh4ra7kc5
7150 >h4f2 !c5a7
7160 >c5d6
7170 >f2a7
7180
#400
8440,8460,8470,8480,8490 +ne5pg4Bb4Rg1
8500 !e5g4
8510 >b4c3
8520 >e5c6
8530 >g1g4
8540
#500
10000,10010,10020,10030,10040 +Bf1Ne2na6ph5
10050 >e2f4
10060 !a6b5c4d3e2f1
10070,10080,10090 !f4h5
#600
11380,11390,11400,11410,11420 +ke8Ba4Rb5
11430 >b5b1 !a4b5c6d7e8
11440
11450 * +ke8Ba4Rb5 >b5b8
11460,11470 !a4b5c6d7e8d8c8b8
11480 >e8e7
#700
12480,12520 +ke6Rd3Rf3Qc1
12530 >c1e3 !e6
12540
"""

def square_list(s):
    assert len(s)%2==0,s
    return [chess.parse_square(s[i:i+2]) for i in range(0,len(s),2)]

def lessons(scripts):
    out=[]
    for row in SCENES.strip().splitlines():
        if row.startswith('#'):
            id=int(row[1:])
            script=ops(scripts[id])
            voices=set(voice(script))
            b=chess.Board(None)
            steps=[]
            out.append(dict(id=id,lib=lib(script),steps=steps))
            continue
        v, *fields=row.split()
        info={}
        for f in fields:
            x=f[1:]
            if f=='*':b.clear()
            elif f in ('home','full'):
                b.reset()
                if f=='home':
                    for sq in range(48,64):b.remove_piece_at(sq)
            elif f[0]=='+':
                for i in range(0,len(x),3):
                    b.set_piece_at(chess.parse_square(x[i+1:i+3]), chess.Piece.from_symbol(x[i]))
            elif f[0]=='-':
                for sq in square_list(x):b.remove_piece_at(sq)
            elif f[0]=='>':
                start,end=square_list(x)
                p=b.remove_piece_at(start)
                assert p, (id,row)
                b.set_piece_at(end,p)
                info['arrow']=[start,end]
            elif f[0]=='!':
                if x.startswith('*'):
                    info['lights']=[m.to_square for m in b.legal_moves if m.from_square==chess.parse_square(x[1:])]
                else:info['lights']=square_list(x)
            elif f[0]=='?':
                info['help']=list(map(int,x.split(',')))
            elif f[0]=='@':
                if x.startswith('all'):
                    info['moves']=[m.uci() for m in b.legal_moves if m.from_square in square_list(x[3:])]
                elif x.startswith('any'):
                    info['moves']=[x[3:]+sq for sq in chess.SQUARE_NAMES if sq!=x[3:]]
                else:info['moves']=x.split(',')
                assert info['moves']
                for move in info['moves']:
                    assert b.piece_at(chess.parse_square(move[:2])),(id,row)
                    if id not in (10,23,27,28,29):
                        assert chess.Move.from_uci(move) in b.legal_moves,(id,row,b)
            else:raise ValueError(f)
        board=''.join(b.piece_at(i).symbol() if b.piece_at(i) else '.' for i in range(64))
        for vid in map(int,v.split(',')):
            assert vid in voices, (id,row,vid)
            assert all(h in voices for h in info.get('help',[])),(id,row)
            steps.append(dict(voice=vid,board=board,**info))
    return out

def output(name,data):
    Path(name+'.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(name,len(data))

def main():
    scripts=read_scripts(sys.argv[1])
    puzzles=[build_puzzle(id,ops(s)) for id,s in scripts.items() if 100<id<800 and id%100]
    output('puzzles',puzzles)
    output('lessons',lessons(scripts))

if __name__=='__main__':main()

