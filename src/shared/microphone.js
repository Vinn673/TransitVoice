export function microphoneMessage(error) {
  switch (error.name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return 'Izin mikrofon ditolak. Izinkan mikrofon di pengaturan situs browser, lalu coba lagi.';
    case 'NotFoundError':
      return 'Mikrofon tidak ditemukan. Sambungkan mikrofon atau pilih perangkat input di pengaturan laptop.';
    case 'NotReadableError':
    case 'AbortError':
      return 'Mikrofon tidak bisa dibuka. Tutup aplikasi lain yang memakai mikrofon, lalu coba lagi.';
    case 'NotSupportedError':
      return 'Perekaman butuh browser yang mendukung mikrofon. Buka RailTalk melalui localhost.';
    default:
      return 'Mikrofon bermasalah. Periksa perangkat input, lalu coba lagi.';
  }
}

export async function openMicrophone(onLevel, onEnded, onAudio = () => {}) {
  if (!navigator.mediaDevices?.getUserMedia || !window.AudioContext) {
    throw new DOMException('Microphone unavailable', 'NotSupportedError');
  }

  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, autoGainControl: false, noiseSuppression: false, echoCancellation: false },
  });

  let context;
  let frame;
  let source;
  let analyser;
  let processor;
  let silentGain;
  let closed = false;
  const tracks = stream.getTracks();
  const close = () => {
    if (closed) return;
    closed = true;
    cancelAnimationFrame(frame);
    for (const track of tracks) {
      track.removeEventListener('ended', onEnded);
      track.stop();
    }
    source?.disconnect();
    analyser?.disconnect();
    processor?.disconnect();
    silentGain?.disconnect();
    if (context && context.state !== 'closed') void context.close().catch(() => {});
  };

  try {
    context = new AudioContext();
    await context.resume();
    source = context.createMediaStreamSource(stream);
    analyser = context.createAnalyser();
    analyser.fftSize = 1024;
    source.connect(analyser);
    processor = context.createScriptProcessor(4096, 1, 1);
    silentGain = context.createGain();
    silentGain.gain.value = 0;
    processor.onaudioprocess = (event) => {
      const input = event.inputBuffer.getChannelData(0);
      const ratio = context.sampleRate / 16000;
      const output = new Int16Array(Math.floor(input.length / ratio));
      for (let i = 0; i < output.length; i++) {
        const sample = input[Math.floor(i * ratio)];
        output[i] = Math.max(-1, Math.min(1, sample)) * 0x7fff;
      }
      if (output.length) onAudio(output.buffer);
    };
    source.connect(processor);
    processor.connect(silentGain);
    silentGain.connect(context.destination);
    for (const track of tracks) track.addEventListener('ended', onEnded);

    const samples = new Float32Array(analyser.fftSize);
    const measure = () => {
      analyser.getFloatTimeDomainData(samples);
      const power = samples.reduce((sum, sample) => sum + sample * sample, 0);
      onLevel(Math.min(1, Math.sqrt(power / samples.length) * 4));
      frame = requestAnimationFrame(measure);
    };
    frame = requestAnimationFrame(measure);
    return { context, source, close };
  } catch (error) {
    close();
    throw error;
  }
}
