import { CurrencyProvider } from '../src/context/Currency';
import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render as baseRender, screen, within } from '@testing-library/react';
import LivePrices from '../src/components/LivePrices';
import type { Game } from '../src/games';
import { request } from '../src/services/http';

vi.mock('../src/services/http', async original => ({ ...await original<typeof import('../src/services/http')>(), request: vi.fn() }));
vi.mock('../src/services/currency', async original => ({
  ...await original<typeof import('../src/services/currency')>(),
  obtenerTasas: vi.fn(async () => ({ base: 'USD', tasas: { USD: 1, CLP: 1000, EUR: 0.8 }, fechas: { CLP: '2026-11-28', EUR: '2026-11-28' }, fuente: 'Frankfurter', urlFuente: 'https://frankfurter.dev/' })),
}));
const render = (ui: Parameters<typeof baseRender>[0]) => baseRender(ui, { wrapper: CurrencyProvider });
beforeEach(() => localStorage.removeItem('gamefinder.moneda'));
const game: Game = { id: 'alfa', title: 'Alfa', platforms: ['PC', 'PS5'], genres: [], price: 5000, rating: 0, reviews: 0, description: 'Prueba', offers: [{ storeId: 'local', name: 'Tienda guardada', price: 5000, currency: 'CLP', platform: 'PS5' }] };
beforeEach(() => vi.mocked(request).mockReset());

it('consulta solo por acción del usuario y muestra ofertas USD de la fuente sin mezclarlas con CLP', async () => {
  vi.mocked(request).mockResolvedValue({ fuente: 'CheapShark', candidatos: [{ id: '1', titulo: 'Alfa' }], juego: { id: '1', titulo: 'Alfa' }, ofertas: [{ id: 'd1', storeId: 'cheapshark:1', name: 'Tienda externa', price: 8, currency: 'USD', platform: 'PC', url: 'https://www.cheapshark.com/redirect?dealID=d1' }] });
  render(<LivePrices game={game} />);
  expect(request).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('radio', { name: 'PC' }));
  const table = await screen.findByRole('table', { name: /Precios para PC/ });
  expect(within(table).getByText('USD')).toBeTruthy();
  expect(within(table).getByText('CLP')).toBeTruthy();
  expect(within(table).getByRole('link', { name: /Ver oferta/ }).getAttribute('href')).toContain('cheapshark.com/redirect');
  expect(screen.queryByText('Selecciona la edición que quieres consultar')).toBeNull();
});

