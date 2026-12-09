import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { fetchScreeningResults } from "../api/screening";
import { Icon } from "../components/Icon";
import { useAuth } from "../context/AuthContext";
import { ScreeningBadge } from "./ScreeningPages";

// Entity 360 block: screening state per customer, with an explicit empty state (FR-701).
export function EntityScreening({ customerId }: { customerId: string }) {
  const { user } = useAuth();
  const allowed = !!user && user.role !== "ROLE_MANAGEMENT";
  const { data, isLoading, isError } = useQuery({
    queryKey: ["screening-results", "customer", customerId],
    queryFn: () => fetchScreeningResults({ customer_id: customerId }),
    enabled: allowed,
    retry: false,
  });
  if (!allowed) return null;

  return (
    <section className="card" aria-labelledby="entity-screening-heading">
      <div className="section-head">
        <div>
          <h2 id="entity-screening-heading">Pemeriksaan daftar pantau</h2>
          <p className="muted">
            Kemiripan nama dengan daftar sintetis. Ini bukan temuan sampai pejabat berwenang mengonfirmasinya.
          </p>
        </div>
        <Link className="btn-link secondary" to="/screening">
          Buka daftar pantau<Icon name="arrow-right" size={15} />
        </Link>
      </div>
      {isLoading && <p role="status" className="muted">Memeriksa hasil daftar pantau…</p>}
      {isError && <p className="muted">Hasil pemeriksaan belum dapat dimuat.</p>}
      {data && data.items.length === 0 && (
        <div className="empty-state">
          <Icon name="shield" size={28} />
          <h3>Tidak ada potential match</h3>
          <p>Belum ada hasil kemiripan untuk pelanggan ini pada daftar pantau yang diperiksa.</p>
        </div>
      )}
      {data && data.items.length > 0 && (
        <ul className="nv-list">
          {data.items.map((r) => (
            <li key={r.id}>
              <span>
                <strong>{r.list_primary_name}</strong>{" "}
                <span className="muted">
                  ({r.list_record_id} · daftar v{r.list_version} · skor {Number(r.combined_score).toFixed(3)})
                </span>
              </span>
              <ScreeningBadge state={r.state} />
              <Link className="btn-link secondary" to={`/screening/${r.id}`}>
                Tinjau<Icon name="arrow-right" size={15} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
