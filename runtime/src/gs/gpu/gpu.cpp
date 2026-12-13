#include "gpu.hpp"
#include "pass_timer.hpp"
#include "../texcoord.hpp"
#include "../mipmap.hpp"
#include "ps2/system.hpp"
#include "ps2/video.hpp"
#ifndef __EMSCRIPTEN__
#include "ps2/hd_ui.hpp"
#endif

#include <webgpu/webgpu.h>
#ifndef __EMSCRIPTEN__
#include <webgpu/wgpu.h>
#endif

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <initializer_list>
#include <memory>
#include <string>
#include <string_view>
#include <unordered_map>

extern const char kGsShader[];
extern const char kBlitShader[];

namespace ps2::gs {
void swizzle_tables(std::vector<std::uint32_t> &out);
}

namespace ps2::gs::gpu {

namespace {

enum Pipeline { kUpload, kCopyRead, kCopyWrite, kLoadClut, kDisplay, kRaster, kResolve, kSnapshot, kDecode, kMatchReplacement,
                kRasterTriangles, kRasterSprites, kRasterCt32Z16s, kRasterTrianglesCt32Z16s,
                kRasterFogModulateTriangles, kDenseTriangles, kPipelines };
const char *const kPipelineNames[kPipelines] = {"upload", "copy_read", "copy_write", "load_clut", "display", "raster", "resolve", "snapshot", "decode", "match_replacement",
                                                "raster_triangles", "raster_sprites", "raster_ct32_z16s", "raster_triangles_ct32_z16s",
                                                "raster_fog_modulate_triangles", "dense_triangles"};

constexpr std::uint32_t kParamStride = 256;
constexpr std::uint32_t kClutSlots = 2048;
constexpr std::uint32_t kClutEntries = 512;
constexpr std::uint32_t kPrimWords = 28;
constexpr std::uint32_t kSetupWords = 34;
constexpr std::uint32_t kDecodedWords = 4u << 20;
constexpr std::uint32_t kDecodePrims = 64;
// The fixed layout is shared with the launcher and the GS shader.
constexpr std::uint32_t kChalkboardSourceWords = 300u * 210u;
constexpr std::uint32_t kChalkboardImageWords = 1800u * 1260u;
constexpr std::uint32_t kReplacementCheck = 1u << 31;
constexpr std::uint32_t kBrandTextureWords = 128u * 128u * 17u;
// The shader uses a 32-bit candidate mask with one slot for play-call text.
constexpr std::uint32_t kMaxBrandLogos = 30;
constexpr std::uint32_t kMenuMainWords = 256u * 184u * 5u;
constexpr std::uint32_t kMenuPromptWords = 256u * 96u * 5u;
constexpr std::uint32_t kMenuFontGroupWords = 3u * 256u * 128u * 5u;
constexpr std::uint32_t kTeamFontExtraWords = kMenuFontGroupWords - kMenuPromptWords;
constexpr std::uint32_t kMenuButtonWords = 3u * 32u * 32u * 17u;
constexpr std::uint32_t kMenuWhistleWords = 64u * 512u * 5u;
constexpr std::uint32_t kMenuWords = kMenuMainWords + kMenuPromptWords + kMenuButtonWords + kMenuWhistleWords;
constexpr std::uint32_t kPlayCallButtonWords = 4u * 32u * 32u * 17u;
constexpr std::uint32_t kBumperButtonWords = 2u * 32u * 32u * 17u;
constexpr std::uint32_t kReplayButtonCount = 8;
constexpr std::uint32_t kReplayButtonWords = kReplayButtonCount * 32u * 32u * 17u;
constexpr std::uint32_t kPlayCallBadgeWords = 64u * 64u * 17u;
constexpr std::uint32_t kPlayCallWords = kBrandTextureWords + kPlayCallButtonWords + kPlayCallBadgeWords;
constexpr std::uint32_t kReplayArrowWords = 64u * 64u * 17u;
constexpr std::uint32_t kReplayCornerWords = 16u * 16u * 17u;
constexpr std::uint32_t kReplayUiWords = kReplayButtonWords + kReplayArrowWords + kReplayCornerWords;
constexpr auto kReplayLayoutWords = kMenuWords + kPlayCallWords + kTeamFontExtraWords + kBumperButtonWords + kReplayUiWords;
constexpr auto kModeSharedWords = kReplayArrowWords + kReplayCornerWords;
struct UiImageGroup {
    std::uint32_t psm, width, height, scale, count = 1;
    constexpr std::uint32_t words() const { return count * width * height * (1u + scale * scale); }
    constexpr std::uint32_t dimensions() const {
        return std::bit_width(width - 1) | (std::bit_width(height - 1) << 8);
    }
};
// These groups follow the legacy replay payload and its two expanded groups.
constexpr UiImageGroup kModeGroups[] = {
    {PSMT8, 8, 8, 4}, {PSMT4, 64, 32, 4}, {PSMT8, 256, 4, 4},
    {PSMT4, 512, 256, 2, 2}, {PSMT8, 64, 32, 4}, {PSMT4, 8, 8, 4},
    {PSMT8, 32, 16, 4}, {PSMT8, 257, 33, 2}, {PSMT8, 256, 16, 4},
    {PSMT4, 150, 85, 4},
};
constexpr std::uint32_t kModeLayoutWords = [] {
    auto words = kReplayLayoutWords + kModeSharedWords;
    for (const auto &group : kModeGroups) words += group.words();
    return words;
}();
constexpr UiImageGroup kTitleGroups[] = {{PSMT8, 512, 256, 4}, {PSMT8, 256, 32, 4}};
constexpr auto kTitleLayoutWords = kModeLayoutWords + kTitleGroups[0].words() + kTitleGroups[1].words();
std::uint32_t g_brand_offset = 0;
std::uint32_t g_logo_count = 0;
std::uint32_t g_mark_groups = 0;
constexpr auto kMarkSizeCount = 11u;
std::array<std::array<std::array<bool, kMarkSizeCount>, kMarkSizeCount>, 2> g_mark_sizes{};

bool team_art_size(std::uint32_t psm, unsigned tw, unsigned th) {
    if ((psm != PSMT4 && psm != PSMT8) || tw >= kMarkSizeCount || th >= kMarkSizeCount) return false;
    return g_mark_sizes[psm == PSMT8][tw][th];
}
bool g_menu_upscale = false;
bool g_play_call_upscale = false;
bool g_iso_ui = false;
bool g_team_fonts = false;
bool g_bumper_icons = false;
bool g_replay_ui = false;
bool g_mode_ui = false;
bool g_title_ui = false;
bool g_receiver_ui = false;
constexpr auto kReceiverLayoutWords = kTitleLayoutWords + 8u * 64u * 64u * 17u;
bool g_chalkboard = false;
constexpr std::array<std::uint32_t, 2> kUniformImageWords{256u * 256u * 5u, 256u * 128u * 5u};
constexpr std::uint32_t kUniformMaxPerSize = 8;
std::uint32_t g_uniform_offset = 0;
std::array<std::uint8_t, 2> g_uniform_counts{};
// N11UNIF3 extends the two body groups with base-level accessory atlases.
constexpr UiImageGroup kUniformDetails[] = {
    {PSMT4, 32, 32, 2}, {PSMT8, 64, 64, 2}, {PSMT4, 128, 64, 2},
    {PSMT4, 128, 128, 2}, {PSMT4, 256, 256, 2}, {PSMT8, 256, 128, 2},
};
std::array<std::uint32_t, std::size(kUniformDetails)> g_detail_offsets{};
std::array<std::uint8_t, std::size(kUniformDetails)> g_detail_counts{};
constexpr auto field_words(std::uint32_t width, std::uint32_t height, unsigned levels) {
    std::uint32_t words = 0;
    for (unsigned i = 0; i < levels; ++i) words += (width >> i) * (height >> i) * 5u;
    return words;
}
constexpr unsigned kFieldTileLevels = 4, kFieldStripLevels = 6;
constexpr auto kFieldTileWords = field_words(64, 64, kFieldTileLevels);
constexpr auto kFieldPackWords = kFieldTileWords + field_words(128, 64, kFieldStripLevels);
std::uint32_t g_field_offset = 0;
std::uint64_t g_uniform_match_jobs = 0, g_uniform_lod_skips = 0;
std::uint64_t g_detail_match_jobs = 0;
std::uint64_t g_field_match_jobs = 0;

Mode g_mode = Mode::off;
std::uint64_t g_dispatches[kPipelines] = {}, g_submits = 0;

WGPUInstance g_instance = nullptr;
WGPUAdapter g_adapter = nullptr;
WGPUSurface g_surface = nullptr;
WGPUTextureFormat g_surface_format = WGPUTextureFormat_Undefined;
WGPUPresentMode g_present_mode = WGPUPresentMode_Fifo;
std::uint32_t g_surface_width = 0, g_surface_height = 0;
WGPURenderPipeline g_blit = nullptr;
WGPURenderPipeline g_blit_paired = nullptr;
WGPUBindGroup g_blit_group = nullptr;
WGPUBuffer g_blit_params = nullptr;
std::uint32_t g_field = 0, g_last_width = 0, g_last_height = 0;
bool g_have_previous = false, g_last_blend = false;
std::uint32_t g_scale = 1, g_copy_words = 1u << 20, g_field_words = 1u << 19;

std::uint32_t field_base(std::uint32_t field) { return g_copy_words + (field & 1u) * g_field_words; }

bool g_timestamps = false;
WGPUQuerySet g_queries = nullptr;
WGPUBuffer g_query_resolve = nullptr, g_query_read = nullptr;
bool g_query_pending = false, g_query_ready = false;
PassTimer g_pass_timer;
WGPUDevice g_device = nullptr;
WGPUQueue g_queue = nullptr;
WGPUBuffer g_vram = nullptr, g_tables = nullptr, g_clut = nullptr, g_scratch = nullptr, g_readback = nullptr, g_decoded = nullptr;
std::uint32_t g_decoded_used = 0;
bool g_rendered[512] = {};
bool g_decode = true;
bool g_raster_fog_modulate = false;
std::uint32_t g_decode_min_coverage = 0;
std::uint32_t g_decode_threads = 64;
// Rotate only the CPU-written command streams. VRAM, textures and decoded
// state must stay shared across ordered submissions.
struct UploadSlot {
    WGPUBuffer params = nullptr, data = nullptr;
    std::uint64_t params_size = 0, data_size = 0;
    WGPUBindGroup group = nullptr;
};
std::array<UploadSlot, 3> g_uploads{};
unsigned g_upload_count = 1;
WGPUBindGroupLayout g_layout = nullptr;
WGPUPipelineLayout g_pipeline_layout = nullptr;

WGPUComputePipeline g_pipelines[kPipelines] = {};

struct Command {
    Pipeline pipeline;
    std::uint32_t x, y;
    std::uint32_t param;
};

struct CommandInfo {
    std::size_t index;
    std::uint32_t values[8];
};
std::vector<CommandInfo> g_command_info;
std::FILE *g_profile_out = nullptr;
std::uint64_t g_profile_from = 0, g_profile_to = 0;
WGPUQuerySet g_profile_queries = nullptr;
WGPUBuffer g_profile_resolve = nullptr, g_profile_read = nullptr;

std::vector<Command> g_commands;
std::vector<std::array<std::uint32_t, kParamStride / 4>> g_param_records;
struct Arena {
    std::unique_ptr<std::uint32_t[]> words;
    std::size_t used = 0, capacity = 0;

