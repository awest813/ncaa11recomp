// Offscreen output for the native 720p comparison runner.
static bool display_720p(const DisplaySource &src, std::vector<std::uint32_t> &rgba,
                         std::uint32_t &width, std::uint32_t &height) {
    constexpr std::uint32_t out_w = 1280, out_h = 720, row_bytes = out_w * 4;
    static WGPUTexture target = nullptr;
    static WGPUTextureView target_view = nullptr;
    static WGPUBuffer pixels = nullptr;
    if (!ps2::widescreen()) {
        std::fprintf(stderr, "[hd-probe] checkpoint must use widescreen presentation\n");
        return false;
    }
    if (!target) {
        g_surface_width = out_w;
        g_surface_height = out_h;
        g_surface_format = WGPUTextureFormat_RGBA8Unorm;
        make_blit();
        WGPUTextureDescriptor td = WGPU_TEXTURE_DESCRIPTOR_INIT;
        td.size = {out_w, out_h, 1};
        td.format = g_surface_format;
        td.usage = WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_CopySrc;
        target = wgpuDeviceCreateTexture(g_device, &td);
        target_view = wgpuTextureCreateView(target, nullptr);
        pixels = make_buffer(row_bytes * out_h, WGPUBufferUsage_CopyDst | WGPUBufferUsage_CopySrc);
    }
    flush_all();
    const auto current = field_base(g_field), previous = field_base(g_field + 1);
    const bool blend = src.halved && g_have_previous && g_last_width == src.width && g_last_height == src.height
                       && !std::getenv("PS2_NO_DEINTERLACE");
    const auto param = push_params({src.fbp, src.fbw, src.psm, src.dbx, src.dby, src.width, src.height,
                                      src.halved ? 1u : 0u, current});
    g_commands.push_back({kDisplay, (src.width * g_scale + 7) / 8, (src.height * g_scale + 7) / 8, param});
    const std::uint32_t blit[] = {src.width * g_scale, src.height * g_scale, current, previous,
                                 blend ? 1u : 0u, out_w, out_h, ps2::video_options()};
    wgpuQueueWriteBuffer(g_queue, g_blit_params, 0, blit, sizeof blit);
    ++g_field;
    g_have_previous = true;
    g_last_width = src.width;
    g_last_height = src.height;
    submit(target_view);

    WGPUCommandEncoder encoder = wgpuDeviceCreateCommandEncoder(g_device, nullptr);
    WGPUTexelCopyTextureInfo from = WGPU_TEXEL_COPY_TEXTURE_INFO_INIT;
    from.texture = target;
    WGPUTexelCopyBufferInfo to = WGPU_TEXEL_COPY_BUFFER_INFO_INIT;
    to.buffer = pixels;
    to.layout.bytesPerRow = row_bytes;
    to.layout.rowsPerImage = out_h;
    const WGPUExtent3D size = {out_w, out_h, 1};
    wgpuCommandEncoderCopyTextureToBuffer(encoder, &from, &to, &size);
    WGPUCommandBuffer copy = wgpuCommandEncoderFinish(encoder, nullptr);
    wgpuQueueSubmit(g_queue, 1, &copy);
    wgpuCommandBufferRelease(copy);
    wgpuCommandEncoderRelease(encoder);
    width = out_w;
    height = out_h;
    rgba.resize(static_cast<std::size_t>(width) * height);
    read_back(pixels, row_bytes * out_h, rgba.data());
    return true;
}
