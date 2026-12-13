#pragma once

#include <cstdint>

namespace ps2::gs::gpu {

// One timestamp query can be outstanding at a time. Charge a measured
// pass when it resolves and use a recent estimate for intervening passes.
// Repricing all past passes on each sample can make the clock run backwards
// when gameplay changes to a lighter scene.
class PassTimer {
    struct Estimate {
        double ns = 0;
        bool valid = false;
    };
    Estimate estimates[2]{};
    bool pending_display = false;
    double total_ns = 0;
public:
    void submit(bool display, bool measured) {
        if (measured) pending_display = display;
        else total_ns += estimates[display].ns;
    }

    void resolve(std::uint64_t start, std::uint64_t end) {
        if (end < start) return;
        const double elapsed = static_cast<double>(end - start);
        auto &estimate = estimates[pending_display];
        estimate.ns = estimate.valid ? estimate.ns + (elapsed - estimate.ns) / 8 : elapsed;
        estimate.valid = true;
        total_ns += elapsed;
    }

    double milliseconds() const { return total_ns / 1e6; }
};

} // namespace ps2::gs::gpu
