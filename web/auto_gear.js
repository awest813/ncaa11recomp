// Add one exact-match descriptor for each shared helmet/pants mip.
// Palette tags change a single RGB channel by one step, outside the
// shader's hash probes. The original source and all art remain intact.
function uniformRegistry(raw,controls,penn,selected) {
  const table=new Uint32Array(raw.buffer,raw.byteOffset+12,raw.byteLength/4-3);
  const [,count,pool]=table;
  const extra=new Map(), keep=new Set(), blocks=new Set([table.length]);
  const check=ok=>{if(!ok) throw Error('Shared gear does not match this artwork pack');};
  const track=x=>{check(x>=pool && x<table.length);blocks.add(x);};
  // Index every original boundary before discarding inactive color choices.
  for (const row of [...penn,...Object.values(controls).flatMap(c=>c.rows)])
    for (const address of row.slice(1)) track(address);
  for(let pos=8196;pos<pool;pos+=6) {
    for(const address of [table[pos+2],table[pos+3]]) {track(address);keep.add(address);}
  }
  // Validate before the first write so a rejected pack stays usable.
  let next=8196;
  for(let bucket=4;bucket<8196;bucket+=2) {
    check(table[bucket]===next);
    next+=6*table[bucket+1];
  }
  check(next===pool && pool===8196+6*count);
  let added=0;
  for (const {tag,rows,automatic=true} of selected) {
    check(rows.length===tag.changes.length);
    for (const [hash,byte,old,value] of tag.changes) {
      const row=rows.find(([index])=>table[index-3]===hash);
      check(row && row.length===3);
      const [index,original,alternate]=row;
      // Quick saves may already contain a tagged texture from a previous game.
      const replacement=automatic ? alternate : table[index];
      const pos=index-3,source=table[pos+2],size=table[pos+1];
      const words=257+((size&65535)*(size>>>16))/4;
      check(!extra.has(pos) && table[pos+5]===4 && table[source]===8 &&
        (table[index]===original || (!automatic && table[index]===alternate)) && source+words<=table.length && byte>=4 && byte<1028 &&
        raw[12+4*source+byte]===old && Math.abs(value-old)===1);
      extra.set(pos,{source,words,byte,value,replacement});
      keep.add(replacement);
      added+=words;
    }
  }
  const order=[...blocks].sort((a,b)=>a-b);
  const addresses=new Map();
  const base=pool+6*extra.size;
  let end=base;
  for(let i=0;i<order.length-1;i++) if(keep.has(order[i])) {
    addresses.set(order[i],end);
    end+=order[i+1]-order[i];
  }
  check(count+extra.size<=8192 && end+added<=table.length);
  // Compact in place towards the start of the pool before making room
  // for descriptors. No second 128 MiB copy at launch.
  const directory=table.slice(0,pool);
  for(let i=0;i<order.length-1;i++) if(keep.has(order[i]))
    table.copyWithin(addresses.get(order[i])-base+pool,order[i],order[i+1]);
  table.copyWithin(base,pool,end-base+pool);
  let cursor=8196;
  for(let bucket=4;bucket<8196;bucket+=2) {
    const start=directory[bucket],stop=start+6*directory[bucket+1];
    table[bucket]=cursor;
    for(let p=start;p<stop;p+=6) {
      table.set(directory.subarray(p,p+6),cursor);
      table[cursor+2]=addresses.get(directory[p+2]);
      table[cursor+3]=addresses.get(directory[p+3]);
      cursor+=6;
      const variant=extra.get(p);
      if (!variant) continue;
      const {source,words,byte,value,replacement}=variant;
      const from=addresses.get(source);
      table.copyWithin(end,from,from+words);
      raw[12+4*end+byte]=value;
      table.copyWithin(cursor,cursor-6,cursor);
      table[cursor+2]=end;
      table[cursor+3]=addresses.get(replacement);
      end+=words;
      cursor+=6;
    }
    table[bucket+1]=(cursor-table[bucket])/6;
  }
  table[1]=count+extra.size;
  table[2]=base;
  table[3]=end-base;
  return raw.subarray(0,12+4*end);
}

// Verify each complete record before enabling its tags. Keep the user's
// original File and cached chunks read-only, including on launch retries.
async function prepareUniformGear(raw,controls,penn,selected,read,digest) {
  const patches=[];
  for(const {tag,automatic=true} of selected) {
    if (!automatic) continue;
    const bytes=await read(tag.offset,tag.length);
    if (bytes.length!==tag.length || await digest(bytes)!==tag.sha256)
      throw Error('Unrecognized uniform data');
    for(const [at,mask] of tag.edits) patches.push([tag.offset+at,bytes[at]^mask]);
  }
  patches.sort((a,b)=>a[0]-b[0]);
  return {registry:uniformRegistry(raw,controls,penn,selected),patches};
}

function uniformReader(read,patches) {
  return (offset,size)=>{
    const bytes=read(offset,size);
    if (offset+size<=patches[0][0] || offset>patches.at(-1)[0]) return bytes;
    return bytes.then(data=>{
      let result=data;
      for(const [at,value] of patches) if (at>=offset && at<offset+data.length) {
        if (result===data) result=new Uint8Array(data);
        result[at-offset]=value;
      }
      return result;
    });
  };
}
