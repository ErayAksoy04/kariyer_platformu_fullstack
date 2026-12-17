"use client";

import React, { useEffect, useState } from "react";
import {
  CandidateItem,
  CaseItem,
  UserPublic,
  createCompanyCase,
  fetchCandidates,
  sendInterviewInvite,
} from "@/lib/api";

interface CompanyPanelProps {
  currentUser: UserPublic | null;
  cases: CaseItem[];
  onCaseCreated: (created: CaseItem) => void;
  onRequireLogin: () => void;
}

export default function CompanyPanel({ currentUser, cases, onCaseCreated, onRequireLogin }: CompanyPanelProps) {
  const [minScore, setMinScore] = useState(4.0);
  const [candidates, setCandidates] = useState<CandidateItem[]>([]);
  const [invitedIds, setInvitedIds] = useState<Record<string, boolean>>({});
  const [title, setTitle] = useState("");
  const [company, setCompany] = useState("PayCore Finans");
  const [category, setCategory] = useState("Yazılım & Mimari");
  const [difficulty, setDifficulty] = useState("Orta");
  const [desc, setDesc] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const isCompany = currentUser?.role === "company";

  useEffect(() => {
    fetchCandidates(minScore)
      .then(setCandidates)
      .catch(() => {});
  }, [minScore]);

  async function handlePublish(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg("");
    setStatusMsg("");
    try {
      const created = await createCompanyCase({
        title,
        sponsor_company: company,
        category,
        difficulty,
        description: desc,
      });
      onCaseCreated(created);
      setTitle("");
      setDesc("");
      setStatusMsg(`"${created.title}" yayınlandı ve pgvector indeksine eklendi!`);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Vaka yayınlanamadı");
    }
  }

  async function handleInvite(candidateUserId: string) {
    setErrorMsg("");
    try {
      await sendInterviewInvite({
        company_name: company,
        candidate_user_id: candidateUserId,
        case_id: cases[0]?.id || "case-fintech-queue",
      });
      setInvitedIds((prev) => ({ ...prev, [candidateUserId]: true }));
      setStatusMsg("Mülakat daveti PostgreSQL interview_invites tablosuna kaydedildi.");
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Davet gönderilemedi");
    }
  }

  return (
    <div className="space-y-6">
      {!isCompany && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 flex flex-wrap items-center justify-between gap-3 text-xs">
          <span className="text-amber-900 font-medium">
            Şirket vakası yayınlamak ve mülakat daveti göndermek için <strong>Şirket (B2B)</strong> rolüyle JWT girişi yapın (Demo: <code>ik@paycore.com</code>).
          </span>
          <button onClick={onRequireLogin} className="px-3 py-1.5 rounded-xl bg-amber-600 text-white font-semibold">
            Şirket Hesabıyla Giriş Yap
          </button>
        </div>
      )}

      {statusMsg && <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-medium">{statusMsg}</div>}
      {errorMsg && <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-medium">{errorMsg}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <form onSubmit={handlePublish} className="lg:col-span-5 bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-3 text-xs">
          <h2 className="text-sm font-bold text-slate-900">Yeni Sponsorlu Vaka Yayınla (B2B)</h2>
          <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Vaka Başlığı" className="w-full p-2.5 border rounded-xl" />
          <input required value={company} onChange={(e) => setCompany(e.target.value)} placeholder="Sponsor Şirket" className="w-full p-2.5 border rounded-xl" />
          <div className="grid grid-cols-2 gap-2">
            <select value={category} onChange={(e) => setCategory(e.target.value)} className="p-2.5 border rounded-xl bg-slate-50">
              <option>Yazılım &amp; Mimari</option>
              <option>Ürün &amp; Strateji</option>
              <option>Veri Bilimi &amp; ML</option>
              <option>İş &amp; Pazarlama</option>
            </select>
            <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)} className="p-2.5 border rounded-xl bg-slate-50">
              <option>Başlangıç</option>
              <option>Orta</option>
              <option>İleri</option>
            </select>
          </div>
          <textarea required rows={4} value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Gerçek iş problemi, kısıtlar ve hedefler..." className="w-full p-2.5 border rounded-xl" />
          <button disabled={!isCompany} type="submit" className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-cyan-600 text-white font-semibold disabled:opacity-40 transition">
            Vakayı Yayınla
          </button>
        </form>

        <div className="lg:col-span-7 bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Yüksek Puanlı Aday Keşfi</h2>
              <p className="text-xs text-slate-500">0–5 rubrik ortalamasına göre filtrelenmiş doğrulanmış aday havuzu</p>
            </div>
            <select
              value={minScore}
              onChange={(e) => setMinScore(parseFloat(e.target.value))}
              className="text-xs border rounded-xl px-2.5 py-1.5 bg-slate-50 font-semibold"
            >
              <option value={0}>Tümü (0+)</option>
              <option value={3.5}>3.5+ / 5</option>
              <option value={4.0}>4.0+ / 5</option>
              <option value={4.5}>4.5+ / 5</option>
            </select>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b text-slate-500 uppercase">
                  <th className="py-2 pr-3">Aday</th>
                  <th className="py-2 pr-3">Üniversite</th>
                  <th className="py-2 pr-3">Ort. Rubrik</th>
                  <th className="py-2 text-right">Aksiyon</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {candidates.map((c) => (
                  <tr key={c.user_id}>
                    <td className="py-2.5 pr-3 font-semibold text-slate-900">
                      {c.full_name}
                      {c.academy_approved && <span className="ml-1 text-[10px] text-emerald-700">✓</span>}
                    </td>
                    <td className="py-2.5 pr-3 text-slate-600">{c.university} · {c.department}</td>
                    <td className="py-2.5 pr-3 font-bold text-emerald-700">{c.avg_score} / 5</td>
                    <td className="py-2.5 text-right">
                      {invitedIds[c.user_id] ? (
                        <span className="text-emerald-700 font-semibold">✓ Davet Gönderildi</span>
                      ) : (
                        <button
                          disabled={!isCompany}
                          onClick={() => handleInvite(c.user_id)}
                          className="px-2.5 py-1 rounded-lg bg-slate-900 hover:bg-cyan-600 text-white font-semibold disabled:opacity-40"
                        >
                          Mülakat Daveti
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
