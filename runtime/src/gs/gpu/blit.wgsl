struct Blit {
    width: u32,
    height: u32,
    current: u32,
    previous: u32,
    blend: u32,
    out_width: u32,
    out_height: u32,
    options: u32,
}

@group(0) @binding(0) var<storage, read> pixels: array<u32>;
@group(0) @binding(1) var<uniform> blit: Blit;
override PAIRED_MINIFICATION: bool = false;

struct VertexOut {
    @builtin(position) position: vec4<f32>,
    @location(0) uv: vec2<f32>,
}

@vertex
fn vs(@builtin(vertex_index) i: u32) -> VertexOut {
    let p = vec2<f32>(f32((i << 1u) & 2u), f32(i & 2u));
    var o: VertexOut;
    o.position = vec4<f32>(p * 2.0 - 1.0, 0.0, 1.0);
    o.uv = vec2<f32>(p.x, 1.0 - p.y);
    return o;
}

fn texel_offset(x: i32, y: i32) -> u32 {
    let cx = u32(clamp(x, 0, i32(blit.width) - 1));
    let cy = u32(clamp(y, 0, i32(blit.height) - 1));
    return cy * blit.width + cx;
}

fn texel(base: u32, x: i32, y: i32) -> vec4<f32> {
    return unpack4x8unorm(pixels[base + texel_offset(x, y)]);
}

struct FilterAxis {
    first: i32,
    count: u32,
    weights: vec4<f32>,
}

fn filter_axis(center: f32, footprint: f32) -> FilterAxis {
    if (footprint > 1.0) {
        // Integrate the source pixels covered by an output pixel. The
        // three-texel footprint covers 1×, 2× and 3× NCAA scanout at
        // 480p/720p while bounding the cost on very small desktop windows.
        let span = min(footprint, 3.0);
        let start = center - span * 0.5;
        let first = floor(start);
        let lo = start - first;
        let hi = lo + span;
        let offsets = vec4<f32>(0.0, 1.0, 2.0, 3.0);
        let weights = (clamp(vec4<f32>(hi) - offsets, vec4<f32>(0.0), vec4<f32>(1.0)) -
                       clamp(vec4<f32>(lo) - offsets, vec4<f32>(0.0), vec4<f32>(1.0))) / span;
        return FilterAxis(i32(first), min(u32(ceil(hi)), 4u), weights);
    }
    let scale = max(floor(1.0 / footprint), 1.0);
    let d = fract(center) - 0.5;
    let region = 0.5 - 0.5 / scale;
    let p = floor(center) + (d - clamp(d, -region, region)) * scale;
    let f = fract(p);
    return FilterAxis(i32(floor(p)), select(2u, 1u, f == 0.0), vec4<f32>(1.0 - f, f, 0.0, 0.0));
}

fn sample_area(base: u32, center: vec2<f32>, footprint: vec2<f32>) -> vec4<f32> {
    let x = filter_axis(center.x, footprint.x);
    let y = filter_axis(center.y, footprint.y);
    var color = vec4<f32>(0.0);
    for (var iy = 0u; iy < y.count; iy++) {
        var row = vec4<f32>(0.0);
        for (var ix = 0u; ix < x.count; ix++) {
            row += texel(base, x.first + i32(ix), y.first + i32(iy)) * x.weights[ix];
        }
        color += row * y.weights[iy];
    }
    return color;
}

struct FieldPair {
    current: vec3<f32>,
    previous: vec3<f32>,
}

fn sample_area_pair(center: vec2<f32>, footprint: vec2<f32>) -> FieldPair {
    // Both interlaced fields have the same geometry. Walk their coverage
    // once while preserving the independent RGB sums used to judge motion.
    let x = filter_axis(center.x, footprint.x);
    let y = filter_axis(center.y, footprint.y);
    var current = vec3<f32>(0.0);
    var previous = vec3<f32>(0.0);
    for (var iy = 0u; iy < y.count; iy++) {
        var current_row = vec3<f32>(0.0);
        var previous_row = vec3<f32>(0.0);
        for (var ix = 0u; ix < x.count; ix++) {
            let offset = texel_offset(x.first + i32(ix), y.first + i32(iy));
            let weight = x.weights[ix];
            current_row += unpack4x8unorm(pixels[blit.current + offset]).rgb * weight;
            previous_row += unpack4x8unorm(pixels[blit.previous + offset]).rgb * weight;
        }
        current += current_row * y.weights[iy];
        previous += previous_row * y.weights[iy];
    }
    return FieldPair(current, previous);
}

