import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import LivePrices from '../src/components/LivePrices';
import type { Game } from '../src/games';
import { request } from '../src/services/http';

vi.mock('../src/services/http', async original => ({ ...await original<typeof import('../src/services/http')>(), request: vi.fn() }));
const game: Game = { id: 'alfa', title: 'Alfa', platforms: ['PC', 'PS5'], genres: [], price: 5000, rating: 0, reviews: 0, description: 'Prueba', offers: [{ storeId: 'local', name: 'Tienda guardada', price: 5000, currency: 'CLP', platform: 'PS5' }] };
beforeEach(() => vi.mocked(request).mockReset());

it('consulta solo por acción del usuario y muestra ofertas USD de la fuente sin mezclarlas con CLP', async () => {
  vi.mocked(request).mockResolvedValue({ fuente: 'CheapShark', candidatos: [{ id: '1', titulo: 'Alfa' }], juego: { id: '1', titulo: 'Alfa' }, ofertas: [{ id: 'd1', storeId: 'cheapshark:1', name: 'Tienda externa', price: 8, currency: 'USD', platform: 'PC', url: 'https://www.cheapshark.com/redirect?dealID=d1' }] });
  render(<LivePrices game={game} />);
  expect(request).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Consultar precios reales de PC' }));
  const table = await screen.findByRole('table', { name: /Precios para PC/ });
  expect(within(table).getByText('USD')).toBeTruthy();
  expect(within(table).queryByText('CLP')).toBeNull();
  expect(within(table).getByRole('link', { name: /Ver oferta/ }).getAttribute('href')).toContain('cheapshark.com/redirect');
  expect(screen.queryByText('Selecciona la edición que quieres consultar')).toBeNull();
});

it('pide elegir cuando la fuente encuentra varias ediciones', async () => {
  vi.mocked(request).mockResolvedValue({ fuente: 'CheapShark', candidatos: [{ id: '1', titulo: 'Alfa A' }, { id: '2', titulo: 'Alfa B' }], juego: null, ofertas: [] });
  render(<LivePrices game={game} />);
  fireEvent.click(screen.getByRole('button', { name: 'Consultar precios reales de PC' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Alfa B · 2' }));
  expect(vi.mocked(request).mock.calls[1][0]).toBe('/juegos/alfa/precios-reales?proveedor_id=2');
});

it('muestra errores de la fuente y permite volver a consultar', async () => {
  vi.mocked(request).mockRejectedValueOnce(new Error('Fuente no disponible')).mockResolvedValueOnce({ candidatos: [], juego: null, ofertas: [] });
  render(<LivePrices game={game} />);
  fireEvent.click(screen.getByRole('button', { name: 'Consultar precios reales de PC' }));
  expect(await screen.findByText('Fuente no disponible')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Volver a intentar' }));
  expect(await screen.findByText('La fuente no encontró este título.')).toBeTruthy();
});

it('exige elegir una edición parcial incluso si hay un solo candidato', async () => {
  vi.mocked(request).mockResolvedValue({ candidatos: [{ id: '9', titulo: 'Alfa Complete Edition' }], juego: null, ofertas: [] });
  render(<LivePrices game={game} />);
  fireEvent.click(screen.getByRole('button', { name: 'Consultar precios reales de PC' }));
  expect(await screen.findByRole('button', { name: 'Alfa Complete Edition · 9' })).toBeTruthy();
  expect(request).toHaveBeenCalledTimes(1);
});

it('una consola conserva sus ofertas guardadas sin consultar la fuente de PC', () => {
  render(<LivePrices game={{ ...game, platforms: ['PS5'] }} />);
  expect(screen.queryByRole('button', { name: 'Consultar precios reales de PC' })).toBeNull();
  expect(screen.getByText('Tienda guardada')).toBeTruthy();
  expect(request).not.toHaveBeenCalled();
});
