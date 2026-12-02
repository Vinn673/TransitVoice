import '../shared/base.css';
import './style.css';
import QRCode from 'qrcode';
import { microphoneMessage, openMicrophone } from '../shared/microphone.js';
import { demoScenarios } from '../services/mock-data.js';

const byId = (id) => document.getElementById(id);
const status = byId('voice-status-text');
const heading = byId('voice-heading');
const copy = byId('voice-copy');
const transcript = byId('transcript');
const transcriptText = byId('transcript-text');
const level = byId('voice-level');
const meter = byId('kiosk-meter');
const action = byId('voice-action');
const actionText = byId('voice-action-text');
const fallback = byId('demo-without-mic');
const footnote = byId('voice-footnote');
const errorBox = byId('voice-error');
const scenario = byId('scenario');
const resultContent = byId('result-content');

const states = {
  ready: ['Siap', 'Mau ke mana?', 'Tanya rute transit atau coba pesan tiket KA Bandara dengan suara.', 'Mulai bicara'],
  opening: ['Siap', 'Mau ke mana?', 'Izinkan akses mikrofon di browser untuk mulai.', 'Membuka mikrofon…'],
  listening: ['Mendengarkan', 'Silakan bicara', 'Tekan Selesai bicara saat ucapanmu sudah lengkap.', 'Selesai bicara'],
  processing: ['Memproses', 'Menyiapkan hasil', 'Kiosk menampilkan hasil dari contoh simulasi.', 'Menyiapkan hasil…'],
  result: ['Hasil', 'Ini hasilnya', 'Periksa tujuan dan detail perjalanan di sebelah kanan.', 'Mulai lagi'],
};

let phase = 'ready';
let microphone;
let transcriptTimer;
let resultTimer;
let activeDemo;
let shownWords = 0;
let microphoneAttempt = 0;

function setPhase(next) {
  phase = next;
  document.body.dataset.phase = next;
  const [label, title, description, buttonText] = states[next];
  if (status.textContent !== label) status.textContent = label;
  heading.textContent = title;
  copy.textContent = description;
  actionText.textContent = buttonText;
  byId('mic-icon').hidden = !['ready', 'result'].includes(next);
  action.disabled = ['opening', 'processing'].includes(next);
  scenario.disabled = ['opening', 'listening', 'processing'].includes(next);
  level.hidden = !(next === 'listening' && microphone);
  transcript.hidden = ['ready', 'opening'].includes(next);
}

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function labelled(label, value, element = 'strong') {
  const group = node('div');
  group.append(node('span', label, 'field-label'), node(element, value));
  return group;
}

function renderTicket(data, isExample = false) {
  const ticket = node('article', null, isExample ? 'ticket ticket--example' : 'ticket');
  const main = node('div', null, 'ticket-main');
  const route = node('div', null, 'ticket-route');
  const arrow = node('span', '→', 'ticket-arrow');
  arrow.setAttribute('aria-hidden', 'true');
  route.append(labelled('Dari', data.from), arrow, labelled('Ke', data.to));
  main.append(node('p', `${isExample ? 'Contoh ' : ''}${data.kind}`, 'ticket-kind'), route);
  const stub = node('div', null, 'ticket-stub');

  if (isExample) {
    stub.append(labelled(data.type === 'route' ? 'Perjalanan' : 'Penumpang', data.detail));
  } else if (data.type === 'route') {
    const steps = node('ol', null, 'route-steps');
    for (const [stop, instruction] of data.stops) {
      const step = node('li');
      step.append(node('strong', stop), node('span', instruction));
      steps.append(step);
    }
    main.append(steps);
    stub.append(labelled('Perjalanan', data.detail));
    if (data.fare) stub.append(labelled('Tarif simulasi', data.fare));
  } else {
    const details = node('div', null, 'ticket-details');
    details.append(labelled('Berangkat', data.departure), labelled('Pesanan', data.detail), labelled('Total simulasi', data.total));
    main.append(details);
    const figure = node('figure', null, 'ticket-qr');
    const canvas = node('canvas');
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', 'QR checkout simulasi TransitVoice');
    figure.append(canvas, node('figcaption', 'QR simulasi'));
    stub.append(figure);
    void QRCode.toCanvas(canvas, `TransitVoice - SIMULASI - ${data.from} - ${data.to} - ${data.departure}`, {
      width: 112,
      margin: 2,
    }).catch(() => figure.replaceChildren(node('figcaption', 'QR simulasi tidak tersedia.')));
  }

  ticket.append(main, stub);
  return ticket;
}