    std::uint32_t *grow(std::size_t count) {
        if (used + count > capacity) {
            std::size_t next = std::max<std::size_t>(capacity * 2, 1u << 20);
            while (next < used + count) next *= 2;
            auto bigger = std::make_unique_for_overwrite<std::uint32_t[]>(next);
            if (used) std::memcpy(bigger.get(), words.get(), used * 4);
            words = std::move(bigger);
            capacity = next;
        }
        std::uint32_t *at = words.get() + used;
        used += count;
        return at;
    }
    std::size_t size() const { return used; }
    bool empty() const { return !used; }
    void clear() { used = 0; }
    std::uint32_t *data() { return words.get(); }
    std::uint32_t &operator[](std::size_t i) { return words[i]; }
} g_arena;
std::uint32_t g_clut_slot = 0, g_clut_loads = 0, g_texflushes = 0;

struct Image {
    bool active = false;
    std::uint32_t dbp = 0, dbw = 0, dpsm = 0, dsax = 0, dsay = 0, rrw = 0, total = 0, done = 0, bpp = 32, lead_bits = 0, id = 0;
    std::vector<std::uint8_t> pending;
} g_image;
std::uint32_t g_image_ids = 0;

struct Range {
    std::uint64_t lo = ~0ull, hi = 0;
    bool overlaps(std::uint64_t a, std::uint64_t b) const { return lo < b && a < hi; }
    void add(std::uint64_t a, std::uint64_t b) {
        lo = std::min(lo, a);
        hi = std::max(hi, b);
    }
};

using PrimitiveRecord = std::array<std::uint32_t, kPrimWords>;
static_assert(sizeof(PrimitiveRecord) == kPrimWords * sizeof(std::uint32_t));

struct Batch {
    std::vector<PrimitiveRecord> prims;
    std::vector<std::uint32_t> setups;
    std::uint64_t key = ~0ull;
    std::uint32_t kinds = 0;
    int minx = 1 << 30, miny = 1 << 30, maxx = -1, maxy = -1;
    std::uint32_t fbp = 0, fbw = 0, fpsm = 0, zbp = 0, zpsm = 0;
    bool zte = false, zwrite = false;
    bool fog_modulate = false;
    std::uint32_t texflushes = 0;
    int rx0 = 0, ry0 = 0, rx1 = -2, ry1 = -2;
    Range fb_range, z_range;
} g_batch;

struct SetupCache {
    std::uint32_t batch_index = ~0u;
    std::uint32_t generation = ~0u, clut = ~0u;
    std::uint64_t attr = ~0ull;
    std::uint32_t setup[kSetupWords] = {};
    std::uint32_t flags = 0;
    std::uint64_t key = 0;
    Range tex;
    bool fog_modulate = false;
} g_setup_cache;

struct PreOp {
    bool clut = false;
    std::uint32_t rec[12] = {};
    Range range;
    std::uint32_t x0 = 0, y0 = 0, x1 = 0, y1 = 0, image = 0;
};

bool uploads_overlap(const PreOp &a, const PreOp &b) {
    if (a.image && a.image == b.image) return false;
    if (!a.range.overlaps(b.range.lo, b.range.hi)) return false;
    if (a.rec[0] != b.rec[0] || a.rec[1] != b.rec[1] || a.rec[2] != b.rec[2]) return true;
    return a.x0 <= b.x1 && b.x0 <= a.x1 && a.y0 <= b.y1 && b.y0 <= a.y1;
}

// Uploads and CLUT loads run before the pending primitive batch unless they touch memory it reads or writes.
std::vector<PreOp> g_pre;
std::vector<Range> g_batch_reads;

int g_tile_size = 16, g_dense_tile_size = 0;
std::vector<std::uint32_t> g_tile_count(128 * 128), g_tile_fill(128 * 128);
std::vector<std::uint32_t> g_touched;

WGPUStringView view(const char *s) { return WGPUStringView{s, WGPU_STRLEN}; }

std::uint32_t bits_per_pixel(std::uint32_t psm) {
    switch (psm) {
    case PSMCT24: case PSMZ24: return 24;
    case PSMCT16: case PSMCT16S: case PSMZ16: case PSMZ16S: return 16;
    case PSMT8: case PSMT8H: return 8;
    case PSMT4: case PSMT4HL: case PSMT4HH: return 4;
    default: return 32;
    }
}

void page_size(std::uint32_t psm, std::uint32_t &pw, std::uint32_t &ph) {
    switch (psm) {
    case PSMCT16: case PSMCT16S: case PSMZ16: case PSMZ16S: pw = 64; ph = 64; break;
    case PSMT8: pw = 128; ph = 64; break;
    case PSMT4: pw = 128; ph = 128; break;
    default: pw = 64; ph = 32; break;
    }
}

Range region(std::uint32_t bp, std::uint32_t bw, std::uint32_t psm, int x0, int y0, int x1, int y1) {
    std::uint32_t pw, ph;
    page_size(psm, pw, ph);
    const std::uint64_t per_row = bw * 64 / pw;
    const auto page = [&](int x, int y) {
        return static_cast<std::uint64_t>(bp) * 256 + (static_cast<std::uint64_t>(std::max(x, 0)) / pw + static_cast<std::uint64_t>(std::max(y, 0)) / ph * per_row) * 8192;
    };
    Range r;
    // Page-aligned bounds include final depth XOR on unaligned base pointers.
    const auto lo = std::min(page(x0, y0), static_cast<std::uint64_t>(bp) * 256) & ~8191ull;
    const auto hi = (page(x1, y1) + 16383ull) & ~8191ull;
    if (hi > kMemorySize) return Range{0, kMemorySize};
    r.add(lo, hi);
    return r;
}

Range texture_range(const std::uint32_t *s) {
    const unsigned tw = s[15] & 255u, th = s[15] >> 8;
    const unsigned width = std::max(1u << tw, (s[18] >> 16) + 1);
    const unsigned height = std::max(1u << th, (s[19] >> 16) + 1);
    Range r = region(s[12], s[13], s[14], 0, 0, width - 1, height - 1);
    if (mipmap::levels(s[31])) {
        for (unsigned level = 1; level <= mipmap::maximum(s[31]); ++level) {
            const auto desc = s[24 + level];
            const auto t = region(desc & 16383u, desc >> 14, s[14], 0, 0,
                std::max(std::max(1u, (1u << tw) >> level), ((s[18] >> 16) >> level) + 1) - 1,
                std::max(std::max(1u, (1u << th) >> level), ((s[19] >> 16) >> level) + 1) - 1);
            if (t.hi > kMemorySize) return Range{0, kMemorySize};
            r.add(t.lo, t.hi);
        }
    }
    return r;
}

std::uint32_t z_max(std::uint32_t psm) {
    switch (psm) {
    case PSMZ24: return 0xFFFFFFu;
    case PSMZ16: case PSMZ16S: return 0xFFFFu;
    default: return 0xFFFFFFFFu;
    }
}

std::uint32_t f2u(float f) {
    std::uint32_t v;
    std::memcpy(&v, &f, 4);
    return v;
}

std::uint32_t push_params(const std::initializer_list<std::uint32_t> values) {
    std::array<std::uint32_t, kParamStride / 4> record{};
    std::size_t i = 0;
    for (std::uint32_t v : values) record[i++] = v;
    g_param_records.push_back(record);
    return static_cast<std::uint32_t>(g_param_records.size() - 1);
}

void dispatch_linear(Pipeline p, std::uint32_t items, std::uint32_t param) {
    const std::uint32_t threads = p == kDecode ? g_decode_threads : 64u;
    const std::uint32_t groups = (items + threads - 1) / threads;
    if (!groups) return;
    g_commands.push_back({p, std::min(groups, 1024u), (groups + 1023) / 1024, param});
}

constexpr std::uint32_t kCacheWords = 4u << 20;
constexpr std::size_t kCacheMinBytes = 256;

struct CacheEntry {
    std::uint64_t key;
    std::uint32_t offset, words;
    std::size_t bytes;
    std::uint64_t used;
};

WGPUBuffer g_cache = nullptr;
std::vector<std::uint32_t> g_cache_copy;
std::deque<CacheEntry> g_cache_ring;
std::unordered_multimap<std::uint64_t, CacheEntry *> g_cache_index;
std::unordered_map<std::uint64_t, std::uint32_t> g_cache_seen;
std::uint32_t g_cache_head = 0;
std::uint64_t g_serial = 1;

std::uint64_t content_key(const std::uint8_t *p, std::size_t n) {
    std::uint64_t h = static_cast<std::uint64_t>(n) * 0x9E3779B97F4A7C15ull;
    const auto mix = [&h](std::uint64_t v) {
        h ^= v + 0x9E3779B97F4A7C15ull + (h << 6) + (h >> 2);
        h *= 0xBF58476D1CE4E5B9ull;
    };
    const std::size_t step = std::max<std::size_t>(8, (n / 64) & ~static_cast<std::size_t>(7));
    std::uint64_t v;
    for (std::size_t i = 0; i + 8 <= n; i += step) {
        std::memcpy(&v, p + i, 8);
        mix(v);
    }
    v = 0;
    std::memcpy(&v, p + n - std::min<std::size_t>(n, 8), std::min<std::size_t>(n, 8));
    mix(v);
    return h;
}

bool cache_find(std::uint64_t key, const std::uint8_t *bytes, std::size_t n, std::uint32_t &offset) {
    const auto [first, last] = g_cache_index.equal_range(key);
    for (auto it = first; it != last; ++it) {
        CacheEntry &e = *it->second;
        if (e.bytes != n || std::memcmp(g_cache_copy.data() + e.offset, bytes, n) != 0) continue;
        e.used = g_serial;
        offset = e.offset;
        return true;
    }
    return false;
}

bool cache_insert(std::uint64_t key, const std::uint8_t *bytes, std::size_t n, std::uint32_t &offset) {
    const auto words = static_cast<std::uint32_t>((n + 3) / 4 + 1);
    if (words > kCacheWords / 4) return false;
    const auto evict_front = [] {
        CacheEntry &front = g_cache_ring.front();
        if (front.used == g_serial) return false;
        const auto [first, last] = g_cache_index.equal_range(front.key);
        for (auto it = first; it != last; ++it)
            if (it->second == &front) {
                g_cache_index.erase(it);
                break;
            }
        g_cache_ring.pop_front();
        return true;
    };
    if (g_cache_head + words > kCacheWords) {
        while (!g_cache_ring.empty() && g_cache_ring.front().offset >= g_cache_head)
            if (!evict_front()) return false;
        g_cache_head = 0;
    }
    while (!g_cache_ring.empty() && g_cache_ring.front().offset < g_cache_head + words)
        if (!evict_front()) return false;
    offset = g_cache_head;
    std::uint32_t *to = g_cache_copy.data() + offset;
    to[words - 1] = 0;
    to[words - 2] = 0;
    std::memcpy(to, bytes, n);
    wgpuQueueWriteBuffer(g_queue, g_cache, static_cast<std::uint64_t>(offset) * 4, to, static_cast<std::uint64_t>(words) * 4);
    g_cache_ring.push_back({key, offset, words, n, g_serial});
    g_cache_index.emplace(key, &g_cache_ring.back());
    g_cache_head += words;
    return true;
}

std::uint32_t arena_append(const void *bytes, std::size_t size) {
    const std::uint32_t offset = static_cast<std::uint32_t>(g_arena.size());
    const std::size_t words = (size + 3) / 4 + 1;
    std::uint32_t *to = g_arena.grow(words);
    to[words - 2] = 0;
    to[words - 1] = 0;
    std::memcpy(to, bytes, size);
    return offset;
}

float u2f(std::uint32_t u) {
    float f;
    std::memcpy(&f, &u, 4);
    return f;
}

struct Span {
    std::int16_t ty, tx0, tx1;
};
std::vector<Span> g_spans;
std::vector<std::uint32_t> g_span_start;

bool tiny_triangle_covered(const std::uint32_t *rec, int x0, int y0, int x1, int y1) {
    const float ax = u2f(rec[4]), ay = u2f(rec[5]), bx = u2f(rec[6]), by = u2f(rec[7]);
    const float cx = u2f(rec[8]), cy = u2f(rec[9]);
    // A scissor can shrink a large triangle to one pixel. Only test edges
    // when the original 12.4 coordinates give exact products in float.
    if (std::max({ax, bx, cx}) - std::min({ax, bx, cx}) > 32.0f ||
        std::max({ay, by, cy}) - std::min({ay, by, cy}) > 32.0f) return true;
    const float sign = u2f(rec[10]) > 0.0f ? 1.0f : -1.0f;
    const auto inside = [&](float from_x, float from_y, float to_x, float to_y, int x, int y, unsigned bit) {
        const float edge = ((from_x - x) * (to_y - y) - (to_x - x) * (from_y - y)) * sign;
        return edge > 0.0f || (edge == 0.0f && (rec[27] & bit));
    };
    for (int y = y0; y <= y1; ++y)
        for (int x = x0; x <= x1; ++x)
            if (inside(bx, by, cx, cy, x, y, 1u) && inside(cx, cy, ax, ay, x, y, 2u) &&
                inside(ax, ay, bx, by, x, y, 4u)) return true;
    return false;
}

// Enumerate native GS sample positions for small triangles. The 32-pixel
// vertex extent keeps the shader's 12.4 edge products exactly representable.
bool add_pixel_spans(const std::uint32_t *rec, int x0, int y0, int x1, int y1) {
    int vx[3], vy[3];
    for (int i = 0; i < 3; ++i) {
        vx[i] = static_cast<int>(u2f(rec[4 + 2 * i]) * 16);
        vy[i] = static_cast<int>(u2f(rec[5 + 2 * i]) * 16);
    }
    if (std::max({vx[0], vx[1], vx[2]}) - std::min({vx[0], vx[1], vx[2]}) > 512 ||
        std::max({vy[0], vy[1], vy[2]}) - std::min({vy[0], vy[1], vy[2]}) > 512) return false;

    const int winding = u2f(rec[10]) > 0.0f ? 1 : -1;
    int row_start[3], step_x[3], step_y[3];
    for (int edge = 0; edge < 3; ++edge) {
        const int from = (edge + 1) % 3, to = (edge + 2) % 3;
        const int gx = (vy[from] - vy[to]) * winding;
        const int gy = (vx[to] - vx[from]) * winding;
        const bool inclusive = (rec[27] & (1u << edge)) != 0;
        row_start[edge] = gx * (16 * x0 - vx[from]) + gy * (16 * y0 - vy[from]) - !inclusive;
        step_x[edge] = gx * 16;
        step_y[edge] = gy * 16;
    }
    for (int y = y0; y <= y1; ++y) {
        int a = row_start[0], b = row_start[1], c = row_start[2];
        int left = x1 + 1, right = x0 - 1;
        for (int x = x0; x <= x1; ++x) {
            if ((a | b | c) >= 0) {
                left = std::min(left, x);
                right = x;
            }
            a += step_x[0];
            b += step_x[1];
            c += step_x[2];
        }
        if (left <= right) {
            g_spans.push_back({static_cast<std::int16_t>(y), static_cast<std::int16_t>(left),
                               static_cast<std::int16_t>(right)});
        }
        for (int edge = 0; edge < 3; ++edge) row_start[edge] += step_y[edge];
    }
    return true;
}

void add_spans(const std::uint32_t *rec, std::uint32_t lo, std::uint32_t hi, int tile_size) {
    const int sc = static_cast<int>(g_scale);
    // Skip empty tile entries only. Batch history also controls texture decoding
    // and framebuffer feedback, even when a triangle has no covered samples.
    if (sc == 1 && rec[1] == 0) {
        const int x0 = lo & 0xFFFFu, y0 = lo >> 16, x1 = hi & 0xFFFFu, y1 = hi >> 16;
        if (tile_size == 1 && x1 - x0 < 16 && y1 - y0 < 16 && add_pixel_spans(rec, x0, y0, x1, y1)) return;
        // Small triangles can straddle a tile boundary while touching
        // samples on only one side. Test each clipped tile independently.
        static const bool clipped_tiles = !std::getenv("PS2_COARSE_SMALL_TILES");
        if (clipped_tiles && tile_size > 1 && x1 - x0 < 4 && y1 - y0 < 4) {
            for (int ty = y0 / tile_size; ty <= y1 / tile_size; ++ty) {
                const int top = std::max(y0, ty * tile_size);
                const int bottom = std::min(y1, (ty + 1) * tile_size - 1);
                for (int tx = x0 / tile_size; tx <= x1 / tile_size; ++tx) {
                    const int left = std::max(x0, tx * tile_size);
                    const int right = std::min(x1, (tx + 1) * tile_size - 1);
                    if (tiny_triangle_covered(rec, left, top, right, bottom))
                        g_spans.push_back({static_cast<std::int16_t>(ty), static_cast<std::int16_t>(tx),
                                           static_cast<std::int16_t>(tx)});
                }
            }
            return;
        }
        if (x1 - x0 <= 1 && y1 - y0 <= 1 && !tiny_triangle_covered(rec, x0, y0, x1, y1)) return;
    }
    const int tx0 = static_cast<int>(lo & 0xFFFFu) * sc / tile_size, ty0 = static_cast<int>(lo >> 16) * sc / tile_size;
    const int tx1 = (static_cast<int>(hi & 0xFFFFu) * sc + sc - 1) / tile_size, ty1 = (static_cast<int>(hi >> 16) * sc + sc - 1) / tile_size;
    const auto whole = [&] {
        for (int ty = ty0; ty <= ty1; ++ty) g_spans.push_back({static_cast<std::int16_t>(ty), static_cast<std::int16_t>(tx0), static_cast<std::int16_t>(tx1)});
    };
    if (rec[1] != 0 || tx1 - tx0 < 2) {
        whole();
        return;
    }
    const double x[3] = {u2f(rec[4]), u2f(rec[6]), u2f(rec[8])}, y[3] = {u2f(rec[5]), u2f(rec[7]), u2f(rec[9])};
    const double inv = u2f(rec[10]);
    static const int kEdges[3][2] = {{1, 2}, {2, 0}, {0, 1}};
    double m[3], q[3];
    int kind[3];
    for (int e = 0; e < 3; ++e) {
        const int a = kEdges[e][0], b = kEdges[e][1];
        const double ca = (y[a] - y[b]) * inv, cb = (x[b] - x[a]) * inv, cc = (x[a] * y[b] - x[b] * y[a]) * inv;
        if (!std::isfinite(ca) || !std::isfinite(cb) || !std::isfinite(cc)) {
            whole();
            return;
        }
        kind[e] = ca > 0.0 ? 1 : ca < 0.0 ? -1 : 0;
        m[e] = kind[e] ? -cb / ca : cb;
        q[e] = kind[e] ? -cc / ca : cc;
    }
    const double span = static_cast<double>(tile_size) / sc;
    for (int ty = ty0; ty <= ty1; ++ty) {
        const double y0 = ty * span - 1.0, y1 = (ty + 1) * span + 1.0;
        double left = -1e30, right = 1e30;
        bool empty = false;
        for (int e = 0; e < 3; ++e) {
            const double a0 = m[e] * y0, a1 = m[e] * y1;
            if (kind[e] == 0) empty = empty || std::max(a0, a1) + q[e] < 0.0;
            else if (kind[e] > 0) left = std::max(left, std::min(a0, a1) + q[e]);
            else right = std::min(right, std::max(a0, a1) + q[e]);
        }
        left -= 1.0;
        right += 1.0;
        if (empty || left > right) continue;
        const int rx0 = std::max(tx0, static_cast<int>(std::floor(std::max(left, -1.0) / span)));
        const int rx1 = std::min(tx1, static_cast<int>(std::floor(std::min(right, 4096.0) / span)));
        if (rx0 <= rx1) g_spans.push_back({static_cast<std::int16_t>(ty), static_cast<std::int16_t>(rx0), static_cast<std::int16_t>(rx1)});
    }
}

bool reads_own_word(const std::uint32_t *rec, const std::uint32_t *setup) {
    if (mipmap::levels(setup[31])) return false;
    const std::uint32_t fpsm = setup[3], tpsm = setup[14];
    if (rec[1] != 1 || (setup[0] & (16u | 16384u)) != 16u || setup[12] != setup[1] || setup[13] != setup[2]) return false;
    float f[6], uv[6];
    std::memcpy(f, rec + 4, sizeof f);
    std::memcpy(uv, rec + 15, sizeof uv);
    const float du = (uv[3] - uv[0]) / 16.0f, dv = (uv[4] - uv[1]) / 16.0f;
    if (f[2] == 0.0f || f[3] == 0.0f || std::fabs(du - f[2]) > 0.0005f * std::fabs(f[2]) || std::fabs(dv - f[3]) > 0.0005f * std::fabs(f[3])) return false;
    const int x0 = static_cast<int>(rec[2] & 0xFFFFu), y0 = static_cast<int>(rec[2] >> 16), x1 = static_cast<int>(rec[3] & 0xFFFFu), y1 = static_cast<int>(rec[3] >> 16);
    const auto texel = [](float a, float b, float origin, float span, int p) {
        return static_cast<int>(std::floor((a + (b - a) * ((static_cast<float>(p) - origin) / span)) / 16.0f));
    };
    for (const int y : {y0, y1})
        if (texel(uv[1], uv[4], f[1], f[3], y) != y) return false;
    const int ox = texel(uv[0], uv[3], f[0], f[2], x0) - x0;
    if (texel(uv[0], uv[3], f[0], f[2], x1) - x1 != ox) return false;
    const auto wide = [](std::uint32_t psm) { return psm == PSMCT32 || psm == PSMCT24 || psm == PSMT8H || psm == PSMT4HL || psm == PSMT4HH; };
    // A 16-bit sprite reading the other half of its word (x ^ 8, a channel shuffle) reads the copy like any other: nothing
    // makes the pixel holding that half read before this one writes, and PCSX2 too reads a draw's texture as it was before it.
    return ox == 0 && (tpsm == fpsm || (wide(fpsm) && wide(tpsm)));
}

bool read_rect(const std::uint32_t *rec, const std::uint32_t *setup, int &u0, int &v0, int &u1, int &v1) {
    const int tw = std::max(1 << (setup[15] & 0xFFu), static_cast<int>(setup[18] >> 16) + 1), th = std::max(1 << (setup[15] >> 8), static_cast<int>(setup[19] >> 16) + 1);
    u0 = v0 = 0;
    u1 = tw - 1;
    v1 = th - 1;
    if (rec[1] != 1 || !(setup[0] & 16u)) return false;
    float uv[6];
    std::memcpy(uv, rec + 15, sizeof uv);
    int a0 = static_cast<int>(std::floor(std::min(uv[0], uv[3]) / 16.0f)) - 1, a1 = static_cast<int>(std::ceil(std::max(uv[0], uv[3]) / 16.0f)) + 1;
    int b0 = static_cast<int>(std::floor(std::min(uv[1], uv[4]) / 16.0f)) - 1, b1 = static_cast<int>(std::ceil(std::max(uv[1], uv[4]) / 16.0f)) + 1;
    const auto clamped = [](std::uint32_t mode, int &lo, int &hi, int size) {
        if (lo >= 0 && hi < size) return true;
        if (mode != 1 || lo + 1 < 0 || hi - 1 >= size) return false;
        lo = std::max(lo, 0);
        hi = std::min(hi, size - 1);
        return true;
    };
    if (!clamped((setup[7] >> 24) & 3u, a0, a1, tw) || !clamped((setup[7] >> 26) & 3u, b0, b1, th)) return false;
    u0 = a0;
    v0 = b0;
    u1 = a1;
    v1 = b1;
    return true;
}

Range pages(std::uint32_t bp, std::uint32_t bw, std::uint32_t psm, int x0, int y0, int x1, int y1) {
    std::uint32_t pw, ph;
    page_size(psm, pw, ph);
    const std::uint64_t per_row = bw * 64 / pw;
    const auto page = [&](int x, int y) {
        return static_cast<std::uint64_t>(bp) * 256 + (static_cast<std::uint64_t>(std::max(x, 0)) / pw + static_cast<std::uint64_t>(std::max(y, 0)) / ph * per_row) * 8192;
    };
    Range r;
    const auto lo = page(x0, y0) & ~8191ull;
    const auto hi = (page(x1, y1) + 16383ull) & ~8191ull;
    if (hi > kMemorySize) return Range{0, kMemorySize};
    r.add(lo, hi);
    return r;
}

void mark_rendered(const Range &r) {
    for (std::uint64_t at = r.lo; at < r.hi; at += 8192) g_rendered[(at >> 13) & 511u] = true;
}

bool rendered(const Range &r) {
    for (std::uint64_t at = r.lo; at < r.hi; at += 8192)
        if (g_rendered[(at >> 13) & 511u]) return true;
    return false;
}

struct Replacement {
    std::uint32_t source = 0, width = 0, height = 0, scale = 0, count = 0, last_match_rows = 0;
    std::uint32_t first_two_match_rows = 0;
    unsigned field_levels = 0, mip_level = 0;
    bool uniform_detail = false;
    unsigned registry_mips = 0;
};

Replacement uniform_detail_for(const std::uint32_t *setup, bool mipmapped) {
    if (!g_detail_offsets.front()) return {};
    const auto mu = (setup[7] >> 24) & 3u, mv = (setup[7] >> 26) & 3u;
    if (mu == 3 || mv == 3) return {};
    const auto inside = [](std::uint32_t mode, std::uint32_t region, std::uint32_t size) {
        return mode != 2 || ((region & 0x3FFu) <= (region >> 16) && (region >> 16) < size);
    };
    for (unsigned i = 0; i < std::size(kUniformDetails); ++i) {
        const auto &group = kUniformDetails[i];
        if (!g_detail_counts[i] || setup[14] != group.psm || setup[15] != group.dimensions()) continue;
        const bool region = mu == 2 || mv == 2;
        // The 128x64 group shares its allocation size with the field strip.
        // Mipmapped uniforms use region clamp. The strip uses ordinary wrap.
        if ((i == 2 && mipmapped && !region) ||
            (i >= 3 && (!mipmapped || !region)) || (i == 1 && (!mipmapped || !region))) return {};
        if (!inside(mu, setup[18], group.width) || !inside(mv, setup[19], group.height)) return {};
        return {g_detail_offsets[i], group.width, group.height, group.scale, g_detail_counts[i], 0, 0, 0, 0, true};
    }
    return {};
}

Replacement replacement_for(std::uint32_t psm, std::uint32_t dimensions, bool mipmapped) {
    if (mipmapped) {
        if (psm == PSMT4 && g_field_offset) {
            if (dimensions == (6u | (6u << 8))) return {g_field_offset, 64, 64, 2, 1, 0, 0, kFieldTileLevels};
            if (dimensions == (7u | (6u << 8))) return {g_field_offset + kFieldTileWords, 128, 64, 2, 1, 0, 0, kFieldStripLevels};
        }
        if (psm != PSMT8 || !g_uniform_offset) return {};
        if (dimensions == (8u | (8u << 8)) && g_uniform_counts[0])
            return {g_uniform_offset, 256, 256, 2, g_uniform_counts[0]};
        if (dimensions == (8u | (7u << 8)) && g_uniform_counts[1])
            return {g_uniform_offset + g_uniform_counts[0] * kUniformImageWords[0], 256, 128, 2, g_uniform_counts[1]};
        return {};
    }
    if (psm == PSMT4) {
        if (g_chalkboard && dimensions == (9u | (8u << 8))) return {kDecodedWords, 300, 210, 6, 1};
        if (g_brand_offset && dimensions == (7u | (7u << 8)))
            return {g_brand_offset, 128, 128, 4, g_logo_count + (g_play_call_upscale ? 1u : 0u), g_iso_ui ? 125u : 0u};
    }
    if (!g_menu_upscale) return {};
    const auto menu = g_brand_offset + g_logo_count * kBrandTextureWords + (g_play_call_upscale ? kBrandTextureWords : 0u);
    if (g_receiver_ui && psm == PSMT8 && dimensions == (6u | (6u << 8)))
        return {g_brand_offset + g_logo_count * kBrandTextureWords + kTitleLayoutWords, 64, 64, 4, 8};
    if (g_title_ui && psm == PSMT8) {
        auto offset = g_brand_offset + g_logo_count * kBrandTextureWords + kModeLayoutWords;
        for (const auto &group : kTitleGroups) {
            if (dimensions == group.dimensions()) return {offset, group.width, group.height, group.scale, 1};
            offset += group.words();
        }
    }
    if (g_mode_ui) {
        auto offset = g_brand_offset + g_logo_count * kBrandTextureWords + kReplayLayoutWords + kModeSharedWords;
        for (const auto &group : kModeGroups) {
            if (psm == group.psm && dimensions == group.dimensions())
                return {offset, group.width, group.height, group.scale, group.count};
            offset += group.words();
        }
    }
    if (psm == PSMT4) {
        if (dimensions == (8u | (8u << 8))) return {menu, 256, 184, 2, 1};
        if (dimensions == (8u | (7u << 8))) {
            const auto source = menu + kMenuMainWords;
            if (g_team_fonts) return {source, 256, 128, 2, 3, 127, 96u | (101u << 16)};
            return {source, 256, 96, 2, 1};
        }
    }
    if (psm == PSMT8) {
        const auto icons = menu + kMenuMainWords + (g_team_fonts ? kMenuFontGroupWords : kMenuPromptWords);
        const auto whistle = icons + kMenuButtonWords + (g_play_call_upscale ? kPlayCallButtonWords : 0u)
            + (g_bumper_icons ? kBumperButtonWords : 0u) + (g_replay_ui ? kReplayButtonWords : 0u);
        if (dimensions == (5u | (5u << 8))) {
            const auto count = g_bumper_icons ? 9u : g_play_call_upscale ? 7u : 3u;
            return {icons, 32, 32, 4, count + (g_replay_ui ? kReplayButtonCount : 0u)};
        }
        if (dimensions == (6u | (9u << 8))) return {whistle, 64, 512, 2, 1};
        if (g_play_call_upscale && dimensions == (6u | (6u << 8)))
            return {whistle + kMenuWhistleWords, 64, 64, 4, g_mode_ui ? 3u : g_replay_ui ? 2u : 1u};
        if (g_replay_ui && dimensions == (4u | (4u << 8)))
            return {whistle + kMenuWhistleWords + kPlayCallBadgeWords + kReplayArrowWords +
                    (g_mode_ui ? kReplayArrowWords : 0u), 16, 16, 4, g_mode_ui ? 2u : 1u};
    }
    return {};
}

bool possibly_samples_base_mip(const std::uint32_t *prim, const std::uint32_t *setup) {
    const auto mip = setup[31];
    // Nearest mip selection rounds at 0.5. Trilinear sampling keeps a
    // contribution from the base until the LOD reaches 1.
    const float next_level = (mipmap::filter(mip) & 1u) ? 1.0f : 0.5f;
    if ((mip & 1u) || (setup[0] & 16u))
        return mipmap::lod(mip, 1.0f, true) < next_level;
    if (prim[1] != 0u) return true;

    const float a = std::bit_cast<float>(prim[17]);
    const float b = std::bit_cast<float>(prim[20]);
    const float c = std::bit_cast<float>(prim[23]);
    if (!std::isfinite(a) || !std::isfinite(b) || !std::isfinite(c)) return true;
    const float sign = a < 0.0f ? -1.0f : 1.0f;
    const float largest = std::max({a * sign, b * sign, c * sign});
    const float smallest = std::min({a * sign, b * sign, c * sign});
    if (largest < 1e-20f || largest > 1e20f || smallest <= largest * 0.5f) return true;

    // Q is affine inside a triangle. Retain the lookup on skinny
    // triangles and near the mip boundary to cover GPU edge rounding.
    const auto spread = [prim](unsigned at) {
        const auto low = std::bit_cast<float>(prim[at]);
        const auto mid = std::bit_cast<float>(prim[at + 2]);
        const auto high = std::bit_cast<float>(prim[at + 4]);
        return std::max({low, mid, high}) - std::min({low, mid, high});
    };
    const float conditioning = spread(4) * spread(5) * std::abs(std::bit_cast<float>(prim[10]));
    if (!(conditioning <= 1024.0f)) return true;
    return mipmap::lod(mip, largest * 1.0625f, false) < next_level + 0.0625f;
}

struct Decode {
    std::uint32_t setup, offset, words;
    Replacement replacement;
};
std::vector<Decode> g_decodes;
std::vector<std::uint64_t> g_decode_coverage;
enum class UniformLod : std::uint8_t { ineligible, distant, base_possible };
std::vector<UniformLod> g_uniform_lod;

void plan_decodes(std::uint32_t prims) {
    Batch &b = g_batch;
    g_decodes.clear();
    const bool decode = g_decode && prims > kDecodePrims;
    if (!decode && !g_chalkboard && !g_brand_offset && !g_uniform_offset && !g_mark_groups) return;
    const std::uint32_t setups = static_cast<std::uint32_t>(b.setups.size() / kSetupWords);
    if (g_uniform_offset) {
        g_uniform_lod.assign(setups, UniformLod::ineligible);
        bool has_candidates = false;
        for (std::uint32_t i = 0; i < setups; ++i) {
            const auto *w = b.setups.data() + i * kSetupWords;
            if (!(w[0] & 2u) || !mipmap::levels(w[31])) continue;
            const auto target = uniform_detail_for(w, true);
            if (target.source || (w[14] == PSMT8 && ((w[7] >> 24) & 10u) == 0 &&
                                  replacement_for(w[14], w[15], true).source)) {
                g_uniform_lod[i] = UniformLod::distant;
                has_candidates = true;
            }
        }
        if (has_candidates) {
            for (std::uint32_t i = 0; i < prims; ++i) {
                const auto *rec = b.prims[i].data();
                auto &lod = g_uniform_lod[rec[0]];
                if (lod == UniformLod::distant &&
                    possibly_samples_base_mip(rec, b.setups.data() + rec[0] * kSetupWords))
                    lod = UniformLod::base_possible;
            }
        }
    }
    if (decode && g_decode_min_coverage) {
        // A full texture decode can cost more than direct sampling when a
        // setup covers few pixels. Use the clipped boxes as an upper bound.
        g_decode_coverage.assign(setups, 0);
        for (std::uint32_t i = 0; i < prims; ++i) {
            const auto lo = b.prims[i][2], hi = b.prims[i][3];
            const auto width = (hi & 0xffffu) - (lo & 0xffffu) + 1;
            const auto height = (hi >> 16u) - (lo >> 16u) + 1;
            g_decode_coverage[b.prims[i][0]] += static_cast<std::uint64_t>(width) * height;
        }
    }
    static const int kKey[] = {12, 13, 14, 15, 16, 17, 20, 22};
    const auto same_source = [](const std::uint32_t *a, const std::uint32_t *b) {
        if ((a[0] ^ b[0]) & 32768u) return false;
        for (int word : kKey) if (a[word] != b[word]) return false;
        return true;
    };
    for (std::uint32_t i = 0; i < setups; ++i) {
        std::uint32_t *w = b.setups.data() + i * kSetupWords;
        if (!(w[0] & 2u)) continue;
        const bool mipmapped = mipmap::levels(w[31]) != 0;
        if (mipmapped && g_uniform_offset && g_uniform_lod[i] == UniformLod::distant) {
            ++g_uniform_lod_skips;
            continue;
        }
        if (g_chalkboard || g_brand_offset || g_uniform_offset || g_mark_groups) {
            auto replacement = ((w[7] >> 24) & 10u) == 0 ? replacement_for(w[14], w[15], mipmapped) : Replacement{};
            if (!replacement.source && g_uniform_offset) replacement = uniform_detail_for(w, mipmapped);
            const auto tw = w[15] & 255u, th = w[15] >> 8;
            if (!replacement.source && team_art_size(w[14], tw, th)) {
                replacement = {1, 1u << tw, 1u << th, 2};
                if (mipmapped) {
                    // Sampling lower replacement levels requires a verified base.
                    const auto levels = std::min({w[14] == PSMT8 ? 4u : 3u, mipmap::maximum(w[31]) + 1u, tw + 1u, th + 1u});
                    for (unsigned level = 0; level < levels; ++level) {
                        if (team_art_size(w[14], tw - level, th - level)) {
                            replacement.registry_mips |= 1u << level;
                            replacement.field_levels = level + 1u;
                        }
                    }
                }
            }
            if (replacement.source) {
                if (replacement.field_levels)
                    replacement.field_levels = std::min(replacement.field_levels, mipmap::maximum(w[31]) + 1u);
                const auto levels = std::max(1u, replacement.field_levels);
                // Matching is independent of blend, scissor and other draw
                // state. Identical sources in this batch read the same VRAM.
                const auto shared = std::find_if(g_decodes.begin(), g_decodes.end(), [&](const Decode &d) {
                    return d.replacement.source == replacement.source &&
                        d.replacement.field_levels == replacement.field_levels &&
                        (!replacement.field_levels || std::equal(w + 25, w + 24 + levels,
                            b.setups.data() + d.setup * kSetupWords + 25)) &&
                        same_source(w, b.setups.data() + d.setup * kSetupWords);
                });
                if (shared != g_decodes.end() || g_decoded_used + 3 * levels <= kDecodedWords) {
                    const auto offset = shared == g_decodes.end() ? g_decoded_used : shared->offset;
                    w[24] = kReplacementCheck | offset;
                    if (shared == g_decodes.end()) {
                        g_decodes.push_back({i, offset, 0, replacement});
                        g_decoded_used += 3 * levels;
                        if (replacement.field_levels) {
                            g_field_match_jobs += replacement.registry_mips ? 1u : levels;
                            if (replacement.registry_mips) continue;
                            for (unsigned level = 1; level < levels; ++level) {
                                replacement.source += replacement.width * replacement.height * 5u;
                                replacement.width >>= 1;
                                replacement.height >>= 1;
                                replacement.mip_level = level;
                                g_decodes.push_back({i, offset + level * 3u, 0, replacement});
                            }
                        }
                        else if (replacement.uniform_detail) ++g_detail_match_jobs;
                        else if (mipmapped) ++g_uniform_match_jobs;
                    }
                    continue;
                }
            }
        }
        // Lower mip levels retain their own VRAM reads and texture addresses.
        if (!decode || mipmapped) continue;
        // A cached decode contains only the declared texture dimensions.
        // Check each setup before sharing that decode across clamp modes.
        const std::uint32_t tw = w[15] & 0xFFu, th = w[15] >> 8;
        const std::uint32_t mu = (w[7] >> 24) & 3u, mv = (w[7] >> 26) & 3u;
        const auto inside = [](std::uint32_t mode, std::uint32_t region, std::uint32_t size) { return mode < 2 || ((region & 0x3FFu) < (1u << size) && (region >> 16) < (1u << size)); };
        if (!inside(mu, w[18], tw) || !inside(mv, w[19], th)) continue;
        bool shared = false;
        for (const Decode &d : g_decodes) {
            if (!d.words) continue;
            const std::uint32_t *o = b.setups.data() + d.setup * kSetupWords;
            if (same_source(w, o)) {
                w[24] = d.offset;
                shared = true;
                break;
            }
        }
        if (shared) continue;
        const std::uint32_t words = 1u << (tw + th);
        if (g_decode_min_coverage && g_decode_coverage[i] * 100 * g_scale * g_scale <
                static_cast<std::uint64_t>(words) * g_decode_min_coverage) continue;
        if (g_decoded_used + words > kDecodedWords) continue;
        if (g_scale > 1 && rendered(pages(w[12], w[13], w[14], 0, 0, (1 << tw) - 1, (1 << th) - 1))) continue;
        w[24] = g_decoded_used;
        g_decodes.push_back({i, g_decoded_used, words, {}});
        g_decoded_used += words;
    }
}

void emit_decodes(const Batch &b, std::uint32_t setup_offset) {
    // These jobs all read the same pre-raster VRAM and CLUT and write
    // disjoint ranges of the decode buffer. Dispatch equal-size jobs together.
    static std::array<std::vector<std::array<std::uint32_t, 2>>, std::bit_width(kDecodedWords)> groups;
    static std::vector<std::array<std::uint32_t, 9>> matches;
    for (const Decode &d : g_decodes) {
        const auto at = setup_offset + d.setup * kSetupWords;
        if (d.words) {
            groups[std::countr_zero(d.words)].push_back({at, d.offset});
        } else {
            const auto &r = d.replacement;
            const auto psm = b.setups[d.setup * kSetupWords + 14u];
            const bool team_art = std::has_single_bit(r.width) && std::has_single_bit(r.height) &&
                team_art_size(psm, std::countr_zero(r.width), std::countr_zero(r.height));
            matches.push_back({at, d.offset, r.count, r.source, r.width, r.height,
                               (r.registry_mips << 17u) | (team_art ? 0x10000u : 0u) | r.scale | (r.field_levels << 8u) | (r.mip_level << 12u) | (r.uniform_detail ? 0x8000u : 0u),
                               r.last_match_rows, r.first_two_match_rows});
        }
    }
    for (std::uint32_t size = 0; size < groups.size(); ++size) {
        auto &jobs = groups[size];
        if (jobs.empty()) continue;
        const auto words = 1u << size;
        const auto workgroups = (words + g_decode_threads - 1u) / g_decode_threads;
        const auto base = arena_append(jobs.data(), jobs.size() * sizeof jobs.front());
        const auto count = static_cast<std::uint32_t>(jobs.size());
        if (workgroups <= 1024) {
            for (std::uint32_t first = 0; first < count; first += 1024) {
                const auto param = push_params({base + first * 2, words, 0});
                g_commands.push_back({kDecode, workgroups, std::min(1024u, count - first), param});
            }
        } else {
            for (std::uint32_t i = 0; i < count; ++i)
                dispatch_linear(kDecode, words, push_params({base + i * 2, words, 1024}));
        }
        jobs.clear();
    }
    if (!matches.empty()) {
        const auto base = arena_append(matches.data(), matches.size() * sizeof matches.front());
        const auto count = static_cast<std::uint32_t>(matches.size());
        g_commands.push_back({kMatchReplacement, std::min(count, 1024u), (count + 1023) / 1024, push_params({base, count})});
        matches.clear();
    }
}

std::uint32_t snapshot_batch(std::uint32_t prims, std::uint32_t &lo, std::uint32_t &hi, std::uint32_t &stride, std::uint32_t &run) {
    Batch &b = g_batch;
    lo = hi = stride = run = 0;
    if (g_batch_reads.empty()) return 0;
    const Range fb = pages(b.fbp, b.fbw, b.fpsm, b.minx, b.miny, b.maxx, b.maxy);
    const Range z = pages(b.zbp, b.fbw, b.zpsm, b.minx, b.miny, b.maxx, b.maxy);
    const auto written = [&](const Range &t) { return t.overlaps(fb.lo, fb.hi) || (b.zwrite && t.overlaps(z.lo, z.hi)); };
    bool any = false;
    for (const Range &t : g_batch_reads) any = any || written(t);
    if (!any) return 0;
    std::uint32_t pw, ph;
    page_size(b.fpsm, pw, ph);
    const int per_row = static_cast<int>((b.fbw * 64 / pw));
    const int fx0 = std::max(b.minx, 0) / static_cast<int>(pw), fy0 = std::max(b.miny, 0) / static_cast<int>(ph);
    const int fx1 = b.maxx / static_cast<int>(pw), fy1 = b.maxy / static_cast<int>(ph);
    int px0 = 1 << 30, py0 = 1 << 30, px1 = -1, py1 = -1;
    bool rect = fx1 < per_row;
    Range shared;
    for (std::uint32_t i = 0; i < prims; ++i) {
        const std::uint32_t *rec = b.prims[i].data();
        const std::uint32_t *setup = b.setups.data() + rec[0] * kSetupWords;
        if (!(setup[0] & 2u) || reads_own_word(rec, setup)) continue;
        int u0, v0, u1, v1;
        read_rect(rec, setup, u0, v0, u1, v1);
        const bool mip = mipmap::levels(setup[31]);
        const Range t = mip ? texture_range(setup) : region(setup[12], setup[13], setup[14], u0, v0, u1, v1);
        if (mip) rect = false;
        if (b.zwrite && t.overlaps(z.lo, z.hi)) {
            shared.add(std::max(t.lo, z.lo), std::min(t.hi, z.hi));
            rect = false;
        }
        if (!t.overlaps(fb.lo, fb.hi)) continue;
        shared.add(std::max(t.lo, fb.lo), std::min(t.hi, fb.hi));
        std::uint32_t tpw, tph;
        page_size(setup[14], tpw, tph);
        if (setup[12] != b.fbp || setup[13] != b.fbw || tpw != pw || tph != ph || u1 / static_cast<int>(pw) >= per_row) {
            rect = false;
            continue;
        }
        const int x0 = std::max(u0 / static_cast<int>(pw), fx0), y0 = std::max(v0 / static_cast<int>(ph), fy0);
        const int x1 = std::min(u1 / static_cast<int>(pw), fx1), y1 = std::min(v1 / static_cast<int>(ph), fy1);
        if (x0 > x1 || y0 > y1) continue;
        px0 = std::min(px0, x0);
        py0 = std::min(py0, y0);
        px1 = std::max(px1, x1);
        py1 = std::max(py1, y1);
    }
    if (shared.lo >= shared.hi) return 0;
    if (rect && px1 >= 0) {
        const std::uint64_t base = static_cast<std::uint64_t>(b.fbp) * 256 + (static_cast<std::uint64_t>(px0) + static_cast<std::uint64_t>(py0) * per_row) * 8192;
        if (base + static_cast<std::uint64_t>(py1 - py0 + 1) * per_row * 8192 <= kMemorySize) {
            lo = static_cast<std::uint32_t>(base / 4);
            run = static_cast<std::uint32_t>(px1 - px0 + 1) * 2048u;
            stride = static_cast<std::uint32_t>(per_row) * 2048u;
            const std::uint32_t rows = static_cast<std::uint32_t>(py1 - py0 + 1);
            hi = lo + (rows - 1) * stride + run;
            const std::uint32_t words = rows * run * g_scale * g_scale;
            dispatch_linear(kSnapshot, words, push_params({lo, words, stride, run}));
            return words;
        }
    }
    lo = static_cast<std::uint32_t>(std::min<std::uint64_t>(shared.lo, kMemorySize) / 4);
    hi = static_cast<std::uint32_t>(std::min<std::uint64_t>(shared.hi, kMemorySize) / 4);
    if (hi <= lo) return 0;
    stride = run = hi - lo;
    const std::uint32_t words = (hi - lo) * g_scale * g_scale;
    dispatch_linear(kSnapshot, words, push_params({lo, words, stride, run}));
    return words;
}

void note_raster(std::uint32_t prims, std::uint32_t tiles, std::uint32_t entries, std::uint32_t snapshot) {
    if (!g_profile_out) return;
    const Batch &b = g_batch;
    const std::uint32_t *first = b.setups.data();
    std::uint32_t textured = 0;
    for (std::uint32_t i = 0; i < prims; ++i) textured += (b.setups[b.prims[i][0] * kSetupWords] & 2u) ? 1u : 0u;
    g_command_info.push_back({g_commands.size(), {prims, tiles, entries, snapshot, b.prims.front()[1], first[3] | (first[14] << 8) | (first[6] << 16), first[0], textured}});
}

void flush_batch() {
    Batch &b = g_batch;
    if (b.prims.empty()) {
        b.key = ~0ull;
        return;
    }
    const std::uint32_t prims = static_cast<std::uint32_t>(b.prims.size());
    // Compact player geometry can put hundreds of triangles in one ordinary tile.
    // Use more workgroups for those batches while preserving each sample's draw order.
    const bool dense = g_dense_tile_size && b.kinds == 1u && b.fpsm == PSMCT32 && b.zpsm == PSMZ16S &&
        prims >= 512 && (b.maxx - b.minx + 1) * (b.maxy - b.miny + 1) <= 32768;
    const int tile_size = dense ? g_dense_tile_size : g_tile_size;
    // The scissor-clipped batch bounds enclose every span. Index the CPU scratch
    // arrays relative to this rectangle, then restore GS tile coordinates on upload.
    const int scale = static_cast<int>(g_scale);
    const int first_x = b.minx * scale / tile_size, first_y = b.miny * scale / tile_size;
    const int columns = ((b.maxx + 1) * scale - 1) / tile_size - first_x + 1;
    const int rows = ((b.maxy + 1) * scale - 1) / tile_size - first_y + 1;
    const auto cells = static_cast<std::size_t>(rows) * columns;
    if (cells > g_tile_count.size()) {
        g_tile_count.resize(cells);
        g_tile_fill.resize(cells);
    }
    const int origin = first_y * columns + first_x;
    g_touched.clear();
    g_spans.clear();
    g_span_start.resize(prims + 1);
    std::uint32_t empty_count = 0;
    for (std::uint32_t i = 0; i < prims; ++i) {
        const std::uint32_t *primitive = b.prims[i].data();
        g_span_start[i] = static_cast<std::uint32_t>(g_spans.size());
        add_spans(primitive, primitive[2], primitive[3], tile_size);
        if (g_span_start[i] == g_spans.size()) ++empty_count;
        for (std::size_t k = g_span_start[i]; k < g_spans.size(); ++k) {
            const Span &sp = g_spans[k];
            std::uint32_t t = static_cast<std::uint32_t>(sp.ty * columns + sp.tx0 - origin);
            for (int tx = sp.tx0; tx <= sp.tx1; ++tx, ++t)
                if (!g_tile_count[t]++) g_touched.push_back(t);
        }
    }
    g_span_start[prims] = static_cast<std::uint32_t>(g_spans.size());
    plan_decodes(prims);
    // Decode and feedback planning still see the complete draw history. Only
    // records referenced by raster tiles need a slot in the GPU upload.
    static const bool compact_upload = !std::getenv("PS2_FULL_PRIM_UPLOAD");
    const bool compact = compact_upload && prims >= 512 && empty_count >= prims / 8;
    const auto prim_offset = static_cast<std::uint32_t>(g_arena.size());
    if (compact) {
        if (g_profile_out && frame_count() >= g_profile_from && frame_count() < g_profile_to)
            std::fprintf(stderr, "[compact-upload] %u/%u records omitted\n", empty_count, prims);
        auto *destination = g_arena.grow((prims - empty_count) * kPrimWords + 1);
        for (std::uint32_t i = 0; i < prims;) {
            while (i < prims && g_span_start[i] == g_span_start[i + 1]) ++i;
            const auto start = i;
            while (i < prims && g_span_start[i] != g_span_start[i + 1]) ++i;
            const auto words = (i - start) * kPrimWords;
            if (words) {
                std::memcpy(destination, b.prims.data() + start, words * 4);
                destination += words;
            }
        }
        *destination = 0;
    } else {
        arena_append(b.prims.data(), b.prims.size() * sizeof(PrimitiveRecord));
    }
    const std::uint32_t setup_offset = arena_append(b.setups.data(), b.setups.size() * 4);
    emit_decodes(b, setup_offset);
    const std::uint32_t tiles = static_cast<std::uint32_t>(g_touched.size());
    const std::uint32_t tile_offset = static_cast<std::uint32_t>(g_arena.size());
    const std::uint32_t list_offset = tile_offset + tiles * 2 + 2;
    std::uint32_t *headers = g_arena.grow(tiles * 2 + 2);
    std::uint32_t total = 0;
    for (std::uint32_t i = 0; i < tiles; ++i) {
        const std::uint32_t t = g_touched[i];
        const std::uint32_t tx = first_x + t % columns, ty = first_y + t / columns;
        headers[i * 2] = tx | (ty << 16);
        headers[i * 2 + 1] = total;
        g_tile_fill[t] = total;
        total += g_tile_count[t];
        g_tile_count[t] = 0;
    }
    headers[tiles * 2] = 0;
    headers[tiles * 2 + 1] = total;
    const std::uint32_t list_words = (total + 1) / 2;
    auto *list = g_arena.grow(list_words);
    if (total & 1u) list[list_words - 1] = 0;
    auto *halves = reinterpret_cast<unsigned char *>(list);
    std::uint32_t live_index = 0;
    for (std::uint32_t i = 0; i < prims; ++i) {
        if (g_span_start[i] == g_span_start[i + 1]) continue;
        const auto index = static_cast<std::uint16_t>(compact ? live_index++ : i);
        for (std::uint32_t k = g_span_start[i]; k < g_span_start[i + 1]; ++k) {
            const Span &sp = g_spans[k];
            std::uint32_t t = static_cast<std::uint32_t>(sp.ty * columns + sp.tx0 - origin);
            for (int tx = sp.tx0; tx <= sp.tx1; ++tx, ++t) std::memcpy(halves + 2u * g_tile_fill[t]++, &index, 2);
        }
    }
    std::uint32_t snapshot_lo, snapshot_hi, snapshot_stride, snapshot_run;
    const std::uint32_t snapshot = snapshot_batch(prims, snapshot_lo, snapshot_hi, snapshot_stride, snapshot_run);
    const std::uint32_t param = push_params({tile_offset, prim_offset, setup_offset, tiles, list_offset, snapshot_lo, snapshot_hi, snapshot_stride, snapshot_run});
    note_raster(prims, tiles, total, snapshot);
    // Specialize whole batches without splitting mixed batches or changing draw order.
    Pipeline pipeline = b.kinds == 1u ? kRasterTriangles : b.kinds == 2u ? kRasterSprites : kRaster;
    if (b.fpsm == PSMCT32 && b.zpsm == PSMZ16S) {
        if (pipeline == kRaster) pipeline = kRasterCt32Z16s;
        if (pipeline == kRasterTriangles) {
            pipeline = g_raster_fog_modulate && b.fog_modulate ? kRasterFogModulateTriangles : kRasterTrianglesCt32Z16s;
        }
    }
    if (dense) pipeline = kDenseTriangles;
    g_commands.push_back({pipeline, std::min(tiles, 1024u), (tiles + 1023) / 1024, param});
    mark_rendered(pages(b.fbp, b.fbw, b.fpsm, b.minx, b.miny, b.maxx, b.maxy));
    if (b.zwrite) mark_rendered(pages(b.zbp, b.fbw, b.zpsm, b.minx, b.miny, b.maxx, b.maxy));
    b.prims.clear();
    b.setups.clear();
    g_batch_reads.clear();
    b.key = ~0ull;
    b.minx = b.miny = 1 << 30;
    b.maxx = b.maxy = -1;
}

void batch_ranges() {
    Batch &b = g_batch;
    if (b.rx0 == b.minx && b.ry0 == b.miny && b.rx1 == b.maxx && b.ry1 == b.maxy) return;
    b.rx0 = b.minx;
    b.ry0 = b.miny;
    b.rx1 = b.maxx;
    b.ry1 = b.maxy;
    b.fb_range = region(b.fbp, b.fbw, b.fpsm, b.minx, b.miny, b.maxx, b.maxy);
    b.z_range = region(b.zbp, b.fbw, b.zpsm, b.minx, b.miny, b.maxx, b.maxy);
}

bool batch_conflict(const Range &r, bool clut) {
    Batch &b = g_batch;
    if (b.prims.empty()) return false;
    batch_ranges();
    if (b.fb_range.overlaps(r.lo, r.hi)) return true;
    if (b.zte && b.z_range.overlaps(r.lo, r.hi)) return true;
    if (!clut)
        for (const Range &t : g_batch_reads)
            if (t.overlaps(r.lo, r.hi)) return true;
    return false;
}

void emit_pre() {
    std::size_t i = 0;
    while (i < g_pre.size()) {
        const bool clut = g_pre[i].clut;
        std::size_t j = i + 1;
        while (j < g_pre.size() && g_pre[j].clut == clut) {
            bool overlap = false;
            if (!clut)
                for (std::size_t k = i; k < j && !overlap; ++k) overlap = uploads_overlap(g_pre[k], g_pre[j]);
            if (overlap) break;
            ++j;
        }
        const std::uint32_t count = static_cast<std::uint32_t>(j - i);
        std::uint32_t *records = g_arena.grow(count * 12u);
        const std::uint32_t offset = static_cast<std::uint32_t>(records - g_arena.data());
        std::uint32_t total = 0;
        for (std::size_t k = i; k < j; ++k) {
            std::memcpy(records + (k - i) * 12, g_pre[k].rec, sizeof g_pre[k].rec);
            if (!clut) {
                records[(k - i) * 12 + 11] = total;
                total += g_pre[k].rec[7];
            }
        }
        // Consecutive CLUT jobs form a chain: each job reads the previous
        // destination slot. The shader carries those entries in its lanes.
        if (clut) g_commands.push_back({kLoadClut, 1, 1, push_params({offset, count})});
        else dispatch_linear(kUpload, total, push_params({offset, count, total}));
        i = j;
    }
    g_pre.clear();
}

void emit_all() {
    emit_pre();
    flush_batch();
}

void queue_pre(const PreOp &op) {
    if (batch_conflict(op.range, op.clut)) emit_all();
    g_pre.push_back(op);
}

void submit(WGPUTextureView present_view = nullptr, WGPURenderPipeline present_pipeline = nullptr);

std::uint64_t queue_upload(const std::uint8_t *bytes, std::size_t size, std::uint32_t lead_bits) {
    Image &im = g_image;
    const std::uint64_t bits = static_cast<std::uint64_t>(size) * 8;
    if (bits <= lead_bits) return 0;
    const std::uint32_t pixels = static_cast<std::uint32_t>(std::min<std::uint64_t>((bits - lead_bits) / im.bpp, im.total - im.done));
    if (!pixels) return 0;
    const std::uint64_t used = lead_bits + static_cast<std::uint64_t>(pixels) * im.bpp;
    PreOp op;
    const auto n = static_cast<std::size_t>((used + 7) / 8);
    std::uint32_t offset = 0, source = 0;
    if (n >= kCacheMinBytes) {
        const std::uint64_t key = content_key(bytes, n);
        bool cached = cache_find(key, bytes, n, offset);
        if (!cached && ++g_cache_seen[key] >= 2) {
            cached = cache_insert(key, bytes, n, offset);
            // The ring cannot evict its oldest entry while the pending submit reads it. A texture drawn every frame
            // is read again before the next insert, so without a submit here the cache would take nothing new
            // once it wraps, and every upload from then on goes through the per-submit buffer.
            if (!cached && !g_cache_ring.empty() && g_cache_ring.front().used == g_serial) {
                emit_all();
                submit(nullptr);
                cached = cache_insert(key, bytes, n, offset);
            }
        }
        if (cached) source = 0x80000000u;
        if (g_cache_seen.size() > 65536) g_cache_seen.clear();
    }
    if (!source) offset = arena_append(bytes, n);
    const std::uint32_t rec[11] = {im.dbp, im.dbw, im.dpsm, im.dsax, im.dsay, im.rrw, im.done, pixels, offset, lead_bits, im.bpp | source};
    std::memcpy(op.rec, rec, sizeof rec);
    const std::uint32_t first = im.done / im.rrw, last = (im.done + pixels - 1) / im.rrw;
    op.range = region(im.dbp, im.dbw, im.dpsm, static_cast<int>(im.dsax), static_cast<int>(im.dsay + first), static_cast<int>(im.dsax + im.rrw - 1),
                      static_cast<int>(im.dsay + last));
    op.x0 = im.dsax;
    op.x1 = im.dsax + im.rrw - 1;
    op.y0 = im.dsay + first;
    op.y1 = im.dsay + last;
    op.image = im.id;
    queue_pre(op);
    im.done += pixels;
    return used;
}

void finish_image_if_done() {
    Image &im = g_image;
    if (im.done < im.total) return;
    im.active = false;
    im.pending.clear();
    const std::uint32_t psm = im.dpsm;
    if (psm != PSMCT32 && psm != PSMCT16 && psm != PSMCT16S && psm != PSMT8 && psm != PSMT4 && psm != PSMZ32 && psm != PSMZ16 && psm != PSMZ16S) return;
    std::uint32_t pw, ph;
    page_size(psm, pw, ph);
    const std::uint32_t per_row = (im.dbw * 64 / pw), rows = im.rrw ? im.total / im.rrw : 0;
    for (std::uint32_t py = (im.dsay + ph - 1) / ph; py < (im.dsay + rows) / ph; ++py)
        for (std::uint32_t px = (im.dsax + pw - 1) / pw; px < (im.dsax + im.rrw) / pw; ++px)
            g_rendered[((im.dbp * 256 + (px + py * per_row) * 8192) >> 13) & 511u] = false;
}

void flush_image() {
    Image &im = g_image;
    if (!im.active || im.pending.empty()) return;
    const std::uint64_t used = queue_upload(im.pending.data(), im.pending.size(), im.lead_bits);
    if (!used) return;
    im.pending.erase(im.pending.begin(), im.pending.begin() + static_cast<std::ptrdiff_t>(used / 8));
    im.lead_bits = static_cast<std::uint32_t>(used % 8);
    finish_image_if_done();
}

void flush_all() {
    flush_image();
    emit_all();
}

void on_error(WGPUDevice const *, WGPUErrorType type, WGPUStringView message, void *, void *) {
    std::fprintf(stderr, "[gpu] error %d: %.*s\n", static_cast<int>(type), static_cast<int>(message.length == WGPU_STRLEN ? std::strlen(message.data) : message.length), message.data);
}

void pump() {
#ifdef __EMSCRIPTEN__
    browser_yield();
    wgpuInstanceProcessEvents(g_instance);
#else
    if (g_device) wgpuDevicePoll(g_device, true, nullptr);
    else wgpuInstanceProcessEvents(g_instance);
#endif
}

void wait_until(const bool &flag) {
    while (!flag) pump();
}

WGPUBuffer make_buffer(std::uint64_t size, WGPUBufferUsage usage) {
    WGPUBufferDescriptor d = WGPU_BUFFER_DESCRIPTOR_INIT;
    d.size = size;
    d.usage = usage;
    return wgpuDeviceCreateBuffer(g_device, &d);
}

void rebuild_group(UploadSlot &slot) {
    if (slot.group) wgpuBindGroupRelease(slot.group);
    WGPUBindGroupEntry e[8] = {};
    WGPUBuffer buffers[8] = {g_vram, g_tables, slot.params, slot.data, g_clut, g_scratch, g_cache, g_decoded};
    for (int i = 0; i < 8; ++i) {
        e[i] = WGPU_BIND_GROUP_ENTRY_INIT;
        e[i].binding = static_cast<std::uint32_t>(i);
        e[i].buffer = buffers[i];
        e[i].size = i == 2 ? kParamStride : WGPU_WHOLE_SIZE;
    }
    WGPUBindGroupDescriptor d = WGPU_BIND_GROUP_DESCRIPTOR_INIT;
    d.layout = g_layout;
    d.entryCount = 8;
    d.entries = e;
    slot.group = wgpuDeviceCreateBindGroup(g_device, &d);
}

UploadSlot &ensure_capacity() {
    auto &slot = g_uploads[(g_serial - 1) % g_upload_count];
    bool changed = false;
    const std::uint64_t data_bytes = std::max<std::uint64_t>(g_arena.size() * 4, 16);
    if (data_bytes > slot.data_size) {
        if (slot.data) wgpuBufferRelease(slot.data);
        slot.data_size = std::max<std::uint64_t>(slot.data_size * 2, (data_bytes + (4u << 20) - 1) & ~((4ull << 20) - 1));
        slot.data = make_buffer(slot.data_size, WGPUBufferUsage_Storage | WGPUBufferUsage_CopyDst);
        changed = true;
    }
    const std::uint64_t param_bytes = std::max<std::uint64_t>(g_param_records.size(), 1) * kParamStride;
    if (param_bytes > slot.params_size) {
        if (slot.params) wgpuBufferRelease(slot.params);
        slot.params_size = std::max<std::uint64_t>(slot.params_size * 2, std::max<std::uint64_t>(param_bytes, 64 * 1024));
        slot.params = make_buffer(slot.params_size, WGPUBufferUsage_Uniform | WGPUBufferUsage_CopyDst);
        changed = true;
    }
    if (changed || !slot.group) rebuild_group(slot);
    return slot;
}

void profile_submit() {
    constexpr std::uint32_t kMax = 2048;
    if (!g_profile_queries) {
        WGPUQuerySetDescriptor qd = WGPU_QUERY_SET_DESCRIPTOR_INIT;
        qd.type = WGPUQueryType_Timestamp;
        qd.count = kMax * 2;
        g_profile_queries = wgpuDeviceCreateQuerySet(g_device, &qd);
        g_profile_resolve = make_buffer(kMax * 16, WGPUBufferUsage_QueryResolve | WGPUBufferUsage_CopySrc);
        g_profile_read = make_buffer(kMax * 16, WGPUBufferUsage_MapRead | WGPUBufferUsage_CopyDst);
    }
    const auto &slot = ensure_capacity();
    wgpuQueueWriteBuffer(g_queue, slot.data, 0, g_arena.data(), g_arena.size() * 4);
    wgpuQueueWriteBuffer(g_queue, slot.params, 0, g_param_records.data(), g_param_records.size() * kParamStride);
    WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(g_device, nullptr);
    const std::uint32_t n = static_cast<std::uint32_t>(std::min<std::size_t>(g_commands.size(), kMax));
    for (std::uint32_t i = 0; i < g_commands.size(); ++i) {
        const Command &c = g_commands[i];
        WGPUPassTimestampWrites writes = WGPU_PASS_TIMESTAMP_WRITES_INIT;
        writes.querySet = g_profile_queries;
        writes.beginningOfPassWriteIndex = i * 2;
        writes.endOfPassWriteIndex = i * 2 + 1;
        WGPUComputePassDescriptor cd = WGPU_COMPUTE_PASS_DESCRIPTOR_INIT;
        if (i < n) cd.timestampWrites = &writes;
        WGPUComputePassEncoder pass = wgpuCommandEncoderBeginComputePass(enc, &cd);
        wgpuComputePassEncoderSetPipeline(pass, g_pipelines[c.pipeline]);
        const std::uint32_t offset = c.param * kParamStride;
        wgpuComputePassEncoderSetBindGroup(pass, 0, slot.group, 1, &offset);
        wgpuComputePassEncoderDispatchWorkgroups(pass, c.x, c.y, 1);
        wgpuComputePassEncoderEnd(pass);
        wgpuComputePassEncoderRelease(pass);
    }
    if (n) {
        wgpuCommandEncoderResolveQuerySet(enc, g_profile_queries, 0, n * 2, g_profile_resolve, 0);
        wgpuCommandEncoderCopyBufferToBuffer(enc, g_profile_resolve, 0, g_profile_read, 0, n * 16);
    }
    WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, nullptr);
    wgpuQueueSubmit(g_queue, 1, &cmd);
    wgpuCommandBufferRelease(cmd);
    wgpuCommandEncoderRelease(enc);
    if (n) {
        bool done = false;
        WGPUBufferMapCallbackInfo cb = WGPU_BUFFER_MAP_CALLBACK_INFO_INIT;
        cb.mode = WGPUCallbackMode_AllowProcessEvents;
        cb.callback = [](WGPUMapAsyncStatus, WGPUStringView, void *flag, void *) { *static_cast<bool *>(flag) = true; };
        cb.userdata1 = &done;
        wgpuBufferMapAsync(g_profile_read, WGPUMapMode_Read, 0, n * 16, cb);
        wait_until(done);
        const auto *t = static_cast<const std::uint64_t *>(wgpuBufferGetConstMappedRange(g_profile_read, 0, n * 16));
        std::size_t info = 0;
        for (std::uint32_t i = 0; t && i < n; ++i) {
            while (info < g_command_info.size() && g_command_info[info].index < i) ++info;
            std::fprintf(g_profile_out, "%llu %u %s %llu %u %u", static_cast<unsigned long long>(frame_count()), i, kPipelineNames[g_commands[i].pipeline],
                         static_cast<unsigned long long>(t[i * 2 + 1] > t[i * 2] ? t[i * 2 + 1] - t[i * 2] : 0), g_commands[i].x, g_commands[i].y);
            if (info < g_command_info.size() && g_command_info[info].index == i)
                for (std::uint32_t v : g_command_info[info].values) std::fprintf(g_profile_out, " %u", v);
            std::fprintf(g_profile_out, "\n");
        }
        wgpuBufferUnmap(g_profile_read);
        std::fflush(g_profile_out);
    }
    g_commands.clear();
    g_command_info.clear();
    ++g_serial;
    g_param_records.clear();
    g_arena.clear();
    g_decoded_used = 0;
    g_clut_loads = 0;
}

bool profiling_commands() {
    return g_profile_out && g_timestamps && !g_commands.empty() &&
           frame_count() >= g_profile_from && frame_count() < g_profile_to;
}

void submit(WGPUTextureView present_view, WGPURenderPipeline present_pipeline) {
    if (g_commands.empty() && !present_view) return;
    if (!present_view && profiling_commands()) {
        profile_submit();
        return;
    }
    const auto &slot = ensure_capacity();
    wgpuQueueWriteBuffer(g_queue, slot.data, 0, g_arena.data(), g_arena.size() * 4);
    wgpuQueueWriteBuffer(g_queue, slot.params, 0, g_param_records.data(), g_param_records.size() * kParamStride);
    if (g_query_ready) {
        const void *mapped = wgpuBufferGetConstMappedRange(g_query_read, 0, 16);
        if (mapped) {
            std::uint64_t t[2];
            std::memcpy(t, mapped, sizeof t);
            g_pass_timer.resolve(t[0], t[1]);
        }
        wgpuBufferUnmap(g_query_read);
        g_query_ready = g_query_pending = false;
    }
    const bool measure = g_timestamps && !g_query_pending;
    WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(g_device, nullptr);
    WGPUPassTimestampWrites writes = WGPU_PASS_TIMESTAMP_WRITES_INIT;
    writes.querySet = g_queries;
    writes.beginningOfPassWriteIndex = 0;
    writes.endOfPassWriteIndex = 1;
    WGPUComputePassDescriptor cd = WGPU_COMPUTE_PASS_DESCRIPTOR_INIT;
    if (measure) cd.timestampWrites = &writes;
    WGPUComputePassEncoder pass = wgpuCommandEncoderBeginComputePass(enc, &cd);
    Pipeline current = kPipelines;
    ++g_submits;
    g_pass_timer.submit(present_view != nullptr, measure);
    for (const Command &c : g_commands) {
        ++g_dispatches[c.pipeline];
        if (c.pipeline != current) {
            wgpuComputePassEncoderSetPipeline(pass, g_pipelines[c.pipeline]);
            current = c.pipeline;
        }
        const std::uint32_t offset = c.param * kParamStride;
        wgpuComputePassEncoderSetBindGroup(pass, 0, slot.group, 1, &offset);
        wgpuComputePassEncoderDispatchWorkgroups(pass, c.x, c.y, 1);
    }
    wgpuComputePassEncoderEnd(pass);
    wgpuComputePassEncoderRelease(pass);
    if (measure) {
        wgpuCommandEncoderResolveQuerySet(enc, g_queries, 0, 2, g_query_resolve, 0);
        wgpuCommandEncoderCopyBufferToBuffer(enc, g_query_resolve, 0, g_query_read, 0, 16);
    }
    if (present_view) {
        WGPURenderPassColorAttachment color = WGPU_RENDER_PASS_COLOR_ATTACHMENT_INIT;
        color.view = present_view;
        color.loadOp = WGPULoadOp_Clear;
        color.storeOp = WGPUStoreOp_Store;
        color.clearValue = WGPUColor{0.0, 0.0, 0.0, 1.0};
        WGPURenderPassDescriptor rd = WGPU_RENDER_PASS_DESCRIPTOR_INIT;
        rd.colorAttachmentCount = 1;
        rd.colorAttachments = &color;
        WGPURenderPassEncoder rp = wgpuCommandEncoderBeginRenderPass(enc, &rd);
        const float w = static_cast<float>(g_surface_width), h = static_cast<float>(g_surface_height);
        const float aspect = ps2::widescreen() ? 16.0f / 9.0f : 4.0f / 3.0f;
        const float vw = std::min(w, h * aspect), vh = vw / aspect;
        wgpuRenderPassEncoderSetViewport(rp, (w - vw) * 0.5f, (h - vh) * 0.5f, vw, vh, 0.0f, 1.0f);
        wgpuRenderPassEncoderSetPipeline(rp, present_pipeline);
        wgpuRenderPassEncoderSetBindGroup(rp, 0, g_blit_group, 0, nullptr);
        wgpuRenderPassEncoderDraw(rp, 3, 1, 0, 0);
        wgpuRenderPassEncoderEnd(rp);
        wgpuRenderPassEncoderRelease(rp);
    }
    WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, nullptr);
    wgpuQueueSubmit(g_queue, 1, &cmd);
    wgpuCommandBufferRelease(cmd);
    wgpuCommandEncoderRelease(enc);
    if (measure) {
        g_query_pending = true;
        WGPUBufferMapCallbackInfo cb = WGPU_BUFFER_MAP_CALLBACK_INFO_INIT;
        cb.mode = WGPUCallbackMode_AllowProcessEvents;
        cb.callback = [](WGPUMapAsyncStatus status, WGPUStringView, void *, void *) {
            if (status == WGPUMapAsyncStatus_Success) g_query_ready = true;
            else g_query_pending = false;
        };
        wgpuBufferMapAsync(g_query_read, WGPUMapMode_Read, 0, 16, cb);
    }
#ifdef __EMSCRIPTEN__
    wgpuInstanceProcessEvents(g_instance);
#else
    wgpuDevicePoll(g_device, false, nullptr);
#endif
    g_commands.clear();
    g_command_info.clear();
    ++g_serial;
    g_param_records.clear();
    g_arena.clear();
    g_decoded_used = 0;
    g_clut_loads = 0;
}

