from casta.cli import main
from tests.conftest import MATTER, USER


def run(capsys, data_dir, *args):
    code = main(["--data-dir", str(data_dir), *args])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_end_to_end_cli_flow(tmp_path, syn, capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)  # force the offline rule-based extractor
    d = tmp_path / "data"
    assert run(capsys, d, "authorize", "--matter", MATTER, "--user", USER)[0] == 0

    code, out, _ = run(capsys, d, "ingest", str(syn / "medical_record_rivera.txt"), "--matter", MATTER, "--user", USER)
    assert code == 0 and "3 entries proposed" in out and "UNVERIFIED" in out

    code, out, _ = run(capsys, d, "export", "--matter", MATTER, "--user", USER)
    assert "no approved entries" in out  # nothing exportable before review

    assert run(capsys, d, "approve", "E-0001", "--user", USER)[0] == 0
    code, out, _ = run(capsys, d, "export", "--matter", MATTER, "--user", USER)
    assert "| 2024-03-03 |" in out and "2024-03-10" not in out


def test_unsupported_file_exits_nonzero_with_clear_message(tmp_path, syn, capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    d = tmp_path / "data"
    run(capsys, d, "authorize", "--matter", MATTER, "--user", USER)
    code, out, err = run(capsys, d, "ingest", str(syn / "witness_note.docx"), "--matter", MATTER, "--user", USER)
    assert code == 2 and "Unsupported file type '.docx'" in err and out == ""


def test_cli_shows_both_sources_for_a_conflict(tmp_path, syn, capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    d = tmp_path / "data"
    run(capsys, d, "authorize", "--matter", MATTER, "--user", USER)
    run(capsys, d, "ingest", str(syn / "police_report_oak5th.txt"), "--matter", MATTER, "--user", USER)
    run(capsys, d, "ingest", str(syn / "client_intake_rivera.txt"), "--matter", MATTER, "--user", USER)
    _, out, _ = run(capsys, d, "queue", "--matter", MATTER, "--user", USER)
    assert "CONFLICT" in out and "police_report_oak5th.txt" in out and "client_intake_rivera.txt" in out
    code, _, err = run(capsys, d, "approve", "E-0003", "--user", USER)  # E-0003 = client's collision date
    assert code == 2 and "--ack-conflict" in err
    assert run(capsys, d, "approve", "E-0003", "--user", USER, "--ack-conflict")[0] == 0
