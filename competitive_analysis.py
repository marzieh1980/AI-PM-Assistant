import csv
import io
import json
import re
from typing import Any, Dict, Iterable, List, Optional

import requests
from docx import Document as DocxDocument

try:
    import pdfplumber
except ImportError:  # pragma: no cover
    pdfplumber = None


DEFAULT_CATEGORIES = [
    "Data Integration & Data Management",
    "Variable Data / Personalization",
    "Template Management",
    "Layout Design",
    "Graphic Design / Editing",
    "Workflow & Automation",
    "Data Mapping",
    "Import / Export",
    "Output Management",
    "Printing",
    "Preview",
    "Color Management",
    "Variable Images / Graphics",
    "Rules / Conditional Logic",
    "Database Connectivity",
    "APIs / Integrations",
    "Platform / OS Support",
    "Scalability / Performance",
    "Security",
    "Administration",
    "Monitoring",
    "Reporting",
    "Versioning",
    "Collaboration",
    "Other",
]

VALID_STATUSES = [
    "Supported",
    "Partially Supported",
    "Not Supported",
    "Not Found",
    "Unknown",
]

VALID_CONFIDENCE = ["High", "Medium", "Low", "Unknown"]

CAPABILITY_SYNONYMS = {
    "variable text": "Variable Text",
    "dynamic text personalization": "Variable Text",
    "text personalization": "Variable Text",
    "merge fields": "Variable Text",
    "personalized text": "Variable Text",
    "variable images": "Variable Images",
    "dynamic image support": "Variable Images",
    "image variable": "Variable Images",
    "variable graphics": "Variable Images",
    "graphics variable": "Variable Images",
    "conditional rendering": "Conditional Rendering",
    "conditional logic": "Conditional Rendering",
    "rules engine": "Conditional Rendering",
    "rule-based logic": "Conditional Rendering",
    "template management": "Template Management",
    "template library": "Template Management",
    "template design": "Template Management",
    "database connectivity": "Database Connectivity",
    "database connectivity and access": "Database Connectivity",
    "database access": "Database Connectivity",
    "barcodes": "Barcodes",
    "qr codes": "QR Codes",
    "qrcode": "QR Codes",
    "qr code": "QR Codes",
    "color calibration": "Color Calibration",
    "advanced color calibration": "Color Calibration",
    "color management": "Color Management",
    "advanced color management": "Color Management",
    "output management": "Output Management",
    "preview": "Preview",
    "job automation": "Workflow & Automation",
    "workflow automation": "Workflow & Automation",
    "printing": "Printing",
    "api": "APIs / Integrations",
    "apis": "APIs / Integrations",
    "security": "Security",
    "scalability": "Scalability / Performance",
    "platform support": "Platform / OS Support",
    "os support": "Platform / OS Support",
}


def normalize_capability_name(feature: str, category: Optional[str] = None) -> str:
    text = str(feature or "").strip()
    if not text:
        return "Other"

    lowered = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    for key, value in CAPABILITY_SYNONYMS.items():
        if key in lowered:
            return value

    if "variable" in lowered and ("text" in lowered or "data" in lowered):
        return "Variable Text"
    if "variable" in lowered and ("image" in lowered or "graphic" in lowered):
        return "Variable Images"
    if "barcode" in lowered:
        return "Barcodes"
    if "qr" in lowered or "quick response" in lowered:
        return "QR Codes"
    if "condition" in lowered or "rule" in lowered:
        return "Conditional Rendering"
    if "template" in lowered:
        return "Template Management"
    if "database" in lowered or "sql" in lowered or "mysql" in lowered or "postgres" in lowered:
        return "Database Connectivity"
    if "color" in lowered and ("calib" in lowered or "profile" in lowered):
        return "Color Calibration"
    if "preview" in lowered:
        return "Preview"
    if "api" in lowered or "integration" in lowered:
        return "APIs / Integrations"
    if "security" in lowered:
        return "Security"
    if "workflow" in lowered or "automation" in lowered:
        return "Workflow & Automation"
    if "print" in lowered:
        return "Printing"

    if category:
        category_text = str(category).lower()
        if "variable" in category_text and "image" in category_text:
            return "Variable Images"
        if "variable" in category_text and "data" in category_text:
            return "Variable Text"

    return text.title()


