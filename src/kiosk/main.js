import '../shared/base.css';
import './style.css';
import QRCode from 'qrcode';
import { microphoneMessage, openMicrophone } from '../shared/microphone.js';
import { demoScenarios, findDemoReply } from '../services/mock-data.js';
import { fetchReplyAudio, hasTtsEndpoint } from '../services/tts.js';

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
const resultHeading = byId('result-heading');
const resultPanel = resultHeading.closest('section');
const currentExample = byId('current-example');
const editor = byId('transcript-editor');
const input = byId('transcript-input');
const transcriptLabel = byId('transcript-label');
const callOptions = byId('call-options');
const endCall = byId('end-call');
const reply = byId('reply');
const replyText = byId('reply-text');
const replyAudio = byId('reply-audio');
const audioStatus = byId('reply-audio-status');
const playReply = byId('play-reply');
const servicesView = byId('services-view');
const ticketsView = byId('tickets-view');
const ticketsHeading = byId('tickets-heading');
const ticketsList = byId('tickets-list');
const storageMessage = byId('ticket-storage-message');
const ticketStorageKey = 'transitvoice-tickets-v1';
const ticketFields = ['kind', 'from', 'to', 'detail', 'departure', 'total'];

function readTickets() {
  try {
    const saved = JSON.parse(localStorage.getItem(ticketStorageKey) ?? '[]');
    return Array.isArray(saved) ? saved.filter((item) =>
      item?.type === 'ticket' && ticketFields.every((key) => typeof item[key] === 'string')) : [];
  } catch {
    return [];
  }
}

const savedTickets = readTickets();

const states = {
  ready: ['Siap', 'Mau ke mana hari ini?', 'Tanya rute, titik transit, dan tarif, atau coba pesan tiket KA Bandara lewat suara.', 'Mulai panggilan'],
  opening: ['Siap', 'Membuka mikrofon', 'Izinkan akses mikrofon di browser untuk mulai.', 'Membuka mikrofon…'],
  listening: ['Mendengarkan', 'Silakan bicara', 'Tekan Selesai bicara saat ucapanmu sudah lengkap.', 'Selesai bicara'],
  review: ['Konfirmasi', 'Sudah benar?', 'Periksa transkrip sebelum melanjutkan.', 'Konfirmasi & lanjut'],
  editing: ['Konfirmasi', 'Koreksi ucapanmu', 'Ubah kata yang belum sesuai, lalu konfirmasi.', 'Konfirmasi & lanjut'],
  processing: ['Memproses', 'Menyiapkan jawaban', 'Transkripsi selesai. TransitVoice sedang mencari jawaban.', 'Menyiapkan jawaban…'],
  result: ['Dijawab', 'Ada lagi?', 'Kamu bisa melanjutkan dengan pertanyaan berikutnya atau mengakhiri sesi.', 'Tanya lagi'],
};

let phase = 'ready';
let microphone;
let transcriptTimer;
let resultTimer;
let activeDemo;
let shownWords = 0;
let microphoneAttempt = 0;
let audioRequest;
let audioUrl;

function stopReplyAudio() {
  audioRequest?.abort();
  audioRequest = undefined;
  replyAudio.pause();
  replyAudio.removeAttribute('src');
  replyAudio.load();
  if (audioUrl) URL.revokeObjectURL(audioUrl);
  audioUrl = undefined;
  playReply.hidden = true;
  audioStatus.textContent = hasTtsEndpoint ? '' : 'Menunggu integrasi Piper.';
}

async function playReplyAudio(text) {
  if (!hasTtsEndpoint) return;
  audioRequest?.abort();
  const request = new AbortController();
  audioRequest = request;
  playReply.hidden = true;

  try {
    if (!audioUrl) {
      audioStatus.textContent = 'Menyiapkan balasan suara…';
      const audio = await fetchReplyAudio(text, request.signal);
      if (request.signal.aborted) return;
      audioUrl = URL.createObjectURL(audio);
      replyAudio.src = audioUrl;
    }
    await replyAudio.play();
    if (!request.signal.aborted) audioStatus.textContent = 'Membacakan jawaban…';
  } catch (error) {
    if (request.signal.aborted) return;
    if (error.name !== 'NotAllowedError') stopReplyAudio();
    audioStatus.textContent = error.name === 'NotAllowedError'
      ? 'Browser meminta klik untuk memutar suara.'
      : 'Balasan suara belum bisa diputar.';
    playReply.hidden = false;
  }
}

