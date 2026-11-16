// Rational 8.7 interpolation anchors independently replayed in PCSX2 v2.8.2.
constexpr std::uint32_t kExpected[2][2][4][2] = {
    {
        {{0x40EE2380u, 0x80EE2380u}, {0x40FFFFFFu, 0xFFFFFFFFu}, {0x40FF63C0u, 0xFFFF63C0u}, {0x40FF63C0u, 0xFFFF63C0u}},
        {{0x40EE2380u, 0x40EE2380u}, {0x40FFFFFFu, 0x80FFFFFFu}, {0x40FF63C0u, 0xC0FF63C0u}, {0x40FF63C0u, 0x80FF63C0u}},
    },
    {
        {{0x42EB2983u, 0x83EB2983u}, {0x42FFFFFFu, 0xFFFFFFFFu}, {0x42FF6BC5u, 0xFFFF6BC5u}, {0x42FF6BC5u, 0xFFFF6BC5u}},
        {{0x42EB2983u, 0x42EB2983u}, {0x42FFFFFFu, 0x80FFFFFFu}, {0x42FF6BC5u, 0xC2FF6BC5u}, {0x42FF6BC5u, 0x80FF6BC5u}},
    },
};
