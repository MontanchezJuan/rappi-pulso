import type { Quality } from "../api";
import { formatNumber } from "../format";

export function QualityView({ quality: q }: { quality: Quality }) {
  const removed = q.filas_originales - q.filas_finales;
  const examples = q.ejemplos_conflicto;
  return (
    <>
      <p className="headline">
        {removed === 0 ? "Se conservaron todas las filas." :
          `Se conservaron ${formatNumber(q.filas_finales)} de ${formatNumber(q.filas_originales)} filas.`}
      </p>
      <dl className="kpis">
        <div><dt>Duplicados exactos</dt><dd className="value">{formatNumber(q.duplicados_exactos)}</dd><dd className="muted">Se conservó una copia</dd></div>
        <div><dt>Lecturas en conflicto</dt><dd className="value">{formatNumber(q.claves_en_conflicto)}</dd><dd className="muted">{q.claves_en_conflicto ? `Mismo registro, distinto valor: ${q.criterio_conflictos}` : "Ninguna"}</dd></div>
        <div><dt>Filas sin fecha válida</dt><dd className="value">{formatNumber(q.filas_sin_fecha)}</dd><dd className="muted">Se excluyen del análisis</dd></div>
        <div><dt>Archivos leídos</dt><dd className="value">{formatNumber(q.archivos.filter((a) => a.estado === "leído").length)}</dd><dd className="muted">de {formatNumber(q.archivos.length)}</dd></div>
      </dl>
      {q.avisos.length > 0 && (
        <section className="panel"><header><h2>Avisos de la carga</h2></header>
          <ul className="notices">{q.avisos.map((a) => <li key={a}>{a}</li>)}</ul></section>
      )}
      <section className="panel">
        <header><h2>Estado de cada columna</h2></header>
        <div className="scroll"><table>
          <thead><tr><th>Columna</th><th>Uso</th><th className="num">Vacíos</th><th className="num">No interpretables</th><th className="num">Fuera de rango</th><th className="num">Ceros</th><th className="num">Valores distintos</th></tr></thead>
          <tbody>{q.columnas.map((c) => (
            <tr key={c.columna}>
              <td>{c.columna}</td><td>{c.rol}</td>
              <td className="num">{formatNumber(c.faltantes)}{c.faltantes > 0 && ` (${formatNumber(c.faltantes_pct)} %)`}</td>
              <td className="num">{formatNumber(c.no_interpretables)}</td><td className="num">{formatNumber(c.fuera_de_rango)}</td>
              <td className="num">{c.ceros === null ? "" : formatNumber(c.ceros)}</td><td className="num">{formatNumber(c.distintos)}</td>
            </tr>))}
          </tbody>
        </table></div>
        <p className="note">Los valores no interpretables y fuera de rango se tratan como faltantes. Los ceros se conservan.</p>
      </section>
      {examples.length > 0 && (
        <section className="panel">
          <header><h2>Ejemplos de lecturas en conflicto</h2></header>
          <div className="scroll"><table>
            <thead><tr>{Object.keys(examples[0]).map((k) => <th key={k}>{k === "_archivo" ? "archivo" : k}</th>)}</tr></thead>
            <tbody>{examples.map((row, i) => <tr key={i}>{Object.values(row).map((v, j) => <td key={j}>{v ?? "Vacío"}</td>)}</tr>)}</tbody>
          </table></div>
        </section>
      )}
    </>
  );
}
