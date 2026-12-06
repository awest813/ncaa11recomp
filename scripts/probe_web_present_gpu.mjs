// Inject into an isolated launcher page before starting a replay. Resolve all
// timestamps once, after the measured interval, to avoid per-field readbacks.
export function measureCanvasPass(canvas, inWindow, fieldCount, interval = 16) {
  const textures = new WeakSet();
  const views = new WeakSet();
  const acquire = GPUCanvasContext.prototype.getCurrentTexture;
  const configure = GPUCanvasContext.prototype.configure;
  const createView = GPUTexture.prototype.createView;
  const beginPass = GPUCommandEncoder.prototype.beginRenderPass;
  const capacity = Math.ceil(fieldCount / interval);
  let device, queries, count = 0, eligible = 0;

  GPUCanvasContext.prototype.configure = function(options) {
    const result = configure.call(this, options);
    if (this.canvas === canvas && options.device !== device) {
      queries?.destroy();
      queries = undefined;
      count = eligible = 0;
      device = options.device;
      if (device.features.has('timestamp-query')) {
        queries = device.createQuerySet({type: 'timestamp', count: capacity * 2});
      }
    }
    return result;
  };
  GPUCanvasContext.prototype.getCurrentTexture = function() {
    const texture = acquire.call(this);
    if (this.canvas === canvas) textures.add(texture);
    return texture;
  };
  GPUTexture.prototype.createView = function(...args) {
    const view = createView.apply(this, args);
    if (textures.has(this)) views.add(view);
    return view;
  };
  GPUCommandEncoder.prototype.beginRenderPass = function(descriptor) {
    if (queries && count < capacity && inWindow() && !descriptor.timestampWrites &&
        descriptor.colorAttachments.some(attachment => attachment && views.has(attachment.view)) && eligible++ % interval === 0) {
      const first = count++ * 2;
      descriptor = {...descriptor, timestampWrites: {
        querySet: queries, beginningOfPassWriteIndex: first, endOfPassWriteIndex: first + 1,
      }};
    }
    return beginPass.call(this, descriptor);
  };
  return async () => {
    GPUCanvasContext.prototype.configure = configure;
    GPUCanvasContext.prototype.getCurrentTexture = acquire;
    GPUTexture.prototype.createView = createView;
    GPUCommandEncoder.prototype.beginRenderPass = beginPass;
    if (!count) {
      queries?.destroy();
      return [];
    }
    const size = count * 16;
    const result = device.createBuffer({size, usage: GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC});
    const readback = device.createBuffer({size, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
    try {
      const encoder = device.createCommandEncoder();
      encoder.resolveQuerySet(queries, 0, count * 2, result, 0);
      encoder.copyBufferToBuffer(result, 0, readback, 0, size);
      device.queue.submit([encoder.finish()]);
      await readback.mapAsync(GPUMapMode.READ);
      const ticks = new BigUint64Array(readback.getMappedRange());
      return Array.from({length: count}, (_, i) => Number(ticks[2 * i + 1] - ticks[2 * i]) / 1e6);
    } finally {
      readback.destroy();
      result.destroy();
      queries.destroy();
    }
  };
}

// Count main-thread WebGPU queue calls between submitted field callbacks.
// Count direct compute commands encoded between two presented fields.
export function measureComputeDispatches() {
  const device = GPUDevice.prototype, pass = GPUComputePassEncoder.prototype;
  const create = device.createComputePipeline, bind = pass.setPipeline, dispatch = pass.dispatchWorkgroups;
  const names = new WeakMap(), current = new WeakMap();
  const totals = Object.create(null);
  let active = false;
  device.createComputePipeline = function(descriptor) {
    const pipeline = create.call(this, descriptor);
    names.set(pipeline, descriptor.compute.entryPoint);
    return pipeline;
  };
  pass.setPipeline = function(pipeline) {
    bind.call(this, pipeline);
    current.set(this, names.get(pipeline) ?? 'unknown');
  };
  pass.dispatchWorkgroups = function(x, y = 1, z = 1) {
    dispatch.call(this, x, y, z);
    if (active) {
      const name = current.get(this) ?? 'unknown';
      const count = totals[name] ??= { dispatches: 0, workgroups: 0 };
      ++count.dispatches;
      count.workgroups += x * y * z;
    }
  };
  return {
    start() { active = true; },
    finish() {
      active = false;
      device.createComputePipeline = create;
      pass.setPipeline = bind;
      pass.dispatchWorkgroups = dispatch;
      return totals;
    },
  };
}

// The timers cover the synchronous browser API calls, not GPU execution.
export function measureQueueCalls() {
  const prototype = GPUQueue.prototype;
  const write = prototype.writeBuffer, submit = prototype.submit;
  let writes = 0, bytes = 0, writeMs = 0, submits = 0, submitMs = 0;
  prototype.writeBuffer = function(buffer, offset, data, dataOffset = 0, size) {
    const elementBytes = data.BYTES_PER_ELEMENT || 1;
    const start = performance.now();
    write.call(this, buffer, offset, data, dataOffset, size);
    writeMs += performance.now() - start;
    ++writes;
    bytes += size === undefined ? data.byteLength - dataOffset * elementBytes : size * elementBytes;
  };
  prototype.submit = function(buffers) {
    const start = performance.now();
    submit.call(this, buffers);
    submitMs += performance.now() - start;
    ++submits;
  };
  return {
    snapshot: field => [field, writes, bytes, writeMs, submits, submitMs],
    restore() {
      prototype.writeBuffer = write;
      prototype.submit = submit;
    },
  };
}
