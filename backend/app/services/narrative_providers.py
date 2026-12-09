"""Narrative providers (ADR-008): an optional LLM endpoint and a deterministic template.

The template writes no prose of its own: every sentence is a fixed frame filled from the
package, and a missing field is stated as missing rather than left out.
"""
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from decimal import Decimal

from app.config import get_settings
from app.services.narrative_package import SECTION_NAMES, ref

LLM_PARAMETERS = {"temperature": 0.2, "max_tokens": 2000, "seed": 7}
BANNER_AI = "AI-GENERATED DRAFT — REQUIRES HUMAN REVIEW"
BANNER_TEMPLATE = "TEMPLATE_DRAFT — NOT AI-GENERATED"

SYSTEM_PROMPT = (
    "Anda menyusun DRAFT narasi pemeriksaan internal untuk ditinjau manusia. Aturan: "
    "(1) gunakan hanya data pada paket yang diberikan, jangan menambah fakta; "
    "(2) setiap paragraf faktual wajib membawa sitasi berupa source_ref yang ada pada paket; "
    "(3) jangan pernah menyatakan atau menyiratkan adanya tindak pidana atau kesimpulan tentang kesalahan seseorang; "
    "(4) untuk screening gunakan hanya empat kata status: POTENTIAL_MATCH, POSSIBLE_MATCH, CONFIRMED_MATCH, DISMISSED_NO_MATCH; "
    "(5) bagian 'Kesenjangan dan keterbatasan' wajib ada dan tidak boleh kosong; "
    "(6) jika suatu bagian tidak dapat didukung paket, nyatakan hal itu, jangan menyimpulkan. "
    "Balas HANYA dengan JSON: {\"sections\":[{\"name\":str,\"paragraphs\":[{\"text\":str,\"citations\":[{\"type\":str,\"id\":str}]}]}]} "
    "dengan tujuh bagian dalam urutan persis seperti constraints.output_sections."
)


class ProviderError(Exception):
    """The provider could not return a usable draft; the caller falls back to the template."""


@dataclass
class ProviderResult:
    sections: list[dict]
    provider: str
    model_id: str | None
    parameters: dict = field(default_factory=dict)
    prompt_text: str | None = None
    response_text: str | None = None
    latency_ms: int = 0


def _p(text: str, *citations: dict) -> dict:
    return {"text": text, "citations": list(citations)}


def build_prompt(package: dict) -> str:
    return json.dumps(package, ensure_ascii=False, sort_keys=True, default=str)


