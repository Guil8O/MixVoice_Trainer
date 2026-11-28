class RecorderWorkletProcessor extends AudioWorkletProcessor {
  process(inputs) {
    const input = inputs[0];
    if (input && input.length > 0 && input[0].length > 0) {
      const channelData = new Float32Array(input[0]);
      this.port.postMessage(channelData, [channelData.buffer]);
    }
    return true;
  }
}

registerProcessor('recorder-worklet', RecorderWorkletProcessor);
