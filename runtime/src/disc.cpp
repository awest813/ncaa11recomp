#include "ps2/disc.hpp"
#include "ps2/memory.hpp"
#include "ncaa_field.hpp"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <map>
#include <sstream>

namespace ps2::disc {

namespace {

std::FILE *g_file = nullptr;
Reader g_reader;
Probe g_probe;
std::uint64_t g_size = 0;
std::uint32_t g_layer1 = 0;
std::map<std::string, Entry> g_index;

std::uint32_t u32(const std::uint8_t *p) {
    std::uint32_t v;
    std::memcpy(&v, p, 4);
    return v;
}

std::string upper(std::string s) {
    for (char &c : s) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    return s;
}

bool walk(std::uint32_t base, std::uint32_t lba, std::uint32_t size, const std::string &prefix, int depth) {
    const std::uint64_t sector = std::uint64_t(base) + lba;
    // Reject corrupt directory extents before allocation or recursion.
    if (depth > 16 || sector > UINT32_MAX || size > (16u << 20) || sector * kSector > g_size ||
        size > g_size - sector * kSector) return false;
    std::vector<std::uint8_t> data((size + kSector - 1) / kSector * kSector);
    if (!read(static_cast<std::uint32_t>(sector), static_cast<std::uint32_t>(data.size() / kSector), data.data())) return false;
    std::size_t off = 0;
    while (off < size) {
        const std::uint8_t length = data[off];
        if (!length) {
            off = (off / kSector + 1) * kSector;
            continue;
        }
        if (length < 34 || length > size - off || (off % kSector) + length > kSector) return false;
        const std::uint8_t *rec = &data[off];
        off += length;
        const std::uint8_t name_len = rec[32];
        if (!name_len || name_len > length - 33) return false;
        std::string name(reinterpret_cast<const char *>(rec + 33), name_len);
        if (name_len == 1 && (name[0] == 0 || name[0] == 1)) continue;
        const auto semi = name.find(';');
        if (semi != std::string::npos) name = name.substr(0, semi);
        const std::string path = prefix + upper(name);
        const bool dir = rec[25] & 2;
        const std::uint64_t at = std::uint64_t(base) + u32(rec + 2);
        const std::uint32_t bytes = u32(rec + 10);
        if (at > UINT32_MAX || at * kSector > g_size || bytes > g_size - at * kSector) return false;
        const Entry entry{static_cast<std::uint32_t>(at), bytes, dir};
        g_index[path] = entry;
        if (dir && !walk(base, u32(rec + 2), bytes, path + "/", depth + 1)) return false;
    }
    return true;
}

bool index_layer(std::uint32_t pvd_sector, std::uint32_t base) {
    std::uint8_t pvd[kSector];
    if (!read(pvd_sector, 1, pvd) || std::memcmp(pvd, "\x01" "CD001\x01", 7) != 0) return false;
    return walk(base, u32(pvd + 158), u32(pvd + 166), "", 0);
}

}

bool open(const std::string &path) {
    if (g_file) std::fclose(g_file);
    g_file = nullptr;
    g_reader = {};
    g_probe = {};
    g_index.clear();
    g_size = 0;
    g_layer1 = 0;
    g_file = std::fopen(path.c_str(), "rb");
    if (!g_file) return false;
#if defined(_WIN32)
    _fseeki64(g_file, 0, SEEK_END);
    const std::uint64_t size = static_cast<std::uint64_t>(_ftelli64(g_file));
#else
    fseeko(g_file, 0, SEEK_END);
    const std::uint64_t size = static_cast<std::uint64_t>(ftello(g_file));
#endif
    std::FILE *file = g_file;
    const bool result = open(path, size, [file](std::uint64_t offset, void *out, std::size_t bytes) {
#if defined(_WIN32)
        _fseeki64(file, static_cast<long long>(offset), SEEK_SET);
#else
        fseeko(file, static_cast<off_t>(offset), SEEK_SET);
#endif
        return std::fread(out, 1, bytes, file);
    });
    if (!result) { std::fclose(g_file); g_file = nullptr; }
    return result;
}

bool open(const std::string &name, std::uint64_t size, Reader reader, Probe probe) {
    g_reader = std::move(reader);
    g_probe = std::move(probe);
    g_size = size;
    g_index.clear();
    g_layer1 = 0;
    if (!index_layer(16, 0)) { g_index.clear(); g_reader = {}; g_probe = {}; return false; }
    std::uint8_t pvd[kSector];
    read(16, 1, pvd);
    const std::uint32_t layer0 = u32(pvd + 80);
    for (std::uint64_t s = layer0; s < std::uint64_t(layer0) + 64 && s * kSector < g_size && s <= UINT32_MAX; ++s) {
        std::uint8_t probe[kSector];
        if (read(s, 1, probe) && std::memcmp(probe, "\x01" "CD001", 6) == 0) {
            g_layer1 = s - 16;
            if (!index_layer(s, g_layer1)) { g_index.clear(); g_reader = {}; g_probe = {}; return false; }
            break;
        }
    }
    std::fprintf(stderr, "[disc] %s: %zu files, %llu sectors, layer 1 at %u\n", name.c_str(), g_index.size(),
                 static_cast<unsigned long long>(g_size / kSector), g_layer1);
    return true;
}

bool is_open() { return static_cast<bool>(g_reader); }

bool read(std::uint32_t sector, std::uint32_t count, void *out) {
    if (!g_reader) return false;
    const std::size_t want = static_cast<std::size_t>(count) * kSector;
    const std::uint64_t offset = static_cast<std::uint64_t>(sector) * kSector;
    if (offset > g_size || want > g_size - offset) return false;
    const std::size_t got = g_reader(offset, out, want);
    if (got < want) std::memset(static_cast<std::uint8_t *>(out) + got, 0, want - got);
    if (got == want) ncaa::bind_home_field(g_ram, sector, count);
    return got == want;
}

bool has_async_reader() { return static_cast<bool>(g_probe); }

bool ready(std::uint32_t sector, std::uint32_t count) {
    return !g_probe || g_probe(static_cast<std::uint64_t>(sector) * kSector, static_cast<std::size_t>(count) * kSector);
}

std::optional<Entry> find(const std::string &raw) {
    std::string path = raw;
    const auto colon = path.find(':');
    if (colon != std::string::npos) path = path.substr(colon + 1);
    std::replace(path.begin(), path.end(), '\\', '/');
    const auto semi = path.find(';');
    if (semi != std::string::npos) path = path.substr(0, semi);
    while (!path.empty() && path.front() == '/') path.erase(path.begin());
    auto it = g_index.find(upper(path));
    if (it == g_index.end()) return std::nullopt;
    return it->second;
}

bool read_file(const std::string &path, std::size_t limit, std::vector<std::uint8_t> &data) {
    data.clear();
    const auto entry = find(path);
    if (!g_reader || !entry || entry->directory || entry->size > limit) return false;
    const std::uint64_t offset = std::uint64_t(entry->sector) * kSector;
    if (offset > g_size || entry->size > g_size - offset) return false;
    data.resize(entry->size);
    if (g_reader(offset, data.data(), data.size()) != data.size()) { data.clear(); return false; }
    return true;
}

bool boot_program(std::string &path, std::vector<std::uint8_t> &data) {
    path.clear(); data.clear();
    std::vector<std::uint8_t> cnf;
    if (!read_file("SYSTEM.CNF", 65536, cnf)) return false;
    std::istringstream input(std::string(cnf.begin(), cnf.end()));
    const auto trim = [](std::string s) {
        const auto begin = s.find_first_not_of(" \t\r\n");
        return begin == std::string::npos ? std::string{} : s.substr(begin, s.find_last_not_of(" \t\r\n") - begin + 1);
    };
    for (std::string line; std::getline(input, line);) {
        const auto equal = line.find('=');
        if (equal == std::string::npos || upper(trim(line.substr(0, equal))) != "BOOT2") continue;
        const auto target = trim(line.substr(equal + 1));
        if (upper(target).rfind("CDROM0:", 0) != 0 || !read_file(target, 32u << 20, data) || data.empty()) return false;
        path = target;
        return true;
    }
    return false;
}

std::uint32_t layer1_start() { return g_layer1; }
std::uint64_t sector_count() { return g_size / kSector; }

}
