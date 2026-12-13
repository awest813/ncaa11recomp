struct Params {
    v: array<vec4<u32>, 16>,
}

@group(0) @binding(0) var<storage, read_write> vram: array<atomic<u32>>;
@group(0) @binding(1) var<storage, read> tables: array<u32>;
@group(0) @binding(2) var<uniform> params: Params;
@group(0) @binding(3) var<storage, read> data: array<u32>;
@group(0) @binding(4) var<storage, read_write> clut: array<u32>;
@group(0) @binding(5) var<storage, read_write> scratch: array<u32>;
@group(0) @binding(6) var<storage, read> cache: array<u32>;
@group(0) @binding(7) var<storage, read_write> decoded: array<u32>;

override SCALE: u32 = 1u;
override DECODE_THREADS: u32 = 64u;

const PSMCT32: u32 = 0x00u;
const PSMCT24: u32 = 0x01u;
const PSMCT16: u32 = 0x02u;
const PSMCT16S: u32 = 0x0Au;
const PSMT8: u32 = 0x13u;
const PSMT4: u32 = 0x14u;
const PSMT8H: u32 = 0x1Bu;
const PSMT4HL: u32 = 0x24u;
const PSMT4HH: u32 = 0x2Cu;
const PSMZ32: u32 = 0x30u;
const PSMZ24: u32 = 0x31u;
const PSMZ16: u32 = 0x32u;
const PSMZ16S: u32 = 0x3Au;

const T_OFF32: u32 = 0u;
const T_OFFZ32: u32 = 2048u;
const T_OFF16: u32 = 4096u;
const T_OFF16S: u32 = 8192u;
const T_OFFZ16: u32 = 12288u;
const T_OFFZ16S: u32 = 16384u;
const T_OFF8: u32 = 20480u;
const T_OFF4: u32 = 28672u;

const CLUT_ENTRIES: u32 = 512u;

fn clut_bank(cpsm: u32, csa: u32) -> u32 {
    return (csa & select(15u, 31u, cpsm == PSMCT16 || cpsm == PSMCT16S)) * 16u;
}

fn prm(i: u32) -> u32 {
    return params.v[i / 4u][i % 4u];
}

struct Loc {
    word: u32,
    shift: u32,
    mask: u32,
}

fn page_addr(bp: u32, bw: u32, x: u32, y: u32, pw: u32, ph: u32) -> u32 {
    let per_row = bw * 64u / pw;
    return bp * 256u + ((x / pw) + (y / ph) * per_row) * 8192u;
}

fn locate(psm: u32, bp: u32, bw: u32, x: u32, y: u32) -> Loc {
    var a = 0u;
    var shift = 0u;
    var mask = 0xFFFFFFFFu;
    switch psm {
        case 0x30u {
            a = (page_addr(bp, bw, x, y, 64u, 32u) + tables[T_OFF32 + (y & 31u) * 64u + (x & 63u)]) ^ 0x1800u;
        }
        case 0x31u {
            a = (page_addr(bp, bw, x, y, 64u, 32u) + tables[T_OFF32 + (y & 31u) * 64u + (x & 63u)]) ^ 0x1800u;
            mask = 0xFFFFFFu;
        }
        case 0x01u {
            a = page_addr(bp, bw, x, y, 64u, 32u) + tables[T_OFF32 + (y & 31u) * 64u + (x & 63u)];
            mask = 0xFFFFFFu;
        }
        case 0x02u {
            a = page_addr(bp, bw, x, y, 64u, 64u) + tables[T_OFF16 + (y & 63u) * 64u + (x & 63u)];
            shift = (a & 2u) * 8u;
            mask = 0xFFFFu;
        }
        case 0x0Au {
            a = page_addr(bp, bw, x, y, 64u, 64u) + tables[T_OFF16S + (y & 63u) * 64u + (x & 63u)];
            shift = (a & 2u) * 8u;
            mask = 0xFFFFu;
        }
        case 0x32u {
            a = (page_addr(bp, bw, x, y, 64u, 64u) + tables[T_OFF16 + (y & 63u) * 64u + (x & 63u)]) ^ 0x1800u;
            shift = (a & 2u) * 8u;
            mask = 0xFFFFu;
        }
        case 0x3Au {
            a = (page_addr(bp, bw, x, y, 64u, 64u) + tables[T_OFF16S + (y & 63u) * 64u + (x & 63u)]) ^ 0x1800u;
            shift = (a & 2u) * 8u;
            mask = 0xFFFFu;
        }
        case 0x13u {
            a = page_addr(bp, bw, x, y, 128u, 64u) + tables[T_OFF8 + (y & 63u) * 128u + (x & 127u)];
            shift = (a & 3u) * 8u;
            mask = 0xFFu;
        }
        case 0x14u {
            let n = tables[T_OFF4 + (y & 127u) * 128u + (x & 127u)];
            a = page_addr(bp, bw, x, y, 128u, 128u) + n / 2u;
            shift = (a & 3u) * 8u + (n & 1u) * 4u;
            mask = 0xFu;
        }
        case 0x1Bu {
            a = page_addr(bp, bw, x, y, 64u, 32u) + tables[T_OFF32 + (y & 31u) * 64u + (x & 63u)];
            shift = 24u;
            mask = 0xFFu;
        }
        case 0x24u {
            a = page_addr(bp, bw, x, y, 64u, 32u) + tables[T_OFF32 + (y & 31u) * 64u + (x & 63u)];
            shift = 24u;
            mask = 0xFu;
        }
        case 0x2Cu {
            a = page_addr(bp, bw, x, y, 64u, 32u) + tables[T_OFF32 + (y & 31u) * 64u + (x & 63u)];
            shift = 28u;
            mask = 0xFu;
        }
        default {
            a = page_addr(bp, bw, x, y, 64u, 32u) + tables[T_OFF32 + (y & 31u) * 64u + (x & 63u)];
        }
    }
    return Loc((a & 0x3FFFFFu) >> 2u, shift, mask);
}

struct Fmt {
    xor_mask: u32,
    base: u32,
    per_row: u32,
    table: u32,
    bits: u32,
    mask: u32,
}

fn fmt_of(psm: u32, bp: u32, bw: u32) -> Fmt {
    var pws = 6u;
    var phs = 5u;
    var table = T_OFF32;
    var xor_mask = 0u;
    var amask = 0u;
    var nbit = 0u;
    var fixed = 0u;
    var mask = 0xFFFFFFFFu;
    switch psm {
        case 0x30u {
            table = T_OFF32;
            xor_mask = 0x1800u;
        }
        case 0x31u {
            table = T_OFF32;
            xor_mask = 0x1800u;
            mask = 0xFFFFFFu;
        }
        case 0x01u {
            mask = 0xFFFFFFu;
        }
        case 0x02u {
            phs = 6u;
            table = T_OFF16;
            amask = 2u;
            mask = 0xFFFFu;
        }
        case 0x0Au {
            phs = 6u;
            table = T_OFF16S;
            amask = 2u;
            mask = 0xFFFFu;
        }
        case 0x32u {
            phs = 6u;
            table = T_OFF16;
            xor_mask = 0x1800u;
            amask = 2u;
            mask = 0xFFFFu;
        }
        case 0x3Au {
            phs = 6u;
            table = T_OFF16S;
            xor_mask = 0x1800u;
            amask = 2u;
            mask = 0xFFFFu;
        }
        case 0x13u {
            pws = 7u;
            phs = 6u;
            table = T_OFF8;
            amask = 3u;
            mask = 0xFFu;
        }
        case 0x14u {
            pws = 7u;
            phs = 7u;
            table = T_OFF4;
            amask = 3u;
            nbit = 1u;
            mask = 0xFu;
        }
        case 0x1Bu {
            fixed = 24u;
            mask = 0xFFu;
        }
        case 0x24u {
            fixed = 24u;
            mask = 0xFu;
        }
        case 0x2Cu {
            fixed = 28u;
            mask = 0xFu;
        }
        default {
        }
    }
    return Fmt(xor_mask, bp * 256u, (bw * 64u) >> pws, table, pws | (phs << 4u) | (amask << 8u) | (nbit << 10u) | (fixed << 11u), mask);
}

fn addr(f: Fmt, x: u32, y: u32) -> Loc {
    let pws = f.bits & 15u;
    let phs = (f.bits >> 4u) & 15u;
    let amask = (f.bits >> 8u) & 3u;
    let nbit = (f.bits >> 10u) & 1u;
    let n = tables[f.table + ((y & ((1u << phs) - 1u)) << pws) + (x & ((1u << pws) - 1u))];
    let a = (f.base + ((x >> pws) + (y >> phs) * f.per_row) * 8192u + (n >> nbit)) ^ f.xor_mask;
    return Loc((a & 0x3FFFFFu) >> 2u, (f.bits >> 11u) + (a & amask) * 8u + (n & nbit) * 4u, f.mask);
}

fn load_at(l: Loc, k: u32) -> u32 {
    return (atomicLoad(&vram[l.word * SCALE * SCALE + k]) >> l.shift) & l.mask;
}

fn read_sample(psm: u32, bp: u32, bw: u32, x: u32, y: u32, k: u32) -> u32 {
    let l = locate(psm, bp, bw, x, y);
    return (atomicLoad(&vram[l.word * SCALE * SCALE + k]) >> l.shift) & l.mask;
}

fn read_pixel(psm: u32, bp: u32, bw: u32, x: u32, y: u32) -> u32 {
    return read_sample(psm, bp, bw, x, y, 0u);
}

