import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { fetchEntity, searchEntities } from "../api/entities";
import { errorMessage } from "../api/errors";
import { GraphPanel } from "../components/GraphPanel";
import { Icon } from "../components/Icon";
import { StatusBadge } from "../components/StatusBadge";
import { patternSummary, patternTitle } from "../explanations";
import { formatAmount, formatDateTime } from "../format";
import { EntityScreening } from "./EntityScreening";
import "../review.css";
import "../investigate.css";

const INITIAL_ALERTS_SHOWN = 10;

export function EntitySearchPage() {
  const [term, setTerm] = useState("");
  const { data, isLoading, error } = useQuery({
    queryKey: ["entities", term],
    queryFn: () => searchEntities(term.trim()),
  });

  return (
    <>
      <div className="page-header">
        <div>
          <p className="eyebrow">PROFIL PELANGGAN</p>
          <h1>Cari pelanggan</h1>
          <p className="page-subtitle">
            Lihat rekening, aktivitas, temuan, daftar pantau, relasi, dan pemeriksaan satu pelanggan di satu halaman.
          </p>
        </div>
      </div>
      <section className="card">
        <div className="section-head">
          <div>
            <h2>Daftar pelanggan</h2>
            <p className="muted">Diurutkan dari pelanggan dengan jumlah temuan terbanyak.</p>
          </div>
          {data && <span className="review-count">{data.total.toLocaleString("id-ID")} pelanggan</span>}
        </div>
        <div className="entity-search-bar">
          <label htmlFor="entity-search">
            Nama atau referensi pelanggan
            <input
              id="entity-search"
              type="search"
              value={term}
              onChange={(event) => setTerm(event.target.value)}
              placeholder="Contoh: CUST-001 atau Budi Santoso"
            />
          </label>
        </div>
        {isLoading && <div className="empty-state" role="status"><Icon name="clock" size={28} /><h3>Mencari…</h3></div>}
        {!!error && <p className="error" role="alert">{errorMessage(error)}</p>}
        {data && data.items.length === 0 && (
          <div className="empty-state">
            <Icon name="search" size={28} />
            <h3>Pelanggan tidak ditemukan</h3>
            <p>Coba kata kunci nama atau referensi lain.</p>
          </div>
        )}
        {data && data.items.length > 0 && (
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Hasil pencarian pelanggan">
            <table className="table">
              <thead>
                <tr>
                  <th>Referensi</th>
                  <th>Nama</th>
                  <th>Jenis</th>
                  <th className="num">Temuan</th>
                  <th>Aksi</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => (
                  <tr key={item.id}>
                    <td><Link className="mono" to={`/entities/${item.id}`}>{item.customer_ref}</Link></td>
                    <td><Link to={`/entities/${item.id}`}>{item.full_name}</Link></td>
                    <td>{item.entity_type === "BUSINESS" ? "Badan usaha" : "Perorangan"}</td>
                    <td className="num">{item.alert_count.toLocaleString("id-ID")}</td>
                    <td><Link to={`/entities/${item.id}`}>Buka Entity 360</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

export function EntityDetailPage() {
  const { id = "" } = useParams();
  const [showAllAlerts, setShowAllAlerts] = useState(false);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["entity", id],
    queryFn: () => fetchEntity(id),
    enabled: id !== "",
  });

  if (isLoading) {
    return (
      <div className="card empty-state" role="status">
        <Icon name="clock" size={28} />
        <h2>Menyiapkan profil pelanggan…</h2>
      </div>
    );
  }
  if (error || !data) {
    return (
      <div className="card review-load-error" role="alert">
        <h1>Profil belum dapat dimuat</h1>
        <p>{errorMessage(error)}</p>
        <button type="button" className="button-secondary" onClick={() => void refetch()}>Coba lagi</button>
        <Link to="/entities">Kembali ke pencarian</Link>
      </div>
    );
  }

  const { profile, transactions } = data;
  const visibleAlerts = showAllAlerts ? data.alerts : data.alerts.slice(0, INITIAL_ALERTS_SHOWN);
  const hiddenCount = data.alerts.length - visibleAlerts.length;

  return (
    <>
      <Link className="btn-link secondary review-back" to="/entities">
        <Icon name="arrow-left" size={16} />Kembali ke pencarian
      </Link>
      <div className="page-header">
        <div>
          <p className="eyebrow">PROFIL PELANGGAN · {profile.customer_ref}</p>
          <h1>{profile.full_name}</h1>
          <p className="page-subtitle">
            {profile.entity_type === "BUSINESS" ? "Badan usaha" : "Perorangan"}
            {profile.country ? ` · Negara ${profile.country}` : ""}
            {profile.date_of_birth ? ` · Lahir ${profile.date_of_birth}` : ""}
            {profile.id_number_masked ? ` · ID ${profile.id_number_masked}` : ""}
          </p>
        </div>
      </div>
      <p className="notice"><Icon name="info" size={18} />{data.notice}</p>

      <section className="card" aria-labelledby="entity-activity-heading">
        <div className="section-head">
          <div>
            <h2 id="entity-activity-heading">Ringkasan aktivitas</h2>
            <p className="muted">
              {transactions.transaction_count.toLocaleString("id-ID")} transaksi
              {transactions.first_transaction_at && transactions.last_transaction_at
                ? `, ${formatDateTime(transactions.first_transaction_at)} sampai ${formatDateTime(transactions.last_transaction_at)}`
                : ""}.
            </p>
          </div>
          <span className="review-count">{transactions.transaction_count.toLocaleString("id-ID")} transaksi</span>
        </div>
        {transactions.flows.length > 0 ? (
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>Mata uang</th>
                  <th>Arah dana</th>
                  <th className="num">Transaksi</th>
                  <th className="num">Total</th>
                </tr>
              </thead>
              <tbody>
                {transactions.flows.map((flow) => (
                  <tr key={`${flow.currency}-${flow.direction}`}>
                    <td>{flow.currency}</td>
                    <td>
                      <span className={`review-direction ${flow.direction === "DEBIT" ? "is-outgoing" : "is-incoming"}`}>
                        {flow.direction === "DEBIT" ? "Keluar" : "Masuk"}
                      </span>
                    </td>
                    <td className="num">{flow.transaction_count.toLocaleString("id-ID")}</td>
                    <td className="num">{formatAmount(flow.total_amount, flow.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty-state">
            <h3>Belum ada ringkasan arus dana</h3>
            <p>Pelanggan ini belum memiliki transaksi tersimpan.</p>
          </div>
        )}
        {transactions.top_channels.length > 0 && (
          <p className="review-caption muted">Kanal terbanyak: {transactions.top_channels.join(", ")}.</p>
        )}
      </section>

      <section className="card" aria-labelledby="entity-accounts-heading">
        <div className="section-head">
          <div><h2 id="entity-accounts-heading">Rekening</h2></div>
          <span className="review-count">{data.accounts.length.toLocaleString("id-ID")} rekening</span>
        </div>
        {data.accounts.length === 0 ? (
          <div className="empty-state"><h3>Belum ada rekening tercatat</h3></div>
        ) : (
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>Nomor</th>
                  <th>Jenis</th>
                  <th>Mata uang</th>
                  <th>Status</th>
                  <th className="num">Transaksi</th>
                </tr>
              </thead>
              <tbody>
                {data.accounts.map((account) => (
                  <tr key={account.account_number}>
                    <td className="mono">{account.account_number}</td>
                    <td>{account.account_type}</td>
                    <td>{account.currency}</td>
                    <td>{account.status}</td>
                    <td className="num">{account.transaction_count.toLocaleString("id-ID")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card" aria-labelledby="entity-findings-heading">
        <div className="section-head">
          <div>
            <h2 id="entity-findings-heading">Temuan dan pemeriksaan</h2>
            <p className="muted">
              {data.alert_counts.total.toLocaleString("id-ID")} temuan:{" "}
              {data.alert_counts.by_status.OPEN.toLocaleString("id-ID")} menunggu,{" "}
              {data.alert_counts.by_status.ESCALATED.toLocaleString("id-ID")} diteruskan,{" "}
              {data.alert_counts.by_status.DISPOSED.toLocaleString("id-ID")} selesai ditinjau.
            </p>
          </div>
          <span className="review-count">{data.alert_counts.total.toLocaleString("id-ID")} temuan</span>
        </div>

        {data.alerts.length === 0 ? (
          <div className="empty-state">
            <Icon name="check" size={28} />
            <h3>Belum ada temuan</h3>
            <p>Belum ada temuan aturan maupun skor model yang tercatat untuk pelanggan ini.</p>
          </div>
        ) : (
          <>
            <ol className="review-finding-list">
              {visibleAlerts.map((alert) => (
                <li key={alert.id}>
                  <article className="review-finding">
                    <div className="review-finding-icon">
                      <Icon name={alert.pattern_code === "ML_SCORE" ? "activity" : "eye"} size={21} />
                    </div>
                    <div className="review-finding-main">
                      <div className="review-finding-meta">
                        <StatusBadge status={alert.status} />
                        <span>Dibuat {formatDateTime(alert.created_at)}</span>
                      </div>
                      <Link className="review-finding-title" to={`/alerts/${alert.id}`}>
                        {patternTitle(alert.pattern_code)}
                      </Link>
                      <p>{patternSummary(alert.pattern_code)}</p>
                      <div className="review-finding-foot">
                        <span className="mono">{alert.pattern_code}</span>
                        {alert.case_id && <Link to={`/cases/${alert.case_id}`}>Lihat pemeriksaan terkait</Link>}
                      </div>
                    </div>
                    <Link
                      className="btn-link review-investigate"
                      to={`/alerts/${alert.id}`}
                      aria-label={`Buka temuan ${patternTitle(alert.pattern_code)}`}
                    >
                      Buka temuan<Icon name="arrow-right" size={17} />
                    </Link>
                  </article>
                </li>
              ))}
            </ol>
            {data.alerts.length > INITIAL_ALERTS_SHOWN && (
              <div className="entity-show-more">
                <button
                  type="button"
                  className="button-secondary"
                  onClick={() => setShowAllAlerts((value) => !value)}
                >
                  {showAllAlerts
                    ? `Ringkas ke ${INITIAL_ALERTS_SHOWN} temuan terbaru`
                    : `Tampilkan semua ${data.alerts.length.toLocaleString("id-ID")} temuan (${hiddenCount.toLocaleString("id-ID")} lainnya)`}
                </button>
              </div>
            )}
          </>
        )}

        {data.cases.length > 0 && (
          <div className="entity-cases-block">
            <h3>Pemeriksaan lanjutan terkait ({data.cases.length.toLocaleString("id-ID")})</h3>
            <ul className="nv-list">
              {data.cases.map((item) => (
                <li key={item.id}>
                  <span>
                    <Link className="mono" to={`/cases/${item.id}`}><strong>{item.case_number}</strong></Link>
                    {" · "}
                    <span className="muted">{item.alert_count} temuan terkait</span>
                  </span>
                  <StatusBadge status={item.status} kind="case" />
                  <Link className="btn-link secondary" to={`/cases/${item.id}`}>
                    Buka pemeriksaan<Icon name="arrow-right" size={15} />
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>

      <EntityScreening customerId={data.profile.id} />
      <GraphPanel
        customerId={data.profile.id}
        cases={data.cases.map((item) => ({ id: item.id, case_number: item.case_number, status: item.status }))}
      />

      <section className="card" aria-labelledby="entity-recent-heading">
        <div className="section-head">
          <div>
            <h2 id="entity-recent-heading">Transaksi terbaru</h2>
            <p className="muted">Maksimal 20 transaksi terakhir milik pelanggan ini.</p>
          </div>
          <span className="review-count">{data.recent_transactions.length.toLocaleString("id-ID")} transaksi</span>
        </div>
        {data.recent_transactions.length === 0 ? (
          <div className="empty-state"><h3>Belum ada transaksi tersimpan</h3></div>
        ) : (
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Transaksi terbaru">
            <table className="table">
              <thead>
                <tr>
                  <th>Transaksi</th>
                  <th>Waktu</th>
                  <th className="num">Nominal</th>
                  <th>Arah</th>
                  <th>Kanal</th>
                  <th>Pihak lawan</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_transactions.map((t) => (
                  <tr key={t.id}>
                    <td>
                      <strong className="mono">{t.transaction_ref}</strong>
                      <div className="review-cell-sub">Rekening {t.account_number}</div>
                    </td>
                    <td>{formatDateTime(t.transaction_date)}</td>
                    <td className="num">{formatAmount(t.amount, t.currency)}</td>
                    <td>
                      <span className={`review-direction ${t.direction === "DEBIT" ? "is-outgoing" : "is-incoming"}`}>
                        {t.direction === "DEBIT" ? "Keluar" : "Masuk"}
                      </span>
                    </td>
                    <td>{t.channel}</td>
                    <td>{t.counterparty_ref ?? "Belum tersedia"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
