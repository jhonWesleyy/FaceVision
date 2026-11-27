/**
 * Formatação de números para a interface (pt-BR).
 */

/** Número com `digits` casas decimais e vírgula como separador (ex.: 0.912 → "0,91"). */
export function formatDecimal(value: number, digits = 2): string {
  return value.toFixed(digits).replace(".", ",");
}