fn store(l: Loc, k: u32, value: u32) {
    let w = l.word * SCALE * SCALE + k;
    if (l.mask == 0xFFFFFFFFu) {
        atomicStore(&vram[w], value);
        return;
    }
    atomicAnd(&vram[w], ~(l.mask << l.shift));
    atomicOr(&vram[w], (value & l.mask) << l.shift);
}

fn write_sample(psm: u32, bp: u32, bw: u32, x: u32, y: u32, k: u32, value: u32) {
    store(locate(psm, bp, bw, x, y), k, value);
}

fn write_pixel(psm: u32, bp: u32, bw: u32, x: u32, y: u32, value: u32) {
    let l = locate(psm, bp, bw, x, y);
    for (var k = 0u; k < SCALE * SCALE; k = k + 1u) {
        store(l, k, value);
    }
}

fn bits_at(offset: u32, bit: u32, count: u32) -> u32 {
    let w = offset + bit / 32u;
    let s = bit % 32u;
    var v = data[w] >> s;
    if (s + count > 32u) {
        v = v | (data[w + 1u] << (32u - s));
    }
    if (count == 32u) {
        return v;
    }
    return v & ((1u << count) - 1u);
}

fn cache_bits_at(offset: u32, bit: u32, count: u32) -> u32 {
    let w = offset + bit / 32u;
    let s = bit % 32u;
    var v = cache[w] >> s;
    if (s + count > 32u) {
        v = v | (cache[w + 1u] << (32u - s));
    }
    if (count == 32u) {
        return v;
    }
    return v & ((1u << count) - 1u);
}