void read_back(WGPUBuffer source, std::uint64_t bytes, void *out, std::uint64_t offset = 0) {
    WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(g_device, nullptr);
    wgpuCommandEncoderCopyBufferToBuffer(enc, source, offset, g_readback, 0, bytes);
    WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, nullptr);
    wgpuQueueSubmit(g_queue, 1, &cmd);
    wgpuCommandBufferRelease(cmd);
    wgpuCommandEncoderRelease(enc);
    bool done = false;
    WGPUBufferMapCallbackInfo cb = WGPU_BUFFER_MAP_CALLBACK_INFO_INIT;
    cb.mode = WGPUCallbackMode_AllowProcessEvents;
    cb.callback = [](WGPUMapAsyncStatus status, WGPUStringView, void *flag, void *) {
        if (status != WGPUMapAsyncStatus_Success) std::fprintf(stderr, "[gpu] map failed %d\n", static_cast<int>(status));
        *static_cast<bool *>(flag) = true;
    };
    cb.userdata1 = &done;
    wgpuBufferMapAsync(g_readback, WGPUMapMode_Read, 0, bytes, cb);
    wait_until(done);
    const void *mapped = wgpuBufferGetConstMappedRange(g_readback, 0, bytes);
    if (mapped) std::memcpy(out, mapped, bytes);
    wgpuBufferUnmap(g_readback);
}

