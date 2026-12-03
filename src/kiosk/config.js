export const IDLE_TIMEOUT_SECONDS = 60;
export const THANKYOU_COUNTDOWN_SECONDS = 15;
export const PAYMENT_VERIFICATION_DELAY_MS = 2500;
export const EMAIL_SIMULATION_DELAY_MS = 1500;
export const PRINT_SIMULATION_DELAY_MS = 1500;
export const SEND_EMAIL_MODE = 'simulated';
export const USE_REAL_PRINT = false;

const query = new URLSearchParams(window.location.search);

export const kioskOptions = {
  debug: query.get('debug') === '1',
  failPayment: query.get('pay') === 'fail',
  idleEnabled: query.get('idle') !== 'off',
  mode: query.get('mode') === 'uji' ? 'uji' : 'demo',
};
