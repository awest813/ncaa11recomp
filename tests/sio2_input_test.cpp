#include "iop/sio2.hpp"
#include "ps2/state.hpp"

#include <atomic>
#include <cstdio>
#include <cstring>
#include <thread>
#include <vector>

namespace {
int failures = 0;
void check(bool ok, const char *message) {
    if (!ok) { std::fprintf(stderr, "FAIL: %s\n", message); ++failures; }
}
struct Memory : ps2::state::Stream {
    std::vector<unsigned char> data;
    std::size_t cursor = 0;
    explicit Memory(bool save) : Stream(save) { set_version(7); }
    void bytes(void *value, std::size_t size) override {
        if (saving()) {
            auto *p = static_cast<unsigned char *>(value);
            data.insert(data.end(), p, p + size);
        } else {
            if (cursor + size > data.size()) throw std::runtime_error("short test state");
            std::memcpy(value, data.data() + cursor, size);
            cursor += size;
        }
    }
};
std::vector<unsigned char> request(int port, std::initializer_list<unsigned> bytes, unsigned size = 9) {
    using namespace ps2::iop::sio2;
    write(0x1F808268, 0xC);
    write(0x1F808200, port | (bytes.size() << 8) | (size << 18));
    for (auto b : bytes) write(0x1F808260, b);
    std::vector<unsigned char> result(size);
    for (auto &b : result) b = read(0x1F808264);
    return result;
}
}

int main() {
    using namespace ps2::iop::sio2;
    reset();
    request(0, {1, 0x43, 0, 1, 0});
    request(0, {1, 0x44, 0, 1, 3});
    request(0, {1, 0x43, 0, 0, 0});
    set_buttons(0, 1u << 14);
    for (int a = 0; a < 4; ++a) set_axis(0, a, 10 + a);
    auto reply = request(0, {1, 0x42, 0, 0, 0});
    check(reply[1] == 0x73 && reply[3] == 0xFF && reply[4] == 0xBF, "analog pad returns host buttons");
    check(reply[5] == 10 && reply[8] == 13, "analog pad returns both host sticks");
    // Empty FIFO snapshot uses the existing v7 120-byte prefix and 14-byte Pad.
    Memory saved(true);
    state(saved);
    check(saved.data.size() == 189, "version-7 SIO2 section retains its byte size");
    check(saved.data[122] == 0 && saved.data[123] == 0x40 && saved.data[124] == 10 && saved.data[127] == 13,
          "version-7 button and axis offsets are unchanged");
    set_connected(0, false);
    set_connected(1, true);
    set_buttons(0, 0);
    Memory loaded(false); loaded.data = saved.data;
    state(loaded);
    check(request(0, {1, 0x42, 0})[1] == 0xFF, "loading does not reconnect an unplugged controller");
    check(request(1, {1, 0x42, 0})[1] == 0x41, "loading preserves a newly connected second controller");
    set_connected(0, true);
    reply = request(0, {1, 0x42, 0});
    check(reply[4] == 0xBF && reply[8] == 13, "loading restores saved buttons and sticks");
    request(0, {1, 0x4F, 0, 0xFF, 0xFF, 3});
    set_pressure(0, 14, 137);
    reply = request(0, {1, 0x42, 0}, 21);
    check(reply[1] == 0x79 && reply[15] == 137 && reply[14] == 0,
          "pressure replies preserve host intensity only for pressed buttons");

    request(0, {1, 0x4D, 0, 0xFF, 1, 0, 0xFF, 0xFF, 0xFF});
    request(1, {1, 0x4D, 0, 0, 1, 0xFF, 0xFF, 0xFF, 0xFF});
    request(0, {1, 0x42, 0, 0x55, 0x90, 3});
    request(1, {1, 0x42, 0, 0, 0x53});
    check(rumble(0) == 0x9001 && rumble(1) == 0x5300,
          "guest motor commands retain their configured positions and separate pads");
    request(0, {1, 0x42, 0, 0xFF, 0, 0});
    check(rumble(0) == 0 && rumble(1) == 0x5300, "stopping one pad preserves the other motor state");
    Memory rumbling(true); state(rumbling);
    Memory restored(false); restored.data = rumbling.data;
    state(restored);
    check(rumble(0) == 0 && rumble(1) == 0, "loading a snapshot clears active motors");

    std::atomic<bool> stop{false};
    std::thread host([&] {
        unsigned value = 0;
        while (!stop.load()) {
            set_buttons(0, ++value);
            for (int a = 0; a < 4; ++a) set_axis(0, a, value + a);
            set_pressure(0, 14, value);
            set_connected(1, value & 1);
        }
    });
    for (int i = 0; i < 2000; ++i) {
        request(0, {1, 0x42, 0});
        Memory snapshot(true); state(snapshot);
        Memory restore(false); restore.data = snapshot.data; state(restore);
        if (i % 100 == 0) reset();
    }
    stop.store(true);
    host.join();
    if (failures) return 1;
    std::puts("SIO2 input, vibration, v7 snapshot layout, connection restore and concurrent host updates passed");
}
