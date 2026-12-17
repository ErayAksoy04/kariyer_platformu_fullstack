"use client";

import React, { useEffect, useState } from "react";
import {
  UniversityAnalytics,
  UserPublic,
  approveStudentPortfolio,
  fetchUniversityAnalytics,
} from "@/lib/api";

interface UniversityPanelProps {
  currentUser: UserPublic | null;
  onRequireLogin: () => void;
}

export default function UniversityPanel({ currentUser, onRequireLogin }: UniversityPanelProps) {
  const [data, setData] = useState<UniversityAnalytics | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const isUni = currentUser?.role === "university";

  async function load() {
    try {
      setData(await fetchUniversityAnalytics());
    } catch {
      setErrorMsg("Üniversite analitikleri alınamadı.");
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function toggleApproval(userId: string, current: boolean) {
    setErrorMsg("");
    try {
      await approveStudentPortfolio(userId, !current);
      await load();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Onay güncellenemedi");
    }
  }

  return (
    <div className="space-y-6">
      {!isUni && (
        <div className="p-4 rounded-2xl bg-cyan-50 border border-cyan-200 flex flex-wrap items-center justify-between gap-3 text-xs">
          <span className="text-cyan-950 font-medium">
            Öğrenci portföylerine Akademi Onayı vermek için <strong>Üniversite (B2B2C)</strong> rolüyle giriş yapın (Demo: <code>kariyer@itu.edu.tr</code>).
          </span>
          <button onClick={onRequireLogin} className="px-3 py-1.5 rounded-xl bg-cyan-600 text-white font-semibold">
            Üniversite Hesabıyla Giriş Yap
          </button>
        </div>
      )}

      {errorMsg && <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs">{errorMsg}</div>}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
          <div className="text-xs text-slate-500">Pilot Üniversite Etkisi</div>
          <div className="text-2xl font-extrabold text-cyan-600 mt-1">%{data?.pilot_university_lift_pct ?? 77.8}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
          <div className="text-xs text-slate-500">Onaylı Öğrenci Portföyü</div>
          <div className="text-2xl font-extrabold text-emerald-600 mt-1">{data?.approved_count ?? 0}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
          <div className="text-xs text-slate-500">Takip Edilen Öğrenci</div>
          <div className="text-2xl font-extrabold text-slate-900 mt-1">{data?.students.length ?? 0}</div>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-3">
        <h2 className="text-sm font-bold text-slate-900">Öğrenci Yetkinlik Takibi &amp; Akademi Onayı</h2>
        <div className="space-y-2.5">
          {(data?.students || []).map((st) => (
            <div key={st.user_id} className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs">
              <div>
                <div className="font-bold text-slate-900">{st.full_name}</div>
                <div className="text-slate-500">
                  {st.university} · {st.department} · {st.solved} vaka · Ort. {st.avg_score} / 5
                </div>
              </div>
              <button
                disabled={!isUni}
                onClick={() => toggleApproval(st.user_id, st.academy_approved)}
                className={`px-3 py-1.5 rounded-lg font-semibold transition disabled:opacity-45 ${
                  st.academy_approved
                    ? "bg-emerald-100 text-emerald-800 hover:bg-emerald-200"
                    : "bg-slate-900 text-white hover:bg-cyan-600"
                }`}
              >
                {st.academy_approved ? "✓ Akademi Onaylı" : "Akademi Onayı Ver"}
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
