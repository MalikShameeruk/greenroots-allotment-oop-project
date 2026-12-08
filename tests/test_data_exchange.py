"""Tests for the optional, user-initiated JSON / CSV import and export."""

import csv
import json
import os

import pytest

from greenroots.exceptions import AllocationError, DataExchangeError
from greenroots.services.system import GreenRootsSystem


def temp_file(tmp_path, name: str) -> str:
    return os.path.join(str(tmp_path), name)


def test_json_round_trip_restores_identical_data(sample_system, tmp_path):
    path = sample_system.data_exchange.export_json(temp_file(tmp_path, "data.json"))
    restored = GreenRootsSystem(today="2026-12-01")
    counts = restored.data_exchange.import_json(path)
    assert counts == {"sites": 2, "plot_holders": 3, "allocations": 2, "charges": 2}
    original = sample_system.data_exchange.build_snapshot()
    copy = restored.data_exchange.build_snapshot()
    original_log, copied_log = original.pop("activity"), copy.pop("activity")
    assert original == copy
    # The audit trail is restored too, plus one entry recording the import itself.
    assert copied_log[:-1] == original_log
    assert copied_log[-1]["category"] == "DATA" and "import" in copied_log[-1]["message"]


def test_imported_data_keeps_business_rules_and_new_ids(sample_system, tmp_path):
    path = sample_system.data_exchange.export_json(temp_file(tmp_path, "data.json"))
    restored = GreenRootsSystem(today="2026-12-01")
    restored.data_exchange.import_json(path)
    occupied = [p for p in restored.sites.list_plots() if p.is_occupied][0]
    holder = restored.members.list_plot_holders()[-1]
    with pytest.raises(AllocationError):
        restored.allocations.allocate_plot(occupied.plot_id, holder.person_id)
    new_plot = restored.sites.add_plot("SITE-001", "Z9", 100)
    assert new_plot.plot_id == "PLOT-0004"  # the sample data has 3 plots


def test_invalid_json_leaves_current_data_untouched(sample_system, tmp_path):
    bad = temp_file(tmp_path, "bad.json")
    with open(bad, "w", encoding="utf-8") as handle:
        json.dump({"format": "greenroots-allotment", "version": 1, "plot_holders": [{"person_id": "PH-1"}]}, handle)
    with pytest.raises(DataExchangeError):
        sample_system.data_exchange.import_json(bad)
    assert len(sample_system.members.list_plot_holders()) == 3


def test_rejects_inconsistent_occupancy(sample_system, tmp_path):
    snapshot = sample_system.data_exchange.build_snapshot()
    snapshot["sites"][0]["plots"][0]["status"] = "AVAILABLE"  # plot has an active allocation
    with pytest.raises(DataExchangeError):
        GreenRootsSystem().data_exchange.store_from_snapshot(snapshot)


def test_rejects_non_greenroots_file(system, tmp_path):
    other = temp_file(tmp_path, "other.json")
    with open(other, "w", encoding="utf-8") as handle:
        json.dump({"hello": "world"}, handle)
    with pytest.raises(DataExchangeError):
        system.data_exchange.import_json(other)
    with pytest.raises(DataExchangeError):
        system.data_exchange.import_json(temp_file(tmp_path, "missing.json"))


def test_csv_exports(sample_system, tmp_path):
    path = sample_system.data_exchange.export_outstanding_csv(temp_file(tmp_path, "owed.csv"))
    with open(path, encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["name"] == "Maryam Hussain" and rows[0]["outstanding_gbp"] == "36.66"
    for method in ("export_plot_holders_csv", "export_plots_csv", "export_payments_csv"):
        assert os.path.isfile(getattr(sample_system.data_exchange, method)(temp_file(tmp_path, f"{method}.csv")))


def test_csv_import_reports_bad_rows(system, tmp_path):
    path = temp_file(tmp_path, "new.csv")
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["first_name", "last_name", "email", "phone", "address", "membership_type", "concession_reason"])
        writer.writerow(["Ann", "Lee", "ann@example.com", "07700 900001", "1 Road", "STANDARD", ""])
        writer.writerow(["Bob", "Ray", "bob@example.com", "07700 900002", "2 Road", "CONCESSIONARY", "STUDENT"])
        writer.writerow(["Cat", "Fox", "not-an-email", "07700 900003", "3 Road", "STANDARD", ""])
        writer.writerow(["Dan", "Hay", "dan@example.com", "07700 900004", "4 Road", "CONCESSIONARY", ""])
    imported, errors = system.data_exchange.import_plot_holders_csv(path)
    assert imported == 2
    assert len(errors) == 2 and errors[0].startswith("Line 4")


def test_missing_extension_is_added(sample_system, tmp_path):
    assert sample_system.data_exchange.export_json(temp_file(tmp_path, "backup")).endswith("backup.json")
    assert sample_system.data_exchange.export_plots_csv(temp_file(tmp_path, "plots")).endswith("plots.csv")