def build_taxonomy(custom_categories: Optional[Iterable[str]] = None) -> List[Dict[str, str]]:
    categories: List[Dict[str, str]] = []
    seen = set()

    for name in DEFAULT_CATEGORIES:
        if name not in seen:
            seen.add(name)
            categories.append({"name": name, "description": "Default functional category"})

    if custom_categories:
        for name in custom_categories:
            label = str(name).strip()
            if label and label not in seen:
                seen.add(label)
                categories.append({"name": label, "description": "User-defined category"})

    return categories


def normalize_capability_status(value: Any) -> str:
    if value is None:
        return "Unknown"

    text = str(value).strip()
    if not text:
        return "Unknown"

    key = re.sub(r"[^a-z]+", " ", text.lower()).strip()
    mapping = {
        "supported": "Supported",
        "support": "Supported",
        "yes": "Supported",
        "partially supported": "Partially Supported",
        "partial support": "Partially Supported",
        "partial": "Partially Supported",
        "not supported": "Not Supported",
        "unsupported": "Not Supported",
        "not found": "Not Found",
        "not enough evidence": "Unknown",
        "unknown": "Unknown",
        "unclear": "Unknown",
    }
    return mapping.get(key, text.title()) if key not in {"not found", "not enough evidence"} else mapping.get(key, "Unknown")


def normalize_confidence(value: Any) -> str:
    if value is None:
        return "Unknown"

    key = str(value).strip().lower()
    mapping = {
        "high": "High",
        "medium": "Medium",
        "moderate": "Medium",
        "low": "Low",
        "unknown": "Unknown",
        "uncertain": "Unknown",
    }
    return mapping.get(key, "Unknown")


def normalize_evidence_status(value: Any) -> str:
    if value is None:
        return "Unknown"

    key = str(value).strip().lower()
    mapping = {
        "confirmed": "Confirmed",
        "direct": "Confirmed",
        "official": "Confirmed",
        "secondary": "Secondary evidence",
        "indirect": "Secondary evidence",
        "not found": "Not found",
        "not enough evidence": "Not enough evidence",
        "unknown": "Unknown",
    }
    return mapping.get(key, "Unknown")


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "item"


def normalize_matrix_status(value: Any) -> str:
    status = normalize_capability_status(value)
    matrix_map = {
        "Supported": "OK",
        "Partially Supported": "Partially",
        "Not Supported": "KO",
        "Not Found": "Unknown",
        "Unknown": "Unknown",
    }
    return matrix_map.get(status, "Unknown")


