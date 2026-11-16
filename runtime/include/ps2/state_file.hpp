#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <stdexcept>

namespace ps2::state {
inline constexpr std::uint32_t kFileVersion = 11;
inline constexpr std::size_t kFileMinimum = (32u << 20) + 20u;
inline constexpr std::size_t kFileMaximum = 128u << 20;
inline constexpr auto kCrcTable = [] {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t i = 0; i < table.size(); ++i) {
        auto c = i;
        for (int bit = 0; bit < 8; ++bit) c = (c >> 1) ^ ((c & 1u) ? 0xEDB88320u : 0u);
        table[i] = c;
    }
    return table;
}();
inline std::uint32_t checksum(const std::uint8_t *data, std::size_t size) {
    std::uint32_t c = ~0u;
    for (std::size_t i = 0; i < size; ++i) c = kCrcTable[(c ^ data[i]) & 255u] ^ (c >> 8);
    return ~c;
}
inline std::uint32_t file_u32(const std::uint8_t *p) {
    return p[0] | (std::uint32_t(p[1]) << 8) | (std::uint32_t(p[2]) << 16) | (std::uint32_t(p[3]) << 24);
}
struct FileInfo {
    std::uint32_t version, game = 0, card = 0, flags = 0;
    std::size_t body_size;
    bool has_card() const { return flags & 1u; }
    bool widescreen() const { return flags & 2u; }
};
inline FileInfo inspect_file(const std::uint8_t *data, std::size_t size) {
    if (size < kFileMinimum || size > kFileMaximum || std::memcmp(data, "PS2STATE", 8) || std::memcmp(data + 12, "ee\0\0\0\0\0\0", 8))
        throw std::runtime_error("That file is not a complete PS2 quick save.");
    FileInfo info{file_u32(data + 8), 0, 0, 0, size};
    if (info.version < 2 || info.version > kFileVersion) throw std::runtime_error("Quick save version is not supported.");
    if (info.version >= 8) {
        info.body_size -= 16;
        info.game = file_u32(data + size - 16);
        info.card = file_u32(data + size - 12);
        info.flags = file_u32(data + size - 8);
        if (info.flags > 3 || checksum(data, size - 4) != file_u32(data + size - 4))
            throw std::runtime_error("The quick save is damaged. It has not been loaded.");
    }
    if (std::memcmp(data + info.body_size - 8, "end\0\0\0\0\0", 8))
        throw std::runtime_error("The quick save is truncated. It has not been loaded.");
    return info;
}
}
