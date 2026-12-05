cmake_minimum_required(VERSION 3.20)
project(ps2-web-recomp CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set(PS2_GENERATED "" CACHE PATH "Folder with the C++ generated for a game")

if(EMSCRIPTEN)
    add_compile_options(-msimd128 -mtail-call -fwasm-exceptions -sWASM_LEGACY_EXCEPTIONS=0 -pthread)
    add_link_options(-msimd128 -mtail-call -fwasm-exceptions -sWASM_LEGACY_EXCEPTIONS=0 -pthread)
endif()

if(NOT EMSCRIPTEN)
    find_package(Threads REQUIRED)
    add_executable(eerecomp
        recomp/main.cpp
        recomp/r5900.cpp
        recomp/elf.cpp
        recomp/analysis.cpp
        recomp/codegen.cpp
        recomp/snr2.cpp)
    target_compile_options(eerecomp PRIVATE -Wall -Wextra)

    add_executable(eetemplates recomp/templates.cpp)
    target_compile_options(eetemplates PRIVATE -Wall -Wextra)

    find_package(ZLIB)
    if(ZLIB_FOUND)
        add_executable(mgs_stages recomp/mgs_stages.cpp)
        target_link_libraries(mgs_stages PRIVATE ZLIB::ZLIB)
    endif()

    add_executable(vujit_dump recomp/vujit_dump.cpp runtime/src/vu_jit.cpp)
    target_include_directories(vujit_dump PRIVATE runtime/include runtime/src)
    add_executable(vurecomp recomp/vurecomp.cpp)
    target_include_directories(vurecomp PRIVATE runtime/include)
    target_compile_options(vurecomp PRIVATE -Wall -Wextra)
endif()

add_library(ps2runtime STATIC
    runtime/src/memory.cpp
    runtime/src/dispatch.cpp
    runtime/src/interp.cpp
    recomp/r5900.cpp
    runtime/src/system.cpp
    runtime/src/kernel.cpp
    runtime/src/hw.cpp
    runtime/src/cop.cpp
    runtime/src/disc.cpp
    runtime/src/dmac.cpp
    runtime/src/vif.cpp
    runtime/src/vu_micro.cpp
    runtime/src/vu_jit.cpp
    runtime/src/vu_jit_web.cpp
    runtime/src/ipu/ipu.cpp
    runtime/src/gs/gs.cpp
    runtime/src/gs/gif.cpp
    runtime/src/gs/queue.cpp
    runtime/src/gs/raster.cpp
    runtime/src/iop/cpu.cpp
    runtime/src/iop/kernel.cpp
    runtime/src/iop/libs.cpp
    runtime/src/iop/hw.cpp
    runtime/src/iop/spu2.cpp
    runtime/src/iop/sio2.cpp
    runtime/src/iop/io.cpp
    runtime/src/iop/cdvd.cpp
    runtime/src/iop/sif.cpp
    runtime/src/iop/cdvdfsv.cpp)
target_include_directories(ps2runtime PUBLIC runtime/include)
target_include_directories(ps2runtime PRIVATE recomp)
target_compile_options(ps2runtime PRIVATE -Wall -Wextra)

set(PS2_WGPU_DIR "${CMAKE_SOURCE_DIR}/third_party/wgpu-native" CACHE PATH "wgpu-native release folder")
if(EMSCRIPTEN OR EXISTS "${PS2_WGPU_DIR}/lib/libwgpu_native.a")
    set(PS2_GS_WGSL "${CMAKE_BINARY_DIR}/gs_wgsl.cpp")
    add_custom_command(OUTPUT "${PS2_GS_WGSL}"
        COMMAND ${CMAKE_COMMAND} -DSRC=${CMAKE_SOURCE_DIR}/runtime/src/gs/gpu/gs.wgsl -DOUT=${PS2_GS_WGSL} -DNAME=kGsShader -P ${CMAKE_SOURCE_DIR}/cmake/embed.cmake
        DEPENDS runtime/src/gs/gpu/gs.wgsl cmake/embed.cmake)
    set(PS2_BLIT_WGSL "${CMAKE_BINARY_DIR}/blit_wgsl.cpp")
    add_custom_command(OUTPUT "${PS2_BLIT_WGSL}"
        COMMAND ${CMAKE_COMMAND} -DSRC=${CMAKE_SOURCE_DIR}/runtime/src/gs/gpu/blit.wgsl -DOUT=${PS2_BLIT_WGSL} -DNAME=kBlitShader -P ${CMAKE_SOURCE_DIR}/cmake/embed.cmake
        DEPENDS runtime/src/gs/gpu/blit.wgsl cmake/embed.cmake)
    target_sources(ps2runtime PRIVATE runtime/src/gs/gpu/gpu.cpp "${PS2_GS_WGSL}" "${PS2_BLIT_WGSL}")
    target_compile_definitions(ps2runtime PUBLIC PS2_GPU)
    set(PS2_ISO_UI_RECORDS "${CMAKE_BINARY_DIR}/iso_ui_records.inc")
    add_custom_command(OUTPUT "${PS2_ISO_UI_RECORDS}"
        COMMAND ${CMAKE_COMMAND} "-DSHELL_SOURCE=${CMAKE_SOURCE_DIR}/web/shell.html" "-DOUT=${PS2_ISO_UI_RECORDS}"
            -P ${CMAKE_SOURCE_DIR}/cmake/iso_ui_records.cmake
        DEPENDS web/shell.html cmake/iso_ui_records.cmake
        VERBATIM)
    target_sources(ps2runtime PRIVATE runtime/src/gs/iso_ui.cpp "${PS2_ISO_UI_RECORDS}")
    target_include_directories(ps2runtime PRIVATE "${CMAKE_BINARY_DIR}")
    if(EMSCRIPTEN)
        target_compile_options(ps2runtime PUBLIC --use-port=emdawnwebgpu)
        target_link_options(ps2runtime PUBLIC --use-port=emdawnwebgpu)
    else()
        target_include_directories(ps2runtime PRIVATE "${PS2_WGPU_DIR}/include")
        target_link_libraries(ps2runtime PUBLIC "${PS2_WGPU_DIR}/lib/libwgpu_native.a" dl pthread m)
        if(APPLE)
            target_link_libraries(ps2runtime PUBLIC "-framework Metal" "-framework QuartzCore" "-framework Foundation" "-framework CoreFoundation" "-framework IOKit" "-framework IOSurface" objc)
        endif()
    endif()
endif()

option(PS2_BUILD_TESTS "Build native synthetic runtime tests (no game data required)" OFF)
if(PS2_BUILD_TESTS AND NOT EMSCRIPTEN)
    enable_testing()
    find_package(SDL2 QUIET)
    if(SDL2_FOUND)
        add_executable(desktop_input_test tests/desktop_input_test.cpp)
        target_include_directories(desktop_input_test PRIVATE host runtime/src)
        target_link_libraries(desktop_input_test PRIVATE ps2runtime SDL2::SDL2)
        add_test(NAME desktop_input COMMAND desktop_input_test)
    endif()
    foreach(name IN ITEMS disc_boot sif_scratchpad sif_manual_rpc sio2_input scripted_input frame_counter video_cadence snapshot_pairing code_templates gs_queue gs_perspective gs_bilinear gs_coordinates gs_fog gs_depth_interpolation gs_clut gs_dither gs_stq_precision gs_mipmap gs_texfunc gs_address spu2_mix spu2_envelope spu2_envelope_clock spu2_gaussian spu2_routing spu2_sweep spu2_fifo spu2_reverb spu2_modulation spu2_sample_state spu2_dma_lifecycle gs_readback kernel_exit_delete_thread gt3_initialization gt3_state card_persistence)
        add_executable(${name}_test tests/${name}_test.cpp)
        target_include_directories(${name}_test PRIVATE runtime/src)
        target_link_libraries(${name}_test PRIVATE ps2runtime)
        add_test(NAME ${name} COMMAND ${name}_test)
    endforeach()
    if(ZLIB_FOUND)
        add_executable(spu2_legacy_audio_test tests/spu2_legacy_audio_test.cpp)
        target_include_directories(spu2_legacy_audio_test PRIVATE runtime/src)
        target_compile_definitions(spu2_legacy_audio_test PRIVATE PS2_FIXTURE_DIR="${CMAKE_SOURCE_DIR}/tests/fixtures")
        target_link_libraries(spu2_legacy_audio_test PRIVATE ps2runtime ZLIB::ZLIB)
        add_test(NAME spu2_legacy_audio COMMAND spu2_legacy_audio_test)
    endif()
    add_test(NAME video_cadence_pal COMMAND video_cadence_test --pal)
    set_tests_properties(gs_readback PROPERTIES TIMEOUT 15)
    set_tests_properties(scripted_input PROPERTIES TIMEOUT 15)
    set_tests_properties(gs_queue PROPERTIES TIMEOUT 30)
    target_link_libraries(gs_queue_test PRIVATE Threads::Threads)
    find_package(Python3 COMPONENTS Interpreter QUIET)
    if(Python3_Interpreter_FOUND)
        add_executable(spu2_sample_clock_test tests/reference/spu2_pcm_native.cpp)
        target_include_directories(spu2_sample_clock_test PRIVATE runtime/src)
        target_link_libraries(spu2_sample_clock_test PRIVATE ps2runtime)
        add_test(NAME spu2_sample_clock COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/spu2_sample_clock_test.py" --runner $<TARGET_FILE:spu2_sample_clock_test> --fixture "${CMAKE_SOURCE_DIR}/tests/fixtures/spu2-pcm-reference.json")
        add_executable(spu2_adma_reference_test tests/reference/spu2_adma_native.cpp)
        target_include_directories(spu2_adma_reference_test PRIVATE runtime/src)
        target_link_libraries(spu2_adma_reference_test PRIVATE ps2runtime)
        add_test(NAME spu2_adma_reference COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/spu2_adma_reference_test.py" --runner $<TARGET_FILE:spu2_adma_reference_test> --fixture "${CMAKE_SOURCE_DIR}/tests/fixtures/spu2-adma-reference.json")
        add_test(NAME spu2_dma_legacy COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/spu2_dma_legacy_test.py" --runner $<TARGET_FILE:spu2_dma_lifecycle_test> --fixture "${CMAKE_SOURCE_DIR}/tests/fixtures/spu2-dma-legacy.json")
        add_executable(spu2_status_reference_test tests/reference/spu2_status_native.cpp)
        target_include_directories(spu2_status_reference_test PRIVATE runtime/src)
        target_link_libraries(spu2_status_reference_test PRIVATE ps2runtime)
        add_test(NAME spu2_status_reference COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/spu2_status_reference_test.py" --runner $<TARGET_FILE:spu2_status_reference_test> --fixture "${CMAKE_SOURCE_DIR}/tests/fixtures/spu2-status-reference.json")
        add_executable(runtime_exit_test tests/runtime_exit_test.cpp)
        target_link_libraries(runtime_exit_test PRIVATE ps2runtime)
        add_test(NAME runtime_exit COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/runtime_exit_test.py" --runner $<TARGET_FILE:runtime_exit_test>)
        add_test(NAME video_cadence_reload COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/video_cadence_reload.py" --runner $<TARGET_FILE:video_cadence_test>)
        add_test(NAME ncaa_asset_audit COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/ncaa_asset_audit_test.py")
        add_test(NAME web_package COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/web_package_test.py")
        add_test(NAME gt3_core COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/gt3_core_test.py")
        add_test(NAME code_windows COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/code_windows_test.py")
        add_test(NAME ncaa_reader_templates COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/ncaa_reader_templates_test.py" --builder $<TARGET_FILE:eetemplates>)
        foreach(name IN ITEMS analysis_tailcall elf_bss elf_text_ranges codegen_fallthrough template_search)
            add_test(NAME ${name} COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tests/${name}.py"
                --recompiler $<TARGET_FILE:eerecomp>)
        endforeach()
    endif()
    find_program(PS2_NODE_EXECUTABLE NAMES node HINTS "${CMAKE_SOURCE_DIR}/tools/bin")
    if(PS2_NODE_EXECUTABLE)
        add_test(NAME web_audio COMMAND "${PS2_NODE_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/scripts/test_web_audio.mjs")
        add_test(NAME web_input COMMAND "${PS2_NODE_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/scripts/test_web_input.mjs")
        add_test(NAME web_card COMMAND "${PS2_NODE_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/scripts/test_web_card.mjs")
        add_test(NAME web_launcher COMMAND "${PS2_NODE_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/scripts/test_web_launcher.mjs")
        add_test(NAME web_runtime COMMAND "${PS2_NODE_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/scripts/test_web_runtime.mjs")
        add_test(NAME web_state COMMAND "${PS2_NODE_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/scripts/test_web_state.mjs")
    endif()
    if(EXISTS "${PS2_WGPU_DIR}/lib/libwgpu_native.a")
        add_test(NAME gs_address_gpu COMMAND gs_address_test --gpu)
        set_tests_properties(gs_address_gpu PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 90)
        add_test(NAME gs_address_gpu_direct COMMAND gs_address_test --gpu)
        set_tests_properties(gs_address_gpu_direct PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 90 ENVIRONMENT "PS2_DECODE=0")
        add_test(NAME gs_texfunc_gpu COMMAND gs_texfunc_test --gpu)
        set_tests_properties(gs_texfunc_gpu PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 60)
        add_test(NAME gs_mipmap_gpu COMMAND gs_mipmap_test --gpu)
        set_tests_properties(gs_mipmap_gpu PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 60)
        add_test(NAME gs_mipmap_gpu_direct COMMAND gs_mipmap_test --gpu)
        set_tests_properties(gs_mipmap_gpu_direct PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 60 ENVIRONMENT "PS2_DECODE=0")
        add_test(NAME gs_stq_precision_gpu COMMAND gs_stq_precision_test --gpu)
        set_tests_properties(gs_stq_precision_gpu PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 60)
        add_test(NAME gs_depth_interpolation_gpu COMMAND gs_depth_interpolation_test --gpu)
        set_tests_properties(gs_depth_interpolation_gpu PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 60)
        add_test(NAME gs_clut_gpu COMMAND gs_clut_test --gpu)
        set_tests_properties(gs_clut_gpu PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 60)
        add_test(NAME gs_dither_gpu COMMAND gs_dither_test --gpu)
        set_tests_properties(gs_dither_gpu PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 60)
        add_test(NAME gs_perspective_gpu COMMAND gs_perspective_test --gpu)
        set_tests_properties(gs_perspective_gpu PROPERTIES SKIP_RETURN_CODE 77)
        add_test(NAME gs_bilinear_gpu COMMAND gs_bilinear_test --gpu)
        set_tests_properties(gs_bilinear_gpu PROPERTIES SKIP_RETURN_CODE 77)
        add_test(NAME gs_bilinear_direct_gpu COMMAND gs_bilinear_test --gpu)
        set_tests_properties(gs_bilinear_direct_gpu PROPERTIES SKIP_RETURN_CODE 77 ENVIRONMENT "PS2_DECODE=0")
        add_test(NAME gs_coordinates_gpu COMMAND gs_coordinates_test --gpu)
        set_tests_properties(gs_coordinates_gpu PROPERTIES SKIP_RETURN_CODE 77)
        add_test(NAME gs_coordinates_direct_gpu COMMAND gs_coordinates_test --gpu)
        set_tests_properties(gs_coordinates_direct_gpu PROPERTIES SKIP_RETURN_CODE 77 ENVIRONMENT "PS2_DECODE=0")
        add_test(NAME gs_fog_gpu COMMAND gs_fog_test --gpu)
        set_tests_properties(gs_fog_gpu PROPERTIES SKIP_RETURN_CODE 77)
        foreach(primitive IN ITEMS sprite line)
            add_executable(gs_${primitive}_coverage_test tests/gs_${primitive}_coverage_test.cpp)
            target_include_directories(gs_${primitive}_coverage_test PRIVATE runtime/src)
            target_link_libraries(gs_${primitive}_coverage_test PRIVATE ps2runtime)
            foreach(scale IN ITEMS 1 2 3)
                add_test(NAME gs_${primitive}_coverage_gpu_${scale}x COMMAND gs_${primitive}_coverage_test)
                set_tests_properties(gs_${primitive}_coverage_gpu_${scale}x PROPERTIES SKIP_RETURN_CODE 77 ENVIRONMENT "PS2_SCALE=${scale}")
            endforeach()
        endforeach()
        add_executable(gs_hd_match_test tests/gs_hd_match_test.cpp)
        target_include_directories(gs_hd_match_test PRIVATE runtime/src)
        target_link_libraries(gs_hd_match_test PRIVATE ps2runtime)
        foreach(lanes IN ITEMS 64 128 256)
            add_test(NAME gs_hd_match_gpu_${lanes} COMMAND gs_hd_match_test)
            set_tests_properties(gs_hd_match_gpu_${lanes} PROPERTIES SKIP_RETURN_CODE 77
                ENVIRONMENT "PS2_SCALE=2;PS2_DECODE_THREADS=${lanes}")
        endforeach()
        foreach(bits IN ITEMS 4 8)
            add_test(NAME gs_hd_match_gpu_tiled_${bits} COMMAND gs_hd_match_test)
            set_tests_properties(gs_hd_match_gpu_tiled_${bits} PROPERTIES SKIP_RETURN_CODE 77
                ENVIRONMENT "PS2_SCALE=2;PS2_TEST_TILED_ART=${bits}")
        endforeach()
        add_executable(gs_rejection_test tests/gs_rejection_test.cpp)
        target_include_directories(gs_rejection_test PRIVATE runtime/src)
        target_link_libraries(gs_rejection_test PRIVATE ps2runtime)
        add_test(NAME gs_rejection COMMAND gs_rejection_test)
        set_tests_properties(gs_rejection PROPERTIES SKIP_RETURN_CODE 77)
        add_executable(gs_texture_test tests/gs_texture_test.cpp)
        target_include_directories(gs_texture_test PRIVATE runtime/src)
        target_link_libraries(gs_texture_test PRIVATE ps2runtime)
        add_test(NAME gs_texture COMMAND gs_texture_test)
        set_tests_properties(gs_texture PROPERTIES SKIP_RETURN_CODE 77)
    endif()
endif()

if(PS2_GENERATED)
    file(GLOB PS2_UNITS CONFIGURE_DEPENDS "${PS2_GENERATED}/*.cpp")
    add_library(ps2game STATIC ${PS2_UNITS})
    target_include_directories(ps2game PRIVATE "${PS2_GENERATED}")
    target_link_libraries(ps2game PUBLIC ps2runtime)
    target_compile_options(ps2game PRIVATE -Wno-unused-label -Wno-unused-variable)
    set(PS2_GAME_FLAGS "" CACHE STRING "Extra compiler flags for the translated game code, e.g. -O1 for a faster build")
    separate_arguments(PS2_GAME_FLAGS_LIST NATIVE_COMMAND "${PS2_GAME_FLAGS}")
    target_compile_options(ps2game PRIVATE ${PS2_GAME_FLAGS_LIST})

    if(EMSCRIPTEN)
        set(PS2_WEB_ELF "" CACHE FILEPATH "Game executable preloaded as /game/core.elf")
        set(PS2_WEB_BOOT_FILE "" CACHE FILEPATH "Text file holding the argv[0] the game sees, preloaded as /game/boot.txt")
        set(PS2_WEB_PATCHES "" CACHE FILEPATH "Patch list the runtime writes into memory, preloaded as /game/patches.txt")
        set(PS2_WEB_BUILD_FILE "" CACHE FILEPATH "ISO-only build metadata; replaces the preloaded game ELF")
        add_executable(ps2web host/web.cpp)
        if(PS2_WEB_BOOT_FILE)
            target_link_options(ps2web PRIVATE "SHELL:--preload-file \"${PS2_WEB_BOOT_FILE}@/game/boot.txt\"")
        endif()
        if(PS2_WEB_PATCHES)
            target_link_options(ps2web PRIVATE "SHELL:--preload-file \"${PS2_WEB_PATCHES}@/game/patches.txt\"")
        endif()
        if(PS2_WEB_BUILD_FILE)
            target_link_options(ps2web PRIVATE "SHELL:--preload-file \"${PS2_WEB_BUILD_FILE}@/game/build.json\"")
            set_property(TARGET ps2web APPEND PROPERTY LINK_DEPENDS "${PS2_WEB_BUILD_FILE}")
        else()
            target_link_options(ps2web PRIVATE "SHELL:--preload-file \"${PS2_WEB_ELF}@/game/core.elf\"")
        endif()
        target_link_libraries(ps2web PRIVATE ps2game ps2runtime)
        target_link_options(ps2web PRIVATE --profiling-funcs -sJSPI -sALLOW_MEMORY_GROWTH=1 -sINITIAL_MEMORY=268435456 -sPTHREAD_POOL_SIZE=2 -sALLOW_TABLE_GROWTH=1 -lidbfs.js -sSTACK_SIZE=16777216 -sENVIRONMENT=web
            -sEXPORTED_FUNCTIONS=_main,_ps2web_pad,_ps2web_pad_connected,_ps2web_resize,_ps2web_pause,_ps2web_is_paused,_ps2web_gpu_ms,_ps2web_frames,_ps2web_primitives,_ps2web_audio_ring,_ps2web_audio_queued_ms,_ps2web_idle_ms,_ps2web_vu_interpreted,_ps2web_quick_state,_ps2web_video_options,_ps2web_stream
            -sEXPORTED_RUNTIME_METHODS=callMain,addRunDependency,removeRunDependency,HEAPU8,ENV
            --shell-file ${CMAKE_SOURCE_DIR}/web/shell.html)
        set_target_properties(ps2web PROPERTIES SUFFIX ".html")
        set_property(TARGET ps2web APPEND PROPERTY LINK_DEPENDS ${CMAKE_SOURCE_DIR}/web/shell.html)
        return()
    endif()

    add_executable(ps2run host/main.cpp)
    target_link_libraries(ps2run PRIVATE ps2game ps2runtime)
    add_executable(ps2threadprobe EXCLUDE_FROM_ALL host/thread_probe.cpp)
    target_include_directories(ps2threadprobe PRIVATE runtime/src)
    target_link_libraries(ps2threadprobe PRIVATE ps2game ps2runtime Threads::Threads)
    if(CMAKE_SYSTEM_NAME STREQUAL "Linux" AND CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64|AMD64")
        target_sources(ps2run PRIVATE host/profile.cpp)
        target_compile_definitions(ps2run PRIVATE PS2_PROFILE)
    endif()
    find_package(SDL2 QUIET)
    if(SDL2_FOUND AND NOT EMSCRIPTEN)
        message(STATUS "Native player: SDL window, input and audio enabled")
        target_sources(ps2run PRIVATE host/window.cpp)
        target_compile_definitions(ps2run PRIVATE PS2_WINDOW)
        target_link_libraries(ps2run PRIVATE SDL2::SDL2)
    else()
        message(STATUS "Native runner is headless; install SDL2 or set SDL2_DIR to enable the desktop frontend")
    endif()
endif()