def generate_business_insights(source_product: str, competitor_products: Iterable[str], feature_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    source_name = str(source_product or "").strip() or "Source Product"
    competitors = [str(item).strip() for item in competitor_products or [] if str(item).strip()]
    source_rows = [row for row in feature_rows if str(row.get("product", "")).strip() == source_name]
    all_features = {}
    for row in feature_rows:
        feature_name = str(row.get("feature") or "").strip()
        if not feature_name:
            continue
        all_features.setdefault(feature_name, {"feature": feature_name, "rows": []})
        all_features[feature_name]["rows"].append(row)

    strengths: List[str] = []
    weaknesses: List[str] = []
    competitor_advantages: List[str] = []
    missing_capabilities: List[str] = []
    improvement_priorities: List[str] = []

    for feature_name, payload in sorted(all_features.items(), key=lambda item: item[0].lower()):
        rows = payload["rows"]
        source_status = next((normalize_capability_status(r.get("status", "Unknown")) for r in rows if str(r.get("product", "")).strip() == source_name), "Unknown")
        relevant_competitors = [r for r in rows if str(r.get("product", "")).strip() != source_name]
        competitor_statuses = [normalize_capability_status(r.get("status", "Unknown")) for r in relevant_competitors]

        if source_status == "Supported":
            if not competitor_statuses or all(status in {"Not Found", "Unknown", "Not Supported"} for status in competitor_statuses):
                strengths.append(f"{feature_name}: documented support in the source product with no clear competitor advantage in the supplied evidence.")

        if source_status in {"Not Found", "Unknown"} and any(status == "Supported" for status in competitor_statuses):
            missing_capabilities.append(f"{feature_name}: documented support in at least one competitor, but no clear evidence for the source product.")
            competitor_advantages.append(f"{feature_name}: competitors appear to have a documented advantage compared with the source product.")

        if source_status in {"Partially Supported", "Not Supported"} and any(status == "Supported" for status in competitor_statuses):
            improvement_priorities.append(f"{feature_name}: the source product is not yet competitive in the supplied evidence and may require additional capability development.")
            weaknesses.append(f"{feature_name}: the source product appears weaker than competitors based on the documented capability evidence.")

    if not strengths:
        strengths = ["No strong source-product capabilities were clearly documented with comparative evidence in the supplied materials."]
    if not weaknesses:
        weaknesses = ["No material weakness was clearly established from the supplied evidence. Additional documentation may be required to confirm gaps."]
    if not competitor_advantages:
        competitor_advantages = ["No competitor advantage was clearly supported by the available evidence."]
    if not missing_capabilities:
        missing_capabilities = ["No clearly missing capability was identified from the reviewed sources."]
    if not improvement_priorities:
        improvement_priorities = ["No urgent improvement priority was strongly supported by the current evidence. Prioritize further validation after additional product documentation is collected."]

    return {
        "source_product": source_name,
        "competitors": competitors,
        "strengths": strengths,
        "source_strengths": strengths,
        "weaknesses": weaknesses,
        "source_weaknesses": weaknesses,
        "competitor_advantages": competitor_advantages,
        "missing_capabilities": missing_capabilities,
        "improvement_priorities": improvement_priorities,
        "documented_facts": [
            f"Source product analyzed: {source_name}",
            f"Competitors reviewed: {', '.join(competitors) if competitors else 'none provided'}",
        ],
    }


def generate_comparison_csv(dataset: Dict[str, Any]) -> str:
    """Export the feature-first comparison matrix as CSV, matching the UI table exactly."""
    feature_matrix = dataset.get("feature_matrix", [])
    if feature_matrix:
        # Build column order from first row, exclude internal _evidence key
        col_order = [k for k in feature_matrix[0].keys() if k != "_evidence"]
        rows = [{k: entry.get(k, "") for k in col_order} for entry in feature_matrix]
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=col_order)
        writer.writeheader()
        writer.writerows(rows)
        return output.getvalue()

    # Fallback to legacy format if feature_matrix is not present
    product_names = [str(item.get("name", "")).strip() for item in dataset.get("products", [])]
    matrix_rows = dataset.get("comparison_matrix") or dataset.get("capability_matrix", [])
    rows = []
    for row in matrix_rows:
        item = {"Feature": row.get("capability", "Unknown")}
        for product_name in product_names:
            item[product_name] = row.get(product_name, "Unknown")
        rows.append(item)
    fieldnames = ["Feature"] + [name for name in product_names if name]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def generate_evidence_csv(dataset: Dict[str, Any]) -> str:
    rows = []
    for row in dataset.get("feature_rows", []):
        rows.append({
            "Functionality": row.get("feature", "Unknown"),
            "Product": row.get("product", "Unknown"),
            "Status": normalize_matrix_status(row.get("status", "Unknown")),
            "Evidence": row.get("evidence", "No evidence provided"),
            "Source": row.get("source", row.get("source_type", "unknown")),
        })

    fieldnames = ["Functionality", "Product", "Status", "Evidence", "Source"]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def _read_text_file(uploaded_file) -> str:
    if uploaded_file is None:
        return ""

    name = str(uploaded_file.name or "").lower()
    if name.endswith(".txt"):
        try:
            return uploaded_file.read().decode("utf-8", errors="ignore")
        except Exception:
            uploaded_file.seek(0)
            return uploaded_file.read().decode("latin-1", errors="ignore")

    if name.endswith(".docx"):
        try:
            uploaded_file.seek(0)
            content = uploaded_file.read()
            doc = DocxDocument(io_bytes:=__import__('io').BytesIO(content))
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            return "\n".join(paragraphs)
        except Exception:
            return ""

    if name.endswith(".pdf"):
        if pdfplumber is None:
            return ""
        try:
            uploaded_file.seek(0)
            with pdfplumber.open(uploaded_file) as pdf:
                pages = [page.extract_text() or "" for page in pdf.pages]
                return "\n".join(pages)
        except Exception:
            return ""

    return ""


def extract_text_from_url(url: str) -> str:
    try:
        response = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        if response.status_code != 200:
            return ""
        text = re.sub(r"<script.*?</script>", " ", response.text, flags=re.S | re.I)
        text = re.sub(r"<style.*?</style>", " ", text, flags=re.S | re.I)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text)
        return text.strip()
    except Exception:
        return ""


