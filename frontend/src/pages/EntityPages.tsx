import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { fetchEntity, searchEntities } from "../api/entities";
import { errorMessage } from "../api/errors";
import { GraphPanel } from "../components/GraphPanel";
import { Icon } from "../components/Icon";
import { EntityScreening } from "./EntityScreening";
import { StatusBadge } from "../components/StatusBadge";
import { patternTitle } from "../explanations";
import { formatAmount, formatDateTime } from "../format";
import "../review.css";

export function EntitySearchPage() {
  const [term, setTerm] = useState("");
  const { data, isLoading, error } = useQuery({ queryKey: ["entities", term], queryFn: () => searchEntities(term.trim()) });
  return (
    <>
      <div className="page-header"><div><p className="eyebrow">PROFIL PELANGGAN</p><h1>Cari pelanggan</h1><p className="page-subtitle">Lihat rekening, aktivitas, temuan, dan pemeriksaan satu pelanggan di satu halaman.</p></div></div>
      <section className="card">
        <label htmlFor="entity-search">Nama atau referensi pelanggan<input id="entity-search" type="search" value={term} onChange={(event) => setTerm(event.target.value)} placeholder="Contoh: CUST-001" /></label>
        {isLoading && <div className="empty-state" role="status"><h3>Mencari…</h3></div>}
        {!!error && <p className="error" role="alert">{errorMessage(error)}</p>}
        {data && data.items.length === 0 && <div className="empty-state"><h3>Pelanggan tidak ditemukan</h3><p>Coba kata kunci lain.</p></div>}
        {data && data.items.length > 0 && <div className="table-scroll" tabIndex={0} role="region" aria-label="Hasil pencarian pelanggan"><table className="table"><thead><tr><th>Referensi</th><th>Nama</th><th>Jenis</th><th className="num">Temuan</th></tr></thead><tbody>{data.items.map((item) => <tr key={item.id}><td><Link className="mono" to={`/entities/${item.id}`}>{item.customer_ref}</Link></td><td>{item.full_name}</td><td>{item.entity_type === "BUSINESS" ? "Badan usaha" : "Perorangan"}</td><td className="num">{item.alert_count}</td></tr>)}</tbody></table></div>}
      </section>
    </>
  );
}

export function EntityDetailPage() {
  const { id = "" } = useParams();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["entity", id], queryFn: () => fetchEntity(id), enabled: id !== "" });
  if (isLoading) return <div className="card empty-state" role="status"><Icon name="clock" size={28} /><h2>Menyiapkan profil pelanggan…</h2></div>;
  if (error || !data) return <div className="card review-load-error" role="alert"><h1>Profil belum dapat dimuat</h1><p>{errorMessage(error)}</p><button type="button" className="button-secondary" onClick={() => void refetch()}>Coba lagi</button><Link to="/entities">Kembali ke pencarian</Link></div>;
  const { profile, transactions } = data;
  return (
    <>
      <Link className="btn-link secondary review-back" to="/entities"><Icon name="arrow-left" size={16} />Kembali ke pencarian</Link>
      <div className="page-header"><div><p className="eyebrow">PROFIL PELANGGAN · {profile.customer_ref}</p><h1>{profile.full_name}</h1><p className="page-subtitle">{profile.entity_type === "BUSINESS" ? "Badan usaha" : "Perorangan"}{profile.country ? ` · ${profile.country}` : ""}{profile.id_number_masked ? ` · ID ${profile.id_number_masked}` : ""}</p></div></div>
      <p className="notice"><Icon name="info" size={18} />{data.notice}</p>
      <section className="card"><div className="section-head"><div><h2>Ringkasan aktivitas</h2><p className="muted">{transactions.transaction_count.toLocaleString("id-ID")} transaksi{transactions.first_transaction_at && transactions.last_transaction_at ? `, ${formatDateTime(transactions.first_transaction_at)} sampai ${formatDateTime(transactions.last_transaction_at)}` : ""}.</p></div></div>
        {transactions.flows.length > 0 && <div className="table-scroll"><table className="table"><thead><tr><th>Mata uang</th><th>Arah dana</th><th className="num">Transaksi</th><th className="num">Total</th></tr></thead><tbody>{transactions.flows.map((flow) => <tr key={`${flow.currency}-${flow.direction}`}><td>{flow.currency}</td><td>{flow.direction === "DEBIT" ? "Keluar" : "Masuk"}</td><td className="num">{flow.transaction_count}</td><td className="num">{formatAmount(flow.total_amount, flow.currency)}</td></tr>)}</tbody></table></div>}
        {transactions.top_channels.length > 0 && <p className="review-caption muted">Kanal terbanyak: {transactions.top_channels.join(", ")}.</p>}
      </section>
      <section className="card"><div className="section-head"><div><h2>Rekening</h2></div><span className="review-count">{data.accounts.length} rekening</span></div>
        <div className="table-scroll"><table className="table"><thead><tr><th>Nomor</th><th>Jenis</th><th>Mata uang</th><th>Status</th><th className="num">Transaksi</th></tr></thead><tbody>{data.accounts.map((account) => <tr key={account.account_number}><td className="mono">{account.account_number}</td><td>{account.account_type}</td><td>{account.currency}</td><td>{account.status}</td><td className="num">{account.transaction_count}</td></tr>)}</tbody></table></div>
      </section>
      <section className="card"><div className="section-head"><div><h2>Temuan dan pemeriksaan</h2><p className="muted">{data.alert_counts.total} temuan: {data.alert_counts.by_status.OPEN} menunggu, {data.alert_counts.by_status.ESCALATED} diteruskan, {data.alert_counts.by_status.DISPOSED} selesai ditinjau.</p></div></div>
        {data.alerts.length === 0 ? <div className="empty-state"><h3>Belum ada temuan</h3></div> : <ol className="review-finding-list">{data.alerts.map((alert) => <li key={alert.id}><article className="review-finding"><div className="review-finding-main"><div className="review-finding-meta"><StatusBadge status={alert.status} /><span>{formatDateTime(alert.created_at)}</span></div><Link className="review-finding-title" to={`/alerts/${alert.id}`}>{patternTitle(alert.pattern_code)}</Link></div></article></li>)}</ol>}
        {data.cases.length > 0 && <p className="review-caption">Pemeriksaan: {data.cases.map((item, index) => <span key={item.id}>{index > 0 && ", "}<Link to={`/cases/${item.id}`}>{item.case_number}</Link></span>)}</p>}
      </section>
      <EntityScreening customerId={data.profile.id} />
      <GraphPanel customerId={data.profile.id} cases={data.cases.map((item) => ({ id: item.id, case_number: item.case_number }))} />
      <section className="card"><div className="section-head"><div><h2>Transaksi terbaru</h2><p className="muted">Maksimal 20 transaksi terakhir.</p></div></div>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Transaksi terbaru"><table className="table"><thead><tr><th>Transaksi</th><th>Waktu</th><th className="num">Nominal</th><th>Arah</th><th>Kanal</th><th>Pihak lawan</th></tr></thead><tbody>{data.recent_transactions.map((t) => <tr key={t.id}><td><strong className="mono">{t.transaction_ref}</strong><div className="review-cell-sub">Rekening {t.account_number}</div></td><td>{formatDateTime(t.transaction_date)}</td><td className="num">{formatAmount(t.amount, t.currency)}</td><td>{t.direction === "DEBIT" ? "Keluar" : "Masuk"}</td><td>{t.channel}</td><td>{t.counterparty_ref ?? "Belum tersedia"}</td></tr>)}</tbody></table></div>
      </section>
    </>
  );
}
