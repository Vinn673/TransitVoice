const endpoint = import.meta.env.VITE_TTS_URL?.trim();

export const hasTtsEndpoint = Boolean(endpoint);

export async function fetchReplyAudio(text, signal) {
  const response = await fetch(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'audio/wav' },
    body: JSON.stringify({ text }),
    signal,
  });
  if (!response.ok) throw new Error(`TTS response: ${response.status}`);
  const audio = await response.blob();
  if (!audio.size || !audio.type.startsWith('audio/')) throw new Error('TTS response is not audio');
  return audio;
}
