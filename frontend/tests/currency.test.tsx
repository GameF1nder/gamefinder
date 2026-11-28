import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { CurrencyPicker, CurrencyProvider, ExchangeNotice, useCurrency } from '../src/context/Currency';
import { convertAmount, obtenerTasas, type ExchangeRates } from '../src/services/currency';
import { money } from '../src/games';

vi.mock('../src/services/currency', async original => ({ ...await original<typeof import('../src/services/currency')>(), obtenerTasas: vi.fn() }));
const rates: ExchangeRates = { base: 'USD', tasas: { USD: 1, CLP: 1000, EUR: 0.8 }, fechas: { CLP: '2026-11-28', EUR: '2026-11-28' }, fuente: 'Frankfurter', urlFuente: 'https://frankfurter.dev/' };
beforeEach(() => { localStorage.clear(); vi.mocked(obtenerTasas).mockReset().mockResolvedValue(rates); });

function Prices() {
  const { formatPrice } = useCurrency();
  return <><CurrencyPicker /><p data-testid="price">{formatPrice(10, 'USD')}</p><ExchangeNotice /></>;
}

it('convierte las tres monedas sin redondear antes de comparar', () => {
  expect(convertAmount(10, 'USD', 'CLP', rates)).toBe(10000);
  expect(convertAmount(10000, 'CLP', 'USD', rates)).toBe(10);
  expect(convertAmount(10000, 'CLP', 'EUR', rates)).toBe(8);
  expect(convertAmount(8, 'EUR', 'CLP', rates)).toBe(10000);
  expect(convertAmount(0, 'USD', 'CLP', rates)).toBe(0);
  expect(convertAmount(0.01, 'USD', 'EUR', rates)).toBe(0.008);
  expect(convertAmount(10, 'USD', 'USD', null)).toBe(10);
});

it('rechaza tasas e importes inválidos y conserva explícitamente el original cuando falta conversión', () => {
  expect(convertAmount(10, 'USD', 'CLP', null)).toBeNull();
  expect(convertAmount(10, 'GBP', 'CLP', rates)).toBeNull();
  expect(convertAmount(-1, 'USD', 'CLP', rates)).toBeNull();
  expect(convertAmount(Infinity, 'USD', 'CLP', rates)).toBeNull();
  expect(convertAmount(10, 'USD', 'EUR', { ...rates, tasas: { ...rates.tasas, EUR: NaN } })).toBeNull();
});

it('aplica CLP inicialmente, comparte la elección y la restaura después de volver a abrir la aplicación', async () => {
  const first = render(<CurrencyProvider><Prices /><CurrencyPicker label="Otra vista" /></CurrencyProvider>);
  await screen.findByText(/Tasas del/);
  expect(screen.getByTestId('price').textContent).toBe(`≈ ${money(10000, 'CLP')}`);
  fireEvent.change(screen.getByLabelText('Moneda'), { target: { value: 'EUR' } });
  expect(screen.getByTestId('price').textContent).toBe(`≈ ${money(8, 'EUR')}`);
  expect(screen.getByLabelText('Otra vista')).toHaveProperty('value', 'EUR');
  expect(localStorage.getItem('gamefinder.moneda')).toBe('EUR');
  first.unmount();
  render(<CurrencyProvider><Prices /></CurrencyProvider>);
  await screen.findByText(/Tasas del/);
  expect(screen.getByLabelText('Moneda')).toHaveProperty('value', 'EUR');
});

it('un fallo de la fuente muestra el importe original y permite reintentar', async () => {
  vi.mocked(obtenerTasas).mockRejectedValueOnce(new Error('fallo de proveedor'));
  render(<CurrencyProvider><Prices /></CurrencyProvider>);
  await screen.findByText(/Cambio no disponible/);
  expect(screen.getByTestId('price').textContent).toBe(`${money(10, 'USD')} USD`);
  fireEvent.click(screen.getByRole('button', { name: 'Reintentar conversión' }));
  await screen.findByText(/Tasas del/);
  expect(screen.getByTestId('price').textContent).toBe(`≈ ${money(10000, 'CLP')}`);
});
