import { useState } from "react";
import { ArrowRight, CheckCheck, Layers3 } from "lucide-react";
import type { Analytics } from "../api/client";

const severityLabels: Record<string, string> = {
  critical: "Critical", high: "High", medium: "Medium", low: "Low", info: "Informational",
};
const categories2021: Record<string, string> = {
  A01: "Access control", A02: "Cryptography", A03: "Injection", A04: "Insecure design",
  A05: "Configuration", A06: "Vulnerable components", A07: "Authentication",
  A08: "Software integrity", A09: "Logging and monitoring", A10: "Server-side requests",
};

function sourcesFrom(categories: Analytics["owasp_categories"]) {
  const sorted = Object.entries(categories).filter(([,count]) => count > 0).sort((a,b) => b[1] - a[1]);
  const visible = sorted.length > 6 ? sorted.slice(0,5) : sorted;
  const sources = visible.map(([key,count]) => {
    const id = key.match(/^A(\d\d):2021\b/i);
    return { key, count, label: id ? categories2021["A"+id[1]] ?? key : key };
  });
  if (sorted.length > visible.length) {
    sources.push({key: "remainder", label: "Other categories", count: sorted.slice(5).reduce((n,[,value]) => n+value,0)});
  }
  return sources;
}

type Segment = { key: string; count: number; share: number; start: number };
function getSeries(counts: Record<string,number>, total: number) {
  let start = 0;
  return [...new Set([...Object.keys(severityLabels), ...Object.keys(counts)])].map(key => {
    const count = counts[key] ?? 0;
    const share = count / total * 100;
    const segment = { key, count, share, start };
    start += share;
    return segment;
  });
}

function Rings({ series, rate, selected, sources }: {
  series: Segment[]; rate: number; selected?: Segment; sources: ReturnType<typeof sourcesFrom>;
}) {
  // The SVG and the source list share the same height. Each connector starts at its row midpoint.
  const segments = series.filter(s => s.count > 0);
  const max = sources[0]?.count || 1;
  return <div className="ring-field">
    <svg viewBox="0 0 600 420" aria-hidden="true" className="rings">
      {sources.map(({ key, count },index) => {
        const y = 420 * (index + .5) / sources.length;
        const angle = ((y - 210) / 210) * 1.05;
        const endX = 300 - 188 * Math.cos(angle);
        const endY = 210 + 188 * Math.sin(angle);
        return <g key={key}>
          <path d={`M0 ${y} C${endX*.43} ${y} ${endX*.55} ${endY} ${endX} ${endY}`}
            fill="none" stroke="#6579ee" strokeWidth={1+count/max*1.8} opacity={.4+count/max*.4}/>
          <circle cx="1" cy={y} r="3" fill="#8595ff"/>
          <circle cx={endX} cy={endY} r="3.5" fill="#a2aeff" stroke="#15182d" strokeWidth="1.5"/>
        </g>;
      })}
      <g transform="translate(300 210)">
        <circle r="188" fill="none" stroke="#343955"/>
        {Array.from({length:120},(_,i) => <line key={i} transform={`rotate(${i*3})`}
          y1="-178" y2={i%5 ? -173 : -166} stroke={i%5 ? "#383d58" : "#757eaa"} strokeWidth={i%5 ? 1 : 1.6}/>)}
        <g transform="rotate(-90)" fill="none">
          <circle r="151" stroke="#222842" strokeWidth="15"/>
          {segments.map(s => {
            const gap = segments.length === 1 ? 0 : Math.min(.45,s.share*.18);
            return <circle key={s.key} className={`segment ${s.key}`} r="151" pathLength="100"
              stroke="currentColor" strokeWidth="15" strokeDasharray={`${s.share-gap} ${100-s.share+gap}`}
              strokeDashoffset={-s.start} opacity={selected && selected.key !== s.key ? .2 : 1}/>;
          })}
          <circle r="128" stroke="#292f4e" strokeWidth="4"/>
          {rate > 0 && <circle r="128" stroke="var(--success)" pathLength="100"
            strokeDasharray={`${rate} ${100-rate}`} strokeWidth="4"/>}
        </g>
        <circle r="112" fill="#10132a" stroke="#232949"/>
      </g>
    </svg>
    <div className="ring-value" aria-live="polite">
      <strong>{(selected?.count ?? series.reduce((n,s)=>n+s.count,0)).toLocaleString()}</strong>
      <span>{selected ? (severityLabels[selected.key] ?? selected.key) + " findings" : "TOTAL FINDINGS"}</span>
      {selected && <small>{Number(selected.share.toFixed(1))}% of total</small>}
    </div>
  </div>;
}

export function ExposureMap({data, openAnalytics, openFindings}: {
  data: Analytics; openAnalytics: () => void; openFindings: () => void;
}) {
  const [focus,setFocus] = useState("");
  const counts = data.vulnerability_distribution;
  const total = Object.values(counts).reduce((sum,n)=>sum+n,0);
  const sources = sourcesFrom(data.owasp_categories);
  if (!total) return <section className="empty-state exposure-blank">
    <h2>No stored findings yet</h2>
    <p>Finding severity and resolution will appear here when an assessment has recorded findings.</p>
    <button className="quiet-action" onClick={openFindings}>View findings <ArrowRight size={15}/></button>
  </section>;

  const series = getSeries(counts,total);
  const selected = series.find(s => s.key === focus);
  return <section className="exposure-map" aria-label="Workspace exposure">
    <div className="map-heading">
      <h2>Exposure sources</h2>
      <button className="quiet-action" onClick={openAnalytics}>View analytics <ArrowRight size={15}/></button>
    </div>
    <div className="map-body">
      <div className="source-list">
        {sources.length ? sources.map(({key,label,count}) =>
          <div className="source-line" key={key}>
            <Layers3 size={16} strokeWidth={1.6}/>
            <span title={key}>{label}</span><strong>{count.toLocaleString()}</strong>
          </div>) : <p>No category data available.</p>}
      </div>
      <Rings series={series} selected={selected} rate={data.remediation_rate} sources={sources}/>
      <div className="breakdown">
        <h2>Severity</h2>
        <div role="group" aria-label="Highlight severity">
          {series.map(s => <button key={s.key} className={`severity-line ${s.key}`}
            aria-pressed={focus===s.key} onClick={() => setFocus(focus === s.key ? "" : s.key)}>
            <i/><span>{severityLabels[s.key] ?? s.key}</span><strong>{s.count.toLocaleString()}</strong>
          </button>)}
        </div>
        <div className="resolution">
          <CheckCheck size={17}/><span>Resolved</span><strong>{data.remediation_rate}%</strong>
        </div>
        <button className="quiet-action" onClick={openFindings}>View findings <ArrowRight size={15}/></button>
      </div>
    </div>
  </section>;
}
