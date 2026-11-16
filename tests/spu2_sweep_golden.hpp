// Golden scheduled PCM checksums, generated with independent integer convolution/gain
// and constant-rate event schedules. No production sweep or mixer helper is used.
// PS2 sweep behavior reference: PCSX2 SPU2/ADSR.cpp; hardware register meanings:
// PS2SDK spu2regs.h and PSX-SPX. This is proxy conformance, not a PS2 capture.
constexpr SweepCase kCases[] = {
    {"linear up", 4096, 0x802C, 4544, {0xE9964326, 0x1AF9A70C, 0xA871F505, 0x8F1DAAEC}},
    {"linear down", 4096, 0xA02C, 3584, {0xBF672492, 0xCA52B4D7, 0xA693077C, 0xE7A63AD9}},
    {"negative up crosses zero", 32, 0x902C, -416, {0xF4DA3D98, 0x55B475A8, 0x5BF66413, 0x805B9AF5}},
    {"negative down", -4096, 0xB02C, -3584, {0x149817A0, 0x149817A0, 0x149817A0, 0x149817A0}},
    {"positive up from negative", -8192, 0x802C, -7744, {0x23D97F98, 0x23D97F98, 0x39E52D06, 0x39E52D06}},
    {"positive down from negative", -8192, 0xA02C, 0, {0x0D968558, 0x0D968558, 0x0D968558, 0x0D968558}},
    {"negative down from positive", 4096, 0xB02C, 0, {0x0D968558, 0x0D968558, 0x0D968558, 0x0D968558}},
    {"exponential down", 4096, 0xE02C, 4032, {0xF4613F83, 0x27CABC6C, 0x47360466, 0xE2AAB3DA}},
    {"fast exponential down", 32766, 0xE000, 0, {0x1FC69141, 0x622B7127, 0x71EDED40, 0xD9F511C2}},
    {"exponential threshold", 24560, 0xC02C, 24686, {0xC57FCECF, 0x80DC0C08, 0xB9CE2D79, 0x17780FF2}},
    {"fast exponential up", 26000, 0xC014, 32767, {0xABF36994, 0x9BEBAF93, 0xB3A95A64, 0x83B19C63}},
    {"negative exponential up", -4096, 0xD02C, -4544, {0xE584FBDC, 0xE584FBDC, 0x7C238795, 0x7C238795}},
    {"exponential down ignores phase", 4096, 0xF02C, 4032, {0xF4613F83, 0x27CABC6C, 0x47360466, 0xE2AAB3DA}},
    {"slow linear up", 4096, 0x8034, 4208, {0xF1F1D443, 0x1A5C21FD, 0x5CF3A9E7, 0xC47E7FD4}},
    {"frozen", 1234, 0x807F, 1234, {0xF0946948, 0x5D3D2355, 0x01DD6607, 0xAC742C1A}},
    {"frozen inverted", 4096, 0x907F, 4096, {0x8047B5CD, 0xCA629CAC, 0x710EBA82, 0x3B2B93E3}},
    {"negative saturation", -32760, 0x902C, -32768, {0x589B0C28, 0x589B0C28, 0xA9D20367, 0xA9D20367}},
    {"positive saturation", 32760, 0x802C, 32767, {0x630F36C1, 0x5AEC2E1E, 0x630F36C1, 0x5AEC2E1E}},
};