std::uint32_t make_setup(const State &st, std::uint64_t attr, std::uint32_t *w) {
    const Context &c = st.ctx[(attr >> 9) & 1u];
    const std::uint32_t fpsm = static_cast<std::uint32_t>(c.frame >> 24) & 0x3Fu;
    std::uint32_t flags = 0;
    if (attr & 0x8u) flags |= 1u;
    if (attr & 0x10u) flags |= 2u;
    if (attr & 0x20u) flags |= 4u;
    if (attr & 0x40u) flags |= 8u;
    if (attr & 0x100u) flags |= 16u;
    if ((c.zbuf >> 32) & 1u) flags |= 32u;
    if (c.test & 1u) flags |= 64u;
    if (((c.test >> 14) & 1u) && fpsm != PSMCT24) flags |= 128u;
    if ((c.test >> 15) & 1u) flags |= 256u;
    if ((c.test >> 16) & 1u) flags |= 512u;
    if (st.pabe & 1u) flags |= 1024u;
    if (st.colclamp & 1u) flags |= 2048u;
    if (c.fba & 1u) flags |= 4096u;
    if ((c.tex0 >> 34) & 1u) flags |= 8192u;
    if ((c.tex1 >> 5) & 1u) flags |= 16384u;
    if ((st.texa >> 15) & 1u) flags |= 32768u;
    const std::uint32_t zpsm = 0x30u | (static_cast<std::uint32_t>(c.zbuf >> 24) & 0xFu);
    const std::uint64_t dimx = (st.dthe & 1u) && (fpsm == PSMCT16 || fpsm == PSMCT16S)
        ? st.dimx & 0x7777777777777777ull : 0;
    if (dimx) flags |= 1u << 16;
    w[0] = flags;
    w[1] = (static_cast<std::uint32_t>(c.frame) & 0x1FFu) * 32u;
    w[2] = static_cast<std::uint32_t>(c.frame >> 16) & 0x3Fu;
    w[3] = fpsm;
    w[4] = static_cast<std::uint32_t>(c.frame >> 32);
    w[5] = (static_cast<std::uint32_t>(c.zbuf) & 0x1FFu) * 32u;
    w[6] = zpsm;
    w[7] = (static_cast<std::uint32_t>(c.test >> 1) & 7u) | ((static_cast<std::uint32_t>(c.test >> 12) & 3u) << 4) |
           ((static_cast<std::uint32_t>(c.test >> 17) & 3u) << 8) | ((static_cast<std::uint32_t>(c.alpha) & 0xFFu) << 12) |
           ((static_cast<std::uint32_t>(c.tex0 >> 35) & 3u) << 20) | ((static_cast<std::uint32_t>(c.clamp) & 0xFu) << 24) |
           ((static_cast<std::uint32_t>(st.scanmsk) & 3u) << 28);
    w[8] = static_cast<std::uint32_t>(c.test >> 4) & 0xFFu;
    w[9] = static_cast<std::uint32_t>(c.alpha >> 32) & 0xFFu;
    w[10] = (static_cast<std::uint32_t>(c.scissor) & 0x7FFu) | ((static_cast<std::uint32_t>(c.scissor >> 16) & 0x7FFu) << 16);
    w[11] = (static_cast<std::uint32_t>(c.scissor >> 32) & 0x7FFu) | ((static_cast<std::uint32_t>(c.scissor >> 48) & 0x7FFu) << 16);
    w[12] = static_cast<std::uint32_t>(c.tex0) & 0x3FFFu;
    w[13] = static_cast<std::uint32_t>(c.tex0 >> 14) & 0x3Fu;
    w[14] = static_cast<std::uint32_t>(c.tex0 >> 20) & 0x3Fu;
    w[15] = std::min<std::uint32_t>(static_cast<std::uint32_t>(c.tex0 >> 26) & 0xFu, 10u) | (std::min<std::uint32_t>(static_cast<std::uint32_t>(c.tex0 >> 30) & 0xFu, 10u) << 8);
    w[16] = static_cast<std::uint32_t>(c.tex0 >> 51) & 0xFu;
    w[17] = (static_cast<std::uint32_t>(c.tex0 >> 56) & 0x1Fu) | (clut_i8_base(c.tex0) << 8);
    w[18] = (static_cast<std::uint32_t>(c.clamp >> 4) & 0x3FFu) | ((static_cast<std::uint32_t>(c.clamp >> 14) & 0x3FFu) << 16);
    w[19] = (static_cast<std::uint32_t>(c.clamp >> 24) & 0x3FFu) | ((static_cast<std::uint32_t>(c.clamp >> 34) & 0x3FFu) << 16);
    w[20] = (static_cast<std::uint32_t>(st.texa) & 0xFFu) | ((static_cast<std::uint32_t>(st.texa >> 32) & 0xFFu) << 8);
    w[21] = static_cast<std::uint32_t>(st.fogcol) & 0xFFFFFFu;
    w[22] = g_clut_slot;
    w[23] = z_max(zpsm);
    w[24] = 0xFFFFFFFFu;
    for (unsigned i = 0; i < 6; ++i) w[25 + i] = mipmap::descriptor(c.miptbp1, c.miptbp2, i + 1);
    w[31] = mipmap::config(c.tex1);
    w[32] = static_cast<std::uint32_t>(dimx);
    w[33] = static_cast<std::uint32_t>(dimx >> 32);
    return flags;
}