class TemplateProvider:
    name = "TEMPLATE"

    def generate(self, package: dict) -> ProviderResult:
        started = time.perf_counter()
        sections = [{"name": name, "paragraphs": []} for name in SECTION_NAMES]
        case_ref = package["case"]["source_ref"]

        for subject in package["subjects"]:
            country = f", negara {subject['country']}" if subject.get("country") else ""
            sections[0]["paragraphs"].append(_p(
                f"Subjek pemeriksaan {package['case']['case_number']} adalah {subject['full_name']} ({subject['customer_ref']}), {subject['entity_type']}{country}.",
                subject["source_ref"],
            ))

        for alert in package["alerts"]:
            summary = alert["transaction_summary"]
            if summary:
                totals = ", ".join(f"{cur} {Decimal(amount):,.2f}" for cur, amount in summary["totals"].items())
                first, last = summary["date_range"]
                text = f"Pada alert {alert['pattern_code']} tercatat {summary['count']} transaksi dengan total {totals}, antara {first} dan {last}, melibatkan {summary['distinct_counterparties']} counterparty."
            else:
                text = f"Pada alert {alert['pattern_code']} tidak ada ringkasan transaksi yang tersimpan."
            sections[1]["paragraphs"].append(_p(text, alert["source_ref"]))
            sections[2]["paragraphs"].append(_p(
                f"Alert {alert['pattern_code']} dipicu aturan dengan kode alasan {alert['reason_code']} versi {alert['rule_version']}. Alasan penandaan yang tercatat: {alert['reason']}",
                alert["source_ref"],
            ))

        if package["screening"]:
            for s in package["screening"]:
                extra = f", atribut pembeda {s['discriminating_attribute']}" if s.get("discriminating_attribute") else ""
                sections[3]["paragraphs"].append(_p(
                    f"Hasil screening terhadap daftar sintetis versi {s['list_version']} untuk {s['customer_ref']} berstatus {s['state']} dengan skor gabungan {s['combined_score']}{extra}.",
                    s["source_ref"],
                ))
        else:
            sections[3]["paragraphs"].append(_p("Tidak ada hasil screening yang tercatat untuk subjek pemeriksaan ini.", case_ref))
        for sig in package["signals"]["graph"]:
            sections[3]["paragraphs"].append(_p(
                f"Sinyal graf {sig['code']} untuk {sig['customer_ref']} bernilai {sig['value']}. {package['signals']['caption']}", sig["source_ref"]
            ))

        for ev in package["evidence"]:
            detail = ev["description"] or "tanpa deskripsi"
            sections[4]["paragraphs"].append(_p(f"Evidence {ev['file_name']} ({ev['evidence_type']}): {detail}", ev["source_ref"]))

        gaps = []
        open_screening = [s for s in package["screening"] if not s["resolved"]]
        if open_screening:
            gaps.append(_p(f"Terdapat {len(open_screening)} hasil screening yang belum diselesaikan oleh peninjau.", *[s["source_ref"] for s in open_screening]))
        if not package["screening"]:
            gaps.append(_p("Belum ada hasil screening untuk subjek; cakupan screening tidak dapat dinilai dari paket ini.", case_ref))
        if not package["signals"]["graph"]:
            gaps.append(_p("Graf relasi belum dibangun atau subjek belum ada pada graf, sehingga tidak ada sinyal relasi dalam paket.", case_ref))
        for note in package["omitted"]:
            gaps.append(_p(note + ".", case_ref))
        for alert in package["alerts"]:
            if not alert["transaction_summary"]:
                gaps.append(_p(f"Alert {alert['pattern_code']} tidak memiliki referensi transaksi tersimpan.", alert["source_ref"]))
        sections[5]["paragraphs"] = gaps or [_p("Tidak ada kesenjangan yang tercatat dalam paket data ini.", case_ref)]

        sections[6]["paragraphs"].append(_p(
            "Untuk dipertimbangkan oleh pemeriksa: menelaah evidence yang terlampir terhadap setiap alert, menyelesaikan hasil screening yang masih terbuka, dan menentukan keputusan pemeriksaan. Keputusan tetap pada manusia.",
            case_ref,
        ))
        return ProviderResult(sections, self.name, None, {}, None, None, int((time.perf_counter() - started) * 1000))


class LlmProvider:
    """Any OpenAI-compatible chat-completions endpoint. Output is validated against the fixed section structure."""
    name = "LLM"

    def __init__(self, endpoint: str, api_key: str, model: str, timeout: int = 30) -> None:
        self.endpoint, self.api_key, self.model, self.timeout = endpoint, api_key, model, timeout

    def generate(self, package: dict) -> ProviderResult:
        prompt = build_prompt(package)
        body = json.dumps({
            "model": self.model, **LLM_PARAMETERS,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
        }).encode()
        request = urllib.request.Request(self.endpoint, data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310 - endpoint is operator configuration
                raw = response.read().decode()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ProviderError(f"PROVIDER_UNAVAILABLE: {exc}") from exc
        latency = int((time.perf_counter() - started) * 1000)
        try:
            content = json.loads(raw)["choices"][0]["message"]["content"]
            sections = validate_sections(json.loads(content)["sections"])
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError(f"INVALID_OUTPUT: {exc}") from exc
        return ProviderResult(sections, self.name, self.model, dict(LLM_PARAMETERS), prompt, raw, latency)


def validate_sections(sections) -> list[dict]:
    """Exactly the seven fixed sections in order, each paragraph with text and a citation list; the gaps section may not be empty."""
    if not isinstance(sections, list) or [s.get("name") for s in sections] != SECTION_NAMES:
        raise ValueError("bagian narasi tidak sesuai struktur tetap")
    clean = []
    for s in sections:
        paragraphs = []
        for p in s.get("paragraphs") or []:
            text = (p.get("text") or "").strip()
            if text:
                paragraphs.append({"text": text, "citations": [{"type": str(c["type"]), "id": str(c["id"])} for c in p.get("citations") or []]})
        clean.append({"name": s["name"], "paragraphs": paragraphs})
    if not clean[5]["paragraphs"]:
        raise ValueError("bagian Kesenjangan dan keterbatasan kosong")
    return clean


def configured_llm() -> LlmProvider | None:
    settings = get_settings()
    if not (settings.narrative_llm_endpoint and settings.narrative_llm_api_key and settings.narrative_llm_model):
        return None
    return LlmProvider(settings.narrative_llm_endpoint, settings.narrative_llm_api_key, settings.narrative_llm_model, settings.narrative_llm_timeout_seconds)


def banner_for(provider: str) -> str:
    return BANNER_TEMPLATE if provider == "TEMPLATE" else BANNER_AI
