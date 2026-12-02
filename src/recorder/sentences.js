// Transkripsi referensi dari tabel bagian 3 di docs/outline.pdf.
export const sentences = [
  'pesan dua tiket kereta bandara dari bni city ke soekarno hatta jam setengah lima sore',
  'saya mau beli satu tiket kereta bandara ke bandara soekarno hatta untuk jam delapan pagi',
  'tolong pesankan tiga tiket kereta bandara dari bni city jam sembilan malam',
  'ada kereta bandara dari bni city ke soekarno hatta yang berangkat setelah jam dua siang tidak',
  'beli empat tiket kereta bandara ke soekarno hatta untuk keberangkatan jam tujuh malam',
  'saya bawa koper besar mau pesan satu tiket kereta bandara jam enam pagi',
  'pesan dua tiket kereta bandara dari bni city jam sebelas siang dan bayar pakai qris',
  'kereta bandara paling pagi dari bni city ke soekarno hatta jam berapa mau pesan satu tiket',
  'pesan tiga tiket kereta bandara dari bni city ke soekarno hatta jam sembilan pagi',
  'tolong booking dua tiket kereta bandara dari bni city jam tiga sore',
  'dari dukuh atas mau ke bogor naik krl transit di mana dan tarifnya berapa',
  'kalau mau ke bekasi dari dukuh atas naik lrt atau krl yang lebih cepat',
  'dari bni city ke serpong naik krl transit di stasiun mana dan berapa lama',
  'saya mau ke stasiun halim dari dukuh atas naik lrt jabodebek tarifnya berapa',
  'dari dukuh atas ke grand indonesia naik mrt turun di stasiun mana',
  'mau ke stasiun sudirman dari bni city jalan kaki atau naik krl',
  'dari dukuh atas ke tangerang naik krl harus transit di stasiun mana',
  'tarif lrt dari dukuh atas ke harjamukti berapa dan berapa lama perjalanannya',
  'dari dukuh atas ke stasiun lebak bulus naik mrt harus transit tidak',
  'mau transfer dari mrt dukuh atas ke lrt jabodebek jalan kakinya berapa menit',
  'saya mau pesan dua tiket kereta bandara dari bni city ke soekarno hatta jam setengah lima sore dan setelah itu tanya kereta bandara terakhir dari bandara ke bni city jam berapa',
  'tolong carikan rute dari dukuh atas ke blok m naik mrt dan sekalian tanya tarifnya lalu pesan satu tiket kereta bandara untuk jam delapan malam',
  'saya baru sampai di dukuh atas bawa dua koper mau ke bandara soekarno hatta naik kereta bandara jam berapa yang paling dekat dan berapa tarifnya',
  'kalau dari dukuh atas ke bekasi naik lrt tarifnya berapa dan kalau mau ke depok naik krl transitnya di mana tolong jelaskan sekalian',
  'saya baru turun dari mrt di dukuh atas mau beli tiket kereta bandara dua orang jam enam sore terus tanya juga kalau mau ke stasiun manggarai naik krl tarifnya berapa',
];

export const fastSentences = [1, 3, 5, 7, 11, 12, 14, 15, 17, 21];
export const normalSentences = sentences.map((_, index) => index + 1);
export const sentenceId = (number) => `K${String(number).padStart(2, '0')}`;
export const recordingKey = (speaker, number, tempo) =>
  `${speaker}_${sentenceId(number).toLowerCase()}_${tempo}`;
