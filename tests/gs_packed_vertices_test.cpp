#include "gs/gif.hpp"
#include "gs/gs.hpp"

#include <algorithm>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

using namespace ps2;

int main() {
    setenv("PS2_GS", "cpu", 1);
    // Offset by one to exercise unaligned DMA input.
    std::vector<std::uint8_t> data(1);
    auto append = [&](Reg128 q) {
        const auto *bytes = reinterpret_cast<const std::uint8_t *>(&q);
        data.insert(data.end(), bytes, bytes + 16);
    };
    for (unsigned layout : {0x412u, 0x512u}) {
        Reg128 tag{};
        tag.d[0] = (3ull << 60) | (1ull << 46) | (4ull << 47) | 0x8007;
        tag.d[1] = 0xfffff000u | layout;
        append(tag);
        for (unsigned i = 0; i < 7; ++i) {
            Reg128 st{}, color{}, pos{};
            st.w[0] = 0x3e000001u + i;
            st.w[1] = 0x3f000002u + i;
            st.w[2] = 0x3f800003u + i;
            for (unsigned c = 0; c < 4; ++c) color.w[c] = 0xff00u + 20 * c + i;
            pos.w[0] = 0x12340000u + (2 + i * 2) * 16;
            pos.w[1] = 0x98760000u + (2 + (i % 2) * 5) * 16;
            pos.w[2] = 0xcd000045u + 0x110u * i;
            pos.w[3] = (17 * i << 4) | ((i % 3 == 0) << 15);
            append(st);
            append(color);
            append(pos);
        }
    }
    auto reset = [] {
        gif::render_reset();
        gs::render_reset();
        gs::write(0x0a, 0x9200000000000000ull);
        gs::write(0x4c, 1ull << 16);
        gs::write(0x40, (31ull << 16) | (31ull << 48));
    };
    struct Snapshot {
        std::array<std::uint8_t, sizeof(gs::State)> state;
        std::uint64_t primitives;
        bool busy;
        bool operator==(const Snapshot &) const = default;
    };
    auto snapshot = [] {
        Snapshot s{};
        std::memcpy(s.state.data(), &gs::g_state, s.state.size());
        s.primitives = gs::primitives_drawn();
        s.busy = gif::busy(1);
        return s;
    };
    const unsigned words = (data.size() - 1) / 16;
    std::vector<Snapshot> expected;
    reset();
    expected.push_back(snapshot());
    for (unsigned i = 0; i < words; ++i) {
        gif::render(1, data.data() + 1 + 16 * i, 1);
        expected.push_back(snapshot());
    }
    const std::vector<std::uint8_t> pixels(gs::memory(), gs::memory() + gs::kMemorySize);
    if (!expected.back().primitives || std::none_of(pixels.begin(), pixels.end(), [](auto b) { return b != 0; })) return 1;
    for (unsigned split = 0; split <= words; ++split) {
        reset();
        gif::render(1, data.data() + 1, split);
        if (!(snapshot() == expected[split])) {
            std::fprintf(stderr, "GS state differs after %u quadwords\n", split);
            return 1;
        }
        gif::render(1, data.data() + 1 + 16 * split, words - split);
        if (!(snapshot() == expected.back()) || std::memcmp(pixels.data(), gs::memory(), pixels.size())) {
            std::fprintf(stderr, "GS state or VRAM differs at split %u\n", split);
            return 1;
        }
    }
}
