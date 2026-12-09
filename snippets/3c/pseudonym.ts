type Entity = {
  type: string;
  value: string;
};

export function pseudonymize(
  text: string,
  entities: Entity[]
) {
  const mapping = new Map<string, string>();

  // Dłuższe fragmenty przetwarzamy jako pierwsze.
  const sorted = [...entities]
    .filter(e => e.value.length > 0)
    .sort((a, b) => b.value.length - a.value.length);

  const seen = new Set<string>();

  for (const entity of sorted) {
    if (seen.has(entity.value)) continue;

    if (!text.includes(entity.value)) continue;

    seen.add(entity.value);

    const token =
      `[[${entity.type}_${mapping.size + 1}]]`;

    mapping.set(token, entity.value);
  }

  // Zamiana w pojedynczym przebiegu, aby nowo
  // wstawione znaczniki nie podlegały podmianie.
  const escapeRegex = (s: string) =>
    s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

  const reverse = new Map(
    [...mapping].map(([token, value]) => [value, token])
  );

  const alternatives = [...reverse.keys()]
    .map(escapeRegex)
    .join('|');

  const transformed = alternatives
    ? text.replace(
        new RegExp(alternatives, 'gu'),
        value => reverse.get(value)!
      )
    : text;

  return {
    transformed,
    mapping
  };
}

export function restore(
  text: string,
  mapping: Map<string, string>
) {
  return text.replace(
    /\[\[[A-Z_]+_\d+\]\]/g,
    token => mapping.get(token) ?? token
  );
}