def _extract_json_from_text(text: str) -> Any:
    if not text:
        return []

    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict):
            return [parsed]
    except Exception:
        pass

    for start_marker in ("[", "{"):
        start = cleaned.find(start_marker)
        if start < 0:
            continue
        end = cleaned.rfind("]" if start_marker == "[" else "}")
        if end <= start:
            continue
        candidate = cleaned[start : end + 1]
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                return [parsed]
        except Exception:
            continue

    # Support common LLM output shaped like a markdown list of objects or a bullet list.
    item_matches = re.findall(r"\{[^\{]*\}", cleaned, flags=re.S)
    objects = []
    for candidate in item_matches:
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                objects.append(obj)
        except Exception:
            continue
    if objects:
        return objects

    return []


def _fallback_capability_extraction(product_name: str, text: str) -> List[Dict[str, Any]]:
    lower_text = text.lower()
    patterns = [
        ("Variable Text", ["variable text", "dynamic text", "text personalization", "merge fields", "personalized text"]),
        ("Variable Images", ["variable images", "image variables", "dynamic image", "variable graphics", "image support"]),
        ("Barcodes", ["barcode"]),
        ("QR Codes", ["qr code", "quick response code"]),
        ("Conditional Rendering", ["conditional rendering", "conditional logic", "rules engine", "if then", "if/then", "rule based"]),
        ("Template Management", ["template management", "template library", "template design", "template"]),
        ("Database Connectivity", ["database connectivity", "mysql", "postgresql", "sql server", "oracle", "database access"]),
        ("Color Calibration", ["color calibration", "advanced color calibration", "spectrophotometer", "icc profile"]),
        ("Color Management", ["color management", "advanced color management"]),
        ("Workflow & Automation", ["workflow automation", "job automation", "rules engine", "automation"]),
        ("APIs / Integrations", ["api", "rest api", "soap", "integration", "webhook"]),
        ("Security", ["security", "authentication", "role-based access", "audit logging", "encryption"]),
        ("Platform / OS Support", ["platform support", "os support", "windows", "linux", "macos"]),
        ("Preview", ["preview", "real-time preview"]),
        ("Printing", ["printing", "direct-to-printer", "pdf output"]),
    ]

    rows: List[Dict[str, Any]] = []
    seen = set()
    for capability, tokens in patterns:
        if any(token in lower_text for token in tokens):
            feature_key = capability.lower()
            if feature_key in seen:
                continue
            seen.add(feature_key)
            evidence_candidates = []
            for sentence in re.split(r"(?<=[.!?])\s+", text):
                sentence_lower = sentence.lower()
                if any(token in sentence_lower for token in tokens):
                    evidence_candidates.append(sentence.strip())
            evidence = evidence_candidates[0] if evidence_candidates else f"Evidence from {product_name} indicates {capability}."
            rows.append({
                "product": product_name,
                "feature": capability,
                "category": capability,
                "status": "Supported",
                "description": f"Capability identified in the product source material as {capability}.",
                "evidence": evidence,
                "source_type": "document",
                "confidence": "Medium",
                "notes": "Derived from evidence found in the source document.",
                "evidence_status": "Confirmed",
            })
    return rows


def _ollama_call(prompt: str, model_name: str) -> str:
    """
    Send ONE prompt to Ollama. Raises RuntimeError with a clear message on any
    failure so the caller can surface the real problem via st.error().
    timeout=60s, num_predict=400 so it finishes in seconds not minutes.
    """
    url = "http://localhost:11434/api/generate"
    try:
        resp = requests.post(
            url,
            json={
                "model": model_name,
                "prompt": prompt,
                "temperature": 0.0,   # deterministic
                "stream": False,
                "options": {"num_predict": 400},
            },
            timeout=60,
        )
        resp.raise_for_status()
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            f"Cannot connect to Ollama at {url}. "
            "Run 'ollama serve' and make sure the model is available."
        )
    except requests.exceptions.Timeout:
        raise RuntimeError(
            "Ollama timed out after 60 s. Try a smaller/faster model."
        )
    except requests.exceptions.HTTPError as exc:
        raise RuntimeError(
            f"Ollama HTTP {exc.response.status_code}: {exc.response.text[:200]}"
        )
    try:
        payload = resp.json()
    except Exception as exc:
        raise RuntimeError(f"Ollama response is not valid JSON: {exc}")

    text = payload.get("response", "").strip()
    if not text:
        raise RuntimeError(
            f"Ollama returned an empty response for model '{model_name}'. "
            "The model may not be loaded."
        )
    return text


