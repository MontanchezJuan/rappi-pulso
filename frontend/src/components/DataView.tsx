import { useEffect, useState } from "react";
import type { Filters, TablePage } from "../api";
import { api } from "../api";
import { formatNumber } from "../format";
import { Empty, Failure, Loading } from "./States";

export function DataView({ filters, version }: { filters: Filters; version: number }) {
  const [page, setPage] = useState(1);
  const [data, setData] = useState<TablePage | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => setPage(1), [filters, version]);
  useEffect(() => {
    const control = new AbortController();
    api.table(filters, page, control.signal).then((d) => { setData(d); setError(""); })
      .catch((e: Error) => { if (e.name !== "AbortError") setError(e.message); });
    return () => control.abort();
  }, [filters, page, version, retry]);

  if (error) return <Failure message={error} onRetry={() => setRetry(retry + 1)} />;
  if (!data) return <Loading />;
  if (!data.total) return <Empty reason="No hay registros con estos filtros." />;
  const pages = Math.ceil(data.total / data.tamano);
  return (
    <section className="panel">
      <header>
        <h2>{formatNumber(data.total)} registros después de la limpieza</h2>
        <div className="tools">
          <button disabled={page <= 1} onClick={() => setPage(page - 1)}>Anterior</button>
          <span>Página {formatNumber(data.pagina)} de {formatNumber(pages)}</span>
          <button disabled={page >= pages} onClick={() => setPage(page + 1)}>Siguiente</button>
        </div>
      </header>
      <div className="scroll"><table>
        <thead><tr>{data.columnas.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>{data.filas.map((row, i) => (
          <tr key={i}>{data.columnas.map((c) => (
            <td key={c} className={typeof row[c] === "number" ? "num left" : ""}>
              {row[c] === null ? <span className="muted">Vacío</span> : typeof row[c] === "number" ? formatNumber(row[c]) : row[c]}
            </td>))}
          </tr>))}
        </tbody>
      </table></div>
    </section>
  );
}