bool texel_rect(const std::uint32_t *setup, const Vertex *v, int count, std::uint32_t prim, bool fst, int rect[4]) {
    const int tw = 1 << (setup[15] & 0xFFu), th = 1 << (setup[15] >> 8);
    float u0 = 1e30f, v0 = 1e30f, u1 = -1e30f, v1 = -1e30f;
    for (int i = 0; i < count; ++i) {
        float u, t;
        if (fst) {
            u = static_cast<float>(v[i].u) / 16.0f;
            t = static_cast<float>(v[i].v) / 16.0f;
        } else {
            const float q = prim == 6 ? v[count - 1].q : v[i].q;
            if (!(q > 0.0f) || !(v[0].q > 0.0f) || !(v[count - 1].q > 0.0f)) return false;
            u = v[i].s / q * static_cast<float>(tw);
            t = v[i].t / q * static_cast<float>(th);
        }
        if (!texcoord::bounded_footprint(u) || !texcoord::bounded_footprint(t)) return false;
        u0 = std::min(u0, u);
        u1 = std::max(u1, u);
        v0 = std::min(v0, t);
        v1 = std::max(v1, t);
    }
    const auto axis = [](std::uint32_t mode, float lo, float hi, int size, std::uint32_t clamp, int &a, int &b) {
        a = static_cast<int>(std::floor(lo)) - 1;
        b = static_cast<int>(std::ceil(hi)) + 1;
        switch (mode) {
        case 0:
            if (a < 0 || b >= size) {
                a = 0;
                b = size - 1;
            }
            return true;
        case 1:
            a = std::clamp(a, 0, size - 1);
            b = std::clamp(b, 0, size - 1);
            return true;
        case 2: {
            const int minv = static_cast<int>(clamp & 0x3FFu), maxv = static_cast<int>(clamp >> 16);
            a = std::clamp(a, minv, std::max(minv, maxv));
            b = std::clamp(b, minv, std::max(minv, maxv));
            return true;
        }
        default: return false;
        }
    };
    int ua, ub, va, vb;
    if (!axis((setup[7] >> 24) & 3u, u0, u1, tw, setup[18], ua, ub) || !axis((setup[7] >> 26) & 3u, v0, v1, th, setup[19], va, vb)) return false;
    rect[0] = std::max(ua, 0);
    rect[1] = std::max(va, 0);
    rect[2] = std::max(ub, 0);
    rect[3] = std::max(vb, 0);
    return true;
}

bool shares_frame(const std::uint32_t *setup, const Batch &b) {
    const auto wide = [](std::uint32_t psm) { return psm == PSMCT32 || psm == PSMCT24 || psm == PSMT8H || psm == PSMT4HL || psm == PSMT4HH; };
    return setup[12] == b.fbp && setup[13] == b.fbw && (setup[14] == b.fpsm || (wide(setup[14]) && wide(b.fpsm)));
}

bool drawn_under(const Batch &b, const int rect[4]) {
    const auto hits = [&](int x0, int y0, int x1, int y1) { return rect[0] <= x1 && x0 <= rect[2] && rect[1] <= y1 && y0 <= rect[3]; };
    const std::size_t prims = b.prims.size();
    if (prims > 64) return hits(b.minx, b.miny, b.maxx, b.maxy);
    for (std::size_t i = 0; i < prims; ++i) {
        const std::uint32_t lo = b.prims[i][2], hi = b.prims[i][3];
        if (hits(static_cast<int>(lo & 0xFFFFu), static_cast<int>(lo >> 16), static_cast<int>(hi & 0xFFFFu), static_cast<int>(hi >> 16))) return true;
    }
    return false;
}

void attrs(std::uint32_t *rec, int n, const Vertex &v, bool fst, const Vertex *color) {
    const Vertex &c = color ? *color : v;
    rec[12 + n] = c.r | (static_cast<std::uint32_t>(c.g) << 8) | (static_cast<std::uint32_t>(c.b) << 16) | (static_cast<std::uint32_t>(c.a) << 24);
    rec[15 + n * 3] = f2u(fst ? static_cast<float>(v.u) : v.s);
    rec[16 + n * 3] = f2u(fst ? static_cast<float>(v.v) : v.t);
    rec[17 + n * 3] = f2u(fst ? 1.0f : v.q);
    rec[11] |= static_cast<std::uint32_t>(v.f) << (8 * n);
}

}

Mode mode() { return g_mode; }