# Status hierarchy for comparison logic (higher index = stronger support)
_STATUS_RANK = {
    "Supported": 3,
    "Partially Supported": 2,
    "Not Supported": 1,
    "Not Documented": 0,
}


def _classify_feature(
    product_name: str,
    feature: str,
    source_text: str,
    additional_instructions: str,
    model_name: str,
) -> Dict[str, Any]:
    """
    Ask Ollama ONE focused question about ONE feature for ONE product.

    Classification rules are explicit in the prompt so the LLM cannot guess:
    - Supported:          clear, direct evidence in the text
    - Partially Supported: limited, indirect, conditional, or plan-restricted support
    - Not Supported:      explicit evidence of absence
    - Not Documented:     feature not mentioned or insufficient evidence
    """
    capped = source_text[:3500]
    extra = (
        f"\nAdditional instructions: {additional_instructions.strip()}"
        if additional_instructions.strip()
        else ""
    )

    prompt = (
        f"You are a precise product analyst. Classify whether the product supports a feature "
        f"based ONLY on the source text below. Never guess or assume.{extra}\n\n"
        f"Product: {product_name}\n"
        f"Feature: {feature}\n\n"
        f"Source text (excerpt):\n{capped}\n\n"
        f"Classification rules (apply exactly one):\n"
        f"- Supported: the text contains clear, direct evidence that this feature is fully available.\n"
        f"- Partially Supported: the text shows the feature exists but is limited, conditional, "
        f"requires an add-on/integration/upgrade, or works only in certain plans.\n"
        f"- Not Supported: the text explicitly states this feature is not available or not supported.\n"
        f"- Not Documented: the feature is not mentioned at all, or evidence is too vague to classify.\n\n"
        f"Reply with ONLY a JSON object, no markdown, no explanation:\n"
        f'{{"status": "<exactly one of: Supported|Partially Supported|Not Supported|Not Documented>", '
        f'"evidence": "<copy the most relevant sentence or phrase from the source text, '
        f'or write Not mentioned if absent>"}}'
    )

    try:
        raw = _ollama_call(prompt, model_name)
        obj = _extract_json_from_text(raw)
        if isinstance(obj, list) and obj:
            obj = obj[0]
        if isinstance(obj, dict) and "status" in obj:
            # Normalise the status string defensively
            raw_status = str(obj.get("status", "")).strip()
            canonical = {
                "supported": "Supported",
                "partially supported": "Partially Supported",
                "partial": "Partially Supported",
                "not supported": "Not Supported",
                "not documented": "Not Documented",
                "not found": "Not Documented",
                "unknown": "Not Documented",
            }.get(raw_status.lower(), "Not Documented")
            return {
                "status": canonical,
                "evidence": str(obj.get("evidence", "Not mentioned")).strip() or "Not mentioned",
            }
    except RuntimeError:
        raise
    except Exception:
        pass
    return {"status": "Not Documented", "evidence": "Parsing error — could not read LLM response"}


def _ollama_json(prompt: str, model_name: str = "mistral") -> List[Dict[str, Any]]:
    """Legacy wrapper — kept so existing call sites still work."""
    text = _ollama_call(prompt, model_name)
    data = _extract_json_from_text(text)
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    return []


def extract_capability_rows(
    product_name: str,
    documents: Iterable[Any] = (),
    urls: Iterable[str] = (),
    categories: Optional[Iterable[str]] = None,
    model_name: str = "mistral",
    additional_instructions: str = "",
) -> List[Dict[str, Any]]:
    """
    For each requested feature send ONE small focused prompt to Ollama.
    Keeps every call well under local-model context limits (~600 tokens in,
    ~60 tokens out) so it finishes in seconds, not minutes.
    """
    feature_list = list(categories or DEFAULT_CATEGORIES)

    # ── 1. Collect all source text ────────────────────────────────────────
    parts: List[str] = []
    for document in documents or []:
        if document is None:
            continue
        text = _read_text_file(document)
        if text.strip():
            parts.append(f"[{getattr(document, 'name', 'document')}]\n{text[:4000]}")

    for url in (urls or []):
        url = str(url).strip()
        if not url:
            continue
        text = extract_text_from_url(url)
        if text:
            parts.append(f"[{url}]\n{text[:4000]}")

    if not parts:
        return []

    # Cap combined source to protect context window
    combined = "\n\n".join(parts)[:8000]

    # ── 2. One focused Ollama call per feature ────────────────────────────
    rows: List[Dict[str, Any]] = []
    for feature in feature_list:
        result = _classify_feature(
            product_name=product_name,
            feature=feature,
            source_text=combined,
            additional_instructions=additional_instructions,
            model_name=model_name,
        )
        rows.append({
            "product": product_name,
            "feature": feature,          # keep the user's exact wording
            "status": result["status"],
            "evidence": result["evidence"],
            "source_type": "mixed" if len(parts) > 1 else ("url" if parts and "[http" in parts[0] else "document"),
        })
    return rows


