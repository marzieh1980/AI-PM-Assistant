import pytest

from competitive_analysis import (
    DEFAULT_CATEGORIES,
    normalize_capability_name,
    normalize_capability_status,
    build_taxonomy,
    compare_capability_rows,
    build_competitive_dataset,
    generate_business_insights,
    normalize_matrix_status,
)


def test_default_taxonomy_contains_required_categories():
    categories = build_taxonomy(DEFAULT_CATEGORIES)
    names = {c["name"] for c in categories}
    assert "Variable Data / Personalization" in names
    assert "Database Connectivity" in names
    assert "Security" in names


def test_capability_status_normalization_keeps_standard_values():
    assert normalize_capability_status("Supported") == "Supported"
    assert normalize_capability_status("partially supported") == "Partially Supported"
    assert normalize_capability_status("not found") == "Not Found"
    assert normalize_capability_status("unknown") == "Unknown"


def test_compare_capability_rows_flags_functional_gap_and_depth_gap():
    rows = [
        {
            "product": "APM Print",
            "feature": "Advanced color calibration",
            "category": "Color Management",
            "status": "Not Found",
            "evidence_status": "Not found",
        },
        {
            "product": "EFI",
            "feature": "Advanced color calibration",
            "category": "Color Management",
            "status": "Supported",
            "evidence_status": "Confirmed",
        },
        {
            "product": "PlanetPress",
            "feature": "Advanced color calibration",
            "category": "Color Management",
            "status": "Supported",
            "evidence_status": "Confirmed",
        },
    ]

    result = compare_capability_rows(rows, source_product="APM Print")
    assert result["functional_gap"] is True
    assert result["evidence_gap"] is False
    assert "APM Print" in result["source_product"]


def test_build_competitive_dataset_keeps_machine_readable_structure():
    dataset = build_competitive_dataset(
        source_product="APM Print",
        competitor_products=["EFI", "PlanetPress"],
        categories=["Variable Data / Personalization", "Color Management"],
        feature_rows=[
            {
                "product": "APM Print",
                "feature": "Dynamic text personalization",
                "category": "Variable Data / Personalization",
                "status": "Supported",
                "evidence_status": "Confirmed",
                "source_type": "document",
                "confidence": "High",
            },
            {
                "product": "EFI",
                "feature": "Dynamic text personalization",
                "category": "Variable Data / Personalization",
                "status": "Supported",
                "evidence_status": "Confirmed",
                "source_type": "url",
                "confidence": "High",
            },
        ],
    )

    assert dataset["source_product"] == "APM Print"
    assert dataset["products"][0]["name"] == "APM Print"
    assert dataset["comparisons"][0]["feature"] == "Variable Text"


def test_normalize_capability_name_unifies_synonyms():
    assert normalize_capability_name("dynamic image support") == "Variable Images"
    assert normalize_capability_name("variable text personalization") == "Variable Text"
    assert normalize_capability_name("conditional rendering") == "Conditional Rendering"


def test_build_competitive_dataset_builds_common_matrix():
    dataset = build_competitive_dataset(
        source_product="APM Print",
        competitor_products=["EFI", "PrintShop Mail"],
        categories=["Variable Data / Personalization", "Variable Images / Graphics"],
        feature_rows=[
            {
                "product": "APM Print",
                "feature": "variable text",
                "category": "Variable Data / Personalization",
                "status": "Supported",
                "evidence_status": "Confirmed",
            },
            {
                "product": "EFI",
                "feature": "dynamic image support",
                "category": "Variable Images / Graphics",
                "status": "Supported",
                "evidence_status": "Confirmed",
            },
            {
                "product": "PrintShop Mail",
                "feature": "variable image support",
                "category": "Variable Images / Graphics",
                "status": "Not Found",
                "evidence_status": "Not found",
            },
        ],
    )

    matrix = dataset["capability_matrix"]
    capability_names = {row["capability"] for row in matrix}
    assert "Variable Text" in capability_names
    assert "Variable Images" in capability_names
    assert any(row["APM Print"] == "Supported" for row in matrix if row["capability"] == "Variable Text")
    assert any(row["PrintShop Mail"] == "Not Found" for row in matrix if row["capability"] == "Variable Images")


def test_generate_business_insights_and_matrix_status_are_generic():
    rows = [
        {
            "product": "Source App",
            "feature": "Workflow automation",
            "category": "Workflow & Automation",
            "status": "Partially Supported",
            "evidence_status": "Confirmed",
            "evidence": "Limited rules only.",
        },
        {
            "product": "Competitor X",
            "feature": "Workflow automation",
            "category": "Workflow & Automation",
            "status": "Supported",
            "evidence_status": "Confirmed",
            "evidence": "Supports full automation and triggers.",
        },
    ]

    matrix_status = normalize_matrix_status("Partially Supported")
    assert matrix_status == "Partially"

    insights = generate_business_insights("Source App", ["Competitor X"], rows)
    assert "strengths" in insights
    assert "improvement_priorities" in insights
    assert "Source App" in insights["source_product"]