bool init(Mode m) {
    if (m == Mode::off) return false;
#ifdef __EMSCRIPTEN__
    g_instance = wgpuCreateInstance(nullptr);
#else
    WGPUInstanceExtras extras = {};
    extras.chain.sType = static_cast<WGPUSType>(WGPUSType_InstanceExtras);
    extras.backends = WGPUInstanceBackend_Primary;
    WGPUInstanceDescriptor id = WGPU_INSTANCE_DESCRIPTOR_INIT;
    id.nextInChain = &extras.chain;
    g_instance = wgpuCreateInstance(&id);
#endif
    if (!g_instance) return false;
    WGPUAdapter adapter = nullptr;
    bool adapter_done = false;
    WGPURequestAdapterOptions options = WGPU_REQUEST_ADAPTER_OPTIONS_INIT;
    options.powerPreference = std::getenv("PS2_GPU_LOW_POWER") ? WGPUPowerPreference_LowPower : WGPUPowerPreference_HighPerformance;
    options.forceFallbackAdapter = std::getenv("PS2_GPU_FALLBACK") != nullptr;
    WGPURequestAdapterCallbackInfo acb = WGPU_REQUEST_ADAPTER_CALLBACK_INFO_INIT;
    acb.mode = WGPUCallbackMode_AllowSpontaneous;
    acb.callback = [](WGPURequestAdapterStatus status, WGPUAdapter a, WGPUStringView, void *out, void *done) {
        if (status == WGPURequestAdapterStatus_Success) *static_cast<WGPUAdapter *>(out) = a;
        *static_cast<bool *>(done) = true;
    };
    acb.userdata1 = &adapter;
    acb.userdata2 = &adapter_done;
    wgpuInstanceRequestAdapter(g_instance, &options, acb);
    while (!adapter_done) pump();
    if (!adapter) {
        std::fprintf(stderr, "[gpu] no adapter\n");
        return false;
    }
    WGPUAdapterInfo info = WGPU_ADAPTER_INFO_INIT;
    if (wgpuAdapterGetInfo(adapter, &info) == WGPUStatus_Success) {
        std::fprintf(stderr, "[gpu] %.*s (%.*s)\n", static_cast<int>(info.device.length), info.device.data, static_cast<int>(info.description.length), info.description.data);
        wgpuAdapterInfoFreeMembers(info);
    }
    WGPULimits supported = WGPU_LIMITS_INIT;
    wgpuAdapterGetLimits(adapter, &supported);
    WGPULimits limits = WGPU_LIMITS_INIT;
    limits.maxStorageBufferBindingSize = supported.maxStorageBufferBindingSize;
    limits.maxBufferSize = supported.maxBufferSize;
    WGPUDeviceDescriptor dd = WGPU_DEVICE_DESCRIPTOR_INIT;
    dd.requiredLimits = &limits;
    const WGPUFeatureName timestamp_feature = WGPUFeatureName_TimestampQuery;
    g_timestamps = wgpuAdapterHasFeature(adapter, WGPUFeatureName_TimestampQuery);
    if (g_timestamps) {
        dd.requiredFeatureCount = 1;
        dd.requiredFeatures = &timestamp_feature;
    }
    dd.uncapturedErrorCallbackInfo.callback = on_error;
    bool device_done = false;
    WGPURequestDeviceCallbackInfo dcb = WGPU_REQUEST_DEVICE_CALLBACK_INFO_INIT;
    dcb.mode = WGPUCallbackMode_AllowSpontaneous;
    dcb.callback = [](WGPURequestDeviceStatus status, WGPUDevice d, WGPUStringView message, void *out, void *done) {
        if (status == WGPURequestDeviceStatus_Success) *static_cast<WGPUDevice *>(out) = d;
        else std::fprintf(stderr, "[gpu] device: %.*s\n", static_cast<int>(message.length), message.data);
        *static_cast<bool *>(done) = true;
    };
    dcb.userdata1 = &g_device;
    dcb.userdata2 = &device_done;
    wgpuAdapterRequestDevice(adapter, &dd, dcb);
    while (!device_done) pump();
    g_adapter = adapter;
    if (!g_device) return false;
    g_queue = wgpuDeviceGetQueue(g_device);

    if (const char *spec = std::getenv("PS2_GPU_PROFILE")) {
        char path[512] = {};
        unsigned long long a = 0, z = 0;
        if (std::sscanf(spec, "%llu,%llu,%511s", &a, &z, path) == 3) {
            g_profile_out = std::fopen(path, "w");
            g_profile_from = a;
            g_profile_to = z;
        }
    }
    if (const char *scale = std::getenv("PS2_SCALE")) g_scale = std::clamp<std::uint32_t>(static_cast<std::uint32_t>(std::atoi(scale)), 1u, 3u);
    g_copy_words = (1u << 20) * g_scale * g_scale;
    if (const char *tile = std::getenv("PS2_RASTER_TILE")) {
        if (std::strcmp(tile, "8") == 0) g_tile_size = 8;
    }
    const char *dense_tile = std::getenv("PS2_DENSE_TILE");
    g_dense_tile_size = 0;
    if (g_scale == 1) {
        if (!dense_tile && !std::getenv("PS2_RASTER_TILE")) g_dense_tile_size = 1;
        if (dense_tile && std::strcmp(dense_tile, "1") == 0) g_dense_tile_size = 1;
        if (dense_tile && std::strcmp(dense_tile, "2") == 0) g_dense_tile_size = 2;
        if (dense_tile && std::strcmp(dense_tile, "4") == 0) g_dense_tile_size = 4;
    }
    g_field_words = (1u << 19) * g_scale * g_scale;
    g_vram = make_buffer(static_cast<std::uint64_t>(kMemorySize) * g_scale * g_scale, WGPUBufferUsage_Storage | WGPUBufferUsage_CopySrc | WGPUBufferUsage_CopyDst);
    std::vector<std::uint32_t> tables;
    swizzle_tables(tables);
    std::uint32_t registry_base = 0;
    bool tiled_team_art = false;
    g_mark_groups = 0;
    g_mark_sizes = {};
#ifdef __EMSCRIPTEN__
    const char *marks_path = "/game/team-art.bin";
#else
    const char *marks_path = std::getenv("PS2_HD_TEAM_ART");
#endif
    if (marks_path) {
        if (auto *file = std::fopen(marks_path, "rb")) {
            char magic[8]{};
            std::uint32_t groups = 0, header[4]{};
            if (std::fread(magic, 1, 8, file) == 8 &&
                (std::memcmp(magic, "N11MARK1", 8) == 0 || std::memcmp(magic, "N11MARK2", 8) == 0) &&
                std::fread(&groups, 4, 1, file) == 1 && groups > 0 && groups <= 7 &&
                std::fread(header, 4, 4, file) == 4 && header[0] == 4096 && header[1] <= 8192 &&
                header[2] == 4 + 2 * header[0] + 6 * header[1]) {
                const std::uint64_t words = static_cast<std::uint64_t>(header[2]) + header[3];
                if (words <= (128u << 18) && (tables.size() + words + 2) * 4 <= supported.maxStorageBufferBindingSize) {
                    const auto start = tables.size();
                    // Include the two lookup words appended before the GPU upload.
                    tables.reserve(start + words + 2);
                    tables.insert(tables.end(), std::begin(header), std::end(header));
                    tables.resize(start + words);
                    if (std::fread(tables.data() + start + 4, 4, words - 4, file) == words - 4 &&
                        std::fgetc(file) == EOF && !std::ferror(file)) {
                        registry_base = static_cast<std::uint32_t>(start);
                        g_mark_groups = groups;
                        tiled_team_art = std::memcmp(magic, "N11MARK2", 8) == 0;
                        const auto *registry = tables.data() + start;
                        const auto descriptors = 4u + 2u * header[0];
                        for (unsigned mark = 0; mark < header[1]; ++mark) {
                            const auto *desc = registry + descriptors + 6u * mark;
                            const auto width = desc[1] & 0xffffu, height = desc[1] >> 16u;
                            if (!(desc[5] & groups) || desc[2] < header[2] || desc[2] >= words ||
                                !std::has_single_bit(width) || !std::has_single_bit(height)) continue;
                            const auto tw = std::countr_zero(width), th = std::countr_zero(height);
                            const auto bits = registry[desc[2]];
                            if ((bits == 4 || bits == 8) && tw < static_cast<int>(kMarkSizeCount) &&
                                th < static_cast<int>(kMarkSizeCount)) g_mark_sizes[bits == 8][tw][th] = true;
                        }
                        std::fprintf(stderr, "[gpu] NCAA team artwork ready (%u texture keys)\n", header[1]);
                    } else tables.resize(start);
                }
            }
            std::fclose(file);
        }
    }
    tables.push_back(g_mark_groups);
    tables.push_back(registry_base);
    g_tables = make_buffer(tables.size() * 4, WGPUBufferUsage_Storage | WGPUBufferUsage_CopyDst);
    wgpuQueueWriteBuffer(g_queue, g_tables, 0, tables.data(), tables.size() * 4);
    g_clut = make_buffer(static_cast<std::uint64_t>(kClutSlots) * kClutEntries * 4, WGPUBufferUsage_Storage | WGPUBufferUsage_CopySrc | WGPUBufferUsage_CopyDst);
    g_scratch = make_buffer((static_cast<std::uint64_t>(g_copy_words) + 2ull * g_field_words) * 4, WGPUBufferUsage_Storage | WGPUBufferUsage_CopySrc);
    g_cache = make_buffer(static_cast<std::uint64_t>(kCacheWords) * 4, WGPUBufferUsage_Storage | WGPUBufferUsage_CopyDst);
    std::uint32_t brand_count = 0;
    const auto load_replacement = [&brand_count](const char *path, std::size_t words, bool brand,
                                                 std::initializer_list<std::uint32_t> extensions = {}) {
        std::vector<std::uint32_t> result;
        if (!path) return result;
        if (std::FILE *file = std::fopen(path, "rb")) {
            char header[8];
            bool valid = !brand;
            if (brand && std::fread(header, 1, sizeof header, file) == sizeof header) {
                constexpr std::string_view prefix = "N11BRND";
                if (std::string_view(header, prefix.size()) == prefix) {
                    if (header[7] == '4') {
                        std::uint8_t count[4];
                        if (std::fread(count, 1, sizeof count, file) == sizeof count &&
                            !count[1] && !count[2] && !count[3] && count[0] && count[0] <= kMaxBrandLogos) {
                            brand_count = count[0];
                            valid = true;
                        }
                    } else if (header[7] >= '1' && header[7] <= '3') {
                        brand_count = 3;
                        valid = true;
                        if (header[7] >= '2') words += kMenuWords;
                        if (header[7] == '3') words += kPlayCallWords;
                    }
                    words += brand_count * kBrandTextureWords;
                }
            }
            if (valid) {
                const auto max_extra = extensions.size() ? std::ranges::max(extensions) : 0;
                result.resize(words + max_extra);
                const auto bytes = std::fread(result.data(), 1, result.size() * 4, file);
                const bool valid_length = bytes == words * 4 || std::ranges::any_of(extensions,
                    [bytes, words](auto extra) { return bytes == (words + extra) * 4; });
                if (valid_length && std::fgetc(file) == EOF && !std::ferror(file)) {
                    result.resize(bytes / 4);
                } else result.clear();
            }
            std::fclose(file);
        }
        return result;
    };
#ifdef __EMSCRIPTEN__
    const char *chalkboard_path = "/game/chalkboard.rgba", *brand_path = "/game/branding.n11brand";
    const char *ui_path = "/game/ui.rgba";
    const char *uniform_path = "/game/uniforms.n11unif";
#else
    const char *chalkboard_path = std::getenv("PS2_HD_CHALKBOARD"), *brand_path = std::getenv("PS2_HD_BRAND");
    const char *ui_path = std::getenv("PS2_HD_UI");
    const char *uniform_path = std::getenv("PS2_HD_UNIFORMS");
#endif
    const auto chalkboard = load_replacement(chalkboard_path, kChalkboardSourceWords + kChalkboardImageWords, false);
    auto branding = load_replacement(brand_path, 0, true);
    g_chalkboard = !chalkboard.empty();
    g_logo_count = branding.empty() ? 0 : brand_count;
    const auto brand_words = g_logo_count * kBrandTextureWords;
    g_play_call_upscale = branding.size() == brand_words + kMenuWords + kPlayCallWords;
    g_menu_upscale = g_play_call_upscale || branding.size() == brand_words + kMenuWords;
    g_iso_ui = false;
    g_team_fonts = false;
    g_bumper_icons = false;
    g_replay_ui = false;
    g_mode_ui = false;
    g_title_ui = false;
    g_receiver_ui = false;
    if (!g_menu_upscale) {
        constexpr auto base_ui_words = kMenuWords + kPlayCallWords;
        constexpr auto bumper_extra_words = kTeamFontExtraWords + kBumperButtonWords;
        const auto ui =
#ifndef __EMSCRIPTEN__
            hd_ui::requested() ? hd_ui::load() :
#endif
            load_replacement(ui_path, base_ui_words, false,
                             {kTeamFontExtraWords, bumper_extra_words, kReplayLayoutWords - base_ui_words,
                              kModeLayoutWords - base_ui_words, kTitleLayoutWords - base_ui_words,
                              kReceiverLayoutWords - base_ui_words});
        g_receiver_ui = ui.size() == kReceiverLayoutWords;
        g_title_ui = g_receiver_ui || ui.size() == kTitleLayoutWords;
        g_mode_ui = g_title_ui || ui.size() == kModeLayoutWords;
        g_replay_ui = g_mode_ui || ui.size() == kReplayLayoutWords;
        g_bumper_icons = g_replay_ui || ui.size() == base_ui_words + bumper_extra_words;
        g_team_fonts = g_bumper_icons || ui.size() == base_ui_words + kTeamFontExtraWords;
        if (g_team_fonts || ui.size() == base_ui_words) {
            branding.insert(branding.end(), ui.begin(), ui.end());
            g_iso_ui = g_menu_upscale = g_play_call_upscale = true;
        }
    }
    g_brand_offset = branding.empty() ? 0 : kDecodedWords + static_cast<std::uint32_t>(chalkboard.size());
    g_uniform_offset = 0;
    g_uniform_counts = {};
    g_detail_counts = {};
    g_detail_offsets = {};
    g_field_offset = 0;
    std::vector<std::uint32_t> uniforms;
    if (uniform_path) {
        if (std::FILE *file = std::fopen(uniform_path, "rb")) {
            std::uint8_t header[10];
            if (std::fread(header, 1, sizeof header, file) == sizeof header &&
                std::memcmp(header, "N11UNIF", 7) == 0 && header[8] <= kUniformMaxPerSize &&
                header[9] <= kUniformMaxPerSize) {
                const bool has_details = header[7] == '3';
                const int field = header[7] == '2' || has_details ? std::fgetc(file) : header[7] == '1' ? 0 : -1;
                decltype(g_detail_counts) counts{};
                const bool valid_details = !has_details ||
                    (std::fread(counts.data(), 1, counts.size(), file) == counts.size() &&
                     std::all_of(counts.begin(), counts.end(), [](auto count) { return count <= kUniformMaxPerSize; }));
                auto uniform_words = header[8] * kUniformImageWords[0] + header[9] * kUniformImageWords[1];
                decltype(g_detail_offsets) offsets{};
                if (valid_details && (field == 0 || field == 1)) {
                    for (unsigned i = 0; i < counts.size(); ++i) {
                        offsets[i] = uniform_words;
                        uniform_words += counts[i] * kUniformDetails[i].words();
                    }
                    uniforms.resize(uniform_words + (field ? kFieldPackWords : 0u));
                }
                if (!uniforms.empty() &&
                    std::fread(uniforms.data(), sizeof(uniforms.front()), uniforms.size(), file) == uniforms.size() &&
                    std::fgetc(file) == EOF && !std::ferror(file)) {
                    g_uniform_counts = {header[8], header[9]};
                    g_uniform_offset = kDecodedWords + static_cast<std::uint32_t>(chalkboard.size() + branding.size());
                    g_detail_counts = counts;
                    if (has_details) {
                        for (unsigned i = 0; i < counts.size(); ++i) g_detail_offsets[i] = g_uniform_offset + offsets[i];
                    }
                    if (field) g_field_offset = g_uniform_offset + uniform_words;
                } else uniforms.clear();
            }
            std::fclose(file);
            if (!g_uniform_offset) std::fprintf(stderr, "[gpu] Invalid NCAA uniform texture pack\n");
        }
    }
    g_decoded = make_buffer((static_cast<std::uint64_t>(kDecodedWords) + chalkboard.size() + branding.size() + uniforms.size()) * 4,
                            WGPUBufferUsage_Storage | WGPUBufferUsage_CopyDst);
    if (g_chalkboard) {
        wgpuQueueWriteBuffer(g_queue, g_decoded, static_cast<std::uint64_t>(kDecodedWords) * 4,
                             chalkboard.data(), chalkboard.size() * 4);
        std::fprintf(stderr, "[gpu] HD chalkboard ready\n");
    }
    if (g_brand_offset) {
        wgpuQueueWriteBuffer(g_queue, g_decoded, static_cast<std::uint64_t>(g_brand_offset) * 4,
                             branding.data(), branding.size() * 4);
        if (g_logo_count) std::fprintf(stderr, "[gpu] NCAA branding pack ready\n");
        if (g_iso_ui) std::fprintf(stderr, "[gpu] NCAA HD UI from ISO ready\n");
        if (g_menu_upscale) std::fprintf(stderr, "[gpu] NCAA menu textures ready\n");
        if (g_play_call_upscale) std::fprintf(stderr, "[gpu] NCAA play-call textures ready\n");
    }
    if (g_uniform_offset) {
        wgpuQueueWriteBuffer(g_queue, g_decoded, static_cast<std::uint64_t>(g_uniform_offset) * 4,
                             uniforms.data(), uniforms.size() * 4);
        if (g_uniform_counts[0] || g_uniform_counts[1]) std::fprintf(stderr, "[gpu] NCAA HD uniform textures ready\n");
        if (std::any_of(g_detail_counts.begin(), g_detail_counts.end(), [](auto count) { return count != 0; }))
            std::fprintf(stderr, "[gpu] NCAA HD uniform accessories ready\n");
        if (g_field_offset) std::fprintf(stderr, "[gpu] NCAA HD field textures ready\n");
    }
    if (const char *decode = std::getenv("PS2_DECODE")) g_decode = std::atoi(decode) != 0;
    if (const char *coverage = std::getenv("PS2_DECODE_MIN_COVERAGE")) {
        char *end = nullptr;
        const long percent = std::strtol(coverage, &end, 10);
        if (end != coverage && *end == '\0')
            g_decode_min_coverage = static_cast<std::uint32_t>(std::clamp(percent, 0L, 1000L));
    }
    if (const char *threads = std::getenv("PS2_DECODE_THREADS")) {
        if (!std::strcmp(threads, "128")) g_decode_threads = 128;
        else if (!std::strcmp(threads, "256")) g_decode_threads = 256;
    }
    g_cache_copy.assign(kCacheWords, 0);
    g_readback = make_buffer(static_cast<std::uint64_t>(g_copy_words) * 4, WGPUBufferUsage_MapRead | WGPUBufferUsage_CopyDst);
    if (g_timestamps) {
        WGPUQuerySetDescriptor qd = WGPU_QUERY_SET_DESCRIPTOR_INIT;
        qd.type = WGPUQueryType_Timestamp;
        qd.count = 2;
        g_queries = wgpuDeviceCreateQuerySet(g_device, &qd);
        g_query_resolve = make_buffer(16, WGPUBufferUsage_QueryResolve | WGPUBufferUsage_CopySrc);
        g_query_read = make_buffer(16, WGPUBufferUsage_MapRead | WGPUBufferUsage_CopyDst);
    }

    WGPUBindGroupLayoutEntry le[8] = {};
    const WGPUBufferBindingType types[8] = {WGPUBufferBindingType_Storage, WGPUBufferBindingType_ReadOnlyStorage, WGPUBufferBindingType_Uniform,
                                            WGPUBufferBindingType_ReadOnlyStorage, WGPUBufferBindingType_Storage, WGPUBufferBindingType_Storage,
                                            WGPUBufferBindingType_ReadOnlyStorage, WGPUBufferBindingType_Storage};
    for (int i = 0; i < 8; ++i) {
        le[i] = WGPU_BIND_GROUP_LAYOUT_ENTRY_INIT;
        le[i].binding = static_cast<std::uint32_t>(i);
        le[i].visibility = WGPUShaderStage_Compute;
        le[i].buffer.type = types[i];
        le[i].buffer.hasDynamicOffset = i == 2;
        le[i].buffer.minBindingSize = i == 2 ? kParamStride : 0;
    }
    WGPUBindGroupLayoutDescriptor ld = WGPU_BIND_GROUP_LAYOUT_DESCRIPTOR_INIT;
    ld.entryCount = 8;
    ld.entries = le;
    g_layout = wgpuDeviceCreateBindGroupLayout(g_device, &ld);
    WGPUPipelineLayoutDescriptor pld = WGPU_PIPELINE_LAYOUT_DESCRIPTOR_INIT;
    pld.bindGroupLayoutCount = 1;
    pld.bindGroupLayouts = &g_layout;
    g_pipeline_layout = wgpuDeviceCreatePipelineLayout(g_device, &pld);

    WGPUShaderSourceWGSL source = WGPU_SHADER_SOURCE_WGSL_INIT;
    source.code = view(kGsShader);
    WGPUShaderModuleDescriptor md = WGPU_SHADER_MODULE_DESCRIPTOR_INIT;
    md.nextInChain = &source.chain;
    WGPUShaderModule module = wgpuDeviceCreateShaderModule(g_device, &md);
    if (const char *specialized = std::getenv("PS2_RASTER_FOG_MODULATE")) g_raster_fog_modulate = std::strcmp(specialized, "1") == 0;
    const char *hash = std::getenv("PS2_PARALLEL_TEXTURE_HASH");
    const bool parallel_hash = hash && std::strcmp(hash, "1") == 0;
    for (int i = 0; i < kPipelines; ++i) {
        if (i == kMatchReplacement && !g_chalkboard && !g_brand_offset && !g_uniform_offset && !g_mark_groups) continue;
        if (i == kDenseTriangles && !g_dense_tile_size) continue;
        if (i == kRasterFogModulateTriangles && !g_raster_fog_modulate) continue;
        WGPUComputePipelineDescriptor cd = WGPU_COMPUTE_PIPELINE_DESCRIPTOR_INIT;
        cd.layout = g_pipeline_layout;
        cd.compute.module = module;
        const bool triangles = i == kRasterTriangles || i == kRasterTrianglesCt32Z16s || i == kRasterFogModulateTriangles || i == kDenseTriangles;
        const bool ct32_z16s = i == kRasterCt32Z16s || i == kRasterTrianglesCt32Z16s || i == kRasterFogModulateTriangles || i == kDenseTriangles;
        const bool raster = i == kRaster || triangles || i == kRasterSprites || ct32_z16s;
        cd.compute.entryPoint = view(raster ? "raster" : kPipelineNames[i]);
        WGPUConstantEntry constants[6] = {WGPU_CONSTANT_ENTRY_INIT, WGPU_CONSTANT_ENTRY_INIT,
                                          WGPU_CONSTANT_ENTRY_INIT, WGPU_CONSTANT_ENTRY_INIT,
                                          WGPU_CONSTANT_ENTRY_INIT, WGPU_CONSTANT_ENTRY_INIT};
        constants[0].key = view("SCALE");
        constants[0].value = static_cast<double>(g_scale);
        constants[1].key = view(raster ? "TILE_SIZE" : "DECODE_THREADS");
        constants[1].value = raster ? (i == kDenseTriangles ? g_dense_tile_size : g_tile_size) : g_decode_threads;
        constants[2].key = view("RASTER_KIND");
        constants[2].value = triangles ? 0 : i == kRasterSprites ? 1 : 4;
        constants[3].key = view("RASTER_CT32_Z16S");
        constants[3].value = ct32_z16s ? 1 : 0;
        constants[4].key = view("TILED_TEAM_ART");
        constants[4].value = tiled_team_art ? 1 : 0;
        constants[5].key = view("RASTER_FOG_MODULATE");
        constants[5].value = i == kRasterFogModulateTriangles ? 1 : 0;
        if (i == kMatchReplacement) {
            constants[2].key = view("TEAM_ART_PARALLEL_HASH");
            constants[2].value = parallel_hash ? 1 : 0;
        }
        cd.compute.constantCount = raster ? 6 : i == kMatchReplacement ? 3 : i == kDecode ? 2 : 1;
        cd.compute.constants = constants;
        g_pipelines[i] = wgpuDeviceCreateComputePipeline(g_device, &cd);
        if (!g_pipelines[i]) return false;
    }
    wgpuShaderModuleRelease(module);
    if (const auto *ring = std::getenv("PS2_UPLOAD_RING"))
        g_upload_count = static_cast<unsigned>(std::clamp(std::atoi(ring), 1, 3));
    ensure_capacity();
    g_mode = m;
    return true;
}

