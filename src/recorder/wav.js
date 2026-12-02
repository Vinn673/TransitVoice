export const WAV_SAMPLE_RATE = 16_000;

export function encodeWav(samples) {
  const headerSize = 44;
  const dataSize = samples.length * 2;
  const buffer = new ArrayBuffer(headerSize + dataSize);
  const view = new DataView(buffer);
  const writeText = (offset, text) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };

  writeText(0, 'RIFF');
  view.setUint32(4, 36 + dataSize, true);
  writeText(8, 'WAVE');
  writeText(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, WAV_SAMPLE_RATE, true);
  view.setUint32(28, WAV_SAMPLE_RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeText(36, 'data');
  view.setUint32(40, dataSize, true);

  for (let i = 0; i < samples.length; i++) {
    const sample = Math.max(-1, Math.min(1, samples[i]));
    const integer = Math.round(sample * (sample < 0 ? 32768 : 32767));
    view.setInt16(headerSize + i * 2, integer, true);
  }
  return new Blob([buffer], { type: 'audio/wav' });
}

export async function wavFromChunks(chunks, sampleRate) {
  const size = chunks.reduce((length, chunk) => length + chunk.length, 0);
  if (!size) throw new Error('No audio frames');
  if (size / sampleRate < 0.25) throw new Error('Recording too short');

  const original = new Float32Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    original.set(chunk, offset);
    offset += chunk.length;
  }
  if (sampleRate === WAV_SAMPLE_RATE) return encodeWav(original);

  const outputLength = Math.ceil(size * WAV_SAMPLE_RATE / sampleRate);
  const context = new OfflineAudioContext(1, outputLength, WAV_SAMPLE_RATE);
  const audio = context.createBuffer(1, size, sampleRate);
  audio.copyToChannel(original, 0);
  const source = context.createBufferSource();
  source.buffer = audio;
  source.connect(context.destination);
  source.start();
  const rendered = await context.startRendering();
  return encodeWav(rendered.getChannelData(0));
}