@compute @workgroup_size(64)
fn upload(@builtin(global_invocation_id) gid: vec3<u32>) {
    let i = gid.x + gid.y * 64u * 1024u;
    if (i >= prm(2u)) {
        return;
    }
    let records = prm(0u);
    var lo = 0u;
    var hi = prm(1u);
    while (hi - lo > 1u) {
        let mid = (lo + hi) / 2u;
        if (data[records + mid * 12u + 11u] <= i) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    let r = records + lo * 12u;
    let k = i - data[r + 11u];
    let rrw = data[r + 5u];
    let p = data[r + 6u] + k;
    let x = (data[r + 3u] + p % rrw) & 0x7FFu;
    let y = (data[r + 4u] + p / rrw) & 0x7FFu;
    let bpp = data[r + 10u] & 0xFFu;
    var v = 0u;
    if ((data[r + 10u] & 0x80000000u) != 0u) {
        v = cache_bits_at(data[r + 8u], data[r + 9u] + k * bpp, bpp);
    } else {
        v = bits_at(data[r + 8u], data[r + 9u] + k * bpp, bpp);
    }
    write_pixel(data[r + 2u], data[r], data[r + 1u], x, y, v);
}

@compute @workgroup_size(64)
fn copy_read(@builtin(global_invocation_id) gid: vec3<u32>) {
    let i = gid.x + gid.y * 64u * 1024u;
    let w = prm(5u);
    let n = SCALE * SCALE;
    if (i >= w * prm(6u) * n) {
        return;
    }
    let pixel = i / n;
    let x = (prm(3u) + pixel % w) & 0x7FFu;
    let y = (prm(4u) + pixel / w) & 0x7FFu;
    scratch[i] = read_sample(prm(2u), prm(0u), prm(1u), x, y, i % n);
}

@compute @workgroup_size(64)
fn copy_write(@builtin(global_invocation_id) gid: vec3<u32>) {
    let i = gid.x + gid.y * 64u * 1024u;
    let w = prm(5u);
    let h = prm(6u);
    let n = SCALE * SCALE;
    if (i >= w * h * n) {
        return;
    }
    let dir = prm(7u);
    let k = i % n;
    let x = (i / n) % w;
    let y = (i / n) / w;
    var sx = x;
    var sy = y;
    if ((dir & 1u) != 0u) {
        sx = w - 1u - x;
    }
    if ((dir & 2u) != 0u) {
        sy = h - 1u - y;
    }
    write_sample(prm(2u), prm(0u), prm(1u), (prm(3u) + x) & 0x7FFu, (prm(4u) + y) & 0x7FFu, k, scratch[(sy * w + sx) * n + k]);
}

fn palette_entry(r: u32, slot: u32, previous: u32) -> u32 {
    let cbp = data[r + 2u];
    let cpsm = data[r + 3u];
    let csm = data[r + 4u];
    let csa = data[r + 5u];
    let eight = data[r + 6u] != 0u;
    let bank = clut_bank(cpsm, csa);
    if (csm != 0u) {
        let index = select(slot - bank, (slot - csa * 16u) & 511u, eight);
        if (index < select(16u, 256u, eight)) {
            return read_pixel(cpsm, cbp, data[r + 7u], data[r + 8u] * 16u + index, data[r + 9u]);
        }
    } else if (eight) {
        let first = select(0u, bank, cpsm == PSMCT32);
        if (slot >= first && slot < 256u) {
            let j = (slot & ~0x18u) | ((slot & 0x08u) << 1u) | ((slot & 0x10u) >> 1u);
            return read_pixel(cpsm, cbp, 1u, j & 15u, j >> 4u);
        }
    } else {
        let index = slot - bank;
        if (index < 16u) {
            return read_pixel(cpsm, cbp, 1u, index & 7u, index >> 3u);
        }
    }
    return previous;
}

@compute @workgroup_size(256)
fn load_clut(@builtin(local_invocation_index) k: u32) {
    let base = prm(0u);
    let src = data[base] * CLUT_ENTRIES;
    // CSM1 32-bit palettes occupy one page. Both logical offsets
    // depend only on this lane, so a chain can reuse the swizzles.
    let j = (k & ~0x18u) | ((k & 8u) << 1u) | ((k & 16u) >> 1u);
    let off8 = tables[T_OFF32 + (j >> 4u) * 64u + (j & 15u)];
    let off4 = tables[T_OFF32 + ((k & 8u) << 3u) + (k & 7u)];
    var low = clut[src + k];
    var high = clut[src + k + 256u];
    // Each job in the group starts with the preceding job's palette. A lane
    // owns the same two entries throughout, including entries a load preserves.
    for (var n = 0u; n < prm(1u); n += 1u) {
        let r = base + n * 12u;
        let dst = data[r + 1u] * CLUT_ENTRIES;
        if (data[r + 3u] == PSMCT32 && data[r + 4u] == 0u) {
            // Only the first 256 slots can change in this layout.
            let bank = (data[r + 5u] & 15u) << 4u;
            let eight = data[r + 6u] != 0u;
            if (select((k & 0xF0u) == bank, k >= bank, eight)) {
                let addr32 = (data[r + 2u] * 256u + select(off4, off8, eight)) & 0x3FFFFFu;
                low = atomicLoad(&vram[(addr32 >> 2u) * SCALE * SCALE]);
            }
        } else {
            low = palette_entry(r, k, low);
            high = palette_entry(r, k + 256u, high);
        }
        clut[dst + k] = low;
        clut[dst + k + 256u] = high;
    }
}

@compute @workgroup_size(8, 8)
fn display(@builtin(global_invocation_id) gid: vec3<u32>) {
    let w = prm(5u) * SCALE;
    let h = prm(6u) * SCALE;
    if (gid.x >= w || gid.y >= h) {
        return;
    }
    let psm = prm(2u);
    var sy = gid.y;
    if (prm(7u) != 0u) {
        sy = gid.y / 2u;
    }
    var c = read_sample(psm, prm(0u), prm(1u), prm(3u) + gid.x / SCALE, prm(4u) + sy / SCALE, (sy % SCALE) * SCALE + gid.x % SCALE);
    if (psm == PSMCT16 || psm == PSMCT16S) {
        c = ((c & 0x1Fu) << 3u) | ((c & 0x3E0u) << 6u) | ((c & 0x7C00u) << 9u);
    }
    scratch[prm(8u) + gid.y * w + gid.x] = c | 0xFF000000u;
}

struct Setup {
    flags: u32,
    fpsm: u32,
    fbmsk: u32,
    modes: u32,
    aref: u32,
    fix: u32,
    tbp: u32,
    tbw: u32,
    tpsm: u32,
    tw: u32,
    th: u32,
    cpsm: u32,
    csa: u32,
    i8_clut_base: u32,
    minu: u32,
    maxu: u32,
    minv: u32,
    maxv: u32,
    ta0: u32,
    ta1: u32,
    fogcol: u32,
    clut: u32,
    zmax: u32,
    dec: u32,
    base: u32,
    mip: u32,
    tf: Fmt,
}

const F_IIP: u32 = 1u;
const F_TME: u32 = 2u;
const F_FGE: u32 = 4u;
const F_ABE: u32 = 8u;
const F_FST: u32 = 16u;
const F_ZMSK: u32 = 32u;
const F_ATE: u32 = 64u;
const F_DATE: u32 = 128u;
const F_DATM: u32 = 256u;
const F_ZTE: u32 = 512u;
const F_PABE: u32 = 1024u;
const F_COLCLAMP: u32 = 2048u;
const F_FBA: u32 = 4096u;
const F_TCC: u32 = 8192u;
const F_BILINEAR: u32 = 16384u;
const F_AEM: u32 = 32768u;
const F_DTHE: u32 = 65536u;

fn load_setup(at: u32) -> Setup {
    var s: Setup;
    s.base = at;
    s.mip = data[at + 31u];
    s.flags = data[at];
    s.fpsm = data[at + 3u];
    s.fbmsk = data[at + 4u];
    s.modes = data[at + 7u];
    s.aref = data[at + 8u];
    s.fix = data[at + 9u];
    s.tbp = data[at + 12u];
    s.tbw = data[at + 13u];
    s.tpsm = data[at + 14u];
    s.tw = data[at + 15u] & 0xFFu;
    s.th = data[at + 15u] >> 8u;
    s.cpsm = data[at + 16u];
    let banks = data[at + 17u];
    s.csa = banks & 31u;
    s.i8_clut_base = banks >> 8u;
    s.minu = data[at + 18u] & 0xFFFFu;
    s.maxu = data[at + 18u] >> 16u;
    s.minv = data[at + 19u] & 0xFFFFu;
    s.maxv = data[at + 19u] >> 16u;
    s.ta0 = data[at + 20u] & 0xFFu;
    s.ta1 = (data[at + 20u] >> 8u) & 0xFFu;
    s.fogcol = data[at + 21u];
    s.clut = data[at + 22u];
    s.zmax = data[at + 23u];
    s.dec = data[at + 24u];
    s.tf = fmt_of(s.tpsm, s.tbp, s.tbw);
    return s;
}

fn has(s: Setup, f: u32) -> bool {
    return (s.flags & f) != 0u;
}

fn mode(s: Setup, shift: u32, bits: u32) -> u32 {
    return (s.modes >> shift) & ((1u << bits) - 1u);
}

// Preserve the seven fractional Gouraud bits through texture multiplication.
fn modulate_color(texture: i32, shade: f32) -> i32 {
    return (texture * i32(shade * 128.0)) >> 14u;
}

fn clamp255(v: i32) -> i32 {
    return clamp(v, 0, 255);
}

fn expand16(c: u32, s: Setup) -> u32 {
    let r = (c & 0x1Fu) << 3u;
    let g = ((c >> 5u) & 0x1Fu) << 3u;
    let b = ((c >> 10u) & 0x1Fu) << 3u;
    var a = s.ta0;
    if ((c & 0x8000u) != 0u) {
        a = s.ta1;
    } else if (has(s, F_AEM) && (c & 0x7FFFu) == 0u) {
        a = 0u;
    }
    return r | (g << 8u) | (b << 16u) | (a << 24u);
}

fn wrap_coord(v: i32, size: i32, m: u32, mn: u32, mx: u32) -> i32 {
    switch m {
        case 0u {
            return v & (size - 1);
        }
        case 1u {
            return clamp(v, 0, size - 1);
        }
        case 2u {
            return clamp(v, i32(mn), i32(mx));
        }
        default {
            return i32((u32(v) & mn) | mx);
        }
    }
}

fn texel_x(s: Setup, xi: i32) -> u32 {
    return u32(wrap_coord(xi, 1 << s.tw, mode(s, 24u, 2u), s.minu, s.maxu));
}

fn texel_y(s: Setup, yi: i32) -> u32 {
    return u32(wrap_coord(yi, 1 << s.th, mode(s, 26u, 2u), s.minv, s.maxv));
}

var<private> snapshot_lo: u32 = 0u;
var<private> snapshot_hi: u32 = 0u;
var<private> snapshot_stride: u32 = 1u;
var<private> snapshot_run: u32 = 1u;

fn load_texel(l: Loc, k: u32) -> u32 {
    if (l.word >= snapshot_lo && l.word < snapshot_hi && (l.word - snapshot_lo) % snapshot_stride < snapshot_run) {
        return (scratch[(l.word - snapshot_lo) * SCALE * SCALE + k] >> l.shift) & l.mask;
    }
    return load_at(l, k);
}

const REPLACEMENT_CHECK: u32 = 0x80000000u;

fn fetch(s: Setup, xi: i32, yi: i32, k: u32) -> u32 {
    let x = texel_x(s, xi);
    let y = texel_y(s, yi);
    if (s.dec < REPLACEMENT_CHECK) {
        return decoded[s.dec + (y << s.tw) + x];
    }
    return convert(s, load_texel(addr(s.tf, x, y), k));
}

fn convert(s: Setup, raw: u32) -> u32 {
    switch s.tpsm {
        case 0x00u, 0x30u {
            return raw;
        }
        case 0x01u, 0x31u {
            var a = s.ta0;
            if (has(s, F_AEM) && (raw & 0xFFFFFFu) == 0u) {
                a = 0u;
            }
            return (raw & 0xFFFFFFu) | (a << 24u);
        }
        case 0x02u, 0x0Au, 0x32u, 0x3Au {
            return expand16(raw, s);
        }
        case 0x13u, 0x1Bu {
            let group = min((raw & 240u) + s.i8_clut_base, 240u);
            let e = clut[s.clut * CLUT_ENTRIES + group + (raw & 15u)];
            if (s.cpsm == PSMCT32 || s.cpsm == PSMCT24) {
                return e;
            }
            return expand16(e, s);
        }
        case 0x14u, 0x24u, 0x2Cu {
            let e = clut[s.clut * CLUT_ENTRIES + clut_bank(s.cpsm, s.csa) + (raw & 15u)];
            if (s.cpsm == PSMCT32 || s.cpsm == PSMCT24) {
                return e;
            }
            return expand16(e, s);
        }
        default {
            return raw;
        }
    }
}

fn expand16_quad(raw: vec4<u32>, s: Setup) -> vec4<u32> {
    let rgb = ((raw & vec4<u32>(0x001Fu)) << vec4<u32>(3u)) |
              ((raw & vec4<u32>(0x03E0u)) << vec4<u32>(6u)) |
              ((raw & vec4<u32>(0x7C00u)) << vec4<u32>(9u));
    var alpha = vec4<u32>(s.ta0);
    if (has(s, F_AEM)) {
        alpha = select(alpha, vec4<u32>(0u), (raw & vec4<u32>(0x7FFFu)) == vec4<u32>(0u));
    }
    alpha = select(alpha, vec4<u32>(s.ta1), (raw & vec4<u32>(0x8000u)) != vec4<u32>(0u));
    return rgb | (alpha << vec4<u32>(24u));
}

fn palette_quad(s: Setup, indices: vec4<u32>) -> vec4<u32> {
    let at = vec4<u32>(s.clut * CLUT_ENTRIES) + indices;
    let colors = vec4<u32>(clut[at.x], clut[at.y], clut[at.z], clut[at.w]);
    if (s.cpsm == PSMCT32 || s.cpsm == PSMCT24) {
        return colors;
    }
    return expand16_quad(colors, s);
}

fn convert_quad(s: Setup, raw: vec4<u32>) -> vec4<u32> {
    switch s.tpsm {
        case 0x01u, 0x31u {
            let rgb = raw & vec4<u32>(0xFFFFFFu);
            var alpha = vec4<u32>(s.ta0);
            if (has(s, F_AEM)) {
                alpha = select(alpha, vec4<u32>(0u), rgb == vec4<u32>(0u));
            }
            return rgb | (alpha << vec4<u32>(24u));
        }
        case 0x02u, 0x0Au, 0x32u, 0x3Au {
            return expand16_quad(raw, s);
        }
        case 0x13u, 0x1Bu {
            let groups = min((raw & vec4<u32>(240u)) + vec4<u32>(s.i8_clut_base), vec4<u32>(240u));
            return palette_quad(s, groups + (raw & vec4<u32>(15u)));
        }
        case 0x14u, 0x24u, 0x2Cu {
            let indices = vec4<u32>(clut_bank(s.cpsm, s.csa)) + (raw & vec4<u32>(15u));
            return palette_quad(s, indices);
        }
        default {
            return raw;
        }
    }
}

fn texture_fixed(value: f32) -> i32 {
    let scaled = value * 65536.0;
    if (!(scaled >= -2147483648.0 && scaled < 2147483648.0)) {
        return bitcast<i32>(0x80000000u);
    }
    return i32(scaled);
}

fn hd_address(value: vec2<i32>, size: vec2<i32>, repeat: vec2<bool>) -> vec2<i32> {
    return select(clamp(value, vec2<i32>(0), size - vec2<i32>(1)), value & (size - vec2<i32>(1)), repeat);
}

fn indexed_mark_color(base: u32, pixel: u32) -> u32 {
    let bits = tables[base];
    let shift = select(3u, 2u, bits == 8u);
    let packed = tables[base + 1u + (1u << bits) + (pixel >> shift)];
    let index = (packed >> ((pixel * bits) & 31u)) & ((1u << bits) - 1u);
    return tables[base + 1u + index];
}

override TILED_TEAM_ART: bool = false;

fn hd_color(base: u32, pixel: u32) -> u32 {
    if ((base & 0x80000000u) != 0u) {
        let art = base & 0x7fffffffu;
        if (!TILED_TEAM_ART) {
            return indexed_mark_color(art, pixel);
        }
        let encoding = tables[art];
        if ((encoding & 256u) == 0u) {
            return indexed_mark_color(art, pixel);
        }
        let bits = encoding & 255u;
        let palette = art + 3u;
        let log_width = tables[art + 1u];
        let x = pixel & ((1u << log_width) - 1u);
        let y = pixel >> log_width;
        let tile = ((y >> 3u) << (log_width - 3u)) + (x >> 3u);
        let map = palette + (1u << bits);
        let index_word = tables[map + (tile >> 1u)];
        let tile_index = (index_word >> ((tile & 1u) * 16u)) & 65535u;
        let per_word = 32u / bits;
        let texel = (y & 7u) * 8u + (x & 7u);
        let packed = tables[map + tables[art + 2u] + tile_index * (64u / per_word) + texel / per_word];
        let index = (packed >> ((texel % per_word) * bits)) & ((1u << bits) - 1u);
        return tables[palette + index];
    }
    return decoded[base + pixel];
}

fn sample_hd(base: u32, size: vec2<i32>, uv: vec2<i32>, linear: bool, use_alpha: bool, repeat: vec2<bool>) -> u32 {
    if (!linear) {
        let p = uv >> vec2<u32>(16u);
        return hd_color(base, u32(p.y * size.x + p.x));
    }
    // Keep the filter inside the verified image. Padded GS rows can
    // contain unrelated pixels and must not bleed into the HD artwork.
    let center = uv - vec2<i32>(32768);
    let lo = center >> vec2<u32>(16u);
    let a = hd_address(lo, size, repeat);
    let b = hd_address(lo + vec2<i32>(1), size, repeat);
    let row_a = u32(a.y * size.x);
    let row_b = u32(b.y * size.x);
    let f = vec2<f32>((bitcast<vec2<u32>>(center) >> vec2<u32>(8u)) & vec2<u32>(255u)) / 256.0;
    let c00 = unpack4x8unorm(hd_color(base, row_a + u32(a.x)));
    let c10 = unpack4x8unorm(hd_color(base, row_a + u32(b.x)));
    let c01 = unpack4x8unorm(hd_color(base, row_b + u32(a.x)));
    let c11 = unpack4x8unorm(hd_color(base, row_b + u32(b.x)));
    let color = mix(mix(c00, c10, f.x), mix(c01, c11, f.x), f.y);
    // RGB-only draws ignore texture alpha. For alpha draws, keep colors
    // in uncovered texels out of the filter by premultiplying the taps.
    if (!use_alpha || color.a == 0.0 || all(vec4<f32>(c00.a, c10.a, c01.a, c11.a) == vec4<f32>(c00.a))) {
        return pack4x8unorm(color);
    }
    let top = mix(c00.rgb * c00.a, c10.rgb * c10.a, f.x);
    let bottom = mix(c01.rgb * c01.a, c11.rgb * c11.a, f.x);
    return pack4x8unorm(vec4<f32>(mix(top, bottom, f.y) / color.a, color.a));
}

fn sample_fixed(s: Setup, uf: i32, vf: i32, k: u32) -> u32 {
    if (!has(s, F_BILINEAR)) {
        return fetch(s, uf >> 16u, vf >> 16u, k);
    }
    let u = bitcast<u32>(uf) - 0x8000u;
    let v = bitcast<u32>(vf) - 0x8000u;
    let x0 = bitcast<i32>(u) >> 16u;
    let y0 = bitcast<i32>(v) >> 16u;
    let fx = (u >> 12u) & 15u;
    let fy = (v >> 12u) & 15u;
    let xa = texel_x(s, x0);
    let xb = texel_x(s, x0 + 1);
    let ya = texel_y(s, y0);
    let yb = texel_y(s, y0 + 1);
    if (s.dec < REPLACEMENT_CHECK) {
        let row_a = s.dec + (ya << s.tw);
        let row_b = s.dec + (yb << s.tw);
        return blend4(decoded[row_a + xa], decoded[row_a + xb], decoded[row_b + xa], decoded[row_b + xb], fx, fy);
    }
    let raw = vec4<u32>(
        load_texel(addr(s.tf, xa, ya), k),
        load_texel(addr(s.tf, xb, ya), k),
        load_texel(addr(s.tf, xa, yb), k),
        load_texel(addr(s.tf, xb, yb), k));
    let colors = convert_quad(s, raw);
    return blend4(colors.x, colors.y, colors.z, colors.w, fx, fy);
}

fn mip_log_q(q: f32) -> f32 {
    let bits = bitcast<u32>(select(q, 1.0, q == 0.0));
    let exponent = f32(i32((bits >> 23u) & 255u) - 127);
    let m = bitcast<f32>((bits & 0x7FFFFFu) | 0x3F800000u);
    let a = 0.204446009836232697516 * m;
    let b = a - 1.04913055217340124191;
    let d = b * m;
    let p = d + 2.28330284476918490682;
    return p * (m - 1.0) + exponent;
}

fn clamp_hd_region(uv: i32, mode: u32, low: u32, high: u32) -> i32 {
    // Outside the region, both GS filter taps address its outermost texel.
    // Bound the HD sample to that texel's center to stay inside the atlas cell.
    if (mode == 2u) {
        return clamp(uv, i32(low) * 65536 + 32768, i32(high) * 65536 + 32768);
    }
    return uv;
}

fn sample_base(s: Setup, uf: i32, vf: i32, k: u32) -> u32 {
    if (s.dec >= REPLACEMENT_CHECK && s.dec != 0xFFFFFFFFu) {
        let match_offset = s.dec & ~REPLACEMENT_CHECK;
        let base = decoded[match_offset];
        if (base != 0u) {
            let geometry = decoded[match_offset + 2u];
            let width = i32(geometry & 65535u);
            let height = i32(decoded[match_offset + 1u]);
            let scale = i32((geometry >> 16u) & 255u);
            let size = vec2<i32>(width, height);
            // A verified mip chain uses the level dimensions directly.
            // Standalone marks honor region clamps. Padded images fall
            // through to the original GS texels outside the verified area.
            let mipChain = ((geometry >> 24u) & 15u) != 0u;
            let region = (geometry & 0x80000000u) != 0u;
            var uv = vec2<i32>(uf, vf);
            var repeat = vec2<bool>(false);
            if (mipChain || region) {
                let mu = mode(s, 24u, 2u);
                let mv = mode(s, 26u, 2u);
                repeat = vec2<bool>(mu == 0u, mv == 0u);
                if (!mipChain) {
                    uv = vec2<i32>(clamp_hd_region(uf, mu, s.minu, s.maxu), clamp_hd_region(vf, mv, s.minv, s.maxv));
                }
                uv = hd_address(uv, size << vec2<u32>(16u), repeat);
            }
            if (mipChain || region || (uf >= 0 && uf < (width << 16u) && vf >= 0 && vf < (height << 16u))) {
                return sample_hd(base, size * scale, uv * scale, has(s, F_BILINEAR), has(s, F_TCC), repeat);
            }
        }
    }
    return sample_fixed(s, uf, vf, k);
}

fn sample_level(s: Setup, uf: i32, vf: i32, level: u32, linear: bool, k: u32) -> u32 {
    var t = s;
    t.flags = (s.flags & ~F_BILINEAR) | select(0u, F_BILINEAR, linear);
    if (level != 0u) {
        let desc = data[s.base + 24u + level];
        t.tbp = desc & 16383u;
        t.tbw = desc >> 14u;
        t.tw = u32(max(0, i32(s.tw) - i32(level)));
        t.th = u32(max(0, i32(s.th) - i32(level)));
        t.minu = s.minu >> level; t.maxu = s.maxu >> level;
        t.minv = s.minv >> level; t.maxv = s.maxv >> level;
        t.tf = fmt_of(t.tpsm, t.tbp, t.tbw);
        t.dec = 0xFFFFFFFFu;
        if (s.dec >= REPLACEMENT_CHECK && s.dec != 0xFFFFFFFFu) {
            let root = s.dec & ~REPLACEMENT_CHECK;
            if (decoded[root] != 0u && level < ((decoded[root + 2u] >> 24u) & 15u)) {
                t.dec = REPLACEMENT_CHECK | (root + level * 3u);
            }
        }
    }
    return sample_base(t, uf >> level, vf >> level, k);
}

fn sample(s: Setup, u: f32, v: f32, q: f32, k: u32) -> u32 {
    let uf = texture_fixed(u); let vf = texture_fixed(v);
    let mxl = min(6u, (s.mip >> 1u) & 7u);
    var linear = has(s, F_BILINEAR);
    var fixed = 0u;
    var level = 0u;
    var tri = false;
    if (mxl != 0u) {
        let bias = f32(bitcast<i32>(s.mip << 11u) >> 20u) / 16.0;
        var lod = bias;
        if ((s.mip & 1u) == 0u && !has(s, F_FST)) {
            lod = bias - mip_log_q(q) * f32(1u << ((s.mip >> 7u) & 3u));
        }
        let mode = (s.mip >> 4u) & 7u;
        linear = select(linear, mode == 1u || (mode & 4u) != 0u, lod > 0.0);
        if (mode >= 2u && mode <= 5u) {
            tri = (mode & 1u) != 0u;
            let limit = (mxl << 16u) - select(0u, 1u, tri);
            fixed = u32(clamp(lod * 65536.0, 0.0, f32(limit)));
            level = select((fixed + 32768u) >> 16u, fixed >> 16u, tri);
        }
    }
    var a = 0u;
    var b = 0u;
    // Use a single sampling call site so the raster pipeline can share
    // the inlined VRAM and artwork filters across all LOD modes. Only
    // a nonzero 15-bit trilinear fraction needs a second texture read.
    for (var tap = 0u; tap < 2u; tap++) {
        let color = sample_level(s, uf, vf, level + tap, linear, k);
        if (tap == 0u) {
            if (!tri || ((fixed & 65535u) >> 1u) == 0u) { return color; }
            a = color;
        } else {
            b = color;
        }
    }
    let fraction = i32((fixed & 65535u) >> 1u);
    var out = 0u;
    for (var shift = 0u; shift < 32u; shift += 8u) {
        let x = i32((a >> shift) & 255u); let y = i32((b >> shift) & 255u);
        out |= u32(x + (((y - x) * fraction) >> 15u)) << shift;
    }
    return out;
}

fn blend4(c00: u32, c10: u32, c01: u32, c11: u32, fx: u32, fy: u32) -> u32 {
    var out = 0u;
    for (var ch = 0u; ch < 32u; ch = ch + 8u) {
        let a = (c00 >> ch) & 0xFFu;
        let b = (c10 >> ch) & 0xFFu;
        let c = (c01 >> ch) & 0xFFu;
        let d = (c11 >> ch) & 0xFFu;
        let top = (a * (16u - fx) + b * fx) >> 4u;
        let bottom = (c * (16u - fx) + d * fx) >> 4u;
        out = out | (((top * (16u - fy) + bottom * fy) >> 4u) << ch);
    }
    return out;
}

override RASTER_CT32_Z16S: bool = false;
override RASTER_FOG_MODULATE: bool = false;

fn read_frame(s: Setup, l: Loc, k: u32) -> u32 {
    let raw = load_at(l, k);
    if (RASTER_CT32_Z16S) {
        return raw;
    }
    switch s.fpsm {
        case 0x01u {
            return raw | 0x80000000u;
        }
        case 0x02u, 0x0Au {
            var a = 0u;
            if ((raw & 0x8000u) != 0u) {
                a = 0x80000000u;
            }
            return ((raw & 0x1Fu) << 3u) | (((raw >> 5u) & 0x1Fu) << 11u) | (((raw >> 10u) & 0x1Fu) << 19u) | a;
        }
        default {
            return raw;
        }
    }
}

fn pack16(v: u32) -> u32 {
    var a = 0u;
    if ((v & 0x80000000u) != 0u) {
        a = 0x8000u;
    }
    return ((v >> 3u) & 0x1Fu) | (((v >> 11u) & 0x1Fu) << 5u) | (((v >> 19u) & 0x1Fu) << 10u) | a;
}

fn write_frame(s: Setup, l: Loc, k: u32, c: u32, mask: u32) {
    switch select(s.fpsm, PSMCT32, RASTER_CT32_Z16S) {
        case 0x02u, 0x0Au {
            let old = load_at(l, k);
            var m16 = pack16(mask);
            if ((mask & 0x80000000u) != 0u) {
                m16 = m16 | 0x8000u;
            }
            store(l, k, (pack16(c) & ~m16) | (old & m16));
        }
        case 0x01u {
            let l32 = Loc(l.word, 0u, 0xFFFFFFFFu);
            let old = load_at(l32, k);
            let m = mask | 0xFF000000u;
            store(l32, k, (c & ~m) | (old & m));
        }
        default {
            var v = c;
            if (mask != 0u) {
                let old = load_at(l, k);
                v = (c & ~mask) | (old & mask);
            }
            store(l, k, v);
        }
    }
}

struct Attr {
    r: f32,
    g: f32,
    b: f32,
    a: f32,
    s: f32,
    t: f32,
    q: f32,
    f: f32,
    z: u32,
    lod_q: f32,
}

var<private> raster_color: Loc;
var<private> raster_depth: Loc;

fn passes_depth(s: Setup, z: u32, zmax: u32, k: u32) -> bool {
    let test = mode(s, 8u, 2u);
    if (test < 2u) {
        return test == 1u;
    }
    let old = load_at(raster_depth, k) & zmax;
    return z > old || (test == 2u && z == old);
}

fn plot(s: Setup, x: i32, y: i32, k: u32, at: Attr) {
    let scanmsk = mode(s, 28u, 2u);
    if (scanmsk == 2u && (y & 1) == 0) {
        return;
    }
    if (scanmsk == 3u && (y & 1) != 0) {
        return;
    }
    let zmax = select(s.zmax, 0xFFFFu, RASTER_CT32_Z16S);
    let z = min(at.z, zmax);
    let fl = raster_color;
    let zl = raster_depth;

    var dst = 0u;
    var have_dst = false;
    if (!RASTER_FOG_MODULATE && has(s, F_DATE)) {
        dst = read_frame(s, fl, k);
        have_dst = true;
        if (((dst & 0x80000000u) != 0u) != has(s, F_DATM)) {
            return;
        }
    }

    let zte = has(s, F_ZTE);
    if (RASTER_KIND != 0u && zte && !passes_depth(s, z, zmax, k)) {
        return;
    }

    var r = i32(at.r);
    var g = i32(at.g);
    var b = i32(at.b);
    var a = i32(at.a);
    if (has(s, F_TME)) {
        var u: f32;
        var v: f32;
        if (has(s, F_FST)) {
            u = at.s / 16.0;
            v = at.t / 16.0;
        } else {
            var q = at.q;
            if (q == 0.0) {
                q = 1.0;
            }
            u = at.s / q * f32(1u << s.tw);
            v = at.t / q * f32(1u << s.th);
        }
        let t = sample(s, u, v, at.lod_q, k);
        let tr = i32(t & 0xFFu);
        let tg = i32((t >> 8u) & 0xFFu);
        let tb = i32((t >> 16u) & 0xFFu);
        let ta = i32(t >> 24u);
        let tcc = has(s, F_TCC);
        switch select(mode(s, 20u, 2u), 0u, RASTER_FOG_MODULATE) {
            case 0u {
                r = clamp255(modulate_color(tr, at.r));
                g = clamp255(modulate_color(tg, at.g));
                b = clamp255(modulate_color(tb, at.b));
                if (tcc) {
                    a = clamp255(modulate_color(ta, at.a));
                }
            }
            case 1u {
                r = tr;
                g = tg;
                b = tb;
                if (tcc) {
                    a = ta;
                }
            }
            case 2u {
                r = clamp255((modulate_color(tr, at.r)) + a);
                g = clamp255((modulate_color(tg, at.g)) + a);
                b = clamp255((modulate_color(tb, at.b)) + a);
                if (tcc) {
                    a = clamp255(ta + a);
                }
            }
            default {
                r = clamp255((modulate_color(tr, at.r)) + a);
                g = clamp255((modulate_color(tg, at.g)) + a);
                b = clamp255((modulate_color(tb, at.b)) + a);
                if (tcc) {
                    a = ta;
                }
            }
        }
    }
    if (RASTER_FOG_MODULATE || has(s, F_FGE)) {
        let f = i32(at.f * 128.0);
        let fr = i32(s.fogcol & 0xFFu);
        let fg = i32((s.fogcol >> 8u) & 0xFFu);
        let fb = i32((s.fogcol >> 16u) & 0xFFu);
        r = (f * r + (32768 - f) * fr) >> 15u;
        g = (f * g + (32768 - f) * fg) >> 15u;
        b = (f * b + (32768 - f) * fb) >> 15u;
    }

    var write_fb = true;
    var write_z = !has(s, F_ZMSK);
    var write_alpha = true;
    if (has(s, F_ATE)) {
        let av = u32(a);
        var ok = false;
        switch mode(s, 0u, 3u) {
            case 0u {
                ok = false;
            }
            case 1u {
                ok = true;
            }
            case 2u {
                ok = av < s.aref;
            }
            case 3u {
                ok = av <= s.aref;
            }
            case 4u {
                ok = av == s.aref;
            }
            case 5u {
                ok = av >= s.aref;
            }
            case 6u {
                ok = av > s.aref;
            }
            default {
                ok = av != s.aref;
            }
        }
        if (!ok) {
            switch mode(s, 4u, 2u) {
                case 0u {
                    return;
                }
                case 1u {
                    write_z = false;
                }
                case 2u {
                    write_fb = false;
                }
                default {
                    write_z = false;
                    write_alpha = false;
                }
            }
        }
    }

    if (write_fb) {
        var rgb = vec3<i32>(r, g, b);
        if (has(s, F_ABE) && (!has(s, F_PABE) || (a & 0x80) != 0)) {
            if (!have_dst) {
                dst = read_frame(s, fl, k);
            }
            let cd = vec3<i32>(i32(dst & 0xFFu), i32((dst >> 8u) & 0xFFu), i32((dst >> 16u) & 0xFFu));
            let cs = vec3<i32>(r, g, b);
            let ad = i32(dst >> 24u);
            let ba = mode(s, 12u, 2u);
            let bb = mode(s, 14u, 2u);
            let bc = mode(s, 16u, 2u);
            let bd = mode(s, 18u, 2u);
            var cc = i32(s.fix);
            if (bc == 0u) {
                cc = a;
            } else if (bc == 1u) {
                cc = ad;
            }
            var av = vec3<i32>(0);
            var bv = vec3<i32>(0);
            var dv = vec3<i32>(0);
            if (ba == 0u) {
                av = cs;
            } else if (ba == 1u) {
                av = cd;
            }
            if (bb == 0u) {
                bv = cs;
            } else if (bb == 1u) {
                bv = cd;
            }
            if (bd == 0u) {
                dv = cs;
            } else if (bd == 1u) {
                dv = cd;
            }
            rgb = (((av - bv) * cc) >> vec3<u32>(7u)) + dv;
        }
        if (has(s, F_DTHE)) {
            let row = u32(y & 3);
            let word = data[s.base + 32u + (row >> 1u)];
            let shift = ((row & 1u) * 4u + u32(x & 3)) * 4u;
            let code = (word >> shift) & 7u;
            rgb += vec3<i32>(i32(code ^ 4u) - 4);
        }
        if (has(s, F_COLCLAMP)) {
            rgb = clamp(rgb, vec3<i32>(0), vec3<i32>(255));
        } else {
            rgb = rgb & vec3<i32>(0xFF);
        }
        var out_a = u32(a & 0xFF);
        if (has(s, F_FBA)) {
            out_a = out_a | 0x80u;
        }
        var mask = s.fbmsk;
        if (!write_alpha) {
            mask = mask | 0xFF000000u;
        }
        write_frame(s, fl, k, u32(rgb.x) | (u32(rgb.y) << 8u) | (u32(rgb.z) << 16u) | (out_a << 24u), mask);
    }
    if (write_z && zte) {
        store(zl, k, z);
    }
}

const PRIM_WORDS: u32 = 28u;
const SETUP_WORDS: u32 = 34u;

fn fat(i: u32) -> f32 {
    return bitcast<f32>(data[i]);
}

fn color3(a: vec4<f32>, b: vec4<f32>, c: vec4<f32>, wa: f32, wb: f32, wc: f32) -> vec4<f32> {
    // Preserve each constant channel independently, including alpha.
    let same = vec4<bool>(a.x == b.x && a.x == c.x, a.y == b.y && a.y == c.y,
                          a.z == b.z && a.z == c.z, a.w == b.w && a.w == c.w);
    return select(a * wa + b * wb + c * wc, a, same);
}

fn vertex_attr(p: u32, n: u32) -> vec4<f32> {
    let c = data[p + 12u + n];
    return vec4<f32>(f32(c & 0xFFu), f32((c >> 8u) & 0xFFu), f32((c >> 16u) & 0xFFu), f32(c >> 24u));
}

fn vertex_tex(p: u32, n: u32) -> vec4<f32> {
    return vec4<f32>(fat(p + 15u + n * 3u), fat(p + 16u + n * 3u), fat(p + 17u + n * 3u), f32((data[p + 11u] >> (n * 8u)) & 0xFFu));
}

fn z_at(p: u32, d: f32) -> u32 {
    let z0 = data[p + 24u];
    let step = floor(d);
    if (step >= 0.0) {
        return z0 + u32(min(step, f32(0xFFFFFFFFu - z0)));
    }
    return z0 - u32(min(-step, f32(z0)));
}

fn line_sample(start: f32, delta: f32, step: i32, count: i32, t: f32) -> i32 {
    if (SCALE == 1u) {
        return i32(round(start + delta * t));
    }
    // Endpoints are exact 12.4 values, including after multiplying by SCALE.
    // Use the remainder to resolve half-pixel ties without float drift. The
    // largest product is (65535 * 3) * (65535 * 3 / 16), which fits in u32.
    let d = i32(delta * 16.0);
    let advance = u32(abs(d)) * u32(step);
    let whole = advance / u32(count);
    let has_fraction = advance != whole * u32(count);
    let negative_fraction = d < 0 && has_fraction;
    let fixed = i32(start * 16.0) + select(i32(whole), -i32(whole), d < 0) -
        i32(negative_fraction);
    let pixel = fixed >> 4u;
    let fraction = fixed & 15;
    let round_up = fraction > 8 || (fraction == 8 && (has_fraction || (pixel & 1) != 0));
    return pixel + i32(round_up);
}

override RASTER_KIND: u32 = 4u;

struct TriangleCoverage {
    edges: vec3<f32>,
    weights: vec2<f32>,
    inside: bool,
}

fn triangle_coverage(p: u32, px: f32, py: f32) -> TriangleCoverage {
    let x0 = fat(p + 4u);
    let y0 = fat(p + 5u);
    let x1 = fat(p + 6u);
    let y1 = fat(p + 7u);
    let x2 = fat(p + 8u);
    let y2 = fat(p + 9u);
    let inv = fat(p + 10u);
    let e0 = (x1 - px) * (y2 - py) - (x2 - px) * (y1 - py);
    let e1 = (x2 - px) * (y0 - py) - (x0 - px) * (y2 - py);
    let e2 = (x0 - px) * (y1 - py) - (x1 - px) * (y0 - py);
    let w0 = e0 * inv;
    let w1 = e1 * inv;
    var coverage = vec3<f32>(w0, w1, e2 * inv);
    if (SCALE == 3u) {
        // Thirds cannot be represented exactly in GS pixel coordinates. Make
        // edge ownership decisions on the 3× grid, where samples are integers.
        let pos = round(vec2<f32>(px, py) * 3.0);
        let a = vec2<f32>(x0, y0) * 3.0 - pos;
        let b = vec2<f32>(x1, y1) * 3.0 - pos;
        let c = vec2<f32>(x2, y2) * 3.0 - pos;
        coverage = vec3<f32>(b.x * c.y - c.x * b.y, c.x * a.y - a.x * c.y, a.x * b.y - b.x * a.y) * inv;
    }
    let inclusive = data[p + 27u];
    // Preserve exact zero-edge ownership for both triangle windings.
    let closed = (vec3<u32>(inclusive) & vec3<u32>(1u, 2u, 4u)) != vec3<u32>(0u);
    if (!all((coverage > vec3<f32>(0.0)) | ((coverage == vec3<f32>(0.0)) & closed))) {
        return TriangleCoverage(vec3<f32>(0.0), vec2<f32>(0.0), false);
    }
    return TriangleCoverage(vec3<f32>(e0, e1, e2), vec2<f32>(w0, w1), true);
}

fn shade_at(p: u32, s: Setup, x: i32, y: i32, k: u32, px: f32, py: f32, prepared: TriangleCoverage) {
    var kind = RASTER_KIND;
    if (RASTER_KIND == 4u) {
        kind = data[p + 1u];
    }
    var at: Attr;
    switch kind {
        case 0u {
            var coverage = prepared;
            if (RASTER_KIND != 0u) {
                coverage = triangle_coverage(p, px, py);
                if (!coverage.inside) {
                    return;
                }
            }
            let e0 = coverage.edges.x;
            let e1 = coverage.edges.y;
            let e2 = coverage.edges.z;
            let w0 = coverage.weights.x;
            let w1 = coverage.weights.y;
            let w2 = 1.0 - w0 - w1;
            // Triangle-only pipelines can reject an occluded sample before
            // interpolating color, fog and perspective texture coordinates.
            let triangle_z = z_at(p, fat(p + 25u) * w1 + fat(p + 26u) * w2);
            if (RASTER_KIND == 0u && has(s, F_ZTE)) {
                let zmax = select(s.zmax, 0xFFFFu, RASTER_CT32_Z16S);
                if (!passes_depth(s, min(triangle_z, zmax), zmax, k)) {
                    return;
                }
            }
            let c = color3(vertex_attr(p, 0u), vertex_attr(p, 1u), vertex_attr(p, 2u), w0, w1, w2);
            let q0 = vertex_tex(p, 0u).z;
            let lod_q = q0 + (vertex_tex(p, 1u).z - q0) * w1 + (vertex_tex(p, 2u).z - q0) * w2;
            var t = vertex_tex(p, 0u) * w0 + vertex_tex(p, 1u) * w1 + vertex_tex(p, 2u) * w2;
            if (has(s, F_TME) && !has(s, F_FST)) {
                let a = vertex_tex(p, 0u).xyz;
                let b = vertex_tex(p, 1u).xyz;
                let c = vertex_tex(p, 2u).xyz;
                if (all(a == b) && all(a == c)) {
                    // A constant coordinate cannot depend on triangle area.
                    // Multiplying Q just above 1 by separately rounded edge
                    // weights can erase its last bit and select another texel.
                    t = vec4<f32>(a, t.w);
                } else {
                    let raw = a * e0 + b * e1 + c * e2;
                    if (raw.z != 0.0) {
                        t = vec4<f32>(raw, t.w);
                    }
                }
            }
            at = Attr(c.x, c.y, c.z, c.w, t.x, t.y, t.z, t.w, triangle_z, lod_q);
        }
        case 1u {
            let x0 = fat(p + 4u);
            let y0 = fat(p + 5u);
            let dx = fat(p + 6u);
            let dy = fat(p + 7u);
            let left = min(x0, x0 + dx);
            let top = min(y0, y0 + dy);
            if (SCALE > 1u && (px < left || px >= max(x0, x0 + dx) || py < top || py >= max(y0, y0 + dy))) {
                return;
            }
            let a = vertex_tex(p, 0u);
            let b = vertex_tex(p, 1u);
            var du = b.x - a.x;
            var dv = b.y - a.y;
            if (has(s, F_FST)) {
                du = du / 16.0;
                dv = dv / 16.0;
            } else {
                var q = b.z;
                if (q == 0.0) {
                    q = 1.0;
                }
                du = du / q * f32(1u << s.tw);
                dv = dv / q * f32(1u << s.th);
            }
            var ux = px;
            var uy = py;
            let direct = s.tpsm == 0x00u || s.tpsm == 0x01u || s.tpsm == 0x02u || s.tpsm == 0x0Au || s.tpsm >= 0x30u;
            let point = has(s, F_TME) && (!has(s, F_BILINEAR) || direct);
            // Keep the native point-sampling phase when the whole-pixel
            // anchor is covered. At a fractional leading edge it may be outside.
            if (point && f32(x) >= left && abs(du) >= abs(dx) * 0.999) {
                ux = f32(x);
            }
            if (point && f32(y) >= top && abs(dv) >= abs(dy) * 0.999) {
                uy = f32(y);
            }
            var tx = 0.0;
            var ty = 0.0;
            if (dx != 0.0) {
                tx = (ux - x0) / dx;
            }
            if (dy != 0.0) {
                ty = (uy - y0) / dy;
            }
            let c = vertex_attr(p, 1u);
            at = Attr(c.x, c.y, c.z, c.w, a.x + (b.x - a.x) * tx, a.y + (b.y - a.y) * ty, b.z, b.w, data[p + 24u], b.z);
        }
        case 2u {
            // Run the line DDA on the render grid. Rounding to GS pixels here
            // would fill an entire block of subsamples for each step at 2×/3×.
            let x0 = fat(p + 4u) * f32(SCALE);
            let y0 = fat(p + 5u) * f32(SCALE);
            let x1 = fat(p + 6u) * f32(SCALE);
            let y1 = fat(p + 7u) * f32(SCALE);
            let sx = x * i32(SCALE) + i32(k % SCALE);
            let sy = y * i32(SCALE) + i32(k / SCALE);
            let steps = i32(data[p + 8u]);
            let count = max(steps, 1);
            var guess = 0;
            if (abs(x1 - x0) >= abs(y1 - y0)) {
                if (x1 != x0) {
                    guess = i32(round((f32(sx) - x0) / (x1 - x0) * f32(steps)));
                }
            } else {
                guess = i32(round((f32(sy) - y0) / (y1 - y0) * f32(steps)));
            }
            var hit = -1;
            for (var k = guess - 1; k <= guess + 1; k = k + 1) {
                if (k < 0 || k >= count || hit >= 0) {
                    continue;
                }
                var t = 0.0;
                if (steps != 0) {
                    t = f32(k) / f32(steps);
                }
                if (line_sample(x0, x1 - x0, k, count, t) == sx &&
                    line_sample(y0, y1 - y0, k, count, t) == sy) {
                    hit = k;
                }
            }
            if (hit < 0) {
                return;
            }
            var t = 0.0;
            if (steps != 0) {
                t = f32(hit) / f32(steps);
            }
            let a = vertex_attr(p, 0u);
            let b = vertex_attr(p, 1u);
            let c = select(a * (1.0 - t) + b * t, b, a == b);
            let tex = vertex_tex(p, 0u) * (1.0 - t) + vertex_tex(p, 1u) * t;
            at = Attr(c.x, c.y, c.z, c.w, tex.x, tex.y, tex.z, tex.w, z_at(p, fat(p + 25u) * t), tex.z);
        }
        default {
            if (x != i32(data[p + 4u]) || y != i32(data[p + 5u])) {
                return;
            }
            let c = vertex_attr(p, 0u);
            let t = vertex_tex(p, 0u);
            at = Attr(c.x, c.y, c.z, c.w, t.x, t.y, t.z, t.w, data[p + 24u], t.z);
        }
    }
    plot(s, x, y, k, at);
}

var<workgroup> replacement_matches: array<u32, 256>;
var<workgroup> replacement_prefix: u32;

fn replacement_rows(mark: u32, candidates: u32, height: u32, last: u32, first_two: u32) -> u32 {
    if (mark + 1u == candidates && last != 0u) { return last; }
    if (first_two != 0u && mark < 2u) { return (first_two >> (mark * 16u)) & 65535u; }
    return height;
}

var<workgroup> mark_source: array<u32,256>;
var<workgroup> mark_live: array<u32,256>;
var<workgroup> mark_descriptor: vec4<u32>;
var<workgroup> mark_mismatch: atomic<u32>;
var<workgroup> mark_verified: u32;
var<workgroup> mark_probes: array<u32, 16>;
override TEAM_ART_PARALLEL_HASH: bool = false;

fn mark_probe(s: Setup, w: u32, h: u32, i: u32) -> u32 {
    let x = ((i * 37u + 17u) % 61u + 1u) * w / 64u;
    let y = ((i * 23u + 29u) % 59u + 2u) * h / 64u;
    return convert(s, load_at(addr(s.tf, x, y), 0u));
}

fn next_mark(registry: u32, key: vec3<u32>, size: u32, groups: u32, start: u32) -> vec4<u32> {
    for (var i = start; i < key.z; i++) {
        let at = key.y + i * 6u;
        if (tables[at] == key.x && tables[at + 1u] == size && (tables[at + 5u] & groups) != 0u) {
            return vec4<u32>(registry + tables[at + 2u], registry + tables[at + 3u], tables[at + 4u], i + 1u);
        }
    }
    return vec4<u32>(0u);
}

fn match_team_art(s: Setup, w: u32, h: u32, lane: u32) -> vec2<u32> {
    let end = arrayLength(&tables);
    let registry = tables[end - 1u];
    let groups = tables[end - 2u];
    let size = w | (h << 16u);
    var key: vec3<u32>;
    if (TEAM_ART_PARALLEL_HASH) {
        if (lane < 16u) {
            mark_probes[lane] = mark_probe(s, w, h, lane);
        }
        workgroupBarrier();
    }
    if (lane == 0u) {
        var hash = w * 65536u + h;
        for (var i = 0u; i < 16u; i++) {
            var color: u32;
            if (TEAM_ART_PARALLEL_HASH) {
                color = mark_probes[i];
            } else {
                color = mark_probe(s, w, h, i);
            }
            hash = (hash ^ color) * 16777619u;
        }
        let bucket = registry + 4u + 2u * (hash & 4095u);
        key = vec3<u32>(hash, registry + tables[bucket], tables[bucket + 1u]);
        mark_descriptor = next_mark(registry, key, size, groups, 0u);
        atomicStore(&mark_mismatch, 0u);
    }
    // Broadcast only a descriptor that needs full verification. Empty
    // buckets and entries with the wrong hash, size or group need no vote.
    var desc = workgroupUniformLoad(&mark_descriptor);
    while (desc.x != 0u) {
        // Width is a power of two. Each aligned group of four pixels
        // therefore shares a row, a GS page and one registry word. Use
        // the live format for VRAM and the descriptor width for indices.
        // The swizzle table counts nibbles for PSMT4 and bytes for PSMT8.
        if (w >= 4u && (s.tpsm == PSMT8 || s.tpsm == PSMT4)) {
            let bits = tables[desc.x];
            let indexed4 = s.tpsm == PSMT4;
            let pageShift = select(6u, 7u, indexed4);
            let texelShift = select(0u, 1u, indexed4);
            let palette = desc.x + 1u;
            let indices = palette + (1u << bits);
            // Cache the two palettes independently. The live CLUT may have
            // a different index order, bit depth or bank from the registry.
            for (var i = lane; i < (1u << bits); i += DECODE_THREADS) {
                mark_source[i] = tables[palette + i];
            }
            for (var i = lane; i <= s.tf.mask; i += DECODE_THREADS) {
                mark_live[i] = convert(s, i);
            }
            workgroupBarrier();
            let widthShift = countTrailingZeros(w);
            for (var p = lane * 4u; p < w*h; p += 4u * DECODE_THREADS) {
                let x = p & (w - 1u);
                let y = p >> widthShift;
                let page = s.tf.base + ((x >> 7u) + (y >> pageShift) * s.tf.per_row) * 8192u;
                let off = s.tf.table + (y & ((1u << pageShift) - 1u)) * 128u + (x & 127u);
                // kColumnWord lays each aligned four-texel group at
                // word offsets 0, 1, 4 and 5 with the same bit shift.
                // All four words are in one 256-byte block. The texture
                // base is block aligned, so wrapping once is sufficient.
                let n = tables[off];
                let first = ((page + (n >> texelShift)) & 0x3FFFFFu) >> 2u;
                let word = (vec4<u32>(first) + vec4<u32>(0u, 1u, 4u, 5u)) * (SCALE*SCALE);
                let shift = (n * (8u >> texelShift)) & 31u;
                let v = vec4<u32>(atomicLoad(&vram[word.x]), atomicLoad(&vram[word.y]), atomicLoad(&vram[word.z]), atomicLoad(&vram[word.w]));
                let raw = (v >> vec4<u32>(shift)) & vec4<u32>(s.tf.mask);
                let packed = tables[indices + ((p * bits) >> 5u)];
                let shifts = vec4<u32>((p * bits) & 31u) + vec4<u32>(0u,1u,2u,3u) * bits;
                let at = ((vec4<u32>(packed) >> shifts) & vec4<u32>((1u << bits) - 1u));
                let expected = vec4<u32>(mark_source[at.x],mark_source[at.y],mark_source[at.z],mark_source[at.w]);
                let live = vec4<u32>(mark_live[raw.x],mark_live[raw.y],mark_live[raw.z],mark_live[raw.w]);
                if (any(live != expected)) {
                    atomicOr(&mark_mismatch, 1u);
                    break;
                }
            }
        } else {
            for (var p = lane; p < w*h; p += DECODE_THREADS) {
                let color = convert(s, load_at(addr(s.tf, p & (w-1u), p >> countTrailingZeros(w)), 0u));
                if (color != indexed_mark_color(desc.x, p)) {
                    atomicOr(&mark_mismatch, 1u);
                    break;
                }
            }
        }
        workgroupBarrier();
        if (lane == 0u) { mark_verified = 1u - atomicLoad(&mark_mismatch); }
        if (workgroupUniformLoad(&mark_verified) != 0u) {
            return vec2<u32>(desc.y | 0x80000000u, desc.z);
        }
        if (lane == 0u) {
            mark_descriptor = next_mark(registry, key, size, groups, desc.w);
            atomicStore(&mark_mismatch, 0u);
        }
        desc = workgroupUniformLoad(&mark_descriptor);
    }
    return vec2<u32>(0u);
}

@compute @workgroup_size(DECODE_THREADS)
fn match_replacement(@builtin(workgroup_id) wid: vec3<u32>, @builtin(local_invocation_index) lane: u32) {
    let index = wid.x + wid.y * 1024u;
    if (index >= prm(1u)) {
        return;
    }
    let job = prm(0u) + index * 9u;
    let out = data[job + 1u];
    // One workgroup verifies the complete decoded texture and live CLUT
    // before a batch can sample its replacement.
    var s = load_setup(data[job]);
    let candidates = data[job + 2u];
    let source = data[job + 3u];
    let width = data[job + 4u];
    let height = data[job + 5u];
    let pixels = width * height;
    let geometry_flags = data[job + 6u];
    let scale = geometry_flags & 255u;
    let level = (geometry_flags >> 12u) & 7u;
    if (level != 0u) {
        let desc = data[s.base + 24u + level];
        s.tf = fmt_of(s.tpsm, desc & 16383u, desc >> 14u);
    }
    let registry_mips = geometry_flags >> 17u;
    if (registry_mips != 0u) {
        let levels = (geometry_flags >> 8u) & 15u;
        for (var mip = 0u; mip < levels; mip++) {
            let w = width >> mip;
            let h = height >> mip;
            let entry = out + 3u * mip;
            var mark = vec2<u32>(0u);
            if ((registry_mips & (1u << mip)) != 0u) {
                if (mip != 0u) {
                    let desc = data[s.base + 24u + mip];
                    s.tf = fmt_of(s.tpsm, desc & 16383u, desc >> 14u);
                }
                mark = match_team_art(s, w, h, lane);
            }
            if (lane == 0u) {
                decoded[entry] = mark.x;
                decoded[entry + 1u] = h;
                decoded[entry + 2u] = w | (((geometry_flags & 0xff00u) | mark.y) << 16u);
            }
            // sample_level consults the root before accessing any child entry.
            if (mip == 0u && mark.x == 0u) { break; }
        }
        return;
    }
    if ((geometry_flags & 0x10000u) != 0u) {
        let mark = match_team_art(s,width,height,lane);
        if (mark.x != 0u) {
            if (lane == 0u) {
                decoded[out] = mark.x;
                decoded[out+1u] = height;
                decoded[out+2u] = width | (((geometry_flags & 0xff00u) | mark.y) << 16u);
            }
            return;
        }
    }
    if (candidates == 0u) {
        if (lane == 0u) {
            decoded[out] = 0u;
            decoded[out + 1u] = 0u;
        }
        return;
    }
    let stride = pixels * (1u + scale * scale);
    var matches = (1u << candidates) - 1u;
    // The logo group has an optional short atlas at the end. The menu
    // font group can have three atlases with different active heights.
    let last_rows = data[job + 7u];
    let first_two = data[job + 8u];
    var probe_rows = select(height, last_rows, last_rows != 0u);
    if (first_two != 0u) {
        probe_rows = min(probe_rows, min(first_two & 65535u, first_two >> 16u));
    }
    // Sample widely spaced texels before a full comparison. A mismatch
    // can rule a candidate out, but a matching prefix never authorizes
    // replacement on its own.
    let probe_pixels = width * probe_rows;
    let band = max(1u, probe_pixels / DECODE_THREADS);
    let probe = min(probe_pixels - 1u, lane * band + (lane * 17u) % band);
    let color = convert(s, load_at(addr(s.tf, probe % width, probe / width), 0u));
    for (var mark = 0u; mark < candidates; mark++) {
        if (color != decoded[source + mark * stride + probe]) {
            matches &= ~(1u << mark);
        }
    }
    replacement_matches[lane] = matches;
    workgroupBarrier();
    if (lane == 0u) {
        for (var i = 1u; i < DECODE_THREADS && matches != 0u; i++) {
            matches &= replacement_matches[i];
        }
        replacement_prefix = matches;
    }
    matches = workgroupUniformLoad(&replacement_prefix);
    if (matches == 0u) {
        if (lane == 0u) {
            decoded[out] = 0u;
            decoded[out + 1u] = 0u;
        }
        return;
    }
    if ((matches & (matches - 1u)) == 0u) {
        // Most matches have one surviving candidate. Hoist its address and
        // extent out of the texel loop regardless of the size of the pack.
        let mark = firstTrailingBit(matches);
        let base = source + mark * stride;
        let limit = width * replacement_rows(mark, candidates, height, last_rows, first_two);
        for (var i = lane; i < limit; i += DECODE_THREADS) {
            let rgba = convert(s, load_at(addr(s.tf, i % width, i / width), 0u));
            if (rgba != decoded[base + i]) {
                matches = 0u;
                break;
            }
        }
    } else {
        for (var i = lane; i < pixels && matches != 0u; i += DECODE_THREADS) {
            let rgba = convert(s, load_at(addr(s.tf, i % width, i / width), 0u));
            for (var pending = matches; pending != 0u; pending &= pending - 1u) {
                let mark = firstTrailingBit(pending);
                let bit = 1u << mark;
                if (i < width * replacement_rows(mark, candidates, height, last_rows, first_two) &&
                    rgba != decoded[source + mark * stride + i]) {
                    matches &= ~bit;
                }
            }
        }
    }
    replacement_matches[lane] = matches;
    workgroupBarrier();
    if (lane == 0u) {
        var result = (1u << candidates) - 1u;
        for (var i = 0u; i < DECODE_THREADS && result != 0u; i++) {
            result &= replacement_matches[i];
        }
        var base = 0u;
        var rows = height;
        if (result != 0u) {
            let match_index = firstTrailingBit(result);
            base = source + match_index * stride + pixels;
            rows = replacement_rows(match_index, candidates, height, last_rows, first_two);
        }
        decoded[out] = base;
        decoded[out + 1u] = rows;
        decoded[out + 2u] = width | (geometry_flags << 16u);
    }
}

@compute @workgroup_size(DECODE_THREADS)
fn decode(@builtin(global_invocation_id) gid: vec3<u32>) {
    // Each row runs a separate job for small textures. A large texture
    // spans rows of 1024 workgroups and has only one job.
    let row_stride = prm(2u);
    let i = gid.x + gid.y * row_stride * DECODE_THREADS;
    if (i >= prm(1u)) {
        return;
    }
    let job = prm(0u) + select(gid.y * 2u, 0u, row_stride != 0u);
    let s = load_setup(data[job]);
    let x = i & ((1u << s.tw) - 1u);
    let y = i >> s.tw;
    decoded[data[job + 1u] + i] = convert(s, load_at(addr(s.tf, x, y), 0u));
}

@compute @workgroup_size(64)
fn snapshot(@builtin(global_invocation_id) gid: vec3<u32>) {
    let i = gid.x + gid.y * 64u * 1024u;
    if (i >= prm(1u)) {
        return;
    }
    let run = prm(3u) * SCALE * SCALE;
    let at = (i / run) * prm(2u) * SCALE * SCALE + i % run;
    scratch[at] = atomicLoad(&vram[prm(0u) * SCALE * SCALE + at]);
}

@compute @workgroup_size(64)
fn resolve(@builtin(global_invocation_id) gid: vec3<u32>) {
    let i = prm(0u) + gid.x + gid.y * 64u * 1024u;
    if (i >= 1048576u) {
        return;
    }
    scratch[i] = atomicLoad(&vram[i * SCALE * SCALE]);
}

override TILE_SIZE: u32 = 16u;

@compute @workgroup_size(TILE_SIZE, TILE_SIZE)
fn raster(@builtin(workgroup_id) wid: vec3<u32>, @builtin(local_invocation_id) lid: vec3<u32>) {
    let index = wid.x + wid.y * 1024u;
    if (index >= prm(3u)) {
        return;
    }
    let tile = prm(0u) + index * 2u;
    let origin = data[tile];
    let sx = (origin & 0xFFFFu) * TILE_SIZE + lid.x;
    let sy = (origin >> 16u) * TILE_SIZE + lid.y;
    let x = i32(sx / SCALE);
    let y = i32(sy / SCALE);
    let k = (sy % SCALE) * SCALE + sx % SCALE;
    let px = f32(x) + f32(sx % SCALE) / f32(SCALE);
    let py = f32(y) + f32(sy % SCALE) / f32(SCALE);
    let xy = u32(x) | (u32(y) << 16u);
    let first = data[tile + 1u];
    let count = data[tile + 3u] - first;
    let lists = prm(4u);
    let prims = prm(1u);
    let setups = prm(2u);
    // The host batch key holds both framebuffer and depth layouts fixed.
    let pitch = data[setups + 2u];
    let fpsm = select(data[setups + 3u], PSMCT32, RASTER_CT32_Z16S);
    let zpsm = select(data[setups + 6u], PSMZ16S, RASTER_CT32_Z16S);
    raster_color = addr(fmt_of(fpsm, data[setups + 1u], pitch), u32(x), u32(y));
    raster_depth = addr(fmt_of(zpsm, data[setups + 5u], pitch), u32(x), u32(y));
    snapshot_lo = prm(5u);
    snapshot_hi = prm(6u);
    snapshot_stride = max(prm(7u), 1u);
    snapshot_run = prm(8u);
    var last_setup = 0xFFFFFFFFu;
    var s: Setup;
    for (var i = 0u; i < count; i = i + 1u) {
        let h = first + i;
        let p = prims + ((data[lists + (h >> 1u)] >> ((h & 1u) * 16u)) & 0xFFFFu) * PRIM_WORDS;
        // The host intersects each primitive's bounds with its GS scissor.
        let lo = data[p + 2u];
        let hi = data[p + 3u];
        // GS coordinates are 11 bits. A negative difference sets bit 15
        // of its half. A borrow from x can affect y only for an x miss,
        // which already rejects the sample.
        if ((((xy - lo) | (hi - xy)) & 0x80008000u) != 0u) {
            continue;
        }
        // Triangle-only batches can reject an uncovered sample before loading draw state.
        var coverage: TriangleCoverage;
        if (RASTER_KIND == 0u) {
            coverage = triangle_coverage(p, px, py);
            if (!coverage.inside) {
                continue;
            }
        }
        let si = data[p];
        if (si != last_setup) {
            s = load_setup(setups + si * SETUP_WORDS);
            if (s.dec >= REPLACEMENT_CHECK && s.dec != 0xFFFFFFFFu &&
                decoded[s.dec & ~REPLACEMENT_CHECK] == 0u) {
                s.dec = 0xFFFFFFFFu;
            }
            last_setup = si;
        }
        shade_at(p, s, x, y, k, px, py, coverage);
    }
}