fn sample(base: u32, uv: vec2<f32>) -> vec4<f32> {
    let size = vec2<f32>(f32(blit.width), f32(blit.height));
    let output = max(vec2<f32>(f32(blit.out_width), f32(blit.out_height)), vec2<f32>(1.0));
    let t = uv * size;
    if (any(output < size)) {
        return sample_area(base, t, size / output);
    }
    let scale = max(floor(output / size), vec2<f32>(1.0));
    let d = fract(t) - 0.5;
    let region = 0.5 - 0.5 / scale;
    let p = floor(t) + (d - clamp(d, -region, region)) * scale;
    let origin = floor(p);
    let f = p - origin;
    let x = i32(origin.x);
    let y = i32(origin.y);
    // At integer magnification the reconstruction has a flat interior.
    // Fetch only the texels that contribute to each axis in that interior.
    let anchor = texel(base, x, y);
    if (f.x == 0.0) {
        if (f.y == 0.0) { return anchor; }
        return mix(anchor, texel(base, x, y + 1), f.y);
    }
    let top = mix(anchor, texel(base, x + 1, y), f.x);
    if (f.y == 0.0) { return top; }
    let bottom = mix(texel(base, x, y + 1), texel(base, x + 1, y + 1), f.x);
    return mix(top, bottom, f.y);
}

fn blend_fields(current: vec3<f32>, previous: vec3<f32>) -> vec3<f32> {
    if ((blit.options & 2u) == 0u) { return (current + previous) * 0.5; }
    // Keep temporal smoothing in steady areas. Reject contrasting history at
    // moving edges, where averaging the two fields leaves a second silhouette.
    let delta = abs(current - previous);
    let motion = max(delta.r, max(delta.g, delta.b));
    let history = 0.5 * (1.0 - smoothstep(8.0 / 255.0, 32.0 / 255.0, motion));
    return mix(current, previous, history);
}

fn scene(uv: vec2<f32>) -> vec3<f32> {
    if (PAIRED_MINIFICATION) {
        let size = vec2<f32>(f32(blit.width), f32(blit.height));
        let output = max(vec2<f32>(f32(blit.out_width), f32(blit.out_height)), vec2<f32>(1.0));
        let pair = sample_area_pair(uv * size, size / output);
        return blend_fields(pair.current, pair.previous);
    }
    let current = sample(blit.current, uv).rgb;
    if (blit.blend == 0u) { return current; }
    return blend_fields(current, sample(blit.previous, uv).rgb);
}

fn luma(c: vec3<f32>) -> f32 { return dot(c, vec3<f32>(0.299, 0.587, 0.114)); }

fn edge_aa(uv: vec2<f32>, center: vec3<f32>) -> vec3<f32> {
    // Fast approximate edge AA, evaluated in image space. Flat regions return
    // unchanged, while edge direction controls subpixel reconstruction.
    let texel_step = 1.0 / vec2<f32>(f32(blit.width), f32(blit.height));
    let nw = luma(scene(uv + texel_step * vec2<f32>(-1.0, -1.0)));
    let ne = luma(scene(uv + texel_step * vec2<f32>(1.0, -1.0)));
    let sw = luma(scene(uv + texel_step * vec2<f32>(-1.0, 1.0)));
    let se = luma(scene(uv + texel_step * vec2<f32>(1.0, 1.0)));
    let m = luma(center);
    let low = min(m, min(min(nw, ne), min(sw, se)));
    let high = max(m, max(max(nw, ne), max(sw, se)));
    if (high - low < max(0.0312, high * 0.125)) { return center; }
    var direction = vec2<f32>(-((nw + ne) - (sw + se)), (nw + sw) - (ne + se));
    let reduce = max((nw + ne + sw + se) * 0.03125, 0.0078125);
    direction = clamp(direction / (min(abs(direction.x), abs(direction.y)) + reduce), vec2<f32>(-8.0), vec2<f32>(8.0)) * texel_step;
    let a = 0.5 * (scene(uv - direction / 6.0) + scene(uv + direction / 6.0));
    let b = a * 0.5 + 0.25 * (scene(uv - direction * 0.5) + scene(uv + direction * 0.5));
    let lb = luma(b);
    return select(b, a, lb < low || lb > high);
}

@fragment
fn fs(in: VertexOut) -> @location(0) vec4<f32> {
    var c = scene(in.uv);
    if ((blit.options & 1u) != 0u) { c = edge_aa(in.uv, c); }
    return vec4<f32>(clamp(c, vec3<f32>(0.0), vec3<f32>(1.0)), 1.0);
}