function setPhase(next) {
  phase = next;
  document.body.dataset.phase = next;
  const [label, title, description, buttonText] = states[next];
  if (status.textContent !== label) status.textContent = label;
  const ticketOnly = scenario.value === 'ticket';
  heading.textContent = ticketOnly && next === 'ready' ? 'Pesan tiket KA Bandara' : title;
  copy.textContent = ticketOnly && next === 'ready' ? 'Sebutkan tujuan, jam berangkat, dan jumlah tiket.' : description;
  actionText.textContent = ticketOnly && next === 'ready' ? 'Mulai bicara' : buttonText;
  resultHeading.textContent = ticketOnly ? 'Tiket KA Bandara' : 'Panduan perjalanan';
  resultPanel.hidden = next === 'ready';
  byId('mic-icon').toggleAttribute('hidden', !['ready', 'result'].includes(next));
  action.disabled = ['opening', 'processing'].includes(next);
  scenario.disabled = ['opening', 'listening', 'review', 'editing', 'processing'].includes(next);
  level.hidden = !(next === 'listening' && microphone);
  transcript.hidden = ['ready', 'opening'].includes(next);
  transcriptText.hidden = next === 'editing';
  transcriptLabel.hidden = next === 'editing';
  editor.hidden = next !== 'editing';
  callOptions.hidden = next !== 'review';
  endCall.hidden = next === 'ready';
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

function renderSavedTicket(data) {
  const ticket = node('article', null, 'saved-ticket');
  const header = node('header', null, 'saved-ticket-header');
  header.append(node('h2', data.kind), node('span', 'Dikonfirmasi · Simulasi', 'booking-status'));
  const route = node('div', null, 'saved-ticket-route');
  const rail = node('span', null, 'saved-ticket-rail');
  rail.setAttribute('aria-hidden', 'true');
  route.append(labelled('Dari', data.from), rail, labelled('Ke', data.to));
  const details = node('div', null, 'saved-ticket-details');
  details.append(labelled('Berangkat', data.departure), labelled('Penumpang', data.detail), labelled('Total simulasi', data.total));
  ticket.append(header, route, details);
  return ticket;
}

function renderTicket(data, mode = 'result') {
  const isExample = mode === 'example';
  const ticket = node('article', null, `ticket ticket--${data.type}`);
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
    steps.setAttribute('role', 'list');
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
    const checkout = node('button', 'Saya sudah bayar', 'button button--primary');
    checkout.type = 'button';
    let saved = false;
    checkout.addEventListener('click', () => {
      if (!saved) {
        saved = true;
        savedTickets.unshift(data);
        try {
          localStorage.setItem(ticketStorageKey, JSON.stringify(savedTickets));
        } catch {
          storageMessage.textContent = 'Penyimpanan browser tidak tersedia. Tiket bisa dilihat selama halaman ini terbuka.';
          storageMessage.hidden = false;
        }
        checkout.textContent = 'Lihat tiket';
      }
      window.location.hash = 'tiket-saya';
    });
    const checkoutBar = node('div', null, 'ticket-checkout');
    checkoutBar.append(checkout, node('p', 'Konfirmasi pembayaran simulasi.'));
    void QRCode.toCanvas(canvas, `TransitVoice - SIMULASI - ${data.from} - ${data.to} - ${data.departure}`, {
      width: 112,
      margin: 2,
    }).then(() => main.append(checkoutBar))
      .catch(() => figure.replaceChildren(node('figcaption', 'QR simulasi tidak tersedia.')));
  }

  ticket.append(main, stub);
  return ticket;
}