def _generate_comparison_text(
    feature: str,
    product_statuses: List[tuple],   # [(product_name, status), ...]
) -> str:
    """
    Generate a deterministic, evidence-consistent comparison sentence.

    Rules (applied in order, no product names hard-coded):
    1. All Supported                        → "All products fully support this feature."
    2. All Partially Supported              → "All products provide partial support for this feature."
    3. All Not Supported                    → "No product supports this feature based on available evidence."
    4. All Not Documented                   → "Insufficient evidence across all products."
    5. All same non-Documented status       → describe the shared status.
    6. One product clearly stronger         → name it explicitly.
    7. Mixed                                → enumerate per product.

    The function NEVER outputs a sentence that contradicts the status values.
    """
    if not product_statuses:
        return "No data available."

    statuses = [s for _, s in product_statuses]
    unique = set(statuses)

    # All identical
    if len(unique) == 1:
        s = statuses[0]
        if s == "Supported":
            return "All products fully support this feature."
        if s == "Partially Supported":
            return "All products provide partial support for this feature."
        if s == "Not Supported":
            return "No product supports this feature based on available evidence."
        return "Insufficient evidence across all products."

    # Rank each product
    ranked = sorted(product_statuses, key=lambda x: _STATUS_RANK.get(x[1], 0), reverse=True)
    top_status = ranked[0][1]
    bottom_status = ranked[-1][1]

    # All products have some level of support (Supported or Partially Supported)
    supported_set = {"Supported", "Partially Supported"}
    if all(s in supported_set for s in statuses):
        strongest = [p for p, s in product_statuses if s == "Supported"]
        partial = [p for p, s in product_statuses if s == "Partially Supported"]
        if strongest and partial:
            s_names = ", ".join(strongest)
            p_names = ", ".join(partial)
            return (
                f"{s_names} {'provides' if len(strongest)==1 else 'provide'} full support; "
                f"{p_names} {'provides' if len(partial)==1 else 'provide'} partial support."
            )

    # Exactly two products — produce a direct comparison sentence
    if len(product_statuses) == 2:
        (n1, s1), (n2, s2) = product_statuses
        r1, r2 = _STATUS_RANK.get(s1, 0), _STATUS_RANK.get(s2, 0)
        if r1 > r2:
            return f"{n1} has stronger documented support than {n2} for this feature."
        if r2 > r1:
            return f"{n2} has stronger documented support than {n1} for this feature."
        return f"Both products have equivalent support for this feature ({s1})."

    # Three or more products — enumerate the highest and lowest
    top_products = [p for p, s in product_statuses if s == top_status]
    bottom_products = [p for p, s in product_statuses if s == bottom_status]

    if top_status == "Supported" and bottom_status in ("Not Supported", "Not Documented"):
        top_names = ", ".join(top_products)
        bot_names = ", ".join(bottom_products)
        return (
            f"{top_names} {'fully supports' if len(top_products)==1 else 'fully support'} this feature; "
            f"{bot_names} {'lacks' if len(bottom_products)==1 else 'lack'} documented support."
        )

    # Fallback: enumerate all
    parts = [f"{p}: {s}" for p, s in product_statuses]
    return " | ".join(parts)


def _validate_matrix_row(row: Dict[str, Any], product_names: List[str]) -> Dict[str, Any]:
    """
    Post-generation consistency check for one matrix row.
    Re-generates the comparison text if it contradicts the status values.
    Returns the (possibly corrected) row.
    """
    statuses = [(p, row.get(p, "Not Documented")) for p in product_names]
    comparison = row.get("Comparison / Key Difference", "")

    # Detect known contradictions
    all_supported = all(s == "Supported" for _, s in statuses)
    any_not_fully = any(s != "Supported" for _, s in statuses)

    needs_regen = False

    # Rule: "All products fully support" is only valid when all are Supported
    if "All products fully support" in comparison and any_not_fully:
        needs_regen = True

    # Rule: if comparison claims product X is stronger, verify X actually has higher rank
    # Simple check: regenerate always from status data so text is always consistent
    # (cheaper than trying to parse the free-text comparison)
    if not needs_regen:
        return row  # no contradiction detected

    # Regenerate from the actual status data
    row["Comparison / Key Difference"] = _generate_comparison_text(
        row.get("Feature", ""), statuses
    )
    return row


