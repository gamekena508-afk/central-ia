"""Smoke tests do laboratório de fusão, sem GPU."""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "lab" / "replicando-fusao-omnivoice" / "runner.py"
OUT = ROOT / "data" / "experimentos" / "benchmarks" / "replicando-fusao-omnivoice"
PUBLIC = ROOT / "app" / "frontend" / "assets" / "benchmarks" / "replicando-fusao-omnivoice"


def load():
    spec = importlib.util.spec_from_file_location("fusion_runner", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_html_has_real_data_without_placeholders():
    html = load().html_report([])
    assert "Replicando Fusão OmniVoice" in html
    assert 'id="alpha"' in html
    assert 'id="scores"' in html
    assert 'id="overview"' in html
    assert "__DATA__" not in html
    assert "similarity_a" in html and "similarity_b" in html


def test_public_report_and_results():
    assert (OUT / "index.html").is_file()
    assert (PUBLIC / "index.html").is_file()
    rows = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    keys = [r["run_key"] for r in rows]
    assert len(keys) == len(set(keys))
    methods = load().METHODS
    for row in rows:
        assert row["method"] in methods
        if row["status"] == "ok":
            assert (OUT / row["audio"]).is_file()
            assert (PUBLIC / row["audio"]).is_file()
        for name, score in row.get("metrics", {}).items():
            if name.startswith("similarity_"):
                assert -1.0 <= score <= 1.0
            elif name in ("wer", "cer"):
                assert score >= 0.0  # WER/CER podem ultrapassar 1 por inserções


def test_separate_reference_pairs():
    runner = load()
    for pair in ("feminino", "masculino"):
        folder = OUT / "pairs" / pair
        public = PUBLIC / "pairs" / pair
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        reference_a, reference_b = runner.PAIR_REFERENCES[pair]
        # O manifesto histórico preserva o caminho original do XTTS para proveniência.
        # A referência operacional foi migrada, mas os bytes/identidade são os mesmos.
        assert hashlib.sha256((ROOT / reference_a).read_bytes()).hexdigest() == manifest["reference_a"]["sha256"]
        assert hashlib.sha256((ROOT / reference_b).read_bytes()).hexdigest() == manifest["reference_b"]["sha256"]
        assert (public / "reference_a.wav").is_file()
        assert (public / "reference_b.wav").is_file()
        rows = json.loads((folder / "results.json").read_text(encoding="utf-8"))
        assert len(rows) >= 120 if pair == "feminino" else len(rows) == 120
        for record in rows:
            if record.get("status") == "ok":
                assert (public / record["audio"]).is_file()
            if record.get("metrics", {}).get("similarity_a") is not None:
                assert record["evaluator"].startswith("XTTS")


def test_female_selected_seeds_have_real_audio_and_pass_gate():
    selection = json.loads((OUT / "pairs" / "feminino" / "approved-selections.json").read_text(encoding="utf-8"))
    rows = json.loads((OUT / "pairs" / "feminino" / "results.json").read_text(encoding="utf-8"))
    by_key = {r["run_key"]: r for r in rows}
    for method in ("codebooks|0.75", "lerp|0.75"):
        selected = selection["selections"].get(method, {})
        assert len(selected) == 10
        for idx, choice in selected.items():
            row = by_key[choice["run_key"]]
            assert row["female_gate"]["status"] == "apto_para_escuta"
            assert row["audio_index"] == int(idx)
            assert row["metrics"]["similarity_a"] >= .69
            assert row["metrics"]["wer"] <= .10
            assert row["pitch"]["valid"]
            assert row["pitch"]["f0_median"] >= 0.8 * selection["criteria"]["reference_f0_hz"]
            assert (PUBLIC / "pairs" / "feminino" / row["audio"]).is_file()


def test_generated_javascript_syntax():
    import subprocess
    html = (PUBLIC / "index.html").read_text(encoding="utf-8")
    js = html.split("<script>", 1)[1].split("</script>", 1)[0]
    result = subprocess.run(["node", "--check"], input=js, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr


if __name__ == "__main__":
    test_html_has_real_data_without_placeholders()
    test_public_report_and_results()
    test_separate_reference_pairs()
    test_female_selected_seeds_have_real_audio_and_pass_gate()
    test_generated_javascript_syntax()
    print("Fusion lab smoke tests: OK")