function renderExample() {
  const demo = demoScenarios[scenario.value];
  currentExample.textContent = `“${demo.text}”`;
  const sample = node('figure', null, 'sample');
  sample.append(node('figcaption', 'Coba ucapkan'), node('blockquote', `“${demo.text}”`));
  resultContent.replaceChildren(sample, renderTicket(demo.example, 'example'));
}

function showCurrentView(moveFocus = false) {
  const showTickets = window.location.hash === '#tiket-saya';
  if (showTickets && phase !== 'ready' && phase !== 'result') resetDemo();
  if (showTickets && phase === 'result') {
    stopReplyAudio();
    playReply.hidden = !hasTtsEndpoint;
  }
  servicesView.hidden = showTickets;
  ticketsView.hidden = !showTickets;
  document.body.dataset.view = showTickets ? 'tickets' : 'services';
  byId('nav-services').ariaCurrent = showTickets ? null : 'page';
  byId('nav-tickets').ariaCurrent = showTickets ? 'page' : null;
  if (showTickets) {
    const count = savedTickets.length;
    byId('tickets-empty').hidden = count > 0;
    byId('book-another').hidden = count === 0;
    byId('tickets-note').textContent = count
      ? `${count} tiket simulasi tersimpan di browser ini.`
      : 'Tiket simulasi tersimpan di browser ini.';
    ticketsList.replaceChildren(...savedTickets.map(renderSavedTicket));
  }
  if (moveFocus) (showTickets ? ticketsHeading : action).focus();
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
    footnote.textContent = 'Audio tetap di browser.';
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
  showError('');
  transcriptText.textContent = activeDemo.text;
  setPhase('review');
  action.focus();
}

function confirmTranscript() {
  const question = phase === 'editing' ? input.value.trim() : transcriptText.textContent;
  if (!question) return;
  transcriptText.textContent = question;
  setPhase('processing');
  resultTimer = window.setTimeout(() => {
    const response = findDemoReply(question);
    resultContent.replaceChildren(...response.results.map((item) => renderTicket(item)));
    replyText.textContent = response.answer;
    reply.hidden = false;
    setPhase('result');
    action.focus();
    void playReplyAudio(response.answer);
  }, 450);
}

function resetDemo() {
  microphoneAttempt++;
  window.clearInterval(transcriptTimer);
  window.clearTimeout(resultTimer);
  closeMicrophone();
  stopReplyAudio();
  reply.hidden = true;
  fallback.hidden = true;
  transcriptText.textContent = '';
  showError('');
  footnote.textContent = 'Audio tetap di browser.';
  renderExample();
  setPhase('ready');
}

action.addEventListener('click', () => {
  if (phase === 'ready') void startWithMic();
  else if (phase === 'listening') finishDemo();
  else if (phase === 'review' || phase === 'editing') confirmTranscript();
  else if (phase === 'result') {
    resetDemo();
    void startWithMic();
  }
});

byId('edit-transcript').addEventListener('click', () => {
  input.value = transcriptText.textContent;
  setPhase('editing');
  input.focus();
});
input.addEventListener('input', () => { action.disabled = !input.value.trim(); });
byId('retry-voice').addEventListener('click', () => {
  resetDemo();
  void startWithMic();
});
endCall.addEventListener('click', () => {
  resetDemo();
  action.focus();
});
playReply.addEventListener('click', () => { void playReplyAudio(replyText.textContent); });
replyAudio.addEventListener('ended', () => { audioStatus.textContent = ''; });

fallback.addEventListener('click', () => {
  showError('');
  fallback.hidden = true;
  footnote.textContent = 'Mode simulasi tanpa mikrofon';
  startDemo();
});

scenario.addEventListener('change', resetDemo);
for (const link of document.querySelectorAll('[data-book-ticket]')) {
  link.addEventListener('click', () => {
    scenario.value = 'ticket';
    resetDemo();
  });
}
window.addEventListener('pagehide', resetDemo);
window.addEventListener('hashchange', () => showCurrentView(true));
renderExample();
setPhase('ready');
showCurrentView();