void draw(const State &st, const Vertex *v, int count) {
    if (g_image.active && !g_image.pending.empty()) flush_image();
    std::uint64_t attr = st.prim;
    if (!(st.prmodecont & 1u)) attr = (st.prim & 7u) | (st.prmode & ~7ull);
    const std::uint32_t prim = static_cast<std::uint32_t>(st.prim) & 7u;
    const Context &c = st.ctx[(attr >> 9) & 1u];
    SetupCache &cache = g_setup_cache;
    if (cache.generation != g_setup_generation || cache.attr != attr || cache.clut != g_clut_slot) {
        cache.batch_index = ~0u;
        cache.generation = g_setup_generation;
        cache.attr = attr;
        cache.clut = g_clut_slot;
        const std::uint32_t *w = cache.setup;
        cache.flags = make_setup(st, attr, cache.setup);
        // Both textured and untextured draws can share the specialized
        // batch. Textured draws use MODULATE. All draws use fog with no DATE.
        cache.fog_modulate = (attr & 0x20u) && !(c.test & 0x4000u) &&
            (!(attr & 0x10u) || ((c.tex0 >> 35) & 3u) == 0);
        // The raster shader uses the first setup's target layouts for the
        // entire batch. A change to either base, pitch or format must flush it.
        cache.key = static_cast<std::uint64_t>(w[1]) | (static_cast<std::uint64_t>(w[2]) << 14) | (static_cast<std::uint64_t>(w[3]) << 20) |
                    (static_cast<std::uint64_t>(w[5]) << 26) | (static_cast<std::uint64_t>(w[6]) << 40);
        if (cache.flags & 2u) {
            cache.tex = texture_range(w);
        }
    }
    const std::uint32_t *setup = cache.setup;
    const std::uint32_t flags = cache.flags;
    const bool fst = flags & 16u, iip = flags & 1u;
    const int ofx = static_cast<int>(c.xyoffset & 0xFFFFu), ofy = static_cast<int>((c.xyoffset >> 32) & 0xFFFFu);
    const int scax0 = static_cast<int>(setup[10] & 0xFFFFu), scax1 = static_cast<int>(setup[10] >> 16);
    const int scay0 = static_cast<int>(setup[11] & 0xFFFFu), scay1 = static_cast<int>(setup[11] >> 16);
    const auto sx = [&](const Vertex &p) { return (static_cast<float>(p.x) - static_cast<float>(ofx)) / 16.0f; };
    const auto sy = [&](const Vertex &p) { return (static_cast<float>(p.y) - static_cast<float>(ofy)) / 16.0f; };
    const float samples = static_cast<float>(g_scale);
    const auto first = [&](float lo) { return static_cast<int>(std::floor(std::ceil(lo * samples) / samples)); };

    PrimitiveRecord record{};
    auto *rec = record.data();
    int minx, miny, maxx, maxy;
    switch (prim) {
    case 3: case 4: case 5: {
        if (count < 3) return;
        // GS positions and offsets are unsigned 12.4 values. Find the
        // clipped sample bounds before unpacking attributes for this triangle.
        const auto first_pixel = [&](std::uint32_t raw, int offset) {
            const int fixed = std::max(0, static_cast<int>(raw) - offset);
            if (g_scale == 1) return (fixed + 15) >> 4;
            const int scale = static_cast<int>(g_scale);
            return ((fixed * scale + 15) >> 4) / scale;
        };
        minx = std::max(scax0, first_pixel(std::min({v[0].x, v[1].x, v[2].x}), ofx));
        miny = std::max(scay0, first_pixel(std::min({v[0].y, v[1].y, v[2].y}), ofy));
        maxx = std::min(scax1, (static_cast<int>(std::max({v[0].x, v[1].x, v[2].x})) - ofx - 1) >> 4);
        maxy = std::min(scay1, (static_cast<int>(std::max({v[0].y, v[1].y, v[2].y})) - ofy - 1) >> 4);
        if (minx > maxx || miny > maxy) return;
        const float x0 = sx(v[0]), y0 = sy(v[0]), x1 = sx(v[1]), y1 = sy(v[1]), x2 = sx(v[2]), y2 = sy(v[2]);
        const float area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
        if (area == 0.0f) return;
        rec[1] = 0;
        const float xy[6] = {x0, y0, x1, y1, x2, y2};
        for (int i = 0; i < 6; ++i) rec[4 + i] = f2u(xy[i]);
        rec[10] = f2u(1.0f / area);
        const float sg = area > 0.0f ? 1.0f : -1.0f;
        const auto inclusive = [&](float ax, float ay, float bx, float by) {
            const float gx = (ay - by) * sg, gy = (bx - ax) * sg;
            return gx > 0.0f || (gx == 0.0f && gy > 0.0f);
        };
        rec[27] = (inclusive(x1, y1, x2, y2) ? 1u : 0u) | (inclusive(x2, y2, x0, y0) ? 2u : 0u) | (inclusive(x0, y0, x1, y1) ? 4u : 0u);
        for (int i = 0; i < 3; ++i) attrs(rec, i, v[i], fst, iip ? nullptr : &v[2]);
        rec[24] = v[0].z;
        rec[25] = f2u(static_cast<float>(static_cast<std::int64_t>(v[1].z) - static_cast<std::int64_t>(v[0].z)));
        rec[26] = f2u(static_cast<float>(static_cast<std::int64_t>(v[2].z) - static_cast<std::int64_t>(v[0].z)));
        break;
    }
    case 6: {
        const float x0 = sx(v[0]), y0 = sy(v[0]), x1 = sx(v[1]), y1 = sy(v[1]);
        minx = std::max(scax0, first(std::min(x0, x1)));
        maxx = std::min(scax1, static_cast<int>(std::ceil(std::max(x0, x1))) - 1);
        miny = std::max(scay0, first(std::min(y0, y1)));
        maxy = std::min(scay1, static_cast<int>(std::ceil(std::max(y0, y1))) - 1);
        rec[1] = 1;
        rec[4] = f2u(x0);
        rec[5] = f2u(y0);
        rec[6] = f2u(x1 - x0);
        rec[7] = f2u(y1 - y0);
        attrs(rec, 0, v[0], fst, nullptr);
        attrs(rec, 1, v[1], fst, nullptr);
        rec[24] = v[1].z;
        break;
    }
    case 1: case 2: {
        const float x0 = sx(v[0]), y0 = sy(v[0]), x1 = sx(v[1]), y1 = sy(v[1]);
        const int steps = static_cast<int>(samples * std::max(std::fabs(x1 - x0), std::fabs(y1 - y0)));
        minx = std::max(scax0, static_cast<int>(std::floor(std::min(x0, x1))) - 1);
        maxx = std::min(scax1, static_cast<int>(std::ceil(std::max(x0, x1))) + 1);
        miny = std::max(scay0, static_cast<int>(std::floor(std::min(y0, y1))) - 1);
        maxy = std::min(scay1, static_cast<int>(std::ceil(std::max(y0, y1))) + 1);
        rec[1] = 2;
        rec[4] = f2u(x0);
        rec[5] = f2u(y0);
        rec[6] = f2u(x1);
        rec[7] = f2u(y1);
        rec[8] = static_cast<std::uint32_t>(steps);
        attrs(rec, 0, v[0], fst, iip ? nullptr : &v[1]);
        attrs(rec, 1, v[1], fst, nullptr);
        rec[24] = v[0].z;
        rec[25] = f2u(static_cast<float>(static_cast<std::int64_t>(v[1].z) - static_cast<std::int64_t>(v[0].z)));
        break;
    }
    case 0: {
        const int x = static_cast<int>(sx(v[0])), y = static_cast<int>(sy(v[0]));
        minx = maxx = x;
        miny = maxy = y;
        if (x < scax0 || x > scax1 || y < scay0 || y > scay1) return;
        rec[1] = 3;
        rec[4] = static_cast<std::uint32_t>(x);
        rec[5] = static_cast<std::uint32_t>(y);
        attrs(rec, 0, v[0], fst, nullptr);
        rec[24] = v[0].z;
        break;
    }
    default:
        return;
    }
    minx = std::max(minx, 0);
    miny = std::max(miny, 0);
    maxx = std::min(maxx, 2047);
    maxy = std::min(maxy, 2047);
    if (minx > maxx || miny > maxy) return;

    Batch &b = g_batch;
    const bool zte = flags & 512u;
    const std::uint64_t key = cache.key;
    if (b.key != ~0ull && b.key != key) emit_all();
    const Range &tex = cache.tex;
    if (flags & 2u) {
        if (!b.prims.empty()) {
            batch_ranges();
            const auto written = [&](const Range &t) { return t.overlaps(b.fb_range.lo, b.fb_range.hi) || (b.zwrite && t.overlaps(b.z_range.lo, b.z_range.hi)); };
            int rect[4];
            if (written(tex)) {
                if (mipmap::levels(setup[31]) || !texel_rect(setup, v, count, prim, fst, rect)) {
                    emit_all();
                } else {
                    const Range used = region(setup[12], setup[13], setup[14], rect[0], rect[1], rect[2], rect[3]);
                    const bool small = rect[2] - rect[0] < 64 && rect[3] - rect[1] < 64;
                    const bool cached = b.texflushes == g_texflushes && small && shares_frame(setup, b);
                    const bool frame = !cached && (shares_frame(setup, b) ? drawn_under(b, rect) : used.overlaps(b.fb_range.lo, b.fb_range.hi));
                    if (frame || (b.zwrite && used.overlaps(b.z_range.lo, b.z_range.hi))) emit_all();
                }
            }
        }
    }
    if (b.prims.empty()) {
        b.kinds = 0;
        b.texflushes = g_texflushes;
        b.key = key;
        b.fbp = setup[1];
        b.fbw = setup[2];
        b.fpsm = setup[3];
        b.zbp = setup[5];
        b.zpsm = setup[6];
        b.zte = false;
        b.zwrite = false;
        b.fog_modulate = true;
        b.rx1 = -2;
    }
    b.fog_modulate = b.fog_modulate && cache.fog_modulate;
    b.zte = b.zte || zte;
    b.zwrite = b.zwrite || (zte && !(flags & 32u));
    // A rebuilt setup may compare equal to the previous one. Compare it once
    // when it first reaches a batch, including after intervening clipped draws.
    if (b.setups.empty() || cache.batch_index == ~0u) {
        const auto setups = static_cast<std::uint32_t>(b.setups.size() / kSetupWords);
        if (setups && std::memcmp(b.setups.data() + (setups - 1) * kSetupWords, setup, kSetupWords * 4) == 0) {
            cache.batch_index = setups - 1;
        } else {
            cache.batch_index = setups;
            b.setups.insert(b.setups.end(), setup, setup + kSetupWords);
        }
        if (flags & 2u) {
            if (g_batch_reads.empty() || g_batch_reads.back().lo != tex.lo || g_batch_reads.back().hi != tex.hi) {
                bool known = false;
                for (const Range &t : g_batch_reads) known = known || (t.lo <= tex.lo && tex.hi <= t.hi);
                if (!known) g_batch_reads.push_back(tex);
            }
        }
    }
    rec[0] = cache.batch_index;
    rec[2] = static_cast<std::uint32_t>(minx) | (static_cast<std::uint32_t>(miny) << 16);
    rec[3] = static_cast<std::uint32_t>(maxx) | (static_cast<std::uint32_t>(maxy) << 16);
    b.kinds |= 1u << rec[1];
    b.prims.push_back(record);
    b.minx = std::min(b.minx, minx);
    b.miny = std::min(b.miny, miny);
    b.maxx = std::max(b.maxx, maxx);
    b.maxy = std::max(b.maxy, maxy);
    if (b.prims.size() >= 65536) emit_all();
}

void image_begin(const State &s) {
    flush_image();
    Image &im = g_image;
    const std::uint64_t buf = s.bitbltbuf, pos = s.trxpos, reg = s.trxreg;
    im = Image{};
    im.dbp = static_cast<std::uint32_t>(buf >> 32) & 0x3FFFu;
    im.dbw = static_cast<std::uint32_t>(buf >> 48) & 0x3Fu;
    im.dpsm = static_cast<std::uint32_t>(buf >> 56) & 0x3Fu;
    im.dsax = static_cast<std::uint32_t>(pos >> 32) & 0x7FFu;
    im.dsay = static_cast<std::uint32_t>(pos >> 48) & 0x7FFu;
    im.rrw = static_cast<std::uint32_t>(reg) & 0xFFFu;
    im.total = im.rrw * (static_cast<std::uint32_t>(reg >> 32) & 0xFFFu);
    im.bpp = bits_per_pixel(im.dpsm);
    im.id = ++g_image_ids ? g_image_ids : ++g_image_ids;
    im.active = im.total != 0;
}

void image_data(const std::uint8_t *data, std::size_t bytes) {
    Image &im = g_image;
    if (!im.active) return;
    if (im.pending.empty() && !im.lead_bits) {
        const std::uint64_t used = queue_upload(data, bytes, 0);
        const std::size_t whole = static_cast<std::size_t>(used / 8);
        if (im.done < im.total && whole < bytes) im.pending.assign(data + whole, data + bytes);
        im.lead_bits = static_cast<std::uint32_t>(used % 8);
        finish_image_if_done();
        return;
    }
    im.pending.insert(im.pending.end(), data, data + bytes);
}

void local_copy(const State &s) {
    flush_all();
    const std::uint64_t buf = s.bitbltbuf, pos = s.trxpos, reg = s.trxreg;
    const std::uint32_t w = static_cast<std::uint32_t>(reg) & 0xFFFu, h = static_cast<std::uint32_t>(reg >> 32) & 0xFFFu;
    if (!w || !h) return;
    mark_rendered(pages(static_cast<std::uint32_t>(buf >> 32) & 0x3FFFu, static_cast<std::uint32_t>(buf >> 48) & 0x3Fu, static_cast<std::uint32_t>(buf >> 56) & 0x3Fu,
                        static_cast<int>(pos >> 32) & 0x7FF, static_cast<int>(pos >> 48) & 0x7FF, (static_cast<int>(pos >> 32) & 0x7FF) + static_cast<int>(w) - 1,
                        (static_cast<int>(pos >> 48) & 0x7FF) + static_cast<int>(h) - 1));
    const std::uint32_t read = push_params({static_cast<std::uint32_t>(buf) & 0x3FFFu, static_cast<std::uint32_t>(buf >> 16) & 0x3Fu, static_cast<std::uint32_t>(buf >> 24) & 0x3Fu,
                                            static_cast<std::uint32_t>(pos) & 0x7FFu, static_cast<std::uint32_t>(pos >> 16) & 0x7FFu, w, h});
    const std::uint32_t write = push_params({static_cast<std::uint32_t>(buf >> 32) & 0x3FFFu, static_cast<std::uint32_t>(buf >> 48) & 0x3Fu, static_cast<std::uint32_t>(buf >> 56) & 0x3Fu,
                                             static_cast<std::uint32_t>(pos >> 32) & 0x7FFu, static_cast<std::uint32_t>(pos >> 48) & 0x7FFu, w, h,
                                             static_cast<std::uint32_t>(pos >> 59) & 3u});
    dispatch_linear(kCopyRead, w * h * g_scale * g_scale, read);
    dispatch_linear(kCopyWrite, w * h * g_scale * g_scale, write);
}

void load_clut(std::uint64_t tex0, std::uint64_t texclut) {
    flush_image();
    if (g_clut_loads + 2 >= kClutSlots) {
        emit_all();
        submit();
    }
    const std::uint32_t psm = static_cast<std::uint32_t>(tex0 >> 20) & 0x3Fu;
    const std::uint32_t cpsm = (static_cast<std::uint32_t>(tex0 >> 51) & 0xFu) == 0 ? PSMCT32 : static_cast<std::uint32_t>(tex0 >> 51) & 0xFu;
    const std::uint32_t next = (g_clut_slot + 1) % kClutSlots;
    const std::uint32_t tc = static_cast<std::uint32_t>(texclut);
    const std::uint32_t cbp = static_cast<std::uint32_t>(tex0 >> 37) & 0x3FFFu, csm = static_cast<std::uint32_t>(tex0 >> 55) & 1u;
    const std::uint32_t cbw = tc & 0x3Fu, cou = (tc >> 6) & 0x3Fu, cov = (tc >> 12) & 0x3FFu;
    PreOp op;
    op.clut = true;
    const std::uint32_t rec[10] = {g_clut_slot, next, cbp, cpsm, csm, static_cast<std::uint32_t>(tex0 >> 56) & 0x1Fu, (psm == PSMT8 || psm == PSMT8H) ? 1u : 0u, cbw, cou, cov};
    std::memcpy(op.rec, rec, sizeof rec);
    op.range = csm ? region(cbp, cbw, cpsm, static_cast<int>(cou * 16), static_cast<int>(cov), static_cast<int>(cou * 16 + 255), static_cast<int>(cov))
                   : region(cbp, 1, cpsm, 0, 0, 15, 15);
    queue_pre(op);
    g_clut_slot = next;
    ++g_clut_loads;
}

void texflush() { ++g_texflushes; }

void flush() {
    if (g_mode == Mode::off) return;
    flush_all();
    submit();
}

void wait_idle() {
    flush_all();
    submit();
    bool done = false;
    WGPUQueueWorkDoneCallbackInfo cb = WGPU_QUEUE_WORK_DONE_CALLBACK_INFO_INIT;
    cb.mode = WGPUCallbackMode_AllowProcessEvents;
    cb.callback = [](WGPUQueueWorkDoneStatus, WGPUStringView, void *flag, void *) { *static_cast<bool *>(flag) = true; };
    cb.userdata1 = &done;
    wgpuQueueOnSubmittedWorkDone(g_queue, cb);
    wait_until(done);
}

