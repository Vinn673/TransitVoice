const bogor = {
  type: 'route',
  kind: 'Rute KRL',
  from: 'Dukuh Atas',
  to: 'Bogor',
  detail: '1 transit',
  stops: [
    ['Sudirman', 'Naik KRL arah Manggarai'],
    ['Manggarai', 'Pindah ke KRL arah Bogor'],
    ['Bogor', 'Turun di tujuan'],
  ],
};

const bandara = {
  type: 'ticket',
  kind: 'Tiket KA Bandara',
  from: 'BNI City',
  to: 'Soekarno Hatta',
  detail: '2 penumpang',
  departure: '16.30',
  total: 'Rp140.000',
};

const blokM = {
  type: 'route',
  kind: 'Rute MRT',
  from: 'Dukuh Atas',
  to: 'Blok M',
  detail: 'Langsung',
  stops: [
    ['Dukuh Atas', 'Naik MRT arah Lebak Bulus'],
    ['Blok M', 'Turun di tujuan'],
  ],
};

export const demoScenarios = {
  route: {
    example: bogor,
    text: 'Dari Dukuh Atas mau ke Bogor, transit di mana dan tarifnya berapa?',
    answer: 'Untuk ke Bogor, naik KRL dari Sudirman lalu transit di Manggarai. Tarif simulasi lima ribu rupiah.',
    results: [{ ...bogor, fare: 'Rp5.000' }],
  },
  ticket: {
    example: bandara,
    text: 'Pesan dua tiket kereta bandara dari BNI City ke Soekarno Hatta jam setengah lima sore.',
    answer: 'Ringkasan simulasi untuk dua penumpang dari BNI City ke Soekarno Hatta, berangkat pukul empat lewat tiga puluh sore. Kode QR simulasi ada di layar.',
    results: [bandara],
  },
  both: {
    example: blokM,
    text: 'Carikan rute dari Dukuh Atas ke Blok M dan pesan satu tiket kereta bandara untuk jam delapan malam.',
    answer: 'Untuk ke Blok M, naik MRT langsung dari Dukuh Atas. Ringkasan tiket kereta bandara untuk satu penumpang pukul delapan malam ada di layar.',
    results: [blokM, { ...bandara, detail: '1 penumpang', departure: '20.00', total: 'Rp70.000' }],
  },
};

const halim = {
  type: 'route',
  kind: 'Rute LRT',
  from: 'Dukuh Atas',
  to: 'Halim',
  detail: 'Langsung',
  stops: [
    ['Dukuh Atas', 'Naik LRT arah Jatimulya'],
    ['Halim', 'Turun di tujuan'],
  ],
};

const halimReply = {
  answer: 'Untuk ke Halim, naik LRT arah Jatimulya dari Dukuh Atas dan turun di Stasiun Halim.',
  results: [halim],
};

const normalize = (text) => text.toLocaleLowerCase('id').replace(/[^\p{L}\p{N} ]/gu, ' ').replace(/\s+/g, ' ').trim();

export function findDemoReply(text) {
  const question = normalize(text);
  const matching = Object.values(demoScenarios).find((demo) => normalize(demo.text) === question);
  if (matching) return matching;
  if (['dari dukuh atas ke halim', 'bagaimana cara ke halim dari dukuh atas'].includes(question)) return halimReply;
  return {
    answer: 'Kalimat ini sudah dikonfirmasi. Untuk melihat contoh jawaban, coba pertanyaan yang ada di layar demo atau ketik “Dari Dukuh Atas ke Halim”.',
    results: [],
  };
}
