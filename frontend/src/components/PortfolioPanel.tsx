"use client";

import React, { useState } from "react";
import { PortfolioData } from "@/lib/api";

interface PortfolioPanelProps {
  portfolio: PortfolioData | null;
}

function RadarChartSVG({ avgScore, solvedCount }: { avgScore: number; solvedCount: number }) {
  const base = Math.max(2.0, Math.min(5.0, avgScore || 3.8));
  const scores = [
    Math.min(5, base + 0.2),
    Math.min(5, base - 0.1 + solvedCount * 0.05),
    Math.min(5, base + 0.1),
    Math.min(5, base - 0.2),
    Math.min(5, base + 0.15),
  ];
  const labels = ["Analitik", "Sistem", "Veri/Metrik", "Risk", "İletişim"];
  const cx = 130;
  const cy = 120;
  const radius = 85;

  const point = (idx: number, val: number) => {
    const angle = (Math.PI * 2 * idx) / 5 - Math.PI / 2;
    const r = (val / 5) * radius;
    return [cx + r * Math.cos(angle), cy + r * Math.sin(angle)];
  };

  const poly = scores.map((s, i) => point(i, s).join(",")).join(" ");

  return (
    <svg viewBox="0 0 260 245" className="w-full max-w-xs mx-auto">
      {[1, 2, 3, 4, 5].map((lvl) => (
        <polygon
          key={lvl}
          points={[0, 1, 2, 3, 4].map((i) => point(i, lvl).join(",")).join(" ")}
          fill="none"
          stroke="#E2E8F0"
          strokeWidth="1"
        />
      ))}
      {[0, 1, 2, 3, 4].map((i) => {
        const [x, y] = point(i, 5);
        const [lx, ly] = point(i, 5.9);
        return (
          <g key={i}>
            <line x1={cx} y1={cy} x2={x} y2={y} stroke="#E2E8F0" strokeWidth="1" />
            <text x={lx} y={ly} textAnchor="middle" className="fill-slate-600 text-[10px] font-semibold">
              {labels[i]}
            </text>
          </g>
        );
      })}
      <polygon points={poly} fill="rgba(6, 182, 212, 0.25)" stroke="#0891B2" strokeWidth="2" />
      {scores.map((s, i) => {
        const [x, y] = point(i, s);
        return <circle key={i} cx={x} cy={y} r="3.5" fill="#0F172A" />;
      })}
    </svg>
  );
}

export default function PortfolioPanel({ portfolio }: PortfolioPanelProps) {
  const [copied, setCopied] = useState(false);

  if (!portfolio) {
    return (
      <div className="bg-white border border-slate-200 rounded-2xl p-8 text-center text-sm text-slate-500">
        Portföy verisi yükleniyor...
      </div>
    );
  }

  const level = Math.floor(portfolio.xp / 500) + 1;
  const pct = Math.min(100, Math.round(((portfolio.xp % 500) / 500) * 100));

  function copyLink() {
    const url = `${window.location.origin}/?portfolio=${portfolio?.user_id}`;
    navigator.clipboard?.writeText(url).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 2500);
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900">Yetkinlik Gelişim Radarı</h2>
            <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-cyan-50 text-cyan-700">
              Ort. {portfolio.avg_score} / 5.0
            </span>
          </div>
          <RadarChartSVG avgScore={portfolio.avg_score} solvedCount={portfolio.submissions.length} />
        </div>

        <div className="lg:col-span-7 bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-slate-900">{portfolio.full_name}</h2>
              <p className="text-xs text-slate-500">
                {portfolio.university || "Üniversite"} · {portfolio.department || "Bölüm"}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {portfolio.academy_approved && (
                <span className="text-[11px] font-bold px-2.5 py-1 rounded-full bg-emerald-100 text-emerald-800">
                  ✓ Akademi Onaylı Portföy
                </span>
              )}
              <button
                onClick={copyLink}
                className="px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-cyan-600 text-white text-xs font-semibold transition"
              >
                {copied ? "Bağlantı Kopyalandı!" : "Portföyü Paylaş"}
              </button>
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="flex justify-between text-xs font-semibold text-slate-700">
              <span>Seviye {level}</span>
              <span>{portfolio.xp} XP</span>
            </div>
            <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
              <div className="h-full bg-gradient-to-r from-cyan-500 to-blue-600 rounded-full" style={{ width: `${pct}%` }} />
            </div>
          </div>

          <div className="space-y-2">
            <div className="text-xs font-bold text-slate-700">Kazanılan Rozetler ({portfolio.badges.length})</div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
              {portfolio.badges.length === 0 ? (
                <p className="col-span-full text-xs text-slate-400">Henüz rozet açılmadı. İlk vakanı çöz!</p>
              ) : (
                portfolio.badges.map((b, i) => (
                  <div key={i} className="p-3 rounded-xl bg-amber-50/70 border border-amber-200 text-xs">
                    <div className="font-bold text-amber-900">{b.name}</div>
                    <div className="text-[11px] text-amber-800/80 mt-0.5">{b.desc}</div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-3">
        <h3 className="text-sm font-bold text-slate-900">Doğrulanmış 0–5 Rubrik Vaka Geçmişi</h3>
        {portfolio.submissions.length === 0 ? (
          <p className="text-xs text-slate-500">Bu oturumda henüz değerlendirilmiş vaka yok. AI Stüdyodan bir vaka çözün.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead>
                <tr className="border-b text-slate-500 text-xs uppercase">
                  <th className="py-2 pr-3">Vaka ID</th>
                  <th className="py-2 pr-3">0–5 Skor</th>
                  <th className="py-2 pr-3">Seviye</th>
                  <th className="py-2 pr-3">XP</th>
                  <th className="py-2 text-right">Gecikme</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {portfolio.submissions.map((s) => (
                  <tr key={s.task_id}>
                    <td className="py-2.5 pr-3 font-semibold text-slate-800">{s.case_id}</td>
                    <td className="py-2.5 pr-3 font-bold text-emerald-700">{s.overall_score} / 5.0</td>
                    <td className="py-2.5 pr-3">{s.tier}</td>
                    <td className="py-2.5 pr-3 text-amber-700 font-semibold">+{s.xp_awarded} XP</td>
                    <td className="py-2.5 text-right text-slate-500">{s.latency_ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
