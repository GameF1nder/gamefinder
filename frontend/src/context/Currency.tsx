import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { money } from '../games';
import { currencies, isCurrency, convertAmount, obtenerTasas, type Currency, type ExchangeRates } from '../services/currency';

const preferenceKey = 'gamefinder.moneda';
interface CurrencyState {
  currency: Currency;
  setCurrency: (currency: Currency) => void;
  rates: ExchangeRates | null;
  error: string;
  refresh: () => void;
}
const CurrencyContext = createContext<CurrencyState | null>(null);

function savedCurrency(): Currency {
  try {
    const saved = localStorage.getItem(preferenceKey);
    return saved && isCurrency(saved) ? saved : 'CLP';
  } catch { return 'CLP'; }
}

export function CurrencyProvider({ children }: { children: ReactNode }) {
  const [currency, updateCurrency] = useState<Currency>(savedCurrency);
  const [rates, setRates] = useState<ExchangeRates | null>(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const next = await obtenerTasas(controller.signal);
        if (!controller.signal.aborted) { setRates(next); setError(''); }
      } catch {
        if (!controller.signal.aborted) { setRates(null); setError('Cambio no disponible. Los importes conservan su moneda original.'); }
      }
    }
    void load();
    const timer = setInterval(() => void load(), 3_600_000);
    return () => { controller.abort(); clearInterval(timer); };
  }, [reload]);
  function setCurrency(next: Currency) {
    updateCurrency(next);
    try { localStorage.setItem(preferenceKey, next); } catch { /* La elección sigue activa durante esta sesión. */ }
  }
  return <CurrencyContext.Provider value={{ currency, setCurrency, rates, error, refresh: () => setReload(value => value + 1) }}>{children}</CurrencyContext.Provider>;
}

export function useCurrency() {
  const state = useContext(CurrencyContext);
  const currency = state?.currency || 'CLP';
  const rates = state?.rates || null;
  function formatPrice(value: number | null | undefined, original = 'CLP') {
    if (value == null) return money(value, original);
    const amount = convertAmount(value, original, currency, rates);
    if (amount === null) return `${money(value, original)} ${original}`;
    return `${original === currency ? '' : '≈ '}${money(amount, currency)}`;
  }
  return { currency, rates, formatPrice };
}

export function CurrencyPicker({ label = 'Moneda', compact = false }: { label?: string; compact?: boolean }) {
  const state = useContext(CurrencyContext);
  if (!state) return null;
  return <label className="flex items-center gap-1 text-[10px] text-slate-400"><span className={compact ? 'sr-only' : ''}>{label}</span>
    <select aria-label={label} value={state.currency} onChange={event => { if (isCurrency(event.target.value)) state.setCurrency(event.target.value); }} className="min-h-10 rounded-lg border border-blue-500/25 bg-field px-2 text-xs text-fg">
      {currencies.map(currency => <option key={currency}>{currency}</option>)}
    </select>
  </label>;
}

export function ExchangeNotice() {
  const state = useContext(CurrencyContext);
  if (!state) return null;
  if (state.error) return <div aria-live="polite" className="text-[10px] leading-5 text-amber-300">{state.error}<button onClick={state.refresh} className="ml-2 min-h-8 text-blue-400 underline">Reintentar conversión</button></div>;
  if (!state.rates) return <p aria-live="polite" className="text-[10px] text-slate-400">Cargando tipo de cambio…</p>;
  const dates = [...new Set(Object.values(state.rates.fechas))].sort();
  return <p className="text-[10px] leading-5 text-slate-400">≈ Conversión de referencia a {state.currency}. Tasas del {dates.join(' / ')} · <a href="https://frankfurter.dev/" target="_blank" rel="noopener noreferrer" className="text-blue-400 underline">Frankfurter</a>. La tienda cobra en su moneda original.</p>;
}