function renderExample() {
  const demo = demoScenarios[scenario.value];
  const sample = node('figure', null, 'sample');
  sample.append(node('figcaption', 'Coba ucapkan'), node('blockquote', `“${demo.text}”`));
  resultContent.replaceChildren(renderTicket(demo.example, true), sample);
}

function closeMicrophone() {
  microphone?.close();
  microphone = undefined;
  meter.value = 0;
}

function showError(text) {
  errorBox.textContent = text;
  errorBox.hidden = !text;
}

function startDemo() {
  activeDemo = demoScenarios[scenario.value];
  shownWords = 0;
  const words = activeDemo.text.split(' ');
  transcriptText.textContent = 'Menunggu transkrip simulasi…';
  setPhase('listening');
  action.focus();
  transcriptTimer = window.setInterval(() => {
    shownWords = Math.min(words.length, shownWords + 3);
    transcriptText.textContent = words.slice(0, shownWords).join(' ') + (shownWords < words.length ? '…' : '');
    if (shownWords === words.length) window.clearInterval(transcriptTimer);
  }, 480);
}

async function startWithMic() {
  const attempt = ++microphoneAttempt;
  showError('');
  fallback.hidden = true;
  setPhase('opening');

  try {
    const opened = await openMicrophone(
      (value) => { meter.value = value; },
      () => {
        if (phase !== 'listening') return;
        closeMicrophone();
        level.hidden = true;
        showError('Mikrofon terputus. Sesi ini tetap bisa diselesaikan sebagai simulasi.');
        footnote.textContent = 'Mode simulasi tanpa mikrofon';
      },
    );
    if (attempt !== microphoneAttempt) {
      opened.close();
      return;
    }
    microphone = opened;
    footnote.textContent = 'Mode simulasi · Audio tetap di browser';
    startDemo();
  } catch (error) {
    if (attempt !== microphoneAttempt) return;
    setPhase('ready');
    showError(microphoneMessage(error));
    fallback.hidden = false;
    fallback.focus();
  }
}

function finishDemo() {
  closeMicrophone();
  window.clearInterval(transcriptTimer);
  transcriptText.textContent = activeDemo.text;
  setPhase('processing');
  resultTimer = window.setTimeout(() => {
    const results = activeDemo.results.map((item) => renderTicket(item));
    resultContent.replaceChildren(...results);
    setPhase('result');
    action.focus();
  }, 650);
}

function resetDemo() {
  transcriptText.textContent = '';
  showError('');
  footnote.textContent = 'Mode simulasi · Audio tetap di browser';
  renderExample();
  setPhase('ready');
}

action.addEventListener('click', () => {
  if (phase === 'ready') void startWithMic();
  else if (phase === 'listening') finishDemo();
  else if (phase === 'result') resetDemo();
});

fallback.addEventListener('click', () => {
  showError('');
  fallback.hidden = true;
  footnote.textContent = 'Mode simulasi tanpa mikrofon';
  startDemo();
});

scenario.addEventListener('change', resetDemo);
window.addEventListener('pagehide', () => {
  microphoneAttempt++;
  fallback.hidden = true;
  window.clearInterval(transcriptTimer);
  window.clearTimeout(resultTimer);
  closeMicrophone();
  resetDemo();
});
setPhase('ready');
