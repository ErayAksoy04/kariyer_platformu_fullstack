"use client";

import React, { useState } from "react";
import { UserPublic, loginUser, registerUser } from "@/lib/api";

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onAuthenticated: (user: UserPublic) => void;
}

export default function AuthModal({ open, onClose, onAuthenticated }: AuthModalProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("ogrenci@itu.edu.tr");
  const [password, setPassword] = useState("demo1234");
  const [role, setRole] = useState<"student" | "company" | "university">("student");
  const [university, setUniversity] = useState("İTÜ");
  const [department, setDepartment] = useState("Bilgisayar Müh.");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  if (!open) return null;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const resp =
        mode === "login"
          ? await loginUser(email, password)
          : await registerUser({
              full_name: fullName,
              email,
              password,
              role,
              university: role === "company" ? undefined : university,
              department,
            });
      onAuthenticated(resp.user);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "İşlem başarısız");
    } finally {
      setLoading(false);
    }
  }

  async function quickLogin(demoEmail: string) {
    setLoading(true);
    setError("");
    try {
      const resp = await loginUser(demoEmail, "demo1234");
      onAuthenticated(resp.user);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Hızlı giriş başarısız");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-5">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-lg font-bold text-slate-900">
              {mode === "login" ? "Hesabına Giriş Yap" : "Yeni Hesap Oluştur"}
            </h3>
            <p className="text-xs text-slate-500">HS256 JWT Kimlik Doğrulama &amp; Rol Bazlı Erişim</p>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-700 text-sm font-bold px-2 py-1">
            ✕
          </button>
        </div>

        <div className="grid grid-cols-2 bg-slate-100 p-1 rounded-xl text-xs font-semibold">
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`py-1.5 rounded-lg transition ${mode === "login" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500"}`}
          >
            Giriş Yap
          </button>
          <button
            type="button"
            onClick={() => setMode("register")}
            className={`py-1.5 rounded-lg transition ${mode === "register" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500"}`}
          >
            Kayıt Ol
          </button>
        </div>

        {error && (
          <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">{error}</div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3 text-xs">
          {mode === "register" && (
            <>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Ad Soyad</label>
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Örn: Umut Polat Güler"
                  className="w-full p-2.5 border border-slate-200 rounded-xl"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Rol</label>
                  <select
                    value={role}
                    onChange={(e) => setRole(e.target.value as "student" | "company" | "university")}
                    className="w-full p-2.5 border border-slate-200 rounded-xl bg-slate-50"
                  >
                    <option value="student">Öğrenci</option>
                    <option value="company">Şirket (B2B)</option>
                    <option value="university">Üniversite (B2B2C)</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Üniversite / Kurum</label>
                  <input
                    value={university}
                    onChange={(e) => setUniversity(e.target.value)}
                    className="w-full p-2.5 border border-slate-200 rounded-xl"
                  />
                </div>
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Bölüm / Birim</label>
                <input
                  value={department}
                  onChange={(e) => setDepartment(e.target.value)}
                  className="w-full p-2.5 border border-slate-200 rounded-xl"
                />
              </div>
            </>
          )}

          <div>
            <label className="block font-semibold text-slate-700 mb-1">E-posta</label>
            <input
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full p-2.5 border border-slate-200 rounded-xl"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Şifre</label>
            <input
              required
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full p-2.5 border border-slate-200 rounded-xl"
            />
          </div>

          <button
            disabled={loading}
            type="submit"
            className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-cyan-600 text-white font-semibold transition disabled:opacity-50"
          >
            {loading ? "İşleniyor..." : mode === "login" ? "JWT ile Giriş Yap" : "Kayıt Ol ve Giriş Yap"}
          </button>
        </form>

        <div className="pt-3 border-t border-slate-100 space-y-2">
          <div className="text-[11px] font-semibold text-slate-500">Hızlı Demo Girişi (Şifre: demo1234)</div>
          <div className="grid grid-cols-3 gap-1.5 text-[11px]">
            <button
              type="button"
              onClick={() => quickLogin("ogrenci@itu.edu.tr")}
              className="py-1.5 px-2 rounded-lg bg-cyan-50 hover:bg-cyan-100 text-cyan-800 font-semibold border border-cyan-200"
            >
              Öğrenci
            </button>
            <button
              type="button"
              onClick={() => quickLogin("ik@paycore.com")}
              className="py-1.5 px-2 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 font-semibold border border-amber-200"
            >
              Şirket (B2B)
            </button>
            <button
              type="button"
              onClick={() => quickLogin("kariyer@itu.edu.tr")}
              className="py-1.5 px-2 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-semibold border border-emerald-200"
            >
              Üniversite
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
