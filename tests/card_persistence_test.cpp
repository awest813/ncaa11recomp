#include "iop/iop.hpp"
#include "iop/sio2.hpp"
#include "ps2/file.hpp"
#include "ps2/system.hpp"

#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <vector>

namespace {
int failures = 0;
void check(bool ok, const char *message) {
    if (!ok) { std::fprintf(stderr, "FAIL: %s\n", message); ++failures; }
}
std::vector<char> read(const std::filesystem::path &path) {
    std::ifstream in(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), {}};
}
void write_card_byte(std::uint8_t value) {
    using namespace ps2::iop::sio2;
    write(0x1F808268, 0xC);
    write(0x1F808200, 2u | (4u << 8) | (8u << 18));
    for (const auto byte : {0x81u, 0x42u, 1u, static_cast<unsigned>(value)}) write(0x1F808260, byte);
}
}

int main() {
    namespace fs = std::filesystem;
    using namespace ps2;
    const auto dir = fs::temp_directory_path() /
        ("ps2-card-test-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    fs::create_directory(dir);
    struct Cleanup { fs::path dir; ~Cleanup() { std::error_code ec; fs::remove_all(dir, ec); } } cleanup{dir};
    const auto card = dir / "card.ps2";
    std::vector<char> initial(528 * 0x4000, static_cast<char>(0xFF));
    check(write_file_atomic(card.string(), initial.data(), initial.size()), "create complete card");
    fs::create_directory(dir / "blocked");
    check(!write_file_atomic((dir / "blocked").string(), initial.data(), initial.size()), "failed replacement reports failure");
    check(fs::is_directory(dir / "blocked"), "failed replacement preserves destination");
    check(write_file_atomic((dir / "empty").string(), nullptr, 0), "empty file accepts null data");
    check(fs::file_size(dir / "empty") == 0, "empty file is complete");

    g_options.memcard_path = card.string();
    int saved = 0;
    g_options.on_memcard_saved = [&] { ++saved; };
    iop::reset();
    write_card_byte(0x42);
    iop::sio2::flush_cards();
    check(saved == 0 && read(card) == initial, "normal writes retain quiet-period debounce");
    g_options.memcard_path = (dir / "missing" / "card.ps2").string();
    iop::sio2::flush_cards(true);
    check(saved == 0 && read(card) == initial, "failed save preserves previous card and emits no saved callback");
    // A failed write must leave the data pending, so the same card can retry.
    g_options.memcard_path = card.string();
    iop::sio2::flush_cards(true);
    const auto updated = read(card);
    check(saved == 1, "pending save retries successfully");
    check(updated.size() == initial.size() && updated.front() == 0x42 && updated[1] == initial[1], "retry writes complete guest card data");
    iop::sio2::flush_cards(true);
    check(saved == 1, "successful save clears pending state");
    for (const auto &entry : fs::directory_iterator(dir))
        check(entry.path().filename().string().find(".tmp.") == std::string::npos, "staging files are cleaned up");
    g_options.on_memcard_saved = {};
    if (failures) return 1;
    std::puts("Card persistence: staged replacement, failed write, retry and forced flush passed");
}