def build_feature_matrix(
    source_product: str,
    competitor_products: List[str],
    all_rows: List[Dict[str, Any]],
    requested_features: List[str],
) -> List[Dict[str, Any]]:
    """
    Build a feature-first comparison matrix.

    - Rows  = exactly the requested features, in order, no duplicates, no extras.
    - Columns = source product + each competitor.
    - Final column = deterministic, status-consistent comparison sentence.
    - _evidence key carries per-product evidence for the detail expander.

    Consistency guarantee: the comparison text is ALWAYS derived from the
    status values in that row, not from any product name assumption.
    """
    all_products: List[str] = [source_product] + [
        p for p in competitor_products if p != source_product
    ]

    # Index rows: feature -> product -> {status, evidence}
    index: Dict[str, Dict[str, Dict]] = {}
    for row in all_rows:
        f = str(row.get("feature", "")).strip()
        p = str(row.get("product", "")).strip()
        if f and p:
            index.setdefault(f, {})[p] = row

    matrix: List[Dict[str, Any]] = []
    seen_features: set = set()

    for feature in requested_features:
        if feature in seen_features:
            continue            # deduplicate
        seen_features.add(feature)

        product_data = index.get(feature, {})
        entry: Dict[str, Any] = {"Feature": feature}

        product_statuses: List[tuple] = []
        for product in all_products:
            row_data = product_data.get(product, {})
            status = row_data.get("status", "Not Documented")
            entry[product] = status
            product_statuses.append((product, status))

        # Generate comparison text from status data — fully deterministic
        entry["Comparison / Key Difference"] = _generate_comparison_text(
            feature, product_statuses
        )

        # Store evidence separately (shown in expander, not in main table)
        entry["_evidence"] = {
            p: product_data.get(p, {}).get("evidence", "Not mentioned")
            for p in all_products
        }

        # Consistency validation pass
        entry = _validate_matrix_row(entry, all_products)

        matrix.append(entry)

    return matrix


def compare_capability_rows(rows: List[Dict[str, Any]], source_product: str) -> Dict[str, Any]:
    source_rows = [r for r in rows if str(r.get("product", "")).strip() == str(source_product).strip()]
    competitor_rows = [r for r in rows if str(r.get("product", "")).strip() != str(source_product).strip()]

    feature_map: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        feature_map.setdefault(str(row.get("feature", "")).strip(), row)

    source_status = "Unknown"
    source_evidence = "Unknown"
    if source_rows:
        source_status = source_rows[0].get("status", "Unknown")
        source_evidence = source_rows[0].get("evidence_status", "Unknown")

    competitor_statuses = [r.get("status", "Unknown") for r in competitor_rows]
    has_competitor_supported = any(s in {"Supported", "Partially Supported"} for s in competitor_statuses)
    functional_gap = source_status in {"Not Found", "Unknown"} and has_competitor_supported

    depth_gap = False
    if source_status in {"Supported", "Partially Supported"} and competitor_rows:
        if any(r.get("status") in {"Supported", "Partially Supported"} for r in competitor_rows):
            depth_gap = source_status == "Partially Supported" and any(r.get("status") == "Supported" for r in competitor_rows)

    evidence_gap = source_evidence in {"Not enough evidence", "Unknown"} or any(
        r.get("evidence_status") in {"Not enough evidence", "Unknown"} for r in rows
    )

    return {
        "source_product": source_product,
        "source_status": source_status,
        "competitor_statuses": competitor_statuses,
        "functional_gap": functional_gap,
        "depth_gap": depth_gap,
        "evidence_gap": evidence_gap,
        "feature_count": len(feature_map),
    }


