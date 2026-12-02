import '../shared/base.css';
import './style.css';
import workletUrl from './pcm-processor.js?url';
import { microphoneMessage, openMicrophone } from '../shared/microphone.js';
import { fastSentences, normalSentences, recordingKey, sentenceId, sentences } from './sentences.js';
import { wavFromChunks } from './wav.js';

const byId = (id) => document.getElementById(id);
const speaker = byId('speaker');
const tempo = byId('tempo');
const picker = byId('sentence-picker');
const startStop = byId('record-button');
const meter = byId('rec-meter');
const playback = byId('playback');
const download = byId('download');
const retry = byId('retry');
const message = byId('rec-error');
const storageKey = 'transitvoice-recordings-v1';

let finished = new Set();
try {
  const saved = JSON.parse(localStorage.getItem(storageKey) ?? '[]');
  if (Array.isArray(saved)) finished = new Set(saved.filter((item) => typeof item === 'string'));
} catch {
  // The current tab can still track progress when storage is unavailable.
}

const states = {
  idle: ['Siap merekam', 'Rekam'],
  opening: ['Membuka mikrofon', 'Membuka mikrofon…'],
  recording: ['Sedang merekam', 'Berhenti'],
  encoding: ['Menyiapkan WAV', 'Menyiapkan WAV…'],
  review: ['Siap didengar ulang', 'Rekam'],
};

let phase = 'idle';
let session;
let elapsedTimer;
let recording;
let playbackUrl;
let generation = 0;

const queue = () => (tempo.value === 'cepat' ? fastSentences : normalSentences);
const currentKey = () => recordingKey(speaker.value, Number(picker.value), tempo.value);

function setPhase(next) {
  phase = next;
  document.body.dataset.phase = next;
  const [status, action] = states[next];
  byId('rec-status-text').textContent = status;
  byId('record-button-text').textContent = action;
  byId('record-actions').hidden = next === 'review';
  byId('review').hidden = next !== 'review';
  startStop.disabled = ['opening', 'encoding'].includes(next);
  for (const field of [speaker, tempo, picker]) field.disabled = next !== 'idle';
}

function showError(text) {
  message.textContent = text;
  message.hidden = !text;
}

function setElapsed(seconds) {
  const time = byId('elapsed');
  const minutes = Math.floor(seconds / 60);
  time.textContent = [minutes, seconds % 60].map((number) => String(number).padStart(2, '0')).join(':');
  time.dateTime = `PT${seconds}S`;
}

function renderSentence() {
  const number = Number(picker.value);
  const kind = tempo.value === 'cepat' ? 'Cepat' : 'Normal';
  byId('sentence-id').textContent = sentenceId(number);
  byId('sentence-mode').textContent = `Tempo ${kind.toLowerCase()}`;
  byId('sentence').textContent = sentences[number - 1];
  byId('tempo-note').textContent = kind === 'Cepat'
    ? 'Baca seperti sedang buru-buru mengejar kereta. Jaga ucapan tetap jelas.'
    : 'Baca dengan tempo bicara biasa.';
}

function renderQueue(selected) {
  const ids = queue();
  const pending = ids.find((number) => !finished.has(recordingKey(speaker.value, number, tempo.value)));
  picker.replaceChildren(...ids.map((number) => {
    const recorded = finished.has(recordingKey(speaker.value, number, tempo.value));
    return new Option(`${sentenceId(number)}${recorded ? ' · Diunduh' : ''}`, String(number));
  }));
  picker.value = String(ids.includes(selected) ? selected : pending ?? ids[0]);
  renderSentence();
}

function renderProgress() {
  const normal = normalSentences.filter((number) => finished.has(recordingKey(speaker.value, number, 'normal'))).length;
  const fast = fastSentences.filter((number) => finished.has(recordingKey(speaker.value, number, 'cepat'))).length;
  const total = normal + fast;
  byId('session-progress').value = total;
  byId('progress-count').textContent = `${total} / 35`;
  byId('progress-note').textContent = `Normal ${normal}/25 · Cepat ${fast}/10`;
}

function hideCompletion() {
  byId('completion').hidden = true;
}

function clearPlayback() {
  playback.pause();
  playback.removeAttribute('src');
  playback.load();
  if (playbackUrl) URL.revokeObjectURL(playbackUrl);
  playbackUrl = undefined;
  recording = undefined;
}

function closeSession(active = session) {
  if (!active) return;
  active.worklet?.disconnect();
  active.worklet?.port.close();
  active.mic.close();
  if (session === active) {
    session = undefined;
    window.clearInterval(elapsedTimer);
    meter.value = 0;
  }
}

function recordingInterrupted() {
  if (phase !== 'recording') return;
  closeSession();
  setPhase('idle');
  showError('Mikrofon terputus. Sambungkan kembali, lalu ulangi kalimat ini.');
  startStop.focus();
}

