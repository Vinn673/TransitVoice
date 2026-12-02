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
    results: [{ ...bogor, fare: 'Rp5.000' }],
  },
  ticket: {
    example: bandara,
    text: 'Pesan dua tiket kereta bandara dari BNI City ke Soekarno Hatta jam setengah lima sore.',
    results: [bandara],
  },
  both: {
    example: blokM,
    text: 'Carikan rute dari Dukuh Atas ke Blok M dan pesan satu tiket kereta bandara untuk jam delapan malam.',
    results: [blokM, { ...bandara, detail: '1 penumpang', departure: '20.00', total: 'Rp70.000' }],
  },
};