def build_competitive_dataset(
    source_product: str,
    competitor_products: Iterable[str],
    categories: Optional[Iterable[str]] = None,
    feature_rows: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    product_names = [str(source_product).strip()]
    for competitor in competitor_products or []:
        name = str(competitor).strip()
        if name and name not in product_names:
            product_names.append(name)

    products = [{"name": name, "type": "source" if name == str(source_product).strip() else "competitor"} for name in product_names]

    taxonomy = build_taxonomy(categories or DEFAULT_CATEGORIES)
    rows = list(feature_rows or [])
    normalized_rows: List[Dict[str, Any]] = []

    for row in rows:
        feature = str(row.get("feature", "")).strip()
        category = str(row.get("category") or "Other").strip() or "Other"
        if not feature:
            continue
        normalized_feature = normalize_capability_name(feature, category)
        normalized_row = dict(row)
        normalized_row["feature"] = normalized_feature
        normalized_row["category"] = category if category in {c["name"] for c in taxonomy} else "Other"
        normalized_row["status"] = normalize_capability_status(row.get("status", "Unknown"))
        normalized_row["matrix_status"] = normalize_matrix_status(normalized_row["status"])
        normalized_row["confidence"] = normalize_confidence(row.get("confidence", "Unknown"))
        normalized_row["evidence_status"] = normalize_evidence_status(row.get("evidence_status", "Unknown"))
        normalized_rows.append(normalized_row)

    comparison_map: Dict[str, Any] = {}
    for row in normalized_rows:
        feature = str(row.get("feature", "")).strip()
        category = str(row.get("category") or "Other").strip() or "Other"
        if not feature:
            continue
        if feature not in comparison_map:
            comparison_map[feature] = {"feature": feature, "category": category, "rows": []}
        comparison_map[feature]["rows"].append(row)

    comparisons = []
    for feature_name, payload in comparison_map.items():
        comparison = compare_capability_rows(payload["rows"], source_product)
        comparisons.append({
            "feature": feature_name,
            "category": payload["category"],
            "source_product": comparison["source_product"],
            "source_status": comparison["source_status"],
            "competitor_statuses": comparison["competitor_statuses"],
            "functional_gap": comparison["functional_gap"],
            "depth_gap": comparison["depth_gap"],
            "evidence_gap": comparison["evidence_gap"],
            "analysis": (
                "Potential competitive gap for the source product."
                if comparison["functional_gap"]
                else "No clear functional gap detected from the available evidence."
            ),
            "recommendation": (
                "Investigate whether the missing capability should be considered for future development."
                if comparison["functional_gap"]
                else "Continue evidence collection to validate maturity and coverage."
            ),
        })

    capability_matrix = []
    details_by_capability: Dict[str, Dict[str, Any]] = {}
    for row in normalized_rows:
        capability = str(row.get("feature", "")).strip()
        product_name = str(row.get("product", "")).strip()
        if not capability:
            continue
        details = details_by_capability.setdefault(capability, {"capability": capability, "category": row.get("category", "Other"), "products": {}})
        details["products"][product_name] = {
            "status": normalize_capability_status(row.get("status", "Unknown")),
            "matrix_status": normalize_matrix_status(row.get("status", "Unknown")),
            "evidence": row.get("evidence", "Not enough evidence"),
            "source": row.get("source", row.get("source_type", "unknown")),
            "confidence": normalize_confidence(row.get("confidence", "Unknown")),
            "evidence_status": normalize_evidence_status(row.get("evidence_status", "Unknown")),
        }

    for capability, info in sorted(details_by_capability.items(), key=lambda item: item[0]):
        row = {"capability": capability, "category": info["category"]}
        for product_name in product_names:
            product_details = info["products"].get(product_name, {})
            row[product_name] = product_details.get("status", "Not Found")
        capability_matrix.append(row)

    comparison_matrix = []
    for row in capability_matrix:
        display_row = {"capability": row.get("capability", "Unknown"), "category": row.get("category", "Other")}
        for product_name in product_names:
            display_row[product_name] = normalize_matrix_status(row.get(product_name, "Unknown"))
        comparison_matrix.append(display_row)

    business_insights = generate_business_insights(source_product, [p for p in product_names if p != str(source_product).strip()], normalized_rows)

    dataset = {
        "source_product": str(source_product).strip(),
        "products": products,
        "categories": taxonomy,
        "feature_rows": normalized_rows,
        "comparisons": comparisons,
        "capability_matrix": capability_matrix,
        "comparison_matrix": comparison_matrix,
        "business_insights": business_insights,
        "comparison_csv": generate_comparison_csv({"products": products, "comparison_matrix": comparison_matrix}),
        "evidence_csv": generate_evidence_csv({"feature_rows": normalized_rows}),
    }
    return dataset
