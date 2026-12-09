// The backend team supplies the URL and the wire format.
const configuredUrl = import.meta.env.VITE_ASR_WS_URL;
export const hasAsrEndpoint = Boolean(configuredUrl);

export function connectSpeechSocket({
  url = configuredUrl,
  decodeMessage,
  onMessage,
  onOpen = () => {},
  onClose = () => {},
  onError = () => {},
}) {
  if (!url) throw new Error('Alamat WebSocket ASR belum dikonfigurasi.');
  if (typeof decodeMessage !== 'function') throw new Error('Dekoder pesan ASR belum dikonfigurasi.');

  const socket = new WebSocket(url);
  socket.binaryType = 'arraybuffer';
  socket.addEventListener('open', onOpen);
  socket.addEventListener('close', onClose);
  socket.addEventListener('error', () => onError(new Error('Koneksi ASR bermasalah.')));
  socket.addEventListener('message', (event) => {
    let message;
    try {
      message = decodeMessage(event.data);
    } catch (error) {
      onError(error);
      return;
    }
    onMessage(message);
  });

  return {
    send(payload) {
      if (socket.readyState !== WebSocket.OPEN) return false;
      socket.send(payload);
      return true;
    },
    close() {
      if (socket.readyState < WebSocket.CLOSING) socket.close();
    },
  };
}
