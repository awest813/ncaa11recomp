"""Generate verified palette tags for shared Home/Away uniform records.

Each tag changes one RGB component in a private read buffer. Require a
same-width literal with no LZ dependents, outside the shader hash samples.
Re-decode the whole record and verify every changed byte before export.
"""
import csv, hashlib, json, struct, sys
from collections import Counter
from pathlib import Path
from audit_ncaa_assets import Image
from ea_madden import Bits,huffman,symbol,LENGTH_BASE,LENGTH_BITS
from ncaa_uniform_sets import uniform_sources, ROOT, CSM1, read_uniform_record
from match_ncaa_asset_captures import archive
from build_ncaa_logo_registry import key,exact_indexed_source

SLOTS={218:'wildcats',231:'cardinals',234:'lsu',460:'knights'}

def literals(data,size):
    bits=Bits(data)
    out=0
    used=bytearray(size)
    choices={}
    while out<size:
        if bits.read(1):raise ValueError('Unsupported block')
        main=huffman([bits.read(4) for _ in range(285)])
        distances=huffman([bits.read(4) for _ in range(30)])
        codes={}
        for i,item in enumerate(main[1]):
            if item and item[0]<256:
                codes[item[0]]=(item[1],i>>(main[0]-item[1]))
        while True:
            bit=bits.byte*8-bits.pending
            value=symbol(bits,main)
            if value==256:break
            if value<256:
                choices[out]=(bit,codes)
                out+=1
                continue
            code=value-257
            length=LENGTH_BASE[code]+bits.read(LENGTH_BITS[code])
            code=symbol(bits,distances)
            extra=max(0,code//2-1)
            distance=((2+(code&1))<<extra if code>=4 else code)+1+bits.read(extra)
            lo,hi=max(0,out-distance),max(0,out-distance+length)
            used[lo:hi]=bytes([1])*(hi-lo)
            out+=length
    return {p:t for p,t in choices.items() if not used[p]}

def tag(record,part,free):
    data,names,descs,palettes,ranges=record
    _,levels,first,pal=ranges[names.index(part)]
    table=struct.unpack_from('<I',data,28)[0]
    start=struct.unpack_from('<I',data,table+12*pal+8)[0]
    counts=[]
    probes=set()
    for w,h,_,_,size,at in descs[first:first+levels]:
        plane=data[at:at+size].translate(CSM1)
        counts.append(Counter(plane))
        for i in range(16):
            x=((i*37+17)%61+1)*w//64
            y=((i*23+29)%59+2)*h//64
            probes.add(plane[y*w+x])
    options=[]
    for index in set.intersection(*map(set,counts))-probes:
        at=start+index*4
        color=data[at:at+4]
        if palettes[pal].count(color)!=1:continue
        for channel in range(3):
            p=at+channel
            if p not in free:continue
            bit,codes=free[p]
            old=data[p]
            width,code=codes[old]
            for delta in [-1,1,-2,2,-3,3]:
                new=old+delta
                if new not in codes or codes[new][0]!=width:continue
                diff=code^codes[new][1]
                offset=bit//8
                mask=(diff<<(24-bit%8-width)).to_bytes(3,'big')
                options.append((abs(delta),sum(c[index] for c in counts),p,new,offset,mask))
    if not options:raise ValueError('No unique palette tag for '+part)
    return min(options)

def generate(iso):
    with (ROOT/'docs/hd/team-logo-roster.csv').open() as stream: roster=list(csv.DictReader(stream))
    disc=Image(iso)
    tags={}
    with disc.file:
        _,span,records=archive(disc,'DATA/UNIFORM.DAT')
        teams,rows,load,plane,*_=uniform_sources(disc,roster)
        for row in rows:
            slot=int(row['slot'])
            if slot not in SLOTS:continue
            entry=records[slot]
            stored=span.read(entry['offset'],entry['bytes'])
            record=load(row)
            free=literals(stored,len(record[0]))
            modified=bytearray(stored)
            expected=bytearray(record[0])
            edits=[]
            parts=['HELMET']+(['HIPTHIGH'] if slot in (234,460) else [])
            for part in parts:
                _,_,p,new,offset,mask=tag(record,part,free)
                expected[p]=new
                for i,m in enumerate(mask):
                    if m:
                        modified[offset+i]^=m
                        edits.append([offset+i,m])
            result=read_uniform_record(entry,modified)
            assert result[0]==expected
            changes=[]
            for part in parts:
                for n in range(4):
                    a=plane(record,part,n)
                    b=plane(result,part,n)
                    aa=exact_indexed_source(a.tobytes())
                    bb=exact_indexed_source(b.tobytes())
                    digest=key(*a.size,aa)
                    assert digest==key(*a.size,bb)
                    diff=[i for i,(x,y) in enumerate(zip(aa,bb)) if x!=y]
                    assert len(diff)==1 and 4<=diff[0]<1028
                    i=diff[0]
                    changes.append([digest,i,aa[i],bb[i]])
            tags[SLOTS[slot]]=dict(offset=int(row['offset']),length=len(stored),sha256=row['sha256'],edits=edits,changes=changes)
    return tags

if __name__=='__main__':
    print(json.dumps(generate(Path(sys.argv[1])),indent=2))
