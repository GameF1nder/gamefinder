import { useEffect, useRef, useState } from 'react';
import type { Game, StoreOffer } from '../games';
import { request, errorMessage } from '../services/http';
import { storeNameKey } from '../services/offers';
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
  const [platform, setPlatform] = useState<string | null | undefined>(undefined);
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
  function selectPlatform(value: string | null) {
    setPlatform(value);
    if (value === 'PC' && !busy && !result) void consult();
  }
  const fetched = result?.ofertas || [];
  const fetchedKeys = new Set(fetched.map(offer => `${offer.currency}:${storeNameKey(offer.name)}`));
  const savedPC = game.offers.filter(offer => offer.platform === 'PC' &&
    !fetchedKeys.has(`${offer.currency}:${storeNameKey(offer.name)}`));
  const liveOffers = platform === 'PC' ? [...fetched, ...savedPC] : undefined;
  return (
    <OfferComparison
      game={game}
      selectedPlatform={platform}
      onPlatformChange={selectPlatform}
      offersOverride={liveOffers}
      preferredCurrency={platform === 'PC' ? 'USD' : undefined}
    >
      {platform === 'PC' && (
        <section aria-label="Fuente de precios de PC" className="space-y-3 rounded-xl border border-blue-500/25 bg-panel p-4">
          <p className="text-xs leading-5 text-slate-400">Precios de PC en USD consultados en CheapShark. Confirma la región de activación antes de comprar.</p>
          {busy && <p role="status" className="text-xs text-blue-400">Consultando precios…</p>}
          {result && !busy && (
            <button disabled={busy} onClick={() => void consult(result.juego?.id)} className="min-h-10 rounded-lg border border-blue-500/30 px-3 py-2 text-xs text-blue-400 hover:bg-blue-500/10">
              Actualizar precios de PC
            </button>
          )}
          {error && <ErrorState message={error} retry={() => void consult(result?.juego?.id)} />}
          {result && !result.candidatos.length && <p role="status" className="text-xs text-slate-400">La fuente no encontró este título.</p>}
          {result && !result.juego && result.candidatos.length > 0 && (
            <fieldset disabled={busy} className="space-y-2">
              <legend className="text-xs">Selecciona la edición que quieres consultar</legend>
              {result.candidatos.map(candidate => (
                <button key={candidate.id} onClick={() => void consult(candidate.id)} className="block min-h-10 w-full rounded-lg border border-blue-500/30 px-3 py-2 text-left text-xs hover:bg-blue-500/10">
                  {candidate.titulo} · {candidate.id}
                </button>
              ))}
            </fieldset>
          )}
          {result?.juego && <p className="text-xs text-slate-300">Edición consultada · {result.juego.titulo}</p>}
          {result?.consultadoEn && <p className="text-[10px] text-slate-400">Consulta en GameFinder · {new Date(result.consultadoEn).toLocaleString('es-CL')}</p>}
          <p className="text-[10px] text-slate-400">Fuente · <a href="https://www.cheapshark.com" target="_blank" rel="noopener noreferrer" className="text-blue-400 underline">CheapShark</a>. Las consultas pueden usar una caché de hasta cinco minutos.</p>
        </section>
      )}
    </OfferComparison>
  );
}