async function beginRecording() {
  if (phase !== 'idle') return;
  if (!window.AudioWorkletNode || !window.OfflineAudioContext) {
    showError('Perekaman WAV membutuhkan browser desktop yang mendukung Web Audio. Buka halaman melalui localhost.');
    return;
  }

  const attempt = ++generation;
  hideCompletion();
  showError('');
  setElapsed(0);
  setPhase('opening');

  try {
    const mic = await openMicrophone((value) => { meter.value = value; }, recordingInterrupted);
    if (attempt !== generation) {
      mic.close();
      return;
    }
    const active = { mic, chunks: [], startedAt: 0 };
    session = active;
    await mic.context.audioWorklet.addModule(workletUrl);
    if (attempt !== generation) return;
    const worklet = new AudioWorkletNode(mic.context, 'pcm-recorder', {
      numberOfInputs: 1,
      numberOfOutputs: 1,
      channelCount: 1,
      channelCountMode: 'explicit',
    });
    active.worklet = worklet;
    worklet.port.onmessage = ({ data }) => {
      if (data === 'stopped') active.onStopped?.();
      else if (data instanceof ArrayBuffer) active.chunks.push(new Float32Array(data));
    };
    worklet.addEventListener('processorerror', recordingInterrupted);
    // The worklet emits silence into the output. Connecting it keeps the graph running.
    mic.source.connect(worklet);
    worklet.connect(mic.context.destination);
    active.startedAt = performance.now();
    elapsedTimer = window.setInterval(() => setElapsed(Math.floor((performance.now() - active.startedAt) / 1000)), 200);
    setPhase('recording');
    startStop.focus();
  } catch (error) {
    if (attempt !== generation) return;
    closeSession();
    setPhase('idle');
    showError(microphoneMessage(error));
    startStop.focus();
  }
}

async function finishRecording() {
  if (phase !== 'recording' || !session) return;
  const active = session;
  const attempt = generation;
  setPhase('encoding');
  window.clearInterval(elapsedTimer);

  try {
    await new Promise((resolve, reject) => {
      const timeout = window.setTimeout(() => reject(new Error('Recorder did not respond')), 1000);
      active.onStopped = () => {
        window.clearTimeout(timeout);
        resolve();
      };
      active.worklet.port.postMessage('stop');
    });

    const { sampleRate } = active.mic.context;
    closeSession(active);
    const blob = await wavFromChunks(active.chunks, sampleRate);
    if (attempt !== generation) return;
    recording = { blob, key: currentKey() };
    playbackUrl = URL.createObjectURL(blob);
    playback.src = playbackUrl;
    byId('filename').textContent = `${recording.key}.wav`;
    setPhase('review');
    download.focus();
  } catch {
    closeSession(active);
    if (attempt !== generation) return;
    setPhase('idle');
    showError('Rekaman terlalu singkat atau WAV gagal dibuat. Ulangi dan ucapkan kalimat sampai selesai.');
    startStop.focus();
  }
}

function downloadAndContinue() {
  if (!recording || phase !== 'review') return;
  const previous = Number(picker.value);
  const ids = queue();
  const url = URL.createObjectURL(recording.blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `${recording.key}.wav`;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);

  finished.add(recording.key);
  try {
    localStorage.setItem(storageKey, JSON.stringify([...finished]));
  } catch {
    // Keep progress available until the current tab is closed.
  }
  const index = ids.indexOf(previous);
  const next = [...ids.slice(index + 1), ...ids.slice(0, index)]
    .find((number) => !finished.has(recordingKey(speaker.value, number, tempo.value)));

  clearPlayback();
  if (!next && tempo.value === 'normal' && fastSentences.some((number) =>
    !finished.has(recordingKey(speaker.value, number, 'cepat')))) {
    tempo.value = 'cepat';
    renderQueue();
  } else {
    renderQueue(next ?? previous);
  }
  renderProgress();
  setElapsed(0);
  setPhase('idle');
  const done = byId('session-progress').value === 35;
  if (done || (!next && ids === fastSentences)) {
    const completion = byId('completion');
    completion.textContent = done ? 'Semua 35 rekaman untuk speaker ini sudah diunduh.' : 'Bagian tempo cepat selesai. Masih ada rekaman normal yang perlu dibuat.';
    completion.hidden = false;
  }
  startStop.focus();
}

function toggleRecording() {
  if (phase === 'idle') void beginRecording();
  else if (phase === 'recording') void finishRecording();
}

startStop.addEventListener('click', toggleRecording);
download.addEventListener('click', downloadAndContinue);
retry.addEventListener('click', () => {
  clearPlayback();
  setElapsed(0);
  setPhase('idle');
  startStop.focus();
});
speaker.addEventListener('change', () => {
  hideCompletion();
  showError('');
  renderQueue();
  renderProgress();
});
tempo.addEventListener('change', () => {
  hideCompletion();
  showError('');
  renderQueue();
});
picker.addEventListener('change', () => {
  hideCompletion();
  showError('');
  renderSentence();
});

document.addEventListener('keydown', (event) => {
  if (event.code !== 'Space' || event.repeat || event.altKey || event.ctrlKey || event.metaKey
    || event.target.closest('button, input, select, textarea, a, audio, [contenteditable]')) return;
  if (phase !== 'idle' && phase !== 'recording') return;
  event.preventDefault();
  toggleRecording();
});

window.addEventListener('pagehide', () => {
  generation++;
  closeSession();
  clearPlayback();
  setElapsed(0);
  setPhase('idle');
});

renderQueue();
renderProgress();
setPhase('idle');
