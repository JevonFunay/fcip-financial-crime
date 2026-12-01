"""Package existing synthetic Lab sources for a workflow demo, without relabelling.

No generation, fitting, database access or activation. Source files stay intact;
monitoring receives observations only, with the simulated key kept separately.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil

from app.ml.lab.mapping import apply_mapping, map_for_monitoring, read_csv_bytes

ANSWER_COLUMNS = {"is_fraud", "pattern_code"}
SOURCE_FILES = {"transactions.csv", "lineage.csv", "scenarios.json", "coverage.json"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames
        if not fields or len(fields) != len(set(fields)):
            raise ValueError("CSV needs unique, nonempty headers")
        result = list(reader)
    if not result or any(None in row for row in result):
        raise ValueError("CSV must contain complete rows")
    return fields, result


def source(folder: Path) -> tuple[dict, list[str], list[dict]]:
    manifest = json.loads((folder / "manifest.json").read_text())
    if manifest.get("version") != "lab_behavioral_coverage_v1" or manifest.get("synthetic") is not True:
        raise ValueError("This packager accepts the documented synthetic coverage source only")
    if set(manifest.get("files", {})) != SOURCE_FILES:
        raise ValueError("Source manifest has an unexpected file inventory")
    for name, expected in manifest["files"].items():
        if sha256(folder / name) != expected["sha256"]:
            raise ValueError(f"Source checksum differs: {name}")
    fields, data = rows(folder / "transactions.csv")
    refs = [r["source_transaction_reference"] for r in data]
    if len(data) != manifest["rows"] or len(refs) != len(set(refs)):
        raise ValueError("Source row count or unique references differ")
    if not ANSWER_COLUMNS <= set(fields) or any(r["is_fraud"] not in {"0", "1"} for r in data):
        raise ValueError("Source must retain its explicit simulated binary key")
    return manifest, fields, data


def package(training: Path, monitoring: Path, out: Path) -> dict:
    if out.exists():
        raise FileExistsError("Choose a new bundle directory; previous bundles are not overwritten")
    train_manifest, fields, train = source(training)
    monitor_manifest, monitor_fields, monitor = source(monitoring)
    if fields != monitor_fields:
        raise ValueError("Training and monitoring must have the same source schema")
    refs = lambda data: {r["source_transaction_reference"] for r in data}
    accounts = lambda data: {r["source_account_id"] for r in data}
    times = lambda data: [datetime.fromisoformat(r["value_datetime"]) for r in data]
    if refs(train) & refs(monitor) or accounts(train) & accounts(monitor):
        raise ValueError("The two generated draws must use distinct references/accounts")
    if max(times(train)) >= min(times(monitor)):
        raise ValueError("Monitoring observations must be later than training observations")
    mapping = json.loads(json.dumps(train_manifest["coverage"]["mapping"]))
    mapping["negative_values"] = ["0"]
    mapped = apply_mapping(read_csv_bytes((training / "transactions.csv").read_bytes()), mapping)
    if mapped.report["quarantined"] or mapped.report["usable_rows"] != len(train) or not mapped.report["ready"]:
        raise ValueError("Training data must pass the existing Lab mapping without losing rows")
    _, lineage = rows(monitoring / "lineage.csv")
    by_ref = {r["transaction_ref"]: r for r in lineage}
    if len(by_ref) != len(lineage) or set(by_ref) != refs(monitor):
        raise ValueError("Monitoring scenario lineage must join one-to-one")

    out.mkdir(parents=True)
    presenter = out / "presenter"
    presenter.mkdir()
    shutil.copyfile(training / "transactions.csv", out / "01_data_belajar.csv")
    observed_fields = [f for f in fields if f not in ANSWER_COLUMNS]
    with (out / "02_transaksi_demo.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=observed_fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(monitor)
    checked = map_for_monitoring(read_csv_bytes((out / "02_transaksi_demo.csv").read_bytes()), mapping)
    if len(checked.frame) != len(monitor) or checked.report["quarantined"]:
        raise ValueError("Label-free monitoring must pass the same observation mapping")
    key_fields = ["source_transaction_reference", "source_account_id", "value_datetime", "amount_original",
                  "label_acuan_simulasi", "pola_skenario", "peran_baris", "tipe_kasus", "id_skenario",
                  "pasangan_dengan_observasi_identik"]
    with (presenter / "02_kunci_skenario.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=key_fields, lineterminator="\n")
        writer.writeheader()
        for row in monitor:
            item = by_ref[row["source_transaction_reference"]]
            writer.writerow({**{f: row[f] for f in key_fields[:4]}, "label_acuan_simulasi": row["is_fraud"],
                             "pola_skenario": item["pattern"], "peran_baris": item["role"],
                             "tipe_kasus": item["case_label"], "id_skenario": item["scenario_id"],
                             "pasangan_dengan_observasi_identik": item["exact_counterfactual"]})
    shutil.copyfile(monitoring / "scenarios.json", presenter / "02_skenario.json")
    (out / "pemetaan_belajar.json").write_text(json.dumps(mapping, indent=2, sort_keys=True) + "\n")
    (out / "BACA_DULU.txt").write_text(
        "PAKET DEMO FCIP — SELURUH DATA SINTETIS\n\n"
        "01_data_belajar.csv: unggah ke Atur deteksi, Siapkan & uji.\n"
        "02_transaksi_demo.csv: unggah ke Periksa data baru setelah model disetujui.\n"
        "presenter/: kunci simulasi untuk presenter; jangan unggah sebagai transaksi/fitur.\n"
        "pemetaan_belajar.json: catatan pemetaan, bukan file transaksi.\n\n"
        "Panduan lengkap: docs/DEMO_FRESH_DATA.md di project, atau LANGKAH_DEMO.md bila disertakan.\n"
        "Label 1 berarti event intervensi sintetis ATO/P04/P05 menurut generator.\n"
        "Label 0 mencakup riwayat, aktivitas biasa dan contoh wajar yang mirip.\n"
        "Flag adalah kebutuhan review manusia; bukan bukti kejahatan.\n"
        "Data ini memperagakan alur aplikasi, bukan sertifikasi akurasi perbankan.\n",
        encoding="utf-8",
    )
    files = {str(p.relative_to(out)): {"sha256": sha256(p), "bytes": p.stat().st_size}
             for p in sorted(out.rglob("*")) if p.is_file()}
    report = {"version": "fcip_demo_bundle_v1", "synthetic": True, "purpose": "Workflow demonstration only",
              "source_generator_changed": False, "labels_changed": False, "model_fitted": False,
              "mapping": mapping, "recommended_train_share": .7,
              "training": {"rows": len(train), "positives": sum(r["is_fraud"] == "1" for r in train),
                           "seed": train_manifest["seed"], "manifest_sha256": sha256(training / "manifest.json"),
                           "source_sha256": sha256(training / "transactions.csv"),
                           "date_from": min(times(train)).isoformat(), "date_to": max(times(train)).isoformat()},
              "monitoring": {"rows": len(monitor), "positives_in_separate_key": sum(r["is_fraud"] == "1" for r in monitor),
                             "seed": monitor_manifest["seed"], "manifest_sha256": sha256(monitoring / "manifest.json"),
                             "source_sha256": sha256(monitoring / "transactions.csv"),
                             "date_from": min(times(monitor)).isoformat(), "date_to": max(times(monitor)).isoformat(),
                             "answer_columns_removed": sorted(ANSWER_COLUMNS)},
              "limits": monitor_manifest["limitations"], "files": files,
              "file_inventory_scope": "Dataset files at packaging time; later presentation guides are documented separately."}
    (out / "manifest.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-source", type=Path, required=True)
    parser.add_argument("--monitoring-source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = package(args.training_source, args.monitoring_source, args.out)
    print(json.dumps({"output": str(args.out), "training_rows": result["training"]["rows"],
                      "monitoring_rows": result["monitoring"]["rows"], "monitoring_has_labels": False}))


if __name__ == "__main__":
    main()
