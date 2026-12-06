# Shared CMake options for the native and web NCAA Football 11 builds.
ncaa11_runtime_options() {
    local build_dir=$1 elf=$2 vu0_header=""
    if [ "${PS2_NCAA11_VU0_AOT:-1}" = 1 ]; then
        mkdir -p "$build_dir"
        vu0_header=$(python3 "$(dirname "${BASH_SOURCE[0]}")/compile_vu0.py" \
            "$build_dir/ncaa11-vu0.inc" --ncaa11-elf "$elf" --skip-unknown-elf) || return 1
    fi
    game_options=("-DPS2_VU0_AOT_HEADER=$vu0_header" "-DPS2_IOP_MIXER=${PS2_NCAA11_IOP_MIXER:-ON}")
}