it('pide elegir cuando la fuente encuentra varias ediciones', async () => {
  vi.mocked(request).mockResolvedValue({ fuente: 'CheapShark', candidatos: [{ id: '1', titulo: 'Alfa A' }, { id: '2', titulo: 'Alfa B' }], juego: null, ofertas: [] });
  render(<LivePrices game={game} />);
  fireEvent.click(screen.getByRole('radio', { name: 'PC' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Alfa B · 2' }));
  expect(vi.mocked(request).mock.calls[1][0]).toBe('/juegos/alfa/precios-reales?proveedor_id=2');
});

it('muestra errores de la fuente y permite volver a consultar', async () => {
  vi.mocked(request).mockRejectedValueOnce(new Error('Fuente no disponible')).mockResolvedValueOnce({ candidatos: [], juego: null, ofertas: [] });
  render(<LivePrices game={game} />);
  fireEvent.click(screen.getByRole('radio', { name: 'PC' }));
  expect(await screen.findByText('Fuente no disponible')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Volver a intentar' }));
  expect(await screen.findByText('La fuente no encontró este título.')).toBeTruthy();
});

it('exige elegir una edición parcial incluso si hay un solo candidato', async () => {
  vi.mocked(request).mockResolvedValue({ candidatos: [{ id: '9', titulo: 'Alfa Complete Edition' }], juego: null, ofertas: [] });
  render(<LivePrices game={game} />);
  fireEvent.click(screen.getByRole('radio', { name: 'PC' }));
  expect(await screen.findByRole('button', { name: 'Alfa Complete Edition · 9' })).toBeTruthy();
  expect(request).toHaveBeenCalledTimes(1);
});

it('una consola conserva sus ofertas guardadas sin consultar la fuente de PC', () => {
  render(<LivePrices game={{ ...game, platforms: ['PS5'] }} />);
  expect(screen.queryByRole('radio', { name: 'PC' })).toBeNull();
  expect(screen.getByText('Tienda guardada')).toBeTruthy();
  expect(request).not.toHaveBeenCalled();
});

it('filtra las tiendas relacionadas y conserva separadas las ofertas al cambiar entre PC y PlayStation', async () => {
  vi.mocked(request).mockResolvedValue({ candidatos: [{ id: '1', titulo: 'Alfa' }], juego: { id: '1', titulo: 'Alfa' }, ofertas: [
    { id: 'steam', storeId: 'cheapshark:1', name: 'Steam', price: 8, currency: 'USD', platform: 'PC' },
  ] });
  render(<LivePrices game={{ ...game, stores: [
    { _id: 'pc', nombre: 'Steam', plataformas: ['PC'] },
    { _id: 'ps', nombre: 'PlayStation Store', plataformas: ['PS5'], url_base: 'https://store.playstation.com' },
    { _id: 'xbox', nombre: 'Microsoft Store', plataformas: ['Xbox'] },
    { _id: 'unknown', nombre: 'Tienda sin configurar' },
  ] }} />);
  expect(screen.getByText('PlayStation Store')).toBeTruthy();
  expect(screen.queryByText('Steam')).toBeNull();
  expect(screen.queryByText('Microsoft Store')).toBeNull();
  expect(screen.queryByText('Tienda sin configurar')).toBeNull();
  expect(screen.getByText('Sin precio registrado')).toBeTruthy();
  expect(screen.getByRole('link', { name: 'Ir a la tienda PlayStation Store (nueva pestaña)' }).getAttribute('href')).toBe('https://store.playstation.com/');
  fireEvent.click(screen.getByRole('radio', { name: 'PC' }));
  await screen.findByText('Edición consultada · Alfa');
  expect(screen.getAllByText('Steam')).toHaveLength(1);
  expect(screen.queryByText('PlayStation Store')).toBeNull();
  fireEvent.click(screen.getByRole('radio', { name: 'PS5' }));
  expect(screen.getByText('PlayStation Store')).toBeTruthy();
  expect(screen.queryByText('Steam')).toBeNull();
  fireEvent.click(screen.getByRole('radio', { name: 'PC' }));
  expect(request).toHaveBeenCalledTimes(1);
});

it('seleccionar PC que ya estaba marcado consulta la fuente una sola vez', async () => {
  vi.mocked(request).mockResolvedValue({ candidatos: [], juego: null, ofertas: [] });
  render(<LivePrices game={{ ...game, offers: [{ storeId: 'pc', name: 'PC guardado', price: 5, currency: 'USD', platform: 'PC' }] }} />);
  fireEvent.click(screen.getByRole('radio', { name: 'PC' }));
  await screen.findByText('La fuente no encontró este título.');
  expect(request).toHaveBeenCalledTimes(1);
});

it('prioriza la fuente para una misma tienda y moneda y conserva las ofertas guardadas en CLP', async () => {
  vi.mocked(request).mockResolvedValue({ candidatos: [{ id: '1', titulo: 'Alfa' }], juego: { id: '1', titulo: 'Alfa' }, ofertas: [
    { storeId: 'cheapshark:1', name: 'Steam', price: 8, currency: 'USD', platform: 'PC' },
  ] });
  render(<LivePrices game={{ ...game, offers: [
    { storeId: 'mongo-steam', name: 'steam', price: 9, currency: 'USD', platform: 'PC' },
    { storeId: 'eneba', name: 'eneba', price: 3000, currency: 'CLP', platform: 'PC' },
    ...game.offers,
  ] }} />);
  fireEvent.click(screen.getByRole('radio', { name: 'PC' }));
  await screen.findByText('Edición consultada · Alfa');
  const table = () => within(screen.getByRole('table'));
  fireEvent.change(screen.getByLabelText('Moneda'), { target: { value: 'USD' } });
  expect(table().getByText('Steam')).toBeTruthy();
  expect(table().queryByText('steam')).toBeNull();
  expect(table().getAllByRole('row')).toHaveLength(3);
  fireEvent.change(screen.getByLabelText('Moneda'), { target: { value: 'CLP' } });
  expect(table().getByText('eneba')).toBeTruthy();
  expect(table().getByText('Steam')).toBeTruthy();
  fireEvent.click(screen.getByRole('radio', { name: 'PS5' }));
  expect(table().getByText('Tienda guardada')).toBeTruthy();
  fireEvent.click(screen.getByRole('radio', { name: 'PC' }));
  expect(screen.getByLabelText('Moneda')).toHaveProperty('value', 'CLP');
  expect(table().getByText('Steam')).toBeTruthy();
});
