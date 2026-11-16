// Standalone independent fixture producer. Compile against pinned PCSX2 v2.8.2
// GSLocalMemory.h and link its unmodified GSTables.cpp object, never this runtime.
#include "GS/GSLocalMemory.h"
#include <cstdio>
int main() {
    const unsigned psms[] = {0,2,10,19,20,48,50,58};
    const unsigned bases[] = {0,1,31,0x2eed,0x3fff};
    const unsigned widths[] = {0,1,2,10};
    const unsigned xs[] = {0,7,31,63,64,127,128,255};
    const unsigned ys[] = {0,31,63,64,127,128,255,256};
    std::puts("// Actual PCSX2 v2.8.2 GSLocalMemory addresses, in format-sized units.\nconstexpr AddressGroup kAddressGroups[] = {");
    for (unsigned p : psms) for (unsigned bp : bases) for (unsigned bw : widths) {
        std::printf("    {%u, %u, %u, {",p,bp,bw);
        for (int y : ys) for (int x : xs) {
            unsigned a=0;
            switch(p) {
            case 0:a=GSLocalMemory::PixelAddress32(x,y,bp,bw);break;
            case 2:a=GSLocalMemory::PixelAddress16(x,y,bp,bw);break;
            case 10:a=GSLocalMemory::PixelAddress16S(x,y,bp,bw);break;
            case 19:a=GSLocalMemory::PixelAddress8(x,y,bp,bw);break;
            case 20:a=GSLocalMemory::PixelAddress4(x,y,bp,bw);break;
            case 48:a=GSLocalMemory::PixelAddress32Z(x,y,bp,bw);break;
            case 50:a=GSLocalMemory::PixelAddress16Z(x,y,bp,bw);break;
            case 58:a=GSLocalMemory::PixelAddress16SZ(x,y,bp,bw);break;
            }
            std::printf("0x%Xu,", a);
        }
        std::puts("}},");
    }
    std::puts("};");
}
