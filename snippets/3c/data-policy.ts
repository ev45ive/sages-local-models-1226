export type Sensitivity =
  | 'PUBLIC'
  | 'INTERNAL'
  | 'CONFIDENTIAL'
  | 'RESTRICTED'
  | 'UNKNOWN';

export type Provenance =
  | 'approved-catalog'
  | 'user-input'
  | 'sql'
  | 'rag'
  | 'llm'
  | 'system';

export interface Data<T> {
  value: T;
  sensitivity: Sensitivity;
  source: Provenance;
}

const rank: Record<Sensitivity, number> = {
  PUBLIC: 0,
  INTERNAL: 1,
  CONFIDENTIAL: 2,
  RESTRICTED: 3,
  UNKNOWN: 4
};

export function derive<T>(
  value: T,
  inputs: Data<unknown>[]
): Data<T> {
  const sensitivity = inputs.reduce<Sensitivity>(
    (current, input) =>
      rank[input.sensitivity] > rank[current]
        ? input.sensitivity
        : current,
    inputs.length ? 'PUBLIC' : 'UNKNOWN'
  );

  return {
    value,
    sensitivity,
    source: 'llm'
  };
}
```
