import { request } from './http';

export const currencies = ['CLP', 'EUR', 'USD'] as const;
export type Currency = typeof currencies[number];
export interface ExchangeRates {
  base: 'USD';
  tasas: Record<Currency, number>;
  fechas: { CLP: string; EUR: string };
  fuente: string;
  urlFuente: string;
}
export async function obtenerTasas(signal?: AbortSignal): Promise<ExchangeRates> {
  const data = await request<ExchangeRates>('/monedas/tasas', { signal });
  if (data?.base !== 'USD' || !data.tasas || !data.fechas ||
      !currencies.every(currency => Number.isFinite(data.tasas[currency]) && data.tasas[currency] > 0) ||
      !['CLP', 'EUR'].every(currency => /^\d{4}-\d{2}-\d{2}$/.test(data.fechas[currency as 'CLP' | 'EUR']))) {
    throw new Error('Tipo de cambio inesperado');
  }
  return data;
}
export const isCurrency = (value: string): value is Currency => currencies.some(currency => currency === value);

export function convertAmount(value: number, from: string, to: Currency, rates: ExchangeRates | null): number | null {
  if (!Number.isFinite(value) || value < 0) return null;
  if (from === to) return value;
  if (!rates || !isCurrency(from)) return null;
  const source = rates.tasas[from], target = rates.tasas[to];
  if (!Number.isFinite(source) || !Number.isFinite(target) || source <= 0 || target <= 0) return null;
  const amount = value / source * target;
  return Number.isFinite(amount) ? amount : null;
}
