import { useEffect, useRef, useState } from 'react';
import type { Game, StoreOffer } from '../games';
import { request, errorMessage } from '../services/http';
import { ErrorState } from './Status';
import OfferComparison from './OfferComparison';

interface LiveResult {
  fuente: string;
  candidatos: { id: string; titulo: string }[];
  juego: { id: string; titulo: string } | null;
  ofertas: StoreOffer[];
  consultadoEn?: string;
}

export default function LivePrices({ game }: { game: Game }) {
  const [result, setResult] = useState<LiveResult | null>(null);
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  async function consult(providerId?: string) {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setBusy(true); setError('');
    const query = providerId ? `?proveedor_id=${encodeURIComponent(providerId)}` : '';
    try {
      const next = await request<LiveResult>(`/juegos/${encodeURIComponent(game.id)}/precios-reales${query}`, { signal: current.signal }, 40000);
      if (!current.signal.aborted) setResult(next);
    } catch (e) {
      if (!current.signal.aborted) setError(errorMessage(e));
    } finally {
      if (!current.signal.aborted) setBusy(false);
    }
  }
  const externalGame = result?.juego ? { ...game, title: result.juego.titulo, platforms: ['PC'], offers: result.ofertas } : null;
  return <div className="space-y-4">
    <section aria-label="Precios reales de PC" className="space-y-3 rounded-xl border border-blue-500/25 bg-panel p-4">
      <h2 className="text-sm font-bold">Precios reales de PC</h2>
      <p className="text-xs leading-5 text-slate-400">Consulta las tiendas cubiertas por CheapShark. Precios en USD. Confirma la región de activación antes de comprar.</p>
      {game.platforms.includes('PC') ? <>
        <button disabled={busy} onClick={() => void consult(result?.juego?.id)} className="min-h-10 rounded-lg bg-blue-600 px-4 py-2 text-xs font-bold text-white hover:bg-blue-500 disabled:opacity-50">{busy ? 'Consultando precios…' : result ? 'Volver a consultar precios' : 'Consultar precios reales de PC'}</button>
        {error && <ErrorState message={error} retry={() => void consult(result?.juego?.id)} />}
        {result && !result.candidatos.length && <p role="status" className="text-xs text-slate-400">La fuente no encontró este título.</p>}
        {result && !result.juego && result.candidatos.length > 0 && <fieldset disabled={busy} className="space-y-2"><legend className="text-xs">Selecciona la edición que quieres consultar</legend>{result.candidatos.map(candidate => <button key={candidate.id} onClick={() => void consult(candidate.id)} className="block min-h-10 w-full rounded-lg border border-blue-500/30 px-3 py-2 text-left text-xs hover:bg-blue-500/10">{candidate.titulo} · {candidate.id}</button>)}</fieldset>}
      </> : <p className="text-xs text-slate-400">Esta fuente cubre juegos de PC. Las ofertas registradas de otras plataformas aparecen abajo.</p>}
      {result?.juego && <p className="text-xs text-slate-300">Edición consultada · {result.juego.titulo}</p>}
      {result?.consultadoEn && <p className="text-[10px] text-slate-400">Consulta en GameFinder · {new Date(result.consultadoEn).toLocaleString('es-CL')}</p>}
      <p className="text-[10px] text-slate-400">Fuente · <a href="https://www.cheapshark.com" target="_blank" rel="noopener noreferrer" className="text-blue-400 underline">CheapShark</a>. Las consultas pueden usar una caché de hasta cinco minutos.</p>
    </section>
    {externalGame && <OfferComparison game={externalGame} />}
    <details open={!externalGame} className="rounded-xl border border-blue-500/25 bg-panel p-3">
      <summary className="cursor-pointer py-2 text-xs font-bold">Precios guardados en GameFinder</summary>
      <p className="mb-3 mt-2 text-xs leading-5 text-slate-400">Datos registrados previamente. Revisa sus enlaces y fecha de actualización.</p>
      <OfferComparison game={game} />
    </details>
  </div>;
}
