import {
  EMAIL_SIMULATION_DELAY_MS,
  PAYMENT_VERIFICATION_DELAY_MS,
  PRINT_SIMULATION_DELAY_MS,
  SEND_EMAIL_MODE,
  THANKYOU_COUNTDOWN_SECONDS,
  USE_REAL_PRINT,
} from './config.js';

const wait = (delay) => new Promise((resolve) => window.setTimeout(resolve, delay));
const validEmail = (email) => /^[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+$/.test(email);

export async function sendTicketEmail(email, ticket) {
  if (SEND_EMAIL_MODE !== 'simulated' || !ticket || !validEmail(email)) {
    throw new Error('Tiket atau alamat email tidak valid.');
  }
  await wait(EMAIL_SIMULATION_DELAY_MS);
}

export function createCheckout({ renderTicket, resetSession, updateStep, failPayment }) {
  const byId = (id) => document.getElementById(id);
  const screens = ['payment', 'delivery', 'confirmation', 'thanks'];
  const services = byId('layanan');
  const emailForm = byId('email-form');
  const emailInput = byId('ticket-email');
  const emailError = byId('email-error');
  const emailStatus = byId('email-status');
  const send = byId('send-ticket');
  const print = byId('print-now');
  const printStatus = byId('print-status');
  const finish = byId('finish-order');
  const retry = byId('retry-payment');
  let order;
  let generation = 0;
  let paymentTimer;
  let countdownTimer;

  function showScreen(screen, step) {
    services.hidden = true;
    for (const name of screens) byId(`${name}-screen`).hidden = name !== screen;
    document.body.dataset.checkout = screen;
    updateStep(step);
    byId(`${screen}-heading`).focus();
  }

  function clear() {
    generation++;
    window.clearTimeout(paymentTimer);
    window.clearInterval(countdownTimer);
    order = undefined;
    emailForm.reset();
    emailInput.value = '';
    emailInput.disabled = false;
    emailInput.removeAttribute('aria-invalid');
    emailError.hidden = true;
    emailError.textContent = '';
    emailStatus.textContent = 'Pengiriman hanya simulasi.';
    printStatus.textContent = USE_REAL_PRINT ? 'Tiket akan dicetak lewat browser.' : 'Pencetakan hanya simulasi.';
    send.disabled = false;
    print.disabled = false;
    finish.hidden = true;
    finish.disabled = false;
    byId('print-ticket').replaceChildren();
    byId('confirmed-ticket').replaceChildren();
    byId('confirmed-route').replaceChildren();
    byId('thanks-countdown').textContent = '';
    for (const name of screens) byId(`${name}-screen`).hidden = true;
    delete document.body.dataset.checkout;
    services.hidden = false;
  }

  function verifyPayment() {
    if (!order) return;
    const heading = byId('payment-heading');
    const copy = byId('payment-copy');
    const spinner = byId('payment-spinner');
    retry.hidden = true;
    spinner.hidden = false;
    heading.textContent = 'Memverifikasi pembayaran';
    copy.textContent = 'Pembayaran sedang diverifikasi dalam simulasi.';
    showScreen('payment', 2);
    paymentTimer = window.setTimeout(() => {
      spinner.hidden = true;
      if (failPayment()) {
        heading.textContent = 'Pembayaran belum terverifikasi';
        copy.textContent = 'Verifikasi simulasi gagal. Coba lagi atau batalkan pesanan.';
        retry.hidden = false;
        retry.focus();
        return;
      }
      byId('print-ticket').replaceChildren(renderTicket(order, 'summary'));
      showScreen('delivery', 3);
    }, PAYMENT_VERIFICATION_DELAY_MS);
  }

  function startPayment(ticket) {
    clear();
    order = ticket;
    verifyPayment();
  }

  function confirmForTest(ticket, routes) {
    clear();
    byId('confirmed-ticket').replaceChildren(renderTicket(ticket, 'summary'));
    byId('confirmed-route').replaceChildren(...routes.map((route) => renderTicket(route)));
    showScreen('confirmation', 1);
  }

  retry.addEventListener('click', verifyPayment);
  emailInput.addEventListener('input', () => {
    emailInput.removeAttribute('aria-invalid');
    emailError.hidden = true;
  });

  emailForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!order || send.disabled) return;
    if (!emailInput.validity.valid || !validEmail(emailInput.value.trim())) {
      emailInput.setAttribute('aria-invalid', 'true');
      emailError.textContent = 'Masukkan alamat email yang valid, misalnya nama@gmail.com.';
      emailError.hidden = false;
      emailInput.focus();
      return;
    }
    const attempt = generation;
    emailError.hidden = true;
    emailInput.disabled = true;
    send.disabled = true;
    emailStatus.textContent = 'Mengirim… (simulasi)';
    try {
      await sendTicketEmail(emailInput.value.trim(), order);
      if (attempt !== generation) return;
      emailStatus.textContent = `Tiket terkirim ke ${emailInput.value.trim()} (simulasi, email tidak dikirim).`;
      finish.hidden = false;
    } catch {
      if (attempt !== generation) return;
      emailStatus.textContent = 'Simulasi pengiriman gagal. Coba lagi.';
      emailInput.disabled = false;
      send.disabled = false;
    }
  });

  print.addEventListener('click', async () => {
    if (!order || print.disabled) return;
    const attempt = generation;
    print.disabled = true;
    printStatus.textContent = 'Mencetak…';
    if (USE_REAL_PRINT) {
      window.print();
    } else {
      await wait(PRINT_SIMULATION_DELAY_MS);
    }
    if (attempt !== generation) return;
    printStatus.textContent = USE_REAL_PRINT ? 'Dialog cetak sudah dibuka.' : 'Tiket tercetak (simulasi).';
    finish.hidden = false;
  });

  finish.addEventListener('click', () => {
    clear();
    const countdown = byId('thanks-countdown');
    const deadline = Date.now() + THANKYOU_COUNTDOWN_SECONDS * 1000;
    countdown.textContent = THANKYOU_COUNTDOWN_SECONDS;
    showScreen('thanks', 3);
    countdownTimer = window.setInterval(() => {
      const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      if (seconds === 0) resetSession();
      else countdown.textContent = seconds;
    }, 250);
  });

  for (const button of document.querySelectorAll('[data-reset-session]')) {
    button.addEventListener('click', resetSession);
  }
  return { clear, startPayment, confirmForTest };
}
