"""Demo artifacts must preserve sources and keep the answer key out of monitoring."""

from datetime import date
import csv
from pathlib import Path

import pytest

from app.scripts.generate_lab_dataset import generate_dataset
from app.scripts.package_demo_dataset import package, sha256


@pytest.fixture(scope="module")
def demo_sources(tmp_path_factory):
    root = tmp_path_factory.mktemp("demo_sources")
    training, monitoring = root / "training", root / "monitoring"
    generate_dataset(training, rows=20000, seed=818181, start=date(2022, 1, 1))
    generate_dataset(monitoring, rows=20000, seed=818182, start=date(2024, 1, 1))
    return training, monitoring


def test_monitoring_has_no_answers_and_presenter_key_matches_source(demo_sources, tmp_path):
    training, monitoring = demo_sources
    before = {str(p): sha256(p) for folder in demo_sources for p in folder.iterdir() if p.is_file()}
    out = tmp_path / "bundle"
    report = package(training, monitoring, out)
    assert (out / "01_data_belajar.csv").read_bytes() == (training / "transactions.csv").read_bytes()
    with (out / "02_transaksi_demo.csv").open() as stream:
        reader = csv.DictReader(stream)
        assert not {"is_fraud", "pattern_code", "scenario_id", "case_label"} & set(reader.fieldnames)
        transactions = {row["source_transaction_reference"]: row for row in reader}
    with (monitoring / "transactions.csv").open() as stream:
        source = {row["source_transaction_reference"]: row for row in csv.DictReader(stream)}
    with (out / "presenter/02_kunci_skenario.csv").open() as stream:
        key = {row["source_transaction_reference"]: row for row in csv.DictReader(stream)}
    assert set(transactions) == set(source) == set(key)
    for ref, row in transactions.items():
        assert all(value == source[ref][name] for name, value in row.items())
        assert key[ref]["label_acuan_simulasi"] == source[ref]["is_fraud"]
    assert report["training"]["rows"] == report["monitoring"]["rows"] == 20000
    assert all(sha256(Path(p)) == digest for p, digest in before.items())


def test_existing_output_is_not_overwritten(demo_sources, tmp_path):
    out = tmp_path / "bundle"
    out.mkdir()
    marker = out / "keep.txt"
    marker.write_text("untouched")
    with pytest.raises(FileExistsError, match="not overwritten"):
        package(*demo_sources, out)
    assert marker.read_text() == "untouched"


def test_source_tampering_is_rejected_before_any_output(demo_sources, tmp_path):
    import shutil

    damaged = tmp_path / "damaged"
    shutil.copytree(demo_sources[0], damaged)
    with (damaged / "transactions.csv").open("ab") as stream:
        stream.write(b"\n")
    out = tmp_path / "bundle"
    with pytest.raises(ValueError, match="checksum differs"):
        package(damaged, demo_sources[1], out)
    assert not out.exists()


def test_reused_draw_cannot_be_presented_as_new_monitoring(demo_sources, tmp_path):
    out = tmp_path / "bundle"
    with pytest.raises(ValueError, match="distinct references/accounts"):
        package(demo_sources[0], demo_sources[0], out)
    assert not out.exists()
