"use client";

import React, { useEffect, useState } from "react";
import AuthModal from "@/components/AuthModal";
import CompanyPanel from "@/components/CompanyPanel";
import PortfolioPanel from "@/components/PortfolioPanel";
import UniversityPanel from "@/components/UniversityPanel";
import {
  ApiError,
  CaseItem,
  EvaluationResult,
  LeaderboardEntry,
  PortfolioData,
  QuotaStatus,
  UserPublic,
  fetchCases,
  fetchLeaderboard,
  fetchMe,
  fetchPortfolio,
  fetchQuota,
  getStoredToken,
  pollSubmissionResult,
  setStoredToken,
  submitAnswerAsync,
  upgradeToPro,
} from "@/lib/api";

type TabKey = "cases" | "studio" | "portfolio" | "leaderboard" | "company" | "university";

export default function HomePage() {
  const [tab, setTab] = useState<TabKey>("cases");
  const [authOpen, setAuthOpen] = useState(false);
  const [currentUser, setCurrentUser] = useState<UserPublic | null>(null);
  const [quota, setQuota] = useState<QuotaStatus | null>(null);
  const [upgrading, setUpgrading] = useState(false);
  const [quotaExceeded, setQuotaExceeded] = useState(false);
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [catFilter, setCatFilter] = useState("all");
  const [selectedCase, setSelectedCase] = useState<CaseItem | null>(null);
  const [answerText, setAnswerText] = useState("");
  const [hintsOpened, setHintsOpened] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [taskStatus, setTaskStatus] = useState("");
  const [evaluation, setEvaluation] = useState<EvaluationResult | null>(null);
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([]);
  const [uniFilter, setUniFilter] = useState("all");
  const [portfolio, setPortfolio] = useState<PortfolioData | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  async function refreshAll(activeUserId?: string) {
    try {
      const uid = activeUserId || currentUser?.id || "u-demo";
      const [caseList, board, port, q] = await Promise.all([
        fetchCases(),
        fetchLeaderboard(uniFilter),
        fetchPortfolio(uid).catch(() => null),
        fetchQuota(uid).catch(() => null),
      ]);
      setCases(caseList);
      if (caseList.length > 0 && !selectedCase) setSelectedCase(caseList[0]);
      setLeaderboard(board);
      if (port) setPortfolio(port);
      if (q) setQuota(q);
      setErrorMsg("");
    } catch {
      setErrorMsg("Backend API bağlantısı kurulamadı (http://localhost:8000). docker compose up ile başlatın.");
    }
  }

  useEffect(() => {
    const token = getStoredToken();
    if (token) {
      fetchMe()
        .then((u) => {
          setCurrentUser(u);
          refreshAll(u.id);
        })
        .catch(() => {
          setStoredToken(null);
          refreshAll("u-demo");
        });
    } else {
      refreshAll("u-demo");
    }
  }, []);

  useEffect(() => {
    fetchLeaderboard(uniFilter).then(setLeaderboard).catch(() => {});
  }, [uniFilter]);

  async function handleUpgradePro() {
    setUpgrading(true);
    setErrorMsg("");
    try {
      const uid = currentUser?.id || "u-demo";
      const updated = await upgradeToPro(uid);
      setQuota(updated);
      setQuotaExceeded(false);
      if (getStoredToken()) {
        fetchMe().then(setCurrentUser).catch(() => {});
      }
      await refreshAll(uid);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Pro yükseltme sırasında hata oluştu.");
    } finally {
      setUpgrading(false);
    }
  }

  async function handleEvaluate() {
    if (!selectedCase || answerText.trim().length < 15) {
      setErrorMsg("Lütfen en az 15 karakterlik bir çözüm yazın.");
      return;
    }
    setErrorMsg("");
    setQuotaExceeded(false);
    setSubmitting(true);
    setEvaluation(null);
    setTaskStatus("1/3: FastAPI -> HTTP 202 Accepted (Redis/Celery kuyruğu)...");
    try {
      const uid = currentUser?.id || "u-demo";
      const accepted = await submitAnswerAsync({
        user_id: uid,
        case_id: selectedCase.id,
        answer_text: answerText,
        hints_used: hintsOpened,
      });
      setTaskStatus(`2/3: Kuyruk alındı (${accepted.task_id}) · pgvector HNSW + 0–5 LLM değerlendiriliyor...`);
      const result = await pollSubmissionResult(accepted.task_id);
      setEvaluation(result);
      setTaskStatus(`3/3: Tamamlandı · Redis ZSET #${result.leaderboard_rank} (+${result.xp_awarded} XP)`);
      await refreshAll(uid);
      if (getStoredToken()) {
        fetchMe().then(setCurrentUser).catch(() => {});
      }
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 402) {
        setQuotaExceeded(true);
      }
      setErrorMsg(err instanceof Error ? err.message : "Değerlendirme sırasında hata oluştu.");
    } finally {
      setSubmitting(false);
    }
  }

  function handleLogout() {
    setStoredToken(null);
    setCurrentUser(null);
    setQuotaExceeded(false);
    refreshAll("u-demo");
  }

  const filteredCases = cases.filter((c) => catFilter === "all" || c.category === catFilter);
  const isLiveAiModel = evaluation ? !evaluation.model.includes("heuristic") : false;

  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-40 bg-slate-950 text-white border-b border-slate-800">
        <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between gap-3">
          <div className="leading-tight shrink-0">
            <div className="font-bold text-sm sm:text-base tracking-tight">KariyerAI · Full-Stack</div>
            <div className="text-[10px] text-slate-400 hidden sm:block">Next.js + FastAPI + pgvector + Gemini AI + Celery</div>
          </div>

          <nav className="flex items-center gap-1 overflow-x-auto text-xs font-semibold">
            {(
              [
                ["cases", "Vakalar"],
                ["studio", "0–5 Stüdyo"],
                ["portfolio", "Portföy"],
                ["leaderboard", "Liderlik"],
                ["company", "Şirket (B2B)"],
                ["university", "Üniversite"],
              ] as [TabKey, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className={`px-2.5 py-1.5 rounded-lg whitespace-nowrap transition ${
                  tab === key ? "bg-cyan-500 text-slate-950" : "bg-slate-900 text-slate-300 hover:text-white"
                }`}
              >
                {label}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2 shrink-0 text-xs">
            {currentUser ? (
              <>
                <span className="hidden md:inline px-2 py-1 rounded-lg bg-slate-800 text-slate-200">
                  {currentUser.full_name} <span className="text-cyan-400">({currentUser.role})</span>
                </span>
                <span className="px-2 py-1 rounded-lg bg-amber-500/20 text-amber-300 border border-amber-400/30 font-bold">
                  {currentUser.xp} XP
                </span>
                <button
                  onClick={handleLogout}
                  className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-rose-600 text-slate-200 font-semibold transition"
                >
                  Çıkış
                </button>
              </>
            ) : (
              <button
                onClick={() => setAuthOpen(true)}
                className="px-3 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold transition"
              >
                Giriş / Kayıt
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-6 space-y-6">
        {errorMsg && (
          <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-medium flex flex-wrap items-center justify-between gap-3">
            <span>{errorMsg}</span>
            {quotaExceeded && (
              <button
                disabled={upgrading}
                onClick={handleUpgradePro}
                className="px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 text-slate-950 font-bold transition disabled:opacity-50"
              >
                {upgrading ? "Yükseltiliyor..." : `Pro Plana Geç (${quota?.pro_price_tl ?? 149} TL/ay)`}
              </button>
            )}
          </div>
        )}

        {tab === "cases" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h1 className="text-lg font-bold text-slate-900">Çok Disiplinli Gerçek İş Vakaları</h1>
                <p className="text-xs text-slate-500">Şeffaf 0–5 rubrik ve kademeli AI ipucu desteğiyle çözüm üretin</p>
              </div>
              <select
                value={catFilter}
                onChange={(e) => setCatFilter(e.target.value)}
                className="text-xs border border-slate-200 rounded-xl px-3 py-2 bg-white font-semibold"
              >
                <option value="all">Tüm Disiplinler</option>
                <option value="Yazılım & Mimari">Yazılım &amp; Mimari</option>
                <option value="Ürün & Strateji">Ürün &amp; Strateji</option>
                <option value="Veri Bilimi & ML">Veri Bilimi &amp; ML</option>
                <option value="İş & Pazarlama">İş &amp; Pazarlama</option>
              </select>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {filteredCases.map((c) => (
                <div key={c.id} className="bg-white border border-slate-200 rounded-2xl p-5 flex flex-col justify-between gap-4 shadow-sm">
                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-[11px] font-semibold">
                      <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">{c.category}</span>
                      <span className="text-amber-600">+{c.xp_reward} XP</span>
                    </div>
                    <h2 className="font-bold text-slate-900 text-sm">{c.title}</h2>
                    <p className="text-xs text-slate-500">{c.summary}</p>
                    {c.is_sponsored && (
                      <span className="inline-block text-[11px] px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 font-semibold">
                        Sponsor: {c.sponsor_company}
                      </span>
                    )}
                  </div>
                  <button
                    onClick={() => {
                      setSelectedCase(c);
                      setHintsOpened(0);
                      setEvaluation(null);
                      setTab("studio");
                    }}
                    className="w-full py-2 rounded-xl bg-slate-900 hover:bg-cyan-600 text-white text-xs font-semibold transition"
                  >
                    Vakayı Çöz
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === "studio" && selectedCase && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-5 space-y-4">
              <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
                <h2 className="font-bold text-slate-900">{selectedCase.title}</h2>
                <p className="text-xs text-slate-600 leading-relaxed">{selectedCase.description}</p>
                <div className="space-y-2 pt-2">
                  <div className="text-xs font-bold text-slate-800">Şeffaf 0–5 Rubrik Kriterleri</div>
                  {selectedCase.rubric.map((r) => (
                    <div key={r.id} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs">
                      <div className="font-semibold flex justify-between">
                        <span>{r.name}</span>
                        <span>%{r.weight_pct}</span>
                      </div>
                      <p className="text-slate-500 text-[11px] mt-0.5">{r.description}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-2.5">
                <div className="flex items-center justify-between text-xs font-bold">
                  <span>Kademeli AI İpucu ({hintsOpened}/{selectedCase.hints.length})</span>
                  <button
                    disabled={hintsOpened >= selectedCase.hints.length}
                    onClick={() => setHintsOpened((h) => Math.min(selectedCase.hints.length, h + 1))}
                    className="px-2.5 py-1 rounded-lg bg-amber-100 text-amber-900 disabled:opacity-40"
                  >
                    Sonraki İpucu
                  </button>
                </div>
                {selectedCase.hints.slice(0, hintsOpened).map((h) => (
                  <div key={h.level} className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-xs">
                    <div className="font-bold text-amber-900">{h.title}</div>
                    <p className="text-amber-950/90 mt-0.5">{h.text}</p>
                  </div>
                ))}
              </div>
            </div>

            <div className="lg:col-span-7 space-y-4">
              {quota && (
                <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2">
                    <span
                      className={`px-2 py-0.5 rounded-full font-bold uppercase text-[10px] ${
                        quota.unlimited
                          ? "bg-emerald-100 text-emerald-800 border border-emerald-200"
                          : "bg-slate-100 text-slate-700 border border-slate-200"
                      }`}
                    >
                      {quota.plan_tier}
                    </span>
                    <span className="text-slate-600">
                      {quota.unlimited
                        ? `Sınırsız AI değerlendirme ve ipucu cezası yok (${quota.used_submissions} gönderim)`
                        : `Ücretsiz değerlendirme hakkı: ${quota.used_submissions} / ${quota.submission_limit} (Kalan: ${quota.remaining_submissions})`}
                    </span>
                  </div>
                  {!quota.unlimited && (
                    <button
                      disabled={upgrading}
                      onClick={handleUpgradePro}
                      className="px-3 py-1 rounded-lg bg-amber-400 hover:bg-amber-500 text-slate-950 font-bold transition disabled:opacity-50"
                    >
                      {upgrading ? "Yükseltiliyor..." : `Pro'ya Geç (${quota.pro_price_tl} TL/ay)`}
                    </button>
                  )}
                </div>
              )}

              <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
                <textarea
                  rows={10}
                  value={answerText}
                  onChange={(e) => setAnswerText(e.target.value)}
                  placeholder="Açık uçlu çözümünüzü, mimari/metrik kararlarınızı ve trade-off analizlerinizi yazın..."
                  className="w-full p-3 text-sm border border-slate-200 rounded-xl bg-slate-50 focus:outline-none focus:ring-2 focus:ring-cyan-500"
                />
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs text-slate-500">{taskStatus}</span>
                  <button
                    disabled={submitting}
                    onClick={handleEvaluate}
                    className="px-4 py-2 rounded-xl bg-slate-900 hover:bg-cyan-600 text-white text-xs font-semibold disabled:opacity-50"
                  >
                    {submitting ? "Değerlendiriliyor..." : "AI ile Değerlendir (202 Kuyruk)"}
                  </button>
                </div>
              </div>

              {evaluation && (
                <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="text-2xl font-extrabold text-cyan-600">{evaluation.overall_score} / 5.0</div>
                      <div className="text-xs text-slate-500">
                        {evaluation.tier} · pgvector Benzerlik: {evaluation.rag_similarity} · {evaluation.latency_ms} ms
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5 mt-2">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                            isLiveAiModel
                              ? "bg-cyan-50 text-cyan-800 border-cyan-200"
                              : "bg-slate-100 text-slate-700 border-slate-200"
                          }`}
                        >
                          Judge: {evaluation.model}
                        </span>
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-indigo-50 text-indigo-800 border border-indigo-200">
                          RAG: {evaluation.rag_backend}
                        </span>
                      </div>
                    </div>
                    <span className="px-3 py-1 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-xs font-bold">
                      +{evaluation.xp_awarded} XP · ZSET #{evaluation.leaderboard_rank}
                    </span>
                  </div>

                  <div className="space-y-2">
                    {evaluation.criteria_scores.map((cs) => (
                      <div key={cs.criterion_id} className="space-y-1 text-xs">
                        <div className="flex justify-between font-semibold">
                          <span>{cs.name} (%{cs.weight_pct})</span>
                          <span>{cs.score} / 5.0</span>
                        </div>
                        <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                          <div className="h-full bg-cyan-500 rounded-full" style={{ width: `${(cs.score / 5) * 100}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                    <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
                      <div className="font-bold text-emerald-900 mb-1">Güçlü Yönler</div>
                      {evaluation.strengths.length > 0 ? (
                        <ul className="list-disc list-inside space-y-1 text-emerald-900/90">
                          {evaluation.strengths.map((s, i) => <li key={i}>{s}</li>)}
                        </ul>
                      ) : (
                        <p className="text-emerald-900/70 italic">Bu yanıt için öne çıkan güçlü yön bulunamadı.</p>
                      )}
                    </div>
                    <div className="p-3 rounded-xl bg-amber-50 border border-amber-200">
                      <div className="font-bold text-amber-900 mb-1">Eksik Analizi (Gap Analysis)</div>
                      {evaluation.gaps.length > 0 ? (
                        <ul className="list-disc list-inside space-y-1 text-amber-950/90">
                          {evaluation.gaps.map((g, i) => <li key={i}>{g}</li>)}
                        </ul>
                      ) : (
                        <p className="text-amber-900/70 italic">Kritik bir eksik tespit edilmedi.</p>
                      )}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "portfolio" && <PortfolioPanel portfolio={portfolio} />}

        {tab === "leaderboard" && (
          <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-slate-900">Redis ZSET Canlı Liderlik Tablosu</h2>
              <select
                value={uniFilter}
                onChange={(e) => setUniFilter(e.target.value)}
                className="text-xs border rounded-xl px-3 py-1.5 bg-slate-50 font-semibold"
              >
                <option value="all">Tüm Üniversiteler</option>
                <option value="İTÜ">İTÜ</option>
                <option value="ODTÜ">ODTÜ</option>
                <option value="YTÜ">YTÜ</option>
                <option value="Boğaziçi">Boğaziçi</option>
              </select>
            </div>
            <table className="w-full text-left text-xs sm:text-sm">
              <thead>
                <tr className="border-b text-slate-500">
                  <th className="py-2">Sıra</th>
                  <th className="py-2">Öğrenci</th>
                  <th className="py-2">Üniversite</th>
                  <th className="py-2">Ort. Rubrik</th>
                  <th className="py-2 text-right">XP</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {leaderboard.map((row) => (
                  <tr key={row.user_id} className={row.user_id === (currentUser?.id || "u-demo") ? "bg-cyan-50 font-semibold" : ""}>
                    <td className="py-2.5">#{row.rank}</td>
                    <td className="py-2.5">{row.full_name}</td>
                    <td className="py-2.5">{row.university}</td>
                    <td className="py-2.5">{row.avg_score} / 5</td>
                    <td className="py-2.5 text-right">{row.xp} XP</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "company" && (
          <CompanyPanel
            currentUser={currentUser}
            cases={cases}
            onCaseCreated={(c) => setCases((prev) => [c, ...prev])}
            onRequireLogin={() => setAuthOpen(true)}
          />
        )}

        {tab === "university" && (
          <UniversityPanel currentUser={currentUser} onRequireLogin={() => setAuthOpen(true)} />
        )}
      </main>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onAuthenticated={(u) => {
          setCurrentUser(u);
          setQuotaExceeded(false);
          refreshAll(u.id);
        }}
      />
    </div>
  );
}
