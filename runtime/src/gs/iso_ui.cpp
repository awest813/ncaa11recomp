#include "ps2/hd_ui.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cstdio>
#include <memory>
#include <optional>
#include <span>
#include <string_view>
#include <utility>

namespace ps2::hd_ui {
namespace {

struct Record {
    std::string_view name;
    std::uint64_t offset;
    std::size_t size;
    std::string_view sha256;
    int width, rows, height, scale;
};

constexpr Record records[] = {
#include "iso_ui_records.inc"
};

std::optional<std::string> iso_path;

std::array<std::uint32_t, 8> sha256(std::span<const std::uint8_t> data) {
    constexpr std::uint32_t round_constants[] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
        0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
        0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
        0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
        0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    };
    std::array<std::uint32_t, 8> hash{
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    };
    std::vector<std::uint8_t> padded((data.size() + 9 + 63) / 64 * 64);
    std::ranges::copy(data, padded.begin());
    padded[data.size()] = 0x80;
    const auto bits = static_cast<std::uint64_t>(data.size()) * 8;
    for (unsigned i = 0; i < 8; ++i) padded[padded.size() - 1 - i] = bits >> (i * 8);
    for (std::size_t at = 0; at < padded.size(); at += 64) {
        std::uint32_t words[64]{};
        for (unsigned i = 0; i < 16; ++i)
            for (unsigned j = 0; j < 4; ++j) words[i] = (words[i] << 8) | padded[at + i * 4 + j];
        for (unsigned i = 16; i < 64; ++i) {
            const auto x = words[i - 15], y = words[i - 2];
            words[i] = words[i - 16] + (std::rotr(x, 7) ^ std::rotr(x, 18) ^ (x >> 3)) + words[i - 7] +
                (std::rotr(y, 17) ^ std::rotr(y, 19) ^ (y >> 10));
        }
        auto [a, b, c, d, e, f, g, h] = hash;
        for (unsigned i = 0; i < 64; ++i) {
            const auto choose = (e & f) ^ (~e & g);
            const auto majority = (a & b) ^ (a & c) ^ (b & c);
            const auto t1 = h + (std::rotr(e, 6) ^ std::rotr(e, 11) ^ std::rotr(e, 25)) + choose + round_constants[i] + words[i];
            const auto t2 = (std::rotr(a, 2) ^ std::rotr(a, 13) ^ std::rotr(a, 22)) + majority;
            h = g; g = f; f = e; e = d + t1;
            d = c; c = b; b = a; a = t1 + t2;
        }
        const std::uint32_t final[] = {a, b, c, d, e, f, g, h};
        for (unsigned i = 0; i < hash.size(); ++i) hash[i] += final[i];
    }
    return hash;
}

bool matches_digest(std::span<const std::uint8_t> data, std::string_view expected) {
    constexpr std::string_view hex = "0123456789abcdef";
    const auto hash = sha256(data);
    if (expected.size() != hash.size() * 8) return false;
    for (std::size_t i = 0; i < expected.size(); ++i)
        if (hex[(hash[i / 8] >> (28 - 4 * (i % 8))) & 15] != expected[i]) return false;
    return true;
}

std::uint32_t word(std::span<const std::uint8_t> bytes, std::size_t at) {
    if (at > bytes.size() || bytes.size() - at < 4) return 0;
    return bytes[at] | (std::uint32_t(bytes[at + 1]) << 8) | (std::uint32_t(bytes[at + 2]) << 16) |
        (std::uint32_t(bytes[at + 3]) << 24);
}

bool decode(std::span<const std::uint8_t> bytes, const Record &record, std::span<std::uint32_t> pixels) {
    if (word(bytes, 0) == 0x53544e46) { // FNTS
        const std::size_t start = 16ull + word(bytes, 28), limit = word(bytes, 24);
        if (word(bytes, 20) != 32 || start < 32 || start > limit || limit > bytes.size() ||
            pixels.size() / 2 > limit - start) return false;
        for (std::size_t i = 0; i < pixels.size(); ++i) {
            const auto index = (bytes[start + i / 2] >> (4 * (i & 1))) & 15;
            pixels[i] = 0x00ffffffu | (std::uint32_t(index * 128 / 15) << 24);
        }
        return true;
    }
    if (word(bytes, 0) != 0x50414d4d || word(bytes, 16) != 1) return false; // MMAP
    const std::size_t image = word(bytes, 24), palette = word(bytes, 28), limit = word(bytes, 32);
    const std::size_t start = word(bytes, image + 12), end = start + word(bytes, image + 8), colors = word(bytes, palette + 8);
    const auto dimensions = std::uint32_t(record.width) | (std::uint32_t(record.rows) << 16);
    const auto format = word(bytes, image + 4), flags = format & 0xffffu, mode = format >> 16u;
    if (flags > 1 || (mode != 0 && mode != 3)) return false;
    const auto palette_bytes = flags ? 1024u : 64u;
    if (word(bytes, image) != dimensions ||
        word(bytes, palette) != (0x00030000u | flags) || word(bytes, palette + 4) != palette_bytes ||
        start < image + 16 || start >= end || end > palette || colors < palette + 12 ||
        colors + palette_bytes > limit || limit > bytes.size()) return false;

    const auto packed_bytes = flags ? pixels.size() : (pixels.size() + 1) / 2;
    auto indices = bytes.subspan(start, end - start);
    std::vector<std::uint8_t> decoded;
    if (mode == 0) {
        if (indices.size() != packed_bytes) return false;
    } else {
        if (indices.front() != 0) return false;
        decoded.resize(packed_bytes);
        std::size_t at = 1, used = 0;
        while (at < indices.size()) {
            const auto command = indices[at++];
            if (!command) break;
            const auto count = std::size_t(command & 127);
            if (!count || count > decoded.size() - used) return false;
            if (command & 128) {
                if (count > indices.size() - at) return false;
                std::copy_n(indices.begin() + at, count, decoded.begin() + used);
                at += count;
                used += count;
            } else {
                if (indices.size() - at < 2) return false;
                const auto distance = std::size_t(indices[at]) | (std::size_t(indices[at + 1]) << 8);
                at += 2;
                if (!distance || distance > used) return false;
                for (std::size_t i = 0; i < count; ++i, ++used) decoded[used] = decoded[used - distance];
            }
        }
        if (used != decoded.size() || at != indices.size() || indices.back() != 0) return false;
        indices = decoded;
    }
    for (std::size_t i = 0; i < pixels.size(); ++i) {
        const auto index = flags ? indices[i] : (indices[i / 2] >> (4 * (i & 1))) & 15;
        const auto entry = flags ? (index & ~24) | ((index & 8) << 1) | ((index & 16) >> 1) : index;
        pixels[i] = word(bytes, colors + entry * 4);
    }
    return true;
}

void upscale(std::span<const std::uint32_t> source, std::span<std::uint32_t> output, const Record &record) {
    // Pixel-center sampling in premultiplied space, stored with straight RGB
    // and GS alpha. Integer weights give the browser's exact 2×/4× rounding.
    const int scale = record.scale, unit = 2 * scale, area = unit * unit;
    const auto axis = [=](int pixel, int size) {
        const int pos = std::clamp(2 * pixel + 1 - scale, 0, (size - 1) * unit);
        const int lo = pos / unit;
        return std::array{lo, std::min(lo + 1, size - 1), pos % unit};
    };
    std::size_t at = 0;
    for (int y = 0; y < record.rows * scale; ++y) {
        const auto [y0, y1, fy] = axis(y, record.rows);
        for (int x = 0; x < record.width * scale; ++x) {
            const auto [x0, x1, fx] = axis(x, record.width);
            const std::uint32_t samples[] = {source[y0 * record.width + x0], source[y0 * record.width + x1],
                source[y1 * record.width + x0], source[y1 * record.width + x1]};
            const int weights[] = {(unit - fx) * (unit - fy), fx * (unit - fy), (unit - fx) * fy, fx * fy};
            std::uint32_t weighted[4], alpha = 0;
            for (unsigned i = 0; i < 4; ++i) {
                weighted[i] = weights[i] * (samples[i] >> 24);
                alpha += weighted[i];
            }
            std::uint32_t rgba = ((alpha + area / 2) / area) << 24;
            if (alpha) {
                for (unsigned shift : {0u, 8u, 16u}) {
                    std::uint32_t channel = 0;
                    for (unsigned i = 0; i < 4; ++i) channel += weighted[i] * ((samples[i] >> shift) & 255u);
                    rgba |= ((channel + alpha / 2) / alpha) << shift;
                }
            } else {
                rgba |= samples[0] & 0xffffffu;
            }
            output[at++] = rgba;
        }
    }
}

bool read_at(std::FILE *file, std::uint64_t offset, std::span<std::uint8_t> bytes) {
#ifdef _WIN32
    if (_fseeki64(file, static_cast<long long>(offset), SEEK_SET) != 0) return false;
#else
    if (fseeko(file, static_cast<off_t>(offset), SEEK_SET) != 0) return false;
#endif
    return std::fread(bytes.data(), 1, bytes.size(), file) == bytes.size();
}

std::vector<std::uint32_t> build_payload(std::FILE *file, bool packed) {
    std::vector<std::uint32_t> payload;
    std::uint64_t packed_offset = 0;
    for (const auto &record : records) {
        std::vector<std::uint8_t> bytes(record.size);
        const auto at = payload.size();
        const auto words = static_cast<std::size_t>(record.width * record.height);
        const auto active_words = static_cast<std::size_t>(record.width * record.rows);
        payload.resize(at + words * (1 + record.scale * record.scale));
        auto output = std::span(payload).subspan(at);
        if (!read_at(file, packed ? packed_offset : record.offset, bytes) ||
            !matches_digest(bytes, record.sha256) || !decode(bytes, record, output.first(active_words))) {
            std::fprintf(stderr, "[hd-ui] The ISO record for %.*s differs from the audited source. Using original art.\n",
                         static_cast<int>(record.name.size()), record.name.data());
            return {};
        }
        packed_offset += record.size;
        upscale(output.first(active_words), output.subspan(words), record);
    }
    if (packed && (std::fgetc(file) != EOF || std::ferror(file))) return {};
    return payload;
}

}

void use_iso(std::string path) { iso_path = std::move(path); }
bool requested() { return iso_path.has_value(); }

std::vector<std::uint32_t> load() {
    if (!iso_path) return {};
    const std::unique_ptr<std::FILE, decltype(&std::fclose)> file(std::fopen(iso_path->c_str(), "rb"), &std::fclose);
    if (!file) {
        std::fprintf(stderr, "[hd-ui] Cannot open the game ISO. Using original art.\n");
        return {};
    }
    return build_payload(file.get(), false);
}

#ifdef __EMSCRIPTEN__
bool write_staged_ui() {
    const std::unique_ptr<std::FILE, decltype(&std::fclose)> source(std::fopen("/game/ui-source.bin", "rb"), &std::fclose);
    if (!source) return false;
    const auto payload = build_payload(source.get(), true);
    if (payload.empty()) return false;
    const char *path = "/game/ui.rgba";
    std::FILE *file = std::fopen(path, "wb");
    if (!file) return false;
    const bool written = std::fwrite(payload.data(), sizeof(payload.front()), payload.size(), file) == payload.size();
    const bool closed = std::fclose(file) == 0;
    if (!written || !closed) {
        std::remove(path);
        return false;
    }
    return true;
}
#endif

}
