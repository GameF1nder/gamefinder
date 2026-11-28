import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render as baseRender, screen, within } from '@testing-library/react';
import { CurrencyProvider } from '../src/context/Currency';
import OfferComparison from '../src/components/OfferComparison';
import type { Game } from '../src/games';
import { request } from '../src/services/http';

vi.mock('../src/services/http', async original => ({ ...await original<typeof import('../src/services/http')>(), request: vi.fn() }));
vi.mock('../src/services/currency', async original => ({
  ...await original<typeof import('../src/services/currency')>(),
  obtenerTasas: vi.fn(async () => ({ base: 'USD', tasas: { USD: 1, CLP: 1000, EUR: 0.8 }, fechas: { CLP: '2026-11-28', EUR: '2026-11-28' }, fuente: 'Frankfurter', urlFuente: 'https://frankfurter.dev/' })),
}));
const render = (ui: Parameters<typeof baseRender>[0]) => baseRender(ui, { wrapper: CurrencyProvider });
beforeEach(() => { localStorage.removeItem('gamefinder.moneda'); vi.mocked(request).mockReset(); });
const game: Game = { id: 'alfa', title: 'Alfa', platforms: ['PC', 'PS5', 'Xbox', 'Switch'], genres: [], price: 5000, rating: 0, reviews: 0, description: 'Prueba',
  stores: [{ _id: 'steam', nombre: 'Steam', plataformas: ['PC'], url_base: 'https://store.steampowered.com' },
    { _id: 'eneba', nombre: 'Eneba', plataformas: ['PC', 'PS5', 'Xbox', 'Switch'], url_base: 'https://www.eneba.com' }],
  offers: [{ storeId: 'steam', name: 'Steam', platform: 'PC', price: 10000, currency: 'CLP', simulated: true },
    ...['PC', 'PS5', 'Xbox', 'Switch'].map((platform, i) => ({ storeId: 'eneba', name: 'Eneba', platform, price: 8000 + i * 1000, currency: 'CLP', simulated: true }))] };

it('muestra Steam solo en PC y Eneba en cada plataforma sin solicitar precios externos', () => {
  render(<OfferComparison game={game} />);
  expect(screen.getByRole('note').textContent).toContain('Precios simulados');
  expect(screen.getByText('Steam')).toBeTruthy();
  for (const platform of ['PS5', 'Xbox', 'Switch']) {
    fireEvent.click(screen.getByRole('radio', { name: platform }));
    expect(screen.queryByText('Steam')).toBeNull();
    const rows = within(screen.getByRole('table'));
    expect(rows.getByText('Eneba')).toBeTruthy();
    expect(rows.getAllByRole('row')).toHaveLength(2); // encabezado y una oferta
  }
  fireEvent.click(screen.getByRole('radio', { name: 'PC' }));
  expect(screen.getByText('Steam')).toBeTruthy();
  expect(request).not.toHaveBeenCalled();
  expect(screen.getByRole('link', { name: /Visitar tienda.*Eneba/ }).getAttribute('href')).toBe('https://www.eneba.com/');
});

it('conserva CLP, EUR y USD y calcula el mínimo únicamente en la plataforma seleccionada', async () => {
  render(<OfferComparison game={game} />);
  expect(screen.getByText('Más barato').closest('tr')?.textContent).toContain('Eneba');
  fireEvent.change(screen.getByLabelText('Moneda'), { target: { value: 'USD' } });
  await screen.findAllByText(/USD/);
  expect(screen.getByText('Más barato').closest('tr')?.textContent).toContain('8,00');
  fireEvent.click(screen.getByRole('radio', { name: 'PS5' }));
  expect(screen.getByLabelText('Moneda')).toHaveProperty('value', 'USD');
  expect(screen.getByText('Más barato').closest('tr')?.textContent).toContain('9,00');
  fireEvent.change(screen.getByLabelText('Moneda'), { target: { value: 'EUR' } });
  expect(screen.getByText('Más barato').closest('tr')?.textContent).toContain('7,20');
  expect(request).not.toHaveBeenCalled();
});