struct PendingDownload {
    WGPUBuffer buffer = nullptr;
    std::uint64_t capacity = 0;
    std::uint8_t *memory = nullptr;
    std::uint32_t offset = 0, bytes = 0, serial = 0;
    bool busy = false, ready = false;
} g_pending;

void collect_download() {
    if (!g_pending.busy || !g_pending.ready) return;
    const void *mapped = wgpuBufferGetConstMappedRange(g_pending.buffer, 0, g_pending.bytes);
    if (mapped) std::memcpy(g_pending.memory + g_pending.offset, mapped, g_pending.bytes);
    wgpuBufferUnmap(g_pending.buffer);
    g_pending.busy = g_pending.ready = false;
}

bool download_async(std::uint8_t *memory, std::uint32_t offset, std::uint32_t bytes, std::uint32_t serial) {
    collect_download();
    if (g_pending.busy) return false;
    if (g_pending.capacity < bytes) {
        if (g_pending.buffer) wgpuBufferRelease(g_pending.buffer);
        g_pending.capacity = bytes;
        g_pending.buffer = make_buffer(bytes, WGPUBufferUsage_MapRead | WGPUBufferUsage_CopyDst);
    }
    flush_all();
    if (g_scale != 1) dispatch_linear(kResolve, bytes / 4, push_params({offset / 4}));
    submit();
    WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(g_device, nullptr);
    wgpuCommandEncoderCopyBufferToBuffer(enc, g_scale == 1 ? g_vram : g_scratch, offset, g_pending.buffer, 0, bytes);
    WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, nullptr);
    wgpuQueueSubmit(g_queue, 1, &cmd);
    wgpuCommandBufferRelease(cmd);
    wgpuCommandEncoderRelease(enc);
    g_pending.memory = memory;
    g_pending.offset = offset;
    g_pending.bytes = bytes;
    g_pending.serial = serial;
    g_pending.busy = true;
    WGPUBufferMapCallbackInfo cb = WGPU_BUFFER_MAP_CALLBACK_INFO_INIT;
    cb.mode = WGPUCallbackMode_AllowProcessEvents;
    cb.callback = [](WGPUMapAsyncStatus status, WGPUStringView, void *, void *) {
        if (status == WGPUMapAsyncStatus_Success) g_pending.ready = true;
        else g_pending.busy = false;
    };
    wgpuBufferMapAsync(g_pending.buffer, WGPUMapMode_Read, 0, bytes, cb);
    return true;
}

bool finish_download(std::uint32_t serial) {
    if (!g_pending.busy || g_pending.serial != serial) return false;
    while (g_pending.busy && !g_pending.ready) pump();
    const bool done = g_pending.ready;
    collect_download();
    return done;
}

void download(std::uint8_t *memory, std::uint32_t offset, std::uint32_t bytes) {
    flush_all();
    if (g_scale == 1) {
        submit();
        read_back(g_vram, bytes, memory + offset, offset);
        return;
    }
    dispatch_linear(kResolve, bytes / 4, push_params({offset / 4}));
    submit();
    read_back(g_scratch, bytes, memory + offset, offset);
}

void read_state(std::vector<std::uint32_t> &vram, std::uint32_t &scale, std::vector<std::uint32_t> &clut) {
    flush_all();
    submit();
    scale = g_scale;
    vram.resize(static_cast<std::size_t>(kMemorySize / 4) * g_scale * g_scale);
    read_back(g_vram, vram.size() * 4, vram.data());
    clut.resize(kClutEntries);
    read_back(g_clut, kClutEntries * 4, clut.data(), static_cast<std::uint64_t>(g_clut_slot) * kClutEntries * 4);
}

void write_state(const std::vector<std::uint32_t> &vram, std::uint32_t scale, const std::vector<std::uint32_t> &clut) {
    wait_idle();
    g_have_previous = false;
    const std::size_t words = kMemorySize / 4;
    const std::uint32_t from = scale * scale, to = g_scale * g_scale;
    std::fill(std::begin(g_rendered), std::end(g_rendered), from == to && to > 1);
    if (from == to && vram.size() == words * to) {
        wgpuQueueWriteBuffer(g_queue, g_vram, 0, vram.data(), vram.size() * 4);
    } else {
        std::vector<std::uint32_t> layers(words * to);
        for (std::size_t w = 0; w < words; ++w)
            for (std::uint32_t k = 0; k < to; ++k) layers[w * to + k] = vram[w * from];
        wgpuQueueWriteBuffer(g_queue, g_vram, 0, layers.data(), layers.size() * 4);
    }
    if (clut.size() >= kClutEntries) wgpuQueueWriteBuffer(g_queue, g_clut, static_cast<std::uint64_t>(g_clut_slot) * kClutEntries * 4, clut.data(), kClutEntries * 4);
    wait_idle();
}

void stats() {
    if (g_mode == Mode::off) return;
    std::fprintf(stderr, "[gpu] %llu submits, dispatches:", static_cast<unsigned long long>(g_submits));
    for (int i = 0; i < kPipelines; ++i) std::fprintf(stderr, " %s %llu", kPipelineNames[i], static_cast<unsigned long long>(g_dispatches[i]));
    std::fprintf(stderr, "\n");
    if (g_uniform_offset)
        std::fprintf(stderr, "[gpu] uniform match jobs %llu, distant setups skipped %llu\n",
                     static_cast<unsigned long long>(g_uniform_match_jobs),
                     static_cast<unsigned long long>(g_uniform_lod_skips));
    if (g_field_offset)
        std::fprintf(stderr, "[gpu] field match jobs %llu\n", static_cast<unsigned long long>(g_field_match_jobs));
    if (g_detail_match_jobs)
        std::fprintf(stderr, "[gpu] uniform accessory match jobs %llu\n", static_cast<unsigned long long>(g_detail_match_jobs));
}

void configure_surface() {
    WGPUSurfaceConfiguration config = WGPU_SURFACE_CONFIGURATION_INIT;
    config.device = g_device;
    config.format = g_surface_format;
    config.usage = WGPUTextureUsage_RenderAttachment;
    config.width = std::max(g_surface_width, 1u);
    config.height = std::max(g_surface_height, 1u);
    config.presentMode = g_present_mode;
    config.alphaMode = WGPUCompositeAlphaMode_Auto;
    wgpuSurfaceConfigure(g_surface, &config);
}

bool attach_surface(const SurfaceTarget &target) {
    if (g_mode != Mode::primary || !g_device) return false;
    WGPUSurfaceDescriptor sd = WGPU_SURFACE_DESCRIPTOR_INIT;
#ifdef __EMSCRIPTEN__
    WGPUEmscriptenSurfaceSourceCanvasHTMLSelector canvas = WGPU_EMSCRIPTEN_SURFACE_SOURCE_CANVAS_HTML_SELECTOR_INIT;
    canvas.selector = view(target.selector ? target.selector : "#canvas");
    sd.nextInChain = &canvas.chain;
#else
    WGPUSurfaceSourceXlibWindow xlib = WGPU_SURFACE_SOURCE_XLIB_WINDOW_INIT;
    WGPUSurfaceSourceWaylandSurface wayland = WGPU_SURFACE_SOURCE_WAYLAND_SURFACE_INIT;
    WGPUSurfaceSourceMetalLayer metal = WGPU_SURFACE_SOURCE_METAL_LAYER_INIT;
    if (target.kind == SurfaceTarget::Metal) {
        metal.layer = target.surface;
        sd.nextInChain = &metal.chain;
    } else if (target.kind == SurfaceTarget::X11) {
        xlib.display = target.display;
        xlib.window = target.window;
        sd.nextInChain = &xlib.chain;
    } else if (target.kind == SurfaceTarget::Wayland) {
        wayland.display = target.display;
        wayland.surface = target.surface;
        sd.nextInChain = &wayland.chain;
    } else {
        return false;
    }
#endif
    g_surface = wgpuInstanceCreateSurface(g_instance, &sd);
    if (!g_surface) return false;
    WGPUSurfaceCapabilities caps = WGPU_SURFACE_CAPABILITIES_INIT;
    if (wgpuSurfaceGetCapabilities(g_surface, g_adapter, &caps) != WGPUStatus_Success || !caps.formatCount) {
        wgpuSurfaceRelease(g_surface);
        g_surface = nullptr;
        return false;
    }
    g_surface_format = caps.formats[0];
    for (std::size_t i = 0; i < caps.formatCount; ++i)
        if (caps.formats[i] == WGPUTextureFormat_BGRA8Unorm || caps.formats[i] == WGPUTextureFormat_RGBA8Unorm) {
            g_surface_format = caps.formats[i];
            break;
        }
    g_present_mode = WGPUPresentMode_Fifo;
    for (const WGPUPresentMode wanted : {WGPUPresentMode_Immediate, WGPUPresentMode_Mailbox})
        for (std::size_t i = 0; i < caps.presentModeCount; ++i)
            if (caps.presentModes[i] == wanted) g_present_mode = wanted;
    wgpuSurfaceCapabilitiesFreeMembers(caps);
    g_surface_width = target.width;
    g_surface_height = target.height;
    configure_surface();

    WGPUShaderSourceWGSL source = WGPU_SHADER_SOURCE_WGSL_INIT;
    source.code = view(kBlitShader);
    WGPUShaderModuleDescriptor md = WGPU_SHADER_MODULE_DESCRIPTOR_INIT;
    md.nextInChain = &source.chain;
    WGPUShaderModule module = wgpuDeviceCreateShaderModule(g_device, &md);
    WGPUBindGroupLayoutEntry le[2] = {WGPU_BIND_GROUP_LAYOUT_ENTRY_INIT, WGPU_BIND_GROUP_LAYOUT_ENTRY_INIT};
    le[0].binding = 0;
    le[0].visibility = WGPUShaderStage_Fragment;
    le[0].buffer.type = WGPUBufferBindingType_ReadOnlyStorage;
    le[1].binding = 1;
    le[1].visibility = WGPUShaderStage_Fragment;
    le[1].buffer.type = WGPUBufferBindingType_Uniform;
    WGPUBindGroupLayoutDescriptor ld = WGPU_BIND_GROUP_LAYOUT_DESCRIPTOR_INIT;
    ld.entryCount = 2;
    ld.entries = le;
    WGPUBindGroupLayout layout = wgpuDeviceCreateBindGroupLayout(g_device, &ld);
    WGPUPipelineLayoutDescriptor pld = WGPU_PIPELINE_LAYOUT_DESCRIPTOR_INIT;
    pld.bindGroupLayoutCount = 1;
    pld.bindGroupLayouts = &layout;
    WGPUPipelineLayout pipeline_layout = wgpuDeviceCreatePipelineLayout(g_device, &pld);
    WGPUColorTargetState color = WGPU_COLOR_TARGET_STATE_INIT;
    color.format = g_surface_format;
    WGPUFragmentState fragment = WGPU_FRAGMENT_STATE_INIT;
    fragment.module = module;
    fragment.entryPoint = view("fs");
    fragment.targetCount = 1;
    fragment.targets = &color;
    WGPURenderPipelineDescriptor rd = WGPU_RENDER_PIPELINE_DESCRIPTOR_INIT;
    rd.layout = pipeline_layout;
    rd.vertex.module = module;
    rd.vertex.entryPoint = view("vs");
    rd.fragment = &fragment;
    g_blit = wgpuDeviceCreateRenderPipeline(g_device, &rd);
    WGPUConstantEntry paired = WGPU_CONSTANT_ENTRY_INIT;
    paired.key = view("PAIRED_MINIFICATION");
    paired.value = 1.0;
    fragment.constantCount = 1;
    fragment.constants = &paired;
    g_blit_paired = wgpuDeviceCreateRenderPipeline(g_device, &rd);
    wgpuShaderModuleRelease(module);
    wgpuPipelineLayoutRelease(pipeline_layout);
    g_blit_params = make_buffer(32, WGPUBufferUsage_Uniform | WGPUBufferUsage_CopyDst);
    WGPUBindGroupEntry be[2] = {WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT};
    be[0].binding = 0;
    be[0].buffer = g_scratch;
    be[0].size = WGPU_WHOLE_SIZE;
    be[1].binding = 1;
    be[1].buffer = g_blit_params;
    be[1].size = 32;
    WGPUBindGroupDescriptor bd = WGPU_BIND_GROUP_DESCRIPTOR_INIT;
    bd.layout = layout;
    bd.entryCount = 2;
    bd.entries = be;
    g_blit_group = wgpuDeviceCreateBindGroup(g_device, &bd);
    wgpuBindGroupLayoutRelease(layout);
    return g_blit != nullptr;
}

void resize_surface(std::uint32_t width, std::uint32_t height) {
    if (!g_surface || (width == g_surface_width && height == g_surface_height)) return;
    g_surface_width = width;
    g_surface_height = height;
    configure_surface();
}

bool has_surface() { return g_surface != nullptr; }

static bool paint_surface(std::uint32_t width, std::uint32_t height, std::uint32_t current,
                          std::uint32_t previous, bool blend) {
    // Mapping timestamp results yields to the browser, which expires the
    // current canvas texture. Finish the readback before acquiring it.
    if (profiling_commands()) profile_submit();
    const float sw = static_cast<float>(g_surface_width), sh = static_cast<float>(g_surface_height);
    const float aspect = ps2::widescreen() ? 16.0f / 9.0f : 4.0f / 3.0f;
    const float vw = std::min(sw, sh * aspect), vh = vw / aspect;
    const std::uint32_t blit[8] = {width * g_scale, height * g_scale, current, previous, blend ? 1u : 0u, static_cast<std::uint32_t>(vw), static_cast<std::uint32_t>(vh), ps2::video_options()};
    wgpuQueueWriteBuffer(g_queue, g_blit_params, 0, blit, sizeof blit);
    WGPUSurfaceTexture st = WGPU_SURFACE_TEXTURE_INIT;
    wgpuSurfaceGetCurrentTexture(g_surface, &st);
    if (st.status != WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal && st.status != WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) {
        if (st.texture) wgpuTextureRelease(st.texture);
        submit();
        configure_surface();
        return true;
    }
    WGPUTextureView target = wgpuTextureCreateView(st.texture, nullptr);
    const bool reducing = blit[5] < blit[0] || blit[6] < blit[1];
    submit(target, g_blit_paired && blend && reducing ? g_blit_paired : g_blit);
#ifndef __EMSCRIPTEN__
    wgpuSurfacePresent(g_surface);
#endif
    wgpuTextureViewRelease(target);
    wgpuTextureRelease(st.texture);
    return true;
}

bool present(const DisplaySource &src) {
    if (!g_surface) return false;
    flush_all();
    const std::uint32_t current = field_base(g_field), previous = field_base(g_field + 1);
    static const bool weave_off = std::getenv("PS2_NO_DEINTERLACE") != nullptr;
    const bool blend = src.halved && g_have_previous && g_last_width == src.width && g_last_height == src.height && !weave_off;
    const std::uint32_t param = push_params({src.fbp, src.fbw, src.psm, src.dbx, src.dby, src.width, src.height, src.halved ? 1u : 0u, current});
    g_commands.push_back({kDisplay, (src.width * g_scale + 7) / 8, (src.height * g_scale + 7) / 8, param});
    ++g_field;
    g_have_previous = src.halved;
    g_last_width = src.width;
    g_last_height = src.height;
    g_last_blend = blend;
    return paint_surface(src.width, src.height, current, previous, blend);
}

bool redraw_surface() {
    if (!g_surface || !g_last_width || !g_last_height) return false;
    // Keep the displayed GS field and its blend history when only the output changes.
    return paint_surface(g_last_width, g_last_height, field_base(g_field - 1), field_base(g_field), g_last_blend);
}

double busy_ms() {
    return g_pass_timer.milliseconds();
}

struct Copy {
    WGPUBuffer buffer = nullptr;
    std::uint64_t size = 0, order = 0;
    std::uint32_t width = 0, height = 0;
    bool busy = false, ready = false;
};
Copy g_copies[3];
std::uint64_t g_copy_order = 0;

bool display_async(const DisplaySource &src, std::vector<std::uint32_t> &rgba, std::uint32_t &width, std::uint32_t &height) {
#ifdef __EMSCRIPTEN__
    wgpuInstanceProcessEvents(g_instance);
#else
    wgpuDevicePoll(g_device, false, nullptr);
#endif
    Copy *newest = nullptr;
    for (Copy &c : g_copies)
        if (c.ready && (!newest || c.order > newest->order)) newest = &c;
    if (newest) {
        const std::uint64_t bytes = static_cast<std::uint64_t>(newest->width) * newest->height * 4;
        const void *mapped = wgpuBufferGetConstMappedRange(newest->buffer, 0, bytes);
        if (mapped) {
            rgba.resize(static_cast<std::size_t>(newest->width) * newest->height);
            std::memcpy(rgba.data(), mapped, bytes);
            width = newest->width;
            height = newest->height;
        }
        for (Copy &c : g_copies)
            if (c.ready && c.order <= newest->order) {
                wgpuBufferUnmap(c.buffer);
                c.ready = c.busy = false;
            }
        if (!mapped) newest = nullptr;
    }
    Copy *slot = nullptr;
    for (Copy &c : g_copies)
        if (!c.busy) slot = &c;
    if (slot) {
        const std::uint64_t bytes = static_cast<std::uint64_t>(src.width) * src.height * g_scale * g_scale * 4;
        if (slot->size < bytes) {
            if (slot->buffer) wgpuBufferRelease(slot->buffer);
            slot->size = bytes;
            slot->buffer = make_buffer(bytes, WGPUBufferUsage_MapRead | WGPUBufferUsage_CopyDst);
        }
        flush_all();
        const std::uint32_t param = push_params({src.fbp, src.fbw, src.psm, src.dbx, src.dby, src.width, src.height, src.halved ? 1u : 0u});
        g_commands.push_back({kDisplay, (src.width * g_scale + 7) / 8, (src.height * g_scale + 7) / 8, param});
        submit();
        WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(g_device, nullptr);
        wgpuCommandEncoderCopyBufferToBuffer(enc, g_scratch, 0, slot->buffer, 0, bytes);
        WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, nullptr);
        wgpuQueueSubmit(g_queue, 1, &cmd);
        wgpuCommandBufferRelease(cmd);
        wgpuCommandEncoderRelease(enc);
        slot->busy = true;
        slot->order = ++g_copy_order;
        slot->width = src.width * g_scale;
        slot->height = src.height * g_scale;
        WGPUBufferMapCallbackInfo cb = WGPU_BUFFER_MAP_CALLBACK_INFO_INIT;
        cb.mode = WGPUCallbackMode_AllowProcessEvents;
        cb.callback = [](WGPUMapAsyncStatus status, WGPUStringView, void *copy, void *) {
            Copy &c = *static_cast<Copy *>(copy);
            if (status == WGPUMapAsyncStatus_Success) c.ready = true;
            else c.busy = false;
        };
        cb.userdata1 = slot;
        wgpuBufferMapAsync(slot->buffer, WGPUMapMode_Read, 0, bytes, cb);
    }
    return newest != nullptr;
}

bool display(const DisplaySource &src, std::vector<std::uint32_t> &rgba, std::uint32_t &width, std::uint32_t &height) {
    flush_all();
    const std::uint32_t param = push_params({src.fbp, src.fbw, src.psm, src.dbx, src.dby, src.width, src.height, src.halved ? 1u : 0u});
    g_commands.push_back({kDisplay, (src.width * g_scale + 7) / 8, (src.height * g_scale + 7) / 8, param});
    submit();
    width = src.width * g_scale;
    height = src.height * g_scale;
    rgba.resize(static_cast<std::size_t>(width) * height);
    read_back(g_scratch, rgba.size() * 4, rgba.data());
    return true;
}

}
