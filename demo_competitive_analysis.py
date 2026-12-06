#!/usr/bin/env python
"""
Quick demo of Competitive Analysis Phase 1

This script shows how to:
1. Extract capabilities from documents
2. Normalize them against the taxonomy
3. Compare products
4. Generate a structured dataset

Run with: python demo_competitive_analysis.py
"""

import json
from pathlib import Path

from competitive_analysis import (
    build_competitive_dataset,
    extract_capability_rows,
    build_taxonomy,
    DEFAULT_CATEGORIES,
)


def demo():
    print("\n" + "=" * 80)
    print("COMPETITIVE PRODUCT ANALYSIS – PHASE 1 DEMO")
    print("=" * 80 + "\n")

    # ─────────────────────────────────────────────────────────────
    # 1. Define products
    # ─────────────────────────────────────────────────────────────
    SOURCE_PRODUCT = "APM Print"
    COMPETITORS = ["EFI", "PrintShop Mail"]
    CATEGORIES = DEFAULT_CATEGORIES

    print("SOURCE PRODUCT:")
    print(f"  {SOURCE_PRODUCT}\n")
    print("COMPETITORS:")
    for c in COMPETITORS:
        print(f"  - {c}")
    print(f"\nCategorizing by {len(CATEGORIES)} functional categories.\n")

    # ─────────────────────────────────────────────────────────────
    # 2. Load evidence documents
    # ─────────────────────────────────────────────────────────────
    doc_dir = Path(__file__).parent / "sample_data"
    
    product_docs = {
        "APM Print": [str(doc_dir / "apm_print_product_info.txt")],
        "EFI": [str(doc_dir / "efi_product_overview.txt")],
        "PrintShop Mail": [str(doc_dir / "printshop_mail_info.txt")],
    }

    print("─" * 80)
    print("PHASE 1: EVIDENCE COLLECTION")
    print("─" * 80)

    for product_name, doc_paths in product_docs.items():
        print(f"\n[{product_name}]")
        for doc_path in doc_paths:
            p = Path(doc_path)
            if p.exists():
                size = p.stat().st_size
                print(f"  ✓ Loaded: {p.name} ({size} bytes)")
            else:
                print(f"  ✗ Not found: {doc_path}")

    # ─────────────────────────────────────────────────────────────
    # 3. Extract capabilities (this would use Ollama in real use)
    # ─────────────────────────────────────────────────────────────
    print("\n" + "─" * 80)
    print("PHASE 1: FEATURE EXTRACTION")
    print("─" * 80)
    print("\n(Note: In a real deployment, this would call Ollama LLM)")
    print("For this demo, we'll show the expected data structure.\n")

    # ─────────────────────────────────────────────────────────────
    # 4. Build the structured dataset
    # ─────────────────────────────────────────────────────────────
    sample_features = [
        {
            "product": "APM Print",
            "feature": "Variable data / text personalization",
            "category": "Variable Data / Personalization",
            "status": "Supported",
            "description": "Supports text merge fields from database",
            "evidence": "Documentation states 'Dynamic text personalization based on variable data'",
            "source_type": "document",
            "confidence": "High",
            "notes": "Core feature",
            "evidence_status": "Confirmed",
        },
        {
            "product": "APM Print",
            "feature": "Variable graphics / images",
            "category": "Variable Images / Graphics",
            "status": "Not Found",
            "description": "No mention of variable image support beyond static embedded graphics",
            "evidence": "Not described in the available documentation",
            "source_type": "document",
            "confidence": "Unknown",
            "notes": "Limitations section states 'Limited to images embedded in templates only'",
            "evidence_status": "Not found",
        },
        {
            "product": "APM Print",
            "feature": "Advanced color calibration",
            "category": "Color Management",
            "status": "Not Found",
            "description": "Basic color output only, no advanced calibration mentioned",
            "evidence": "Documentation states 'Basic color output support (RGB/CMYK)' and 'No advanced color calibration'",
            "source_type": "document",
            "confidence": "High",
            "notes": "Explicit limitation listed",
            "evidence_status": "Confirmed",
        },
        {
            "product": "EFI",
            "feature": "Variable data / text personalization",
            "category": "Variable Data / Personalization",
            "status": "Supported",
            "description": "Full variable data support including text and images",
            "evidence": "Documentation states 'Full variable data support: text, images, barcodes, QR codes'",
            "source_type": "document",
            "confidence": "High",
            "notes": "Core product feature",
            "evidence_status": "Confirmed",
        },
        {
            "product": "EFI",
            "feature": "Variable graphics / images",
            "category": "Variable Images / Graphics",
            "status": "Supported",
            "description": "Full image variable support with dynamic sizing and cropping",
            "evidence": "Documentation explicitly lists 'Image variable support with dynamic sizing and cropping'",
            "source_type": "document",
            "confidence": "High",
            "notes": "",
            "evidence_status": "Confirmed",
        },
        {
            "product": "EFI",
            "feature": "Advanced color calibration",
            "category": "Color Management",
            "status": "Supported",
            "description": "Advanced color calibration with ICC profiles and spectrophotometer integration",
            "evidence": "Documentation states 'Advanced color calibration and profiling, ICC color profile support, Spectrophotometer integration'",
            "source_type": "document",
            "confidence": "High",
            "notes": "Enterprise-grade capability",
            "evidence_status": "Confirmed",
        },
        {
            "product": "PrintShop Mail",
            "feature": "Variable data / text personalization",
            "category": "Variable Data / Personalization",
            "status": "Partially Supported",
            "description": "Variable text merge supported, but with limitations on nested structures",
            "evidence": "Documentation states 'Variable text data merge' and 'Limited support for repeating sections'",
            "source_type": "document",
            "confidence": "High",
            "notes": "Limited to simple merges",
            "evidence_status": "Confirmed",
        },
        {
            "product": "PrintShop Mail",
            "feature": "Variable graphics / images",
            "category": "Variable Images / Graphics",
            "status": "Not Found",
            "description": "No variable graphics support mentioned",
            "evidence": "Not described in documentation; 'KNOWN LIMITATIONS' section lists 'No variable graphics support'",
            "source_type": "document",
            "confidence": "High",
            "notes": "Explicitly listed as limitation",
            "evidence_status": "Confirmed",
        },
        {
            "product": "PrintShop Mail",
            "feature": "Advanced color calibration",
            "category": "Color Management",
            "status": "Not Found",
            "description": "No advanced color management or calibration",
            "evidence": "Documentation states 'No advanced color management or calibration, No color profiling support'",
            "source_type": "document",
            "confidence": "High",
            "notes": "Explicitly listed as limitation",
            "evidence_status": "Confirmed",
        },
    ]

    dataset = build_competitive_dataset(
        source_product=SOURCE_PRODUCT,
        competitor_products=COMPETITORS,
        categories=CATEGORIES,
        feature_rows=sample_features,
    )

    print("\n" + "─" * 80)
    print("PHASE 1: STRUCTURED DATASET")
    print("─" * 80)

    print(f"\nSource Product: {dataset['source_product']}")
    print(f"Products Analyzed: {[p['name'] for p in dataset['products']]}")
    print(f"Categories: {len(dataset['categories'])}")
    print(f"Features Extracted: {len(dataset['feature_rows'])}")
    print(f"Comparisons Generated: {len(dataset['comparisons'])}")

    # ─────────────────────────────────────────────────────────────
    # 5. Display comparisons
    # ─────────────────────────────────────────────────────────────
    print("\n" + "─" * 80)
    print("COMPETITIVE COMPARISON SUMMARY")
    print("─" * 80)

    for comp in dataset["comparisons"]:
        print(f"\n[{comp['feature'].upper()}]")
        print(f"  Category: {comp['category']}")
        print(f"  Source ({SOURCE_PRODUCT}): {comp['source_status']}")
        print(f"  Competitors: {comp['competitor_statuses']}")
        print(f"  Functional Gap: {comp['functional_gap']}")
        print(f"  Depth Gap: {comp['depth_gap']}")
        print(f"  Analysis: {comp['analysis']}")

    # ─────────────────────────────────────────────────────────────
    # 6. Export
    # ─────────────────────────────────────────────────────────────
    print("\n" + "─" * 80)
    print("EXPORT DATASET")
    print("─" * 80)

    output_file = Path(__file__).parent / "competitive_analysis_demo_output.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(dataset, f, indent=2, ensure_ascii=False)

    print(f"\nDataset exported to: {output_file}")
    print(f"Size: {output_file.stat().st_size} bytes")

    print("\n" + "=" * 80)
    print("DEMO COMPLETE")
    print("=" * 80)
    print("\nKey Findings:")
    print("  ✓ APM Print: Competitive on basic text personalization")
    print("  ✗ APM Print: Gap on variable graphics and color management")
    print("  ✓ EFI: More advanced in graphics, color calibration, and automation")
    print("  ✓ PrintShop Mail: Limited scope, not competitive on advanced features")
    print("\nNext: Load this dataset into Phase 2 dashboards for visualization.")
    print()


if __name__ == "__main__":
    demo()
