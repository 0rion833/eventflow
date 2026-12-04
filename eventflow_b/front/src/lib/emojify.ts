// Моментальная замена слов на эмодзи в комментариях.
// Набор намеренно «лёгкий»: полный каталог gemoji остаётся на бекенде,
// но в тексте мы подсвечиваем только частые живые слова.

type Rule = { pattern: RegExp; emoji: string };

const RULES: Rule[] = [
  { pattern: /(?<![\p{L}])(огон[ьа-я]*|пожар[а-я]*|жар[а-я]*)(?![\p{L}])/giu, emoji: "🔥" },
  { pattern: /(?<![\p{L}])(серд[а-я]*|любов[а-я]*|влюб[а-я]*)(?![\p{L}])/giu, emoji: "❤️" },
  { pattern: /(?<![\p{L}])(лайк[а-я]*|класс[а-я]*|круто|супер|отличн[а-я]*)(?![\p{L}])/giu, emoji: "👍" },
  { pattern: /(?<![\p{L}])(праздник[а-я]*|ура|поздрав[а-я]*)(?![\p{L}])/giu, emoji: "🎉" },
  { pattern: /(?<![\p{L}])(звезд[а-я]*|звёзд[а-я]*)(?![\p{L}])/giu, emoji: "⭐" },
  { pattern: /(?<![\p{L}])(ракет[а-я]*|запуск[а-я]*)(?![\p{L}])/giu, emoji: "🚀" },
  { pattern: /(?<![\p{L}])(идея|идеи|идей|мысл[а-я]*)(?![\p{L}])/giu, emoji: "💡" },
  { pattern: /(?<![\p{L}])(музык[а-я]*|песн[а-я]*)(?![\p{L}])/giu, emoji: "🎵" },
  { pattern: /(?<![\p{L}])(кофе|кофеёк)(?![\p{L}])/giu, emoji: "☕" },
  { pattern: /(?<![\p{L}])(пицц[а-я]*)(?![\p{L}])/giu, emoji: "🍕" },
  { pattern: /(?<![\p{L}])(смех|смешн[а-я]*|хаха+|ахах+)(?![\p{L}])/giu, emoji: "😂" },
  { pattern: /(?<![\p{L}])(груст[а-я]*|печал[а-я]*)(?![\p{L}])/giu, emoji: "😢" },
  { pattern: /(?<![\p{L}])(привет[а-я]*|здравствуй[а-я]*)(?![\p{L}])/giu, emoji: "👋" },
  { pattern: /(?<![\p{L}])(спасибо|благодар[а-я]*)(?![\p{L}])/giu, emoji: "🙏" },
  { pattern: /(?<![\p{L}])(окей|ок)(?![\p{L}])/giu, emoji: "👌" },
  { pattern: /(?<![\p{L}])(готово|сделано|успех[а-я]*)(?![\p{L}])/giu, emoji: "✅" },
  { pattern: /(?<![\p{L}])(торт[а-я]*|день рождения)(?![\p{L}])/giu, emoji: "🎂" },
  { pattern: /(?<![\p{L}])(цвет[а-я]*|цветы)(?![\p{L}])/giu, emoji: "🌸" },
  { pattern: /(?<![\p{L}])(солнц[а-я]*)(?![\p{L}])/giu, emoji: "☀️" },
  { pattern: /(?<![\p{L}])(луна|ночь|ночи)(?![\p{L}])/giu, emoji: "🌙" },
];

/** Заменить слова на эмодзи, не трогая уже вставленные символы. */
export function emojify(text: string): string {
  let result = text;
  for (const rule of RULES) {
    result = result.replace(rule.pattern, rule.emoji);
  }
  return result;
}

export { RULES as EMOJI_WORD_RULES };
