const patterns = {
  PESEL: /\b\d{11}\b/gu,

  EMAIL:
    /[\w.+-]+@[\w.-]+\.[a-z]{2,}/giu,

  PHONE:
    /(?<!\d)(?:\+48[\s-]?)?(?:\d[\s-]?){8}\d(?!\d)/gu,

  IBAN_PL:
    /\bPL(?:[\s-]?\d){26}\b/giu
};

export function detectPII(text: string) {
  const findings = [];

  for (const [type, regex] of Object.entries(patterns)) {
    for (const match of text.matchAll(regex)) {
      findings.push({
        type,
        start: match.index,
        end: match.index + match[0].length,
        value: match[0]
      });
    }
  }

  return findings;
}
