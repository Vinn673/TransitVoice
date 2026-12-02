class PcmRecorder extends AudioWorkletProcessor {
  constructor() {
    super();
    this.batch = new Float32Array(2048);
    this.used = 0;
    this.finished = false;
    this.port.onmessage = ({ data }) => {
      if (data !== 'stop') return;
      this.finished = true;
      this.flush();
      this.port.postMessage('stopped');
    };
  }

  flush() {
    if (!this.used) return;
    const samples = this.batch.slice(0, this.used);
    this.port.postMessage(samples.buffer, [samples.buffer]);
    this.used = 0;
  }

  process(inputs) {
    if (this.finished) return false;
    const channel = inputs[0]?.[0];
    if (!channel) return true;

    for (const sample of channel) {
      this.batch[this.used++] = sample;
      if (this.used === this.batch.length) this.flush();
    }
    return true;
  }
}

registerProcessor('pcm-recorder', PcmRecorder);
